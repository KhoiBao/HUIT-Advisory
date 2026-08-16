import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ChatFeedbackPayload, ChatFeedbackStatus } from '../services/chat-feedback.service';

type RatingField = keyof Pick<
  ChatFeedbackPayload,
  'response_time_rating' | 'accuracy_rating' | 'reliability_rating' | 'helpfulness_rating'
>;

@Component({
  selector: 'app-chat-feedback',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chat-feedback.component.html',
  styleUrls: ['./chat-feedback.component.scss']
})
export class ChatFeedbackComponent implements OnChanges {
  @Input() status: ChatFeedbackStatus | null = null;
  @Input() panelOpen = false;
  @Input() submitting = false;
  @Input() submitError = '';

  @Output() togglePanel = new EventEmitter<void>();
  @Output() closePanel = new EventEmitter<void>();
  @Output() submitRatings = new EventEmitter<ChatFeedbackPayload>();

  ratings: ChatFeedbackPayload = {
    response_time_rating: 0,
    accuracy_rating: 0,
    reliability_rating: 0,
    helpfulness_rating: 0,
    comment: '',
  };

  readonly criteria: Array<{ key: RatingField; label: string; description: string }> = [
    {
      key: 'response_time_rating',
      label: 'Thời gian phản hồi',
      description: 'Đánh giá tốc độ chatbot phản hồi câu hỏi của bạn.',
    },
    {
      key: 'accuracy_rating',
      label: 'Độ chính xác',
      description: 'Mức độ đúng và sát với nhu cầu câu hỏi của bạn.',
    },
    {
      key: 'reliability_rating',
      label: 'Độ đáng tin',
      description: 'Mức độ bạn tin tưởng nội dung phản hồi từ chatbot.',
    },
    {
      key: 'helpfulness_rating',
      label: 'Mức độ hữu ích',
      description: 'Câu trả lời có giúp bạn giải quyết vấn đề hay không.',
    },
  ];

  ngOnChanges(changes: SimpleChanges): void {
    if (changes['status']?.currentValue?.submitted) {
      this.resetForm();
    }
  }

  setRating(field: RatingField, value: number): void {
    this.ratings[field] = value;
  }

  isFilled(field: RatingField, value: number): boolean {
    return this.ratings[field] >= value;
  }

  canSubmit(): boolean {
    return this.criteria.every(({ key }) => this.ratings[key] >= 1 && this.ratings[key] <= 5);
  }

  handleSubmit(): void {
    if (!this.canSubmit() || this.submitting) {
      return;
    }

    this.submitRatings.emit({
      ...this.ratings,
      comment: (this.ratings.comment || '').trim(),
    });
  }

  private resetForm(): void {
    this.ratings = {
      response_time_rating: 0,
      accuracy_rating: 0,
      reliability_rating: 0,
      helpfulness_rating: 0,
      comment: '',
    };
  }
}
