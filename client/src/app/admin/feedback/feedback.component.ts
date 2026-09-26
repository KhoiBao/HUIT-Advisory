import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { environment } from '../../../environments/environment';

interface FeedbackItem {
  id: number;
  feedback_session_id: string;
  assistant_response_count: number;
  response_time_rating: number;
  accuracy_rating: number;
  reliability_rating: number;
  helpfulness_rating: number;
  overall_rating: number;
  comment: string;
  submitted_at: string | null;
}

interface FeedbackSummary {
  total_feedback: number;
  avg_response_time_rating: number | null;
  avg_accuracy_rating: number | null;
  avg_reliability_rating: number | null;
  avg_helpfulness_rating: number | null;
  avg_overall_rating: number | null;
  latest_submitted_at: string | null;
}

interface FeedbackPagination {
  limit: number;
  offset: number;
  total: number;
  has_more: boolean;
}

@Component({
  standalone: false,
  selector: 'app-feedback-admin',
  templateUrl: './feedback.component.html',
  styleUrls: ['./feedback.component.scss']
})
export class FeedbackComponent implements OnInit {
  feedbackItems: FeedbackItem[] = [];
  summary: FeedbackSummary | null = null;
  pagination: FeedbackPagination = {
    limit: 5,
    offset: 0,
    total: 0,
    has_more: false,
  };
  pageInput = 1;
  loading = true;
  error = '';
  readonly apiUrl = `${environment.apiUrl}/admin`;

  constructor(private cdr: ChangeDetectorRef) {}

  ngOnInit(): void {
    this.loadFeedback();
  }

  async loadFeedback(offset: number = this.pagination.offset): Promise<void> {
    this.loading = true;
    this.error = '';
    this.cdr.detectChanges();

    try {
      const response = await fetch(`${this.apiUrl}/feedback?limit=${this.pagination.limit}&offset=${offset}`, { credentials: 'include' });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: Failed to fetch feedback`);
      }

      const data = await response.json();
      this.feedbackItems = data.items || [];
      this.summary = data.summary || null;
      this.pagination = data.pagination || this.pagination;
      this.pageInput = this.currentPage;
    } catch (error: any) {
      console.error('Error loading feedback:', error);
      this.error = error?.message || 'Không tải được danh sách đánh giá';
    } finally {
      this.loading = false;
      this.cdr.detectChanges();
    }
  }

  async nextPage(): Promise<void> {
    if (!this.pagination.has_more) {
      return;
    }
    await this.loadFeedback(this.pagination.offset + this.pagination.limit);
  }

  async previousPage(): Promise<void> {
    if (this.pagination.offset === 0) {
      return;
    }
    await this.loadFeedback(Math.max(0, this.pagination.offset - this.pagination.limit));
  }

  get pageStart(): number {
    return this.pagination.total === 0 ? 0 : this.pagination.offset + 1;
  }

  get pageEnd(): number {
    return Math.min(this.pagination.offset + this.feedbackItems.length, this.pagination.total);
  }

  get currentPage(): number {
    return Math.floor(this.pagination.offset / this.pagination.limit) + 1;
  }

  get totalPages(): number {
    return Math.max(1, Math.ceil(this.pagination.total / this.pagination.limit));
  }

  get pageItems(): Array<number | 'ellipsis'> {
    const total = this.totalPages;
    const current = this.currentPage;

    if (total <= 7) {
      return Array.from({ length: total }, (_, index) => index + 1);
    }

    const pages = new Set<number>([1, total, current]);
    for (let page = current - 1; page <= current + 1; page++) {
      if (page > 1 && page < total) pages.add(page);
    }

    const sortedPages = Array.from(pages).sort((a, b) => a - b);
    const items: Array<number | 'ellipsis'> = [];
    sortedPages.forEach((page, index) => {
      if (index > 0 && page - sortedPages[index - 1] > 1) items.push('ellipsis');
      items.push(page);
    });
    return items;
  }

  async goToPage(page: number): Promise<void> {
    if (page === this.currentPage || page < 1 || page > this.totalPages) return;
    await this.loadFeedback((page - 1) * this.pagination.limit);
  }

  async goToInputPage(): Promise<void> {
    const page = Number(this.pageInput);
    if (!Number.isFinite(page)) {
      this.pageInput = this.currentPage;
      return;
    }
    await this.goToPage(Math.max(1, Math.min(this.totalPages, page)));
  }

  formatRating(value: number | null | undefined): string {
    return value == null ? '-' : value.toFixed(2);
  }

  trackByFeedbackId(_: number, item: FeedbackItem): number {
    return item.id;
  }
}
