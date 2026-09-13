import { ChangeDetectorRef, Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { environment } from '../../../environments/environment';

@Component({
  standalone: false,
  selector: 'app-document-detail',
  templateUrl: './document-detail.component.html',
  styleUrls: ['./document-detail.component.scss']
})
export class DocumentDetailComponent implements OnInit {
  apiUrl = `${environment.apiUrl}/admin`;
  fileId = '';
  document: any = null;
  nodes: any[] = [];
  nodeQuery = '';
  nodeSort = 'index_asc';
  loading = true;
  error = '';
  editingNode: any = null;
  saving = false;
  deletingNodeId: string | null = null;
  showingAddForm = false;
  addingNode = false;
  newNode = { title: '', content: '' };

  constructor(private route: ActivatedRoute, private router: Router, private cdr: ChangeDetectorRef) {}

  get filteredNodes(): any[] {
    const query = this.nodeQuery.trim().toLowerCase();
    const result = query
      ? this.nodes.filter(node => `${node.title} ${node.content}`.toLowerCase().includes(query))
      : [...this.nodes];
    const [field, direction] = this.nodeSort.split('_');
    const multiplier = direction === 'desc' ? -1 : 1;
    return result.sort((a, b) => {
      const left = field === 'index' ? Number(a.index) : String(a[field] || '').toLowerCase();
      const right = field === 'index' ? Number(b.index) : String(b[field] || '').toLowerCase();
      return (left === right ? 0 : left < right ? -1 : 1) * multiplier;
    });
  }

  nodeNumber(index: any): number { return Number(index) + 1; }

  ngOnInit(): void {
    this.fileId = this.route.snapshot.paramMap.get('fileId') || '';
    void this.loadNodes();
  }

  async loadNodes(): Promise<void> {
    this.loading = true;
    this.error = '';
    try {
      const response = await fetch(`${this.apiUrl}/documents/${encodeURIComponent(this.fileId)}/nodes`, { credentials: 'include' });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Không thể tải nội dung tài liệu');
      this.nodes = data.nodes || [];
      this.document = this.nodes[0]?.payload ? {
        file_id: this.fileId,
        filename: this.nodes[0].payload.original_filename || this.nodes[0].payload.filename || this.fileId,
        title: this.nodes[0].payload.title,
        program: this.nodes[0].payload.program,
        cohort: this.nodes[0].payload.cohort,
        curriculum_year: this.nodes[0].payload.curriculum_year,
        version: this.nodes[0].payload.version,
        tags: this.nodes[0].payload.tags || []
      } : { file_id: this.fileId, filename: this.fileId };
    } catch (error: any) {
      this.error = error.message || 'Không thể tải tài liệu';
    } finally {
      this.loading = false;
      this.cdr.detectChanges();
    }
  }

  startEdit(node: any): void {
    this.editingNode = { ...node };
  }

  cancelEdit(): void { this.editingNode = null; }

  openAddForm(): void {
    this.newNode = { title: '', content: '' };
    this.showingAddForm = true;
  }

  cancelAdd(): void {
    if (this.addingNode) return;
    this.showingAddForm = false;
  }

  async addNode(): Promise<void> {
    if (!this.newNode.content.trim() || this.addingNode) return;
    this.addingNode = true;
    try {
      const response = await fetch(`${this.apiUrl}/documents/${encodeURIComponent(this.fileId)}/nodes`, {
        method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(this.newNode)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Không thể thêm node');
      this.nodes = [...this.nodes, data.node];
      this.showingAddForm = false;
      this.newNode = { title: '', content: '' };
    } catch (error: any) { alert(error.message || 'Không thể thêm node'); }
    finally { this.addingNode = false; this.cdr.detectChanges(); }
  }

  async saveNode(): Promise<void> {
    if (!this.editingNode || this.saving) return;
    this.saving = true;
    try {
      const response = await fetch(`${this.apiUrl}/documents/${encodeURIComponent(this.fileId)}/nodes/${encodeURIComponent(this.editingNode.id)}`, {
        method: 'PUT', credentials: 'include', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: this.editingNode.title, content: this.editingNode.content })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Không thể cập nhật node');
      const node = this.nodes.find(item => item.id === this.editingNode.id);
      if (node) { node.title = this.editingNode.title; node.content = this.editingNode.content; node.payload.title = node.title; node.payload.text = node.content; }
      this.editingNode = null;
    } catch (error: any) { alert(error.message || 'Không thể cập nhật node'); }
    finally { this.saving = false; this.cdr.detectChanges(); }
  }

  async deleteNode(node: any): Promise<void> {
    if (this.deletingNodeId || this.saving) return;
    if (!confirm(`Bạn có chắc muốn xóa node #${Number(node.index) + 1}?`)) return;
    this.deletingNodeId = node.id;
    this.cdr.detectChanges();
    try {
      const response = await fetch(`${this.apiUrl}/data/delete/${encodeURIComponent(node.id)}`, { method: 'DELETE', credentials: 'include' });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Không thể xóa node');
      this.nodes = this.nodes.filter(item => item.id !== node.id);
    } catch (error: any) { alert(error.message || 'Không thể xóa node'); }
    finally { this.deletingNodeId = null; this.cdr.detectChanges(); }
  }

  back(): void { void this.router.navigate(['/admin/documents']); }
}
