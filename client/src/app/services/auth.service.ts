import { Injectable } from '@angular/core';
import { environment } from '../../environments/environment';

export interface AdminUser {
  id: number;
  email: string;
  role: string;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly authUrl = `${environment.apiUrl}/auth`;

  async login(email: string, password: string): Promise<AdminUser> {
    const response = await fetch(`${this.authUrl}/login`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password })
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || 'Đăng nhập thất bại.');
    return body.user;
  }

  async getCurrentUser(): Promise<AdminUser | null> {
    const response = await fetch(`${this.authUrl}/me`, { credentials: 'include' });
    if (response.status === 401) return null;
    if (response.status === 403) throw new Error('FORBIDDEN');
    if (!response.ok) throw new Error('Không thể kiểm tra phiên đăng nhập.');
    const body = await response.json();
    return body.user || null;
  }

  async logout(): Promise<void> {
    await fetch(`${this.authUrl}/logout`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' }
    });
  }
}
