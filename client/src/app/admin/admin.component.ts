import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

@Component({
  standalone: false,
  selector: 'app-admin',
  templateUrl: './admin.component.html',
  styleUrls: ['./admin.component.scss']
})
export class AdminComponent {
  constructor(private auth: AuthService, private router: Router) {}

  async logout(): Promise<void> {
    await this.auth.logout();
    await this.router.navigate(['/login']);
  }

  navItems = [
    { path: '/admin/dashboard', label: 'Dashboard', icon: 'fa-solid fa-chart-line' },
    { path: '/admin/feedback', label: 'Feedback', icon: 'fa-solid fa-star-half-stroke' },
    { path: '/admin/documents', label: 'Documents', icon: 'fa-solid fa-file-invoice' },
    { path: '/admin/unanswered', label: 'Missing Answers', icon: 'fa-solid fa-circle-question' },
    { path: '/admin/data-upload', label: 'Upload Data', icon: 'fa-solid fa-upload' },
    { path: '/admin/search', label: 'Search Data', icon: 'fa-solid fa-magnifying-glass' }
  ];
}
