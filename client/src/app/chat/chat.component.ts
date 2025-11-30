import { Component, OnInit, ViewChild, ElementRef, AfterViewChecked } from '@angular/core';
import { environment } from '../../environments/environment';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
}

@Component({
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

  ngOnInit() {
    this.resetConversation();
    this.addWelcomeMessage();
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
  }

  addWelcomeMessage() {
    this.messages.push({
      role: 'assistant',
      content: 'Xin chào! Tôi là chatbot hỗ trợ của Khoa Công nghệ Thông tin. Bạn có thể hỏi tôi về chương trình đào tạo, tuyển sinh, hoặc các hoạt động của khoa. 😊',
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

      // Add assistant message
      this.messages.push({
        role: 'assistant',
        content: data.message,
        timestamp: new Date()
      });
      this.shouldScroll = true;

    } catch (error) {
      console.error('Error sending message:', error);
      this.messages.push({
        role: 'assistant',
        content: 'Xin lỗi, đã có lỗi xảy ra. Vui lòng thử lại sau. 😔',
        timestamp: new Date()
      });
      this.shouldScroll = true;
    } finally {
      this.isLoading = false;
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
    this.addWelcomeMessage();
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
