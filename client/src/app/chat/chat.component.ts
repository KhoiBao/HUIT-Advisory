import { Component, OnInit, OnDestroy, ViewChild, ElementRef, AfterViewChecked, ChangeDetectorRef } from '@angular/core';
import { environment } from '../../environments/environment';
import { ChatStreamService, ChatSource } from '../services/chat-stream.service';
import { ChatFeedbackPayload, ChatFeedbackService, ChatFeedbackStatus } from '../services/chat-feedback.service';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  htmlContent?: string;
  sources?: ChatSource[];
  timestamp: Date;
}

@Component({
  standalone: false,
  selector: 'app-chat',
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.scss']
})
export class ChatComponent implements OnInit, AfterViewChecked, OnDestroy {
  @ViewChild('messagesContainer') private messagesContainer!: ElementRef;

  messages: Message[] = [];
  userInput: string = '';
  isLoading: boolean = false;
  apiUrl = environment.apiUrl;
  streamStatus = '';
  private streamController?: AbortController;

  ngOnDestroy() { this.streamController?.abort(); }

  private shouldScroll = false;
  feedbackStatus: ChatFeedbackStatus | null = null;
  feedbackPanelOpen = false;
  feedbackSubmitting = false;
  feedbackSubmitError = '';

  constructor(
    private chatStream: ChatStreamService,
    private cdr: ChangeDetectorRef,
    private chatFeedbackService: ChatFeedbackService,
  ) {}

  async ngOnInit() {
    const saved = localStorage.getItem('chatHistory');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        this.messages = parsed.map((msg: any) => ({
          role: msg.className === 'outgoing' ? 'user' : 'assistant',
          content: msg.content,
          sources: msg.sources || [],
          htmlContent: msg.className === 'incoming'
            ? this.processMarkdownSync(msg.content)
            : undefined,
          timestamp: new Date()
        }));
      } catch {
        this.initWelcomeMessage();
      }
    } else {
      this.initWelcomeMessage();
    }

    await this.loadFeedbackStatus();
  }

  private async loadFeedbackStatus() {
    try {
      this.feedbackStatus = await this.chatFeedbackService.getStatus();
    } catch (error) {
      console.error('Error loading feedback status:', error);
    }
  }

  private processMarkdownSync(text: string): string {
    return this.chatStream.render(text);
  }

  private initWelcomeMessage() {
    this.messages = [];
    this.addWelcomeMessage();
    this.saveMessages();
  }

  ngAfterViewChecked() {
    if (this.shouldScroll) {
      this.scrollToBottom();
      this.shouldScroll = false;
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
      this.feedbackPanelOpen = false;
      this.feedbackSubmitError = '';
      await this.loadFeedbackStatus();
      return true;
    } catch (error) {
      console.error('Error resetting conversation:', error);
      this.messages.push({ role: 'assistant', content: 'Không thể xóa hội thoại. Vui lòng thử lại.', htmlContent: 'Không thể xóa hội thoại. Vui lòng thử lại.', timestamp: new Date() });
      return false;
    } finally {
      this.isLoading = false;
      this.streamStatus = '';
      this.cdr.detectChanges();
    }
  }

  addWelcomeMessage() {
    const welcomeText = `Xin chào! Tôi là chatbot hỗ trợ của Khoa Công nghệ Thông tin - Đại học Công Thương TP.HCM. 👋
Hãy đặt câu hỏi của bạn! 😊`;

    this.messages.push({
      role: 'assistant',
      content: welcomeText,
      htmlContent: this.processMarkdownSync(welcomeText),
      timestamp: new Date()
    });
    this.shouldScroll = true;
  }

  async sendMessage() {
    if (!this.userInput.trim() || this.isLoading) return;

    const userMessage = this.userInput.trim();
    this.userInput = '';

    // Add user message
    this.messages.push({
      role: 'user',
      content: userMessage,
      timestamp: new Date()
    });
    this.saveMessages();
    this.shouldScroll = true;

    this.isLoading = true;

    const controller = new AbortController();
    this.streamController = controller;
    this.streamStatus = 'Đang tìm tài liệu…';
    const reply: Message = {
      role: 'assistant',
      content: '', htmlContent: '', sources: [], timestamp: new Date()
    };
    this.messages.push(reply);
    try {
      await this.chatStream.send(userMessage, controller.signal, event => {
        if (controller.signal.aborted) return;
        if (event.type === 'status') this.streamStatus = event.message || '';
        if (event.type === 'sources') reply.sources = event.sources || [];
        if (event.type === 'delta') {
          reply.content += event.text || '';
          reply.htmlContent = this.processMarkdownSync(reply.content);
          this.streamStatus = '';
        }
        if (event.type === 'done') {
          this.feedbackStatus = event.feedback || this.feedbackStatus;
          this.saveMessages();
        }
        this.shouldScroll = true;
        this.cdr.detectChanges();
      });
    } catch (error: any) {
      if (!controller.signal.aborted) {
        reply.content += '\n\n' + (error.message || 'Câu trả lời bị gián đoạn. Vui lòng thử lại.');
        reply.htmlContent = this.processMarkdownSync(reply.content);
        this.saveMessages();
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

  handleKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  async clearChat() {
    if (!await this.resetConversation()) return;
    this.messages = [];
    localStorage.removeItem('chatHistory');
    this.addWelcomeMessage();
    this.saveMessages();
  }

  async toggleFeedbackPanel() {
    this.feedbackPanelOpen = !this.feedbackPanelOpen;
    this.feedbackSubmitError = '';

    if (this.feedbackPanelOpen && (this.feedbackStatus?.notification_count || 0) > 0) {
      try {
        this.feedbackStatus = await this.chatFeedbackService.markNotificationSeen();
      } catch (error) {
        console.error('Error marking feedback notification as seen:', error);
      }
    }
  }

  closeFeedbackPanel() {
    this.feedbackPanelOpen = false;
    this.feedbackSubmitError = '';
  }

  async submitFeedback(payload: ChatFeedbackPayload) {
    this.feedbackSubmitting = true;
    this.feedbackSubmitError = '';

    try {
      const result = await this.chatFeedbackService.submitFeedback(payload);
      this.feedbackStatus = result.status;
    } catch (error: any) {
      this.feedbackSubmitError = error?.message || 'Không thể gửi đánh giá. Vui lòng thử lại.';
    } finally {
      this.feedbackSubmitting = false;
      this.cdr.detectChanges();
    }
  }
  private saveMessages() {
    const toSave = this.messages.map(msg => ({
      className: msg.role === 'user' ? 'outgoing' : 'incoming',
      content: msg.content,
      sources: msg.sources || []
    }));
    localStorage.setItem('chatHistory', JSON.stringify(toSave));
  }

  private scrollToBottom() {
    try {
      this.messagesContainer.nativeElement.scrollTop =
        this.messagesContainer.nativeElement.scrollHeight;
    } catch (err) {
      console.error('Scroll error:', err);
    }
  }
}
