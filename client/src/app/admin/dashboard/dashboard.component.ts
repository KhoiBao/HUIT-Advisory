import { Component, OnInit } from '@angular/core';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss']
})
export class DashboardComponent implements OnInit {
  stats: any = null;
  collections: string[] = [];
  loading: boolean = true;
  error: string = '';
  apiUrl = `${environment.apiUrl}/admin`;

  ngOnInit() {
    this.loadStatistics();
    this.loadCollections();
  }

  async loadStatistics() {
    try {
      const response = await fetch(`${this.apiUrl}/stats`);
      
      console.log('Stats response status:', response.status);
      
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}: Failed to fetch statistics`);
      }
      
      const data = await response.json();
      console.log('Stats data:', data);
      
      this.stats = data;
      this.loading = false;
    } catch (error: any) {
      console.error('Error loading statistics:', error);
      this.error = error.message || 'Failed to load statistics';
      this.loading = false;
    }
  }

  async loadCollections() {
    try {
      const response = await fetch(`${this.apiUrl}/collections`);
      if (!response.ok) throw new Error('Failed to fetch collections');
      
      const data = await response.json();
      this.collections = data.collections || [];
    } catch (error) {
      console.error('Error loading collections:', error);
    }
  }

  async refreshStats() {
    this.loading = true;
    await this.loadStatistics();
  }
}
