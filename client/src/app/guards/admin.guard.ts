import { Injectable } from '@angular/core';
import { CanActivate, Router, UrlTree } from '@angular/router';
import { AuthService } from '../services/auth.service';

@Injectable({ providedIn: 'root' })
export class AdminGuard implements CanActivate {
  constructor(private auth: AuthService, private router: Router) {}

  async canActivate(): Promise<boolean | UrlTree> {
    try {
      const user = await this.auth.getCurrentUser();
      if (user?.role === 'admin') return true;
      return this.router.parseUrl(user ? '/403' : '/login');
    } catch (error: any) {
      return error?.message === 'FORBIDDEN'
        ? this.router.parseUrl('/403')
        : this.router.parseUrl('/login');
    }
  }
}
