import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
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

    constructor(private cdr: ChangeDetectorRef) { }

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
            this.cdr.detectChanges();
        }
    }

    async deleteDocument(item: any) {
        const idToDelete = item.file_id || item.filename;
        if (!confirm(`Bạn có chắc muốn xoá toàn bộ dữ liệu liên quan đến "${item.filename}"?`)) {
            return;
        }

        try {
            const response = await fetch(`${this.apiUrl}/documents/${idToDelete}`, {
                method: 'DELETE'
            });
            if (response.ok) {
                this.loadDocuments(); // Refresh list
            } else {
                const data = await response.json();
                alert(`Lỗi: ${data.error || 'Không thể xoá'}`);
            }
        } catch (err) {
            alert('Lỗi kết nối khi xoá tài liệu');
        }
    }
}
