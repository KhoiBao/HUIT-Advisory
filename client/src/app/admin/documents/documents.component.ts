import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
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
    deletingDocumentId: string | null = null;
    documentQuery = '';
    programFilter = '';
    cohortFilter = '';
    yearFilter = '';
    tagFilter = '';
    documentSort = 'created_at_desc';
    selectedDocument: any | null = null;
    nodes: any[] = [];
    nodeQuery = '';
    nodeSort = 'index_asc';
    currentPage = 1;
    pageInput = 1;
    readonly pageSize = 10;
    loadingNodes = false;
    nodeError = '';
    apiUrl = `${environment.apiUrl}/admin`;

    constructor(private cdr: ChangeDetectorRef, private router: Router) { }

    get filteredDocuments(): any[] {
        const query = this.documentQuery.trim().toLowerCase();
        const tag = this.tagFilter.trim().toLowerCase();
        const filtered = this.documents.filter(doc => {
            const haystack = `${doc.filename} ${doc.title} ${doc.version || ''}`.toLowerCase();
            const tags = (Array.isArray(doc.tags) ? doc.tags : [doc.tags || ''])
                .map((value: any) => String(value).toLowerCase());
            return (!query || haystack.includes(query))
                && (!this.programFilter || doc.program === this.programFilter)
                && (!this.cohortFilter || doc.cohort === this.cohortFilter)
                && (!this.yearFilter || String(doc.curriculum_year || '') === this.yearFilter)
                && (!tag || tags.some((value: string) => value.includes(tag)));
        });
        const isCreatedAt = this.documentSort.startsWith('created_at');
        const isCurriculumYear = this.documentSort.startsWith('curriculum_year');
        const field = isCreatedAt ? 'created_at' : isCurriculumYear ? 'curriculum_year' : this.documentSort.split('_')[0];
        const direction = this.documentSort.endsWith('_desc') ? 'desc' : 'asc';
        const multiplier = direction === 'desc' ? -1 : 1;
        return filtered.sort((a, b) => {
            const left = isCreatedAt ? Date.parse(a.created_at || '') : isCurriculumYear ? Number(a.curriculum_year || 0) : String(a[field] || '').toLowerCase();
            const right = isCreatedAt ? Date.parse(b.created_at || '') : isCurriculumYear ? Number(b.curriculum_year || 0) : String(b[field] || '').toLowerCase();
            if (left === right) return 0;
            return (left < right ? -1 : 1) * multiplier;
        });
    }

    get filteredNodes(): any[] {
        const query = this.nodeQuery.trim().toLowerCase();
        const filtered = !query
            ? [...this.nodes]
            : this.nodes.filter(node => `${node.title} ${node.content}`.toLowerCase().includes(query));
        const [field, direction] = this.nodeSort.split('_');
        const multiplier = direction === 'desc' ? -1 : 1;
        return filtered.sort((a, b) => {
            const left = field === 'index' ? Number(a.index) : String(a[field] || '').toLowerCase();
            const right = field === 'index' ? Number(b.index) : String(b[field] || '').toLowerCase();
            if (left === right) return 0;
            return (left < right ? -1 : 1) * multiplier;
        });
    }

    get totalPages(): number {
        return Math.max(1, Math.ceil(this.filteredDocuments.length / this.pageSize));
    }

    get visiblePage(): number {
        return Math.min(this.currentPage, this.totalPages);
    }

    get paginatedDocuments(): any[] {
        const start = (this.visiblePage - 1) * this.pageSize;
        return this.filteredDocuments.slice(start, start + this.pageSize);
    }

    get pageStart(): number {
        return this.filteredDocuments.length === 0 ? 0 : (this.visiblePage - 1) * this.pageSize + 1;
    }

    get pageEnd(): number {
        return Math.min(this.visiblePage * this.pageSize, this.filteredDocuments.length);
    }

    get pageItems(): Array<number | 'ellipsis'> {
        const total = this.totalPages;
        const current = this.visiblePage;

        if (total <= 7) {
            return Array.from({ length: total }, (_, index) => index + 1);
        }

        const pages = new Set<number>([1, total, current]);
        for (let page = current - 1; page <= current + 1; page++) {
            if (page > 1 && page < total) pages.add(page);
        }

        const sortedPages = Array.from(pages).sort((a, b) => a - b);
        const items: Array<number | 'ellipsis'> = [];
        sortedPages.forEach((page, index) => {
            if (index > 0 && page - sortedPages[index - 1] > 1) items.push('ellipsis');
            items.push(page);
        });
        return items;
    }

    previousPage(): void {
        this.currentPage = Math.max(1, this.visiblePage - 1);
        this.pageInput = this.currentPage;
    }

    nextPage(): void {
        this.currentPage = Math.min(this.totalPages, this.visiblePage + 1);
        this.pageInput = this.currentPage;
    }

    goToPage(page: number): void {
        this.currentPage = Math.max(1, Math.min(this.totalPages, page));
        this.pageInput = this.currentPage;
    }

    goToInputPage(): void {
        const page = Number(this.pageInput);
        this.goToPage(Number.isFinite(page) ? page : this.currentPage);
    }

    resetToFirstPage(): void {
        this.currentPage = 1;
        this.pageInput = 1;
    }

    ngOnInit() {
        this.loadDocuments();
    }

    async loadDocuments() {
        this.loading = true;
        this.error = '';
        try {
            const response = await fetch(`${this.apiUrl}/documents`, { credentials: 'include' });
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
        if (this.deletingDocumentId) {
            return;
        }

        if (!confirm(`Bạn có chắc muốn xoá toàn bộ dữ liệu liên quan đến "${item.filename}"?`)) {
            return;
        }

        this.deletingDocumentId = idToDelete;
        this.cdr.detectChanges();

        try {
            const response = await fetch(`${this.apiUrl}/documents/${idToDelete}`, {
                method: 'DELETE',
                credentials: 'include'
            });
            if (response.ok) {
                await this.loadDocuments(); // Refresh after all related nodes are removed
            } else {
                const data = await response.json();
                alert(`Lỗi: ${data.error || 'Không thể xoá'}`);
            }
        } catch (err) {
            alert('Lỗi kết nối khi xoá tài liệu');
        } finally {
            this.deletingDocumentId = null;
            this.cdr.detectChanges();
        }
    }

    async openDocument(item: any) {
        await this.router.navigate(['/admin/documents', item.file_id]);
    }
}
