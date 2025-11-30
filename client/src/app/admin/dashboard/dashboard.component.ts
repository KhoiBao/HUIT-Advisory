import { Component, OnInit } from '@angular/core';

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss']
})
export class DashboardComponent implements OnInit {
  stats = {
    collections: 0,
    totalPoints: 0,
    totalVectors: 0,
    memoryUsage: '0 MB'
  };

  constructor() {}

  ngOnInit() {
    this.loadStatistics();
  }

  async loadStatistics() {
    try {
      const response = await fetch('http://localhost:5000/api/admin/statistics');
      const data = await response.json();
      
      if (data.success) {
        this.stats = {
          collections: data.data.total_collections,
          totalPoints: data.data.total_points,
          totalVectors: data.data.total_vectors,
          memoryUsage: data.data.memory_usage
        };
      }
    } catch (error) {
      console.error('Failed to load statistics:', error);
    }
  }
}
