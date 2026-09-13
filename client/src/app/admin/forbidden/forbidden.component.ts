import { Component } from '@angular/core';

@Component({
  standalone: false,
  selector: 'app-forbidden',
  template: '<main class="forbidden"><h1>403</h1><p>Bạn không có quyền truy cập khu vực quản trị.</p><a routerLink="/">Về trang chủ</a></main>',
  styles: ['.forbidden { min-height: 100vh; display: grid; place-content: center; gap: .5rem; text-align: center; background: #f5f7fa; } h1 { margin: 0; color: #b91c1c; font-size: 4rem; } p { color: #475569; } a { color: #1e40af; text-decoration: none; }']
})
export class ForbiddenComponent {}
