import { AfterViewInit, Component, OnInit, OnDestroy, ViewChild, ElementRef, Renderer2, ChangeDetectorRef, EventEmitter, Output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { ChatStreamService, ChatSource } from '../services/chat-stream.service';
import { Router } from '@angular/router';
import { environment } from '../../environments/environment';
import { ChatFeedbackService, ChatFeedbackStatus } from '../services/chat-feedback.service';

interface ChatMessage {
  className: 'outgoing' | 'incoming';
  content: string;
  htmlContent?: string;
  sources?: ChatSource[];
}

@Component({
  selector: 'app-chatbot',
  standalone: true,
  imports: [FormsModule, CommonModule],
  templateUrl: './chatbot.component.html',
  styleUrls: ['./chatbot.component.scss']
})
export class ChatbotComponent implements OnInit, AfterViewInit, OnDestroy {

  private static readonly DISPLAY_CHARS_PER_TICK = 2;
  private static readonly DISPLAY_INTERVAL_MS = 30;

  @ViewChild('chatbox') chatboxRef!: ElementRef<HTMLUListElement>;
  @ViewChild('chatInput') chatInputRef!: ElementRef<HTMLTextAreaElement>;
  @Output() feedbackStatusChange = new EventEmitter<ChatFeedbackStatus | null>();
  isChatbotOpen: boolean = false;
  userMessage: string = '';
  chatHistory: ChatMessage[] = [];
  inputInitHeight: number = 0;
  isLoading: boolean = false;
  apiUrl = environment.apiUrl;
  streamStatus = '';
  private streamController?: AbortController;
  private displayQueue: Promise<void> = Promise.resolve();

  ngOnDestroy() { this.streamController?.abort(); }

  feedbackStatus: ChatFeedbackStatus | null = null;

  constructor(
    private chatStream: ChatStreamService,
    private renderer: Renderer2,
    private router: Router,
    private cdr: ChangeDetectorRef,
    private chatFeedbackService: ChatFeedbackService,
  ) {}

  async ngOnInit(): Promise<void> {
    const savedHistory = localStorage.getItem('chatHistory');
    if (savedHistory) {
      try {
        const parsed = JSON.parse(savedHistory);
        this.chatHistory = parsed.map((msg: any) => ({
          className: msg.className,
          content: msg.content,
          sources: msg.sources || [],
          htmlContent: msg.className === 'incoming'
            ? this.processMarkdownSync(msg.content)
            : undefined
        }));
      } catch {
        this.initWelcomeMessage();
      }
    } else {
      this.initWelcomeMessage();
    }

    await this.loadFeedbackStatus();
  }

  private async loadFeedbackStatus(): Promise<void> {
    try {
      this.feedbackStatus = await this.chatFeedbackService.getStatus();
      this.feedbackStatusChange.emit(this.feedbackStatus);
      this.cdr.detectChanges();
    } catch (error) {
      console.error('Error loading feedback status:', error);
    }
  }

  private initWelcomeMessage(): void {
    const welcomeText = `Xin chào! Tôi là chatbot hỗ trợ của Khoa Công nghệ Thông tin - Đại học Công Thương TP.HCM. 👋
Hãy đặt câu hỏi của bạn! 😊`;
    this.chatHistory = [{
      className: 'incoming',
      content: welcomeText,
      htmlContent: this.processMarkdownSync(welcomeText)
    }];
    this.saveChatHistory();
  }

  private processMarkdownSync(text: string): string {
    return this.chatStream.render(text);
  }

  ngAfterViewInit(): void {
    if (this.chatInputRef) {
      this.inputInitHeight = this.chatInputRef.nativeElement.scrollHeight;
    }
  }

  async resetConversation(): Promise<boolean> {
    this.streamController?.abort();
    this.streamController = undefined;
    this.isLoading = true;
    this.streamStatus = 'Đang xóa hội thoại…';
    try {
      const response = await fetch(`${this.apiUrl}/reset-context`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' }
      });
      if (!response.ok) throw new Error('Reset failed');
      localStorage.removeItem('chatHistory');
      this.initWelcomeMessage();
      await this.loadFeedbackStatus();
      return true;
    } catch (error) {
      console.error('Error resetting conversation:', error);
      this.chatHistory.push({ className: 'incoming', content: 'Không thể xóa hội thoại. Vui lòng thử lại.', htmlContent: 'Không thể xóa hội thoại. Vui lòng thử lại.' });
      return false;
    } finally {
      this.isLoading = false;
      this.streamStatus = '';
      this.cdr.detectChanges();
    }
  }

  toggleChatbot(): void {
    this.isChatbotOpen = !this.isChatbotOpen;
    if (this.isChatbotOpen) {
      this.renderer.addClass(document.body, 'show-chatbot');
    } else {
      this.renderer.removeClass(document.body, 'show-chatbot');
    }
  }

  closeChatbot(): void {
    this.isChatbotOpen = false;
    this.renderer.removeClass(document.body, 'show-chatbot');
  }

  routeChat(): void {
    this.streamController?.abort();
    this.router.navigate(['/chat']);
  }

  handleEnterKey(event: any): void {
    const keyboardEvent = event as KeyboardEvent;
    if (keyboardEvent.key === "Enter" && !keyboardEvent.shiftKey) {
      keyboardEvent.preventDefault();
      this.handleChat();
    }
  }

  adjustTextareaHeight(): void {
    const textarea = this.chatInputRef.nativeElement;
    textarea.style.height = `${this.inputInitHeight}px`;
    textarea.style.height = `${textarea.scrollHeight}px`;
  }

  handleChat(): void {
    const message = this.userMessage.trim();
    if (!message || this.isLoading) return;

    this.chatHistory.push({
      className: 'outgoing',
      content: message
    });
    this.saveChatHistory();

    this.userMessage = '';

    if (this.chatInputRef) {
      this.chatInputRef.nativeElement.style.height = `${this.inputInitHeight}px`;
    }

    this.scrollToBottom();
    this.isLoading = true;
    this.cdr.detectChanges();

    this.generateResponse(message);
  }

  async generateResponse(userMessage: string): Promise<void> {
    const controller = new AbortController();
    this.streamController = controller;
    this.displayQueue = Promise.resolve();
    this.streamStatus = 'Đang tìm tài liệu…';
    const reply: ChatMessage = {
      className: 'incoming',
      content: '', htmlContent: '', sources: []
    };
    this.chatHistory.push(reply);
    try {
      await this.chatStream.send(userMessage, controller.signal, event => {
        if (controller.signal.aborted) return;
        if (event.type === 'status') this.streamStatus = event.message || '';
        if (event.type === 'sources') reply.sources = event.sources || [];
        if (event.type === 'delta') {
          this.queueTextForDisplay(reply, event.text || '', controller.signal);
          this.streamStatus = '';
        }
        if (event.type === 'done') {
          this.feedbackStatus = event.feedback || this.feedbackStatus;
          this.feedbackStatusChange.emit(this.feedbackStatus);
        }
        this.scrollToBottom();
        this.cdr.detectChanges();
      });
      await this.displayQueue;
      this.saveChatHistory();
    } catch (error: any) {
      if (!controller.signal.aborted) {
        await this.displayQueue;
        reply.content += '\n\n' + (error.message || 'Câu trả lời bị gián đoạn. Vui lòng thử lại.');
        reply.htmlContent = this.processMarkdownSync(reply.content);
        this.saveChatHistory();
      }
    } finally {
      if (this.streamController === controller) {
        this.isLoading = false;
        this.streamStatus = '';
        this.streamController = undefined;
        this.cdr.detectChanges();
      }
    }
  }

  private queueTextForDisplay(reply: ChatMessage, text: string, signal: AbortSignal): void {
    if (!text) return;

    this.displayQueue = this.displayQueue.then(async () => {
      const characters = Array.from(text);
      for (let index = 0; index < characters.length; index += ChatbotComponent.DISPLAY_CHARS_PER_TICK) {
        if (signal.aborted) return;
        reply.content += characters.slice(index, index + ChatbotComponent.DISPLAY_CHARS_PER_TICK).join('');
        reply.htmlContent = this.processMarkdownSync(reply.content);
        this.scrollToBottom();
        this.cdr.detectChanges();
        await new Promise(resolve => setTimeout(resolve, ChatbotComponent.DISPLAY_INTERVAL_MS));
      }
    });
  }

  private saveChatHistory(): void {
    const toSave = this.chatHistory.map(msg => ({
      className: msg.className,
      content: msg.content,
      sources: msg.sources || []
    }));
    localStorage.setItem('chatHistory', JSON.stringify(toSave));
  }

  private scrollToBottom(): void {
    setTimeout(() => {
      if (this.chatboxRef) {
        this.chatboxRef.nativeElement.scrollTop = this.chatboxRef.nativeElement.scrollHeight;
      }
    }, 0);
  }
}
