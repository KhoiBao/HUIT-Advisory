import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { ChatFeedbackPayload, ChatFeedbackService, ChatFeedbackStatus } from '../services/chat-feedback.service';

@Component({
  standalone: false,
  selector: 'app-home',
  templateUrl: './home.component.html',
  styleUrls: ['./home.component.scss']
})
export class HomeComponent {
  feedbackStatus: ChatFeedbackStatus | null = null;
  feedbackPanelOpen = false;
  feedbackSubmitting = false;
  feedbackSubmitError = '';

  constructor(
    private chatFeedbackService: ChatFeedbackService,
    private cdr: ChangeDetectorRef,
  ) {}

  async ngOnInit(): Promise<void> {
    await this.loadFeedbackStatus();
  }

  async loadFeedbackStatus(): Promise<void> {
    try {
      this.feedbackStatus = await this.chatFeedbackService.getStatus();
      this.cdr.detectChanges();
    } catch (error) {
      console.error('Error loading feedback status:', error);
    }
  }

  handleFeedbackStatusChange(status: ChatFeedbackStatus | null): void {
    this.feedbackStatus = status;
    this.cdr.detectChanges();
  }

  async toggleFeedbackPanel(): Promise<void> {
    this.feedbackPanelOpen = !this.feedbackPanelOpen;
    this.feedbackSubmitError = '';

    if (this.feedbackPanelOpen && (this.feedbackStatus?.notification_count || 0) > 0) {
      try {
        this.feedbackStatus = await this.chatFeedbackService.markNotificationSeen();
        this.cdr.detectChanges();
      } catch (error) {
        console.error('Error marking feedback notification as seen:', error);
      }
    }
  }

  closeFeedbackPanel(): void {
    this.feedbackPanelOpen = false;
    this.feedbackSubmitError = '';
  }

  async submitFeedback(payload: ChatFeedbackPayload): Promise<void> {
    this.feedbackSubmitting = true;
    this.feedbackSubmitError = '';

    try {
      const result = await this.chatFeedbackService.submitFeedback(payload);
      this.feedbackStatus = result.status;
      this.cdr.detectChanges();
    } catch (error: any) {
      this.feedbackSubmitError = error?.message || 'Không thể gửi đánh giá. Vui lòng thử lại.';
    } finally {
      this.feedbackSubmitting = false;
      this.cdr.detectChanges();
    }
  }
}
