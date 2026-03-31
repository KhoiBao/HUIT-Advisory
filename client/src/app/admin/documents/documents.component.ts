import { Component, OnInit } from '@angular/core';
import { environment } from '../../../environments/environment';

@Component({
    standalone: false,
    selector: 'app-documents',
    templateUrl: './documents.component.html',
    styleUrls: ['./documents.component.scss']
})
export class DocumentsComponent implements OnInit {
    documents: any[] = [];
    loading: boolean = true;
    error: string = '';
    apiUrl = `${environment.apiUrl}/admin`;

    constructor() { }

    ngOnInit() {
        this.loadDocuments();
    }

    async loadDocuments() {
        this.loading = true;
        this.error = '';
        try {
            const response = await fetch(`${this.apiUrl}/documents`);
            if (!response.ok) throw new Error('Không thể tải danh sách tài liệu');
            const data = await response.json();
            this.documents = data.documents || [];
        } catch (err: any) {
            this.error = err.message;
        } finally {
            this.loading = false;
        }
    }

    async deleteDocument(filename: string) {
        if (!confirm(`Bạn có chắc muốn xoá toàn bộ dữ liệu liên quan đến file "${filename}"?`)) {
            return;
        }

        // Note: Hiện tại Backend delete_point chỉ nhận point_id đơn lẻ.
        // Việc xoá theo filename cần được implement thêm ở Backend.
        // Tạm thời hiển thị thông báo.
        alert('Chức năng xoá file đang được cập nhật ở phía Server.');
    }
}
