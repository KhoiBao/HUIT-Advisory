import { Component } from '@angular/core';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-search',
  templateUrl: './search.component.html',
  styleUrls: ['./search.component.scss']
})
export class SearchComponent {
  apiUrl = `${environment.apiUrl}/admin/data`;
  
  searchQuery: string = '';
  searchLimit: number = 10;
  searchCollection: string = '';
  searchResults: any[] = [];
  isSearching: boolean = false;
  searchError: string = '';

  async search() {
    if (!this.searchQuery.trim()) {
      this.searchError = 'Please enter a search query';
      return;
    }

    this.isSearching = true;
    this.searchError = '';
    this.searchResults = [];

    try {
      const response = await fetch(`${this.apiUrl}/data/search`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: this.searchQuery,
          limit: this.searchLimit,
          collection: this.searchCollection || undefined
        })
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Search failed');
      }

      this.searchResults = result.results || [];
      
      if (this.searchResults.length === 0) {
        this.searchError = 'No results found';
      }
    } catch (error: any) {
      console.error('Search error:', error);
      this.searchError = error.message || 'Search failed. Please try again.';
      this.searchResults = [];
    } finally {
      this.isSearching = false;
    }
  }

  handleKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter') {
      this.search();
    }
  }

  clearSearch() {
    this.searchQuery = '';
    this.searchResults = [];
    this.searchError = '';
  }

  async deletePoint(pointId: string) {
    if (!confirm(`Are you sure you want to delete point ${pointId}?`)) {
      return;
    }

    try {
      const url = this.searchCollection 
        ? `${this.apiUrl}/data/delete/${pointId}?collection=${this.searchCollection}`
        : `${this.apiUrl}/data/delete/${pointId}`;
        
      const response = await fetch(url, {
        method: 'DELETE'
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Delete failed');
      }

      // Remove from results
      this.searchResults = this.searchResults.filter(r => r.id !== pointId);
      alert(result.message || 'Point deleted successfully');
    } catch (error: any) {
      console.error('Delete error:', error);
      alert(error.message || 'Failed to delete point');
    }
  }
}
