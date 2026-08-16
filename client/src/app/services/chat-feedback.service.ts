import { Injectable } from '@angular/core';
import { environment } from '../../environments/environment';

export interface ChatFeedbackStatus {
  feedback_session_id: string;
  assistant_response_count: number;
  response_threshold: number;
  notification_count: number;
  prompt_available: boolean;
  notification_triggered: boolean;
  submitted: boolean;
  submitted_at: string | null;
  eligible_for_feedback: boolean;
  remaining_until_prompt: number;
}

export interface ChatFeedbackPayload {
  response_time_rating: number;
  accuracy_rating: number;
  reliability_rating: number;
  helpfulness_rating: number;
  comment?: string;
}

interface SubmitFeedbackResponse {
  feedback_id: number;
  status: ChatFeedbackStatus;
}

@Injectable({
  providedIn: 'root'
})
export class ChatFeedbackService {
  private readonly apiUrl = environment.apiUrl;

  async getStatus(): Promise<ChatFeedbackStatus> {
    return this.request<ChatFeedbackStatus>('/feedback/status', { method: 'GET' });
  }

  async markNotificationSeen(): Promise<ChatFeedbackStatus> {
    return this.request<ChatFeedbackStatus>('/feedback/notification/read', { method: 'POST' });
  }

  async submitFeedback(payload: ChatFeedbackPayload): Promise<SubmitFeedbackResponse> {
    return this.request<SubmitFeedbackResponse>('/feedback/submit', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  private async request<T>(endpoint: string, init: RequestInit): Promise<T> {
    const response = await fetch(`${this.apiUrl}${endpoint}`, {
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
      },
      ...init,
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.error || `HTTP error! status: ${response.status}`);
    }

    return data as T;
  }
}
