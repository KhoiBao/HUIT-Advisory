import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from '../../services/auth.service';

@Component({
  standalone: false,
  selector: 'app-admin-login',
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.scss']
})
export class AdminLoginComponent {
  email = '';
  password = '';
  error = '';
  loading = false;

  constructor(private auth: AuthService, private router: Router) {}

  async submit(): Promise<void> {
    if (!this.email || !this.password || this.loading) return;
    this.loading = true;
    this.error = '';
    try {
      await this.auth.login(this.email, this.password);
      await this.router.navigate(['/admin/dashboard']);
    } catch (error: any) {
      this.error = error?.message || 'Đăng nhập thất bại.';
    } finally {
      this.loading = false;
    }
  }
}
