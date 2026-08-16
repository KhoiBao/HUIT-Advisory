import { AfterViewInit, Component, OnInit, ViewChild, ElementRef, Renderer2, ChangeDetectorRef, EventEmitter, Output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CommonModule } from '@angular/common';
import { marked } from 'marked';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { Router } from '@angular/router';
import { environment } from '../../environments/environment';
import { ChatFeedbackService, ChatFeedbackStatus } from '../services/chat-feedback.service';

interface ChatMessage {
  className: 'outgoing' | 'incoming';
  content: string;
  htmlContent?: SafeHtml;
}

@Component({
  selector: 'app-chatbot',
  standalone: true,
  imports: [FormsModule, CommonModule],
  templateUrl: './chatbot.component.html',
  styleUrls: ['./chatbot.component.scss']
})
export class ChatbotComponent implements OnInit, AfterViewInit {

  @ViewChild('chatbox') chatboxRef!: ElementRef<HTMLUListElement>;
  @ViewChild('chatInput') chatInputRef!: ElementRef<HTMLTextAreaElement>;
  @Output() feedbackStatusChange = new EventEmitter<ChatFeedbackStatus | null>();
  isChatbotOpen: boolean = false;
  userMessage: string = '';
  chatHistory: ChatMessage[] = [];
  inputInitHeight: number = 0;
  isLoading: boolean = false;
  apiUrl = environment.apiUrl;
  feedbackStatus: ChatFeedbackStatus | null = null;

  constructor(
    private sanitizer: DomSanitizer,
    private renderer: Renderer2,
    private router: Router,
    private cdr: ChangeDetectorRef,
    private chatFeedbackService: ChatFeedbackService,
  ) {
    marked.setOptions({
      breaks: true,
      gfm: true
    });
  }

  async ngOnInit(): Promise<void> {
    const savedHistory = localStorage.getItem('chatHistory');
    if (savedHistory) {
      try {
        const parsed = JSON.parse(savedHistory);
        this.chatHistory = parsed.map((msg: any) => ({
          className: msg.className,
          content: msg.content,
          htmlContent: msg.className === 'incoming'
            ? this.sanitizer.bypassSecurityTrustHtml(
                msg.htmlContent || this.processMarkdownSync(msg.content)
              )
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
      htmlContent: this.sanitizer.bypassSecurityTrustHtml(this.processMarkdownSync(welcomeText))
    }];
    this.saveChatHistory();
  }

  private processMarkdownSync(text: string): string {
    const rawMarkdown = this.extractMarkdown(text);
    let htmlContent = marked.parse(rawMarkdown) as string;
    htmlContent = this.removeWrapperPTags(htmlContent);
    return this.convertTextToLink(htmlContent);
  }

  ngAfterViewInit(): void {
    if (this.chatInputRef) {
      this.inputInitHeight = this.chatInputRef.nativeElement.scrollHeight;
    }
  }

  async resetConversation(): Promise<void> {
    try {
      await fetch(`${this.apiUrl}/reset-context`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' }
      });
    } catch (error) {
      console.error('Error resetting conversation:', error);
    }
    localStorage.removeItem('chatHistory');
    this.initWelcomeMessage();
    await this.loadFeedbackStatus();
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
    try {
      const response = await fetch(`${this.apiUrl}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ message: userMessage })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      this.feedbackStatus = data.feedback || this.feedbackStatus;
      this.feedbackStatusChange.emit(this.feedbackStatus);
      this.cdr.detectChanges();

      const rawMarkdown = this.extractMarkdown(data.message);
      let htmlContent = await marked.parse(rawMarkdown);
      htmlContent = this.removeWrapperPTags(htmlContent);
      htmlContent = this.convertTextToLink(htmlContent);

      this.chatHistory.push({
        className: 'incoming',
        content: data.message,
        htmlContent: this.sanitizer.bypassSecurityTrustHtml(htmlContent)
      });
      this.saveChatHistory();
      this.scrollToBottom();
      this.cdr.detectChanges();

    } catch (error: any) {
      console.error("Error occurred:", error);
      let errorMessage = "Oops! Có lỗi xảy ra. Vui lòng thử lại.";

      if (error.message.includes("Failed to fetch")) {
        errorMessage = "Không thể kết nối đến máy chủ. Vui lòng kiểm tra kết nối mạng hoặc thử lại sau.";
      } else if (error.message.includes("HTTP error")) {
        errorMessage = `Oops! Có lỗi xảy ra (${error.message}). Vui lòng thử lại.`;
      }

      this.chatHistory.push({
        className: 'incoming',
        content: errorMessage,
        htmlContent: this.sanitizer.bypassSecurityTrustHtml(`<div class="error">${errorMessage}</div>`)
      });
      this.saveChatHistory();
      this.scrollToBottom();
      this.cdr.detectChanges();
    } finally {
      this.isLoading = false;
      this.cdr.detectChanges();
    }
  }

  private saveChatHistory(): void {
    const toSave = this.chatHistory.map(msg => ({
      className: msg.className,
      content: msg.content,
      htmlContent: msg.className === 'incoming'
        ? (msg.htmlContent as any)?.changingThisBreaksApplicationSecurity || ''
        : undefined
    }));
    localStorage.setItem('chatHistory', JSON.stringify(toSave));
  }

  private extractMarkdown(text: string): string {
    const markdownMatch = text.match(/```markdown\s*([\s\S]*?)```/);
    if (markdownMatch) {
      return markdownMatch[1].trim();
    }
    return text;
  }

  private removeWrapperPTags(html: string): string {
    return html.replace(/<p>(.*?)<\/p>/g, (match, content) => {
      if (/<(div|ul|ol|table|blockquote|h[1-6]|hr)/.test(content)) {
        return match;
      }
      return content;
    });
  }

  private convertTextToLink(text: string): string {
    const anchorPattern = /<a href="([^"]+)">([^<]+)<\/a>/gi;
    return text.replace(anchorPattern, function (match, url, innerText) {
      return `<a href="${url}" target="_blank" style="color: blue; text-decoration: underline;">Tại đây</a>`;
    });
  }

  private scrollToBottom(): void {
    setTimeout(() => {
      if (this.chatboxRef) {
        this.chatboxRef.nativeElement.scrollTop = this.chatboxRef.nativeElement.scrollHeight;
      }
    }, 0);
  }
}
