import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';

@Component({
  standalone: false,
  selector: 'app-search',
  templateUrl: './search.component.html',
  styleUrls: ['./search.component.scss']
})
export class SearchComponent implements OnInit {
  apiUrl = `${environment.apiUrl}/admin/data`;
  
  searchQuery: string = '';
  searchLimit: number = 10;
  searchCollection: string = '';
  searchResults: any[] = [];
  isSearching: boolean = false;
  searchError: string | null = null; // Changed type to allow null
  searchDebug: any = null;
  debugMode: boolean = false;
  private activeSearchController: AbortController | null = null;

  constructor(private http: HttpClient, private cdr: ChangeDetectorRef) { }

  private setSearching(value: boolean) {
    this.isSearching = value;
    this.cdr.detectChanges();
  }

  ngOnInit(): void {
  }

  async search() {
    if (this.isSearching) {
      return;
    }

    this.setSearching(true);
    this.searchResults = [];
    this.searchDebug = null;
    this.searchError = null;

    const body = {
      query: this.searchQuery,
      limit: this.searchLimit,
      collection: this.searchCollection,
      debug: this.debugMode
    };

    try {
      const data = await firstValueFrom(
        this.http.post<any>(`${this.apiUrl}/search`, body, {
          headers: { 'Content-Type': 'application/json' },
          withCredentials: true
        })
      );

      if (data && data.results) {
        this.searchResults = data.results.map((res: any) => ({
          id: res.id,
          payload: res.payload || {},
          score: res.score,
          final_score: res.final_score,
          dense_score: res.dense_score,
          text: res.payload?.text || res.payload?.content || res.payload?.body || '',
          source: res.payload?.source || 'N/A',
          title: res.payload?.title || 'N/A',
          section: res.payload?.section || '',
          text_length: res.payload?.text_length || 0,
          debug: res.debug || null
        }));
        if (data.debug) {
          this.searchDebug = data.debug;
        }
      } else {
        this.searchResults = [];
      }
    } catch (err: any) {
      console.error('API Error:', err);
      this.searchError = `Failed to fetch results: ${err?.message || 'Unknown error'}`;
      this.searchResults = [];
    } finally {
      this.setSearching(false);
    }
  }

  handleKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter') {
      event.preventDefault();
      if (!this.isSearching) {
        void this.search();
      }
    }
  }

  clearSearch() {
    if (this.activeSearchController) {
      this.activeSearchController.abort();
      this.activeSearchController = null;
    }
    this.setSearching(false);
    this.searchQuery = '';
    this.searchResults = [];
    this.searchError = null; // Changed to null
    this.searchDebug = null;
  }

  getResultScorePercent(result: any): string {
    const score = Number(result?.final_score ?? result?.score ?? result?.dense_score ?? 0);
    if (!Number.isFinite(score)) {
      return '0.00';
    }
    const percent = Math.max(0, Math.min(1, score)) * 100;
    return percent.toFixed(2);
  }

  async deletePoint(pointId: string) {
    if (!confirm(`Are you sure you want to delete point ${pointId}?`)) {
      return;
    }

    try {
      const url = this.searchCollection 
        ? `${this.apiUrl}/delete/${pointId}?collection=${this.searchCollection}`
        : `${this.apiUrl}/delete/${pointId}`;

      const result = await firstValueFrom(this.http.delete<any>(url, { withCredentials: true }));

      // Remove from results
      this.searchResults = this.searchResults.filter(r => r.id !== pointId);
      alert(result.message || 'Point deleted successfully');
    } catch (error: any) {
      console.error('Delete error:', error);
      alert(error?.error?.error || error?.message || 'Failed to delete point');
    }
  }
}
