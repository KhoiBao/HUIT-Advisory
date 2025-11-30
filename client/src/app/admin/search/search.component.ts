import { Component } from '@angular/core';

@Component({
  selector: 'app-search',
  templateUrl: './search.component.html',
  styleUrls: ['./search.component.scss']
})
export class SearchComponent {
  searchQuery: string = '';
  searchResults: any[] = [];
  isSearching: boolean = false;

  async search() {
    if (!this.searchQuery.trim()) {
      return;
    }

    this.isSearching = true;
    this.searchResults = [];

    try {
      const response = await fetch('http://localhost:5000/api/admin/search', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          query: this.searchQuery,
          collection_name: 'huit_knowledge',
          limit: 10
        })
      });

      const data = await response.json();

      if (data.success) {
        this.searchResults = data.data.results || [];
      }
    } catch (error) {
      console.error('Search error:', error);
    } finally {
      this.isSearching = false;
    }
  }
}
