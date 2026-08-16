import { Component, OnInit, ViewChild, ElementRef, AfterViewChecked, ChangeDetectorRef } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { environment } from '../../environments/environment';
import { marked } from 'marked';
import { ChatFeedbackPayload, ChatFeedbackService, ChatFeedbackStatus } from '../services/chat-feedback.service';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  htmlContent?: SafeHtml;
  timestamp: Date;
}

@Component({
  standalone: false,
  selector: 'app-chat',
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.scss']
})
export class ChatComponent implements OnInit, AfterViewChecked {
  @ViewChild('messagesContainer') private messagesContainer!: ElementRef;

  messages: Message[] = [];
  userInput: string = '';
  isLoading: boolean = false;
  apiUrl = environment.apiUrl;
  private shouldScroll = false;
  feedbackStatus: ChatFeedbackStatus | null = null;
  feedbackPanelOpen = false;
  feedbackSubmitting = false;
  feedbackSubmitError = '';

  constructor(
    private sanitizer: DomSanitizer,
    private cdr: ChangeDetectorRef,
    private chatFeedbackService: ChatFeedbackService,
  ) {
    // Configure marked for better markdown rendering
    marked.setOptions({
      breaks: true,
      gfm: true
    });
  }

  async ngOnInit() {
    const saved = localStorage.getItem('chatHistory');
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        this.messages = parsed.map((msg: any) => ({
          role: msg.className === 'outgoing' ? 'user' : 'assistant',
          content: msg.content,
          htmlContent: msg.className === 'incoming'
            ? this.sanitizer.bypassSecurityTrustHtml(msg.htmlContent || this.processMarkdownSync(msg.content))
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
    const rawMarkdown = this.extractMarkdown(text);
    let htmlContent = marked.parse(rawMarkdown) as string;
    htmlContent = this.removeWrapperPTags(htmlContent);
    return this.convertTextToLink(htmlContent);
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

  async resetConversation() {
    try {
      await fetch(`${this.apiUrl}/reset-context`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' }
      });
    } catch (error) {
      console.error('Error resetting conversation:', error);
    }
    await this.loadFeedbackStatus();
    this.feedbackPanelOpen = false;
    this.feedbackSubmitError = '';
  }

  addWelcomeMessage() {
    const welcomeText = `Xin chào! Tôi là chatbot hỗ trợ của Khoa Công nghệ Thông tin - Đại học Công Thương TP.HCM. 👋
Hãy đặt câu hỏi của bạn! 😊`;

    this.messages.push({
      role: 'assistant',
      content: welcomeText,
      htmlContent: this.sanitizer.bypassSecurityTrustHtml(this.processMarkdownSync(welcomeText)),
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

    try {
      const response = await fetch(`${this.apiUrl}/chat`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: userMessage })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      this.feedbackStatus = data.feedback || this.feedbackStatus;

      const rawMarkdown = this.extractMarkdown(data.message);
      let htmlContent = await marked.parse(rawMarkdown);
      htmlContent = this.removeWrapperPTags(htmlContent);
      htmlContent = this.convertTextToLink(htmlContent);

      this.messages.push({
        role: 'assistant',
        content: data.message,
        htmlContent: this.sanitizer.bypassSecurityTrustHtml(htmlContent),
        timestamp: new Date()
      });
      this.saveMessages();
      this.shouldScroll = true;
      this.cdr.detectChanges();

    } catch (error) {
      console.error('Error sending message:', error);
      this.messages.push({
        role: 'assistant',
        content: 'Xin lỗi, đã có lỗi xảy ra. Vui lòng thử lại sau. 😔',
        timestamp: new Date()
      });
      this.saveMessages();
      this.shouldScroll = true;
      this.cdr.detectChanges();
    } finally {
      this.isLoading = false;
      this.cdr.detectChanges();
    }
  }

  handleKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  clearChat() {
    this.messages = [];
    this.resetConversation();
    localStorage.removeItem('chatHistory');
    this.addWelcomeMessage();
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
      htmlContent: msg.role === 'assistant'
        ? (msg.htmlContent as any)?.changingThisBreaksApplicationSecurity || ''
        : undefined
    }));
    localStorage.setItem('chatHistory', JSON.stringify(toSave));
  }

  private extractMarkdown(text: string): string {
    // Remove ```markdown wrapper if present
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

  private scrollToBottom() {
    try {
      this.messagesContainer.nativeElement.scrollTop =
        this.messagesContainer.nativeElement.scrollHeight;
    } catch (err) {
      console.error('Scroll error:', err);
    }
  }
}
