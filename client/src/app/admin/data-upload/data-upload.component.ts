import { Component } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-data-upload',
  templateUrl: './data-upload.component.html',
  styleUrls: ['./data-upload.component.scss']
})
export class DataUploadComponent {
  apiUrl = `${environment.apiUrl}/admin/data`;
  activeTab: 'file' | 'url' | 'sitemap' | 'product' = 'file';
  
  // File upload
  selectedFile: File | null = null;
  fileForm: FormGroup;
  
  urlForm = {
    url: '',
    title: '',
    query_selector: '.content',
    collection: ''
  };

  sitemapForm = {
    sitemap_url: '',
    collection: ''
  };

  productForm = {
    product_url: '',
    collection: ''
  };

  uploadStatus: string = '';
  statusType: 'success' | 'error' | 'info' = 'info';
  isUploading: boolean = false;

  constructor(private fb: FormBuilder) {
    this.fileForm = this.fb.group({
      title: ['', Validators.required], // Required now
      tags: [''],
      collection: [''],
      chunk_size: [500, [Validators.min(100), Validators.max(5000)]],
      parsing_mode: ['chunk'] // 'chunk', 'structured', or 'full'
    });
  }

  setTab(tab: 'file' | 'url' | 'sitemap' | 'product') {
    this.activeTab = tab;
    this.uploadStatus = '';
  }

  onFileSelected(event: any) {
    const file = event.target.files[0];
    if (file) {
      // Validate file type
      const allowedTypes = ['.txt', '.docx', '.pdf'];
      const fileName = file.name.toLowerCase();
      const isAllowed = allowedTypes.some(ext => fileName.endsWith(ext));
      
      if (!isAllowed) {
        this.showMessage('File type not allowed. Please upload .txt, .docx, or .pdf files.', 'error');
        event.target.value = '';
        return;
      }
      
      // Validate file size (10MB)
      const maxSize = 10 * 1024 * 1024;
      if (file.size > maxSize) {
        this.showMessage('File too large. Maximum size is 10MB.', 'error');
        event.target.value = '';
        return;
      }
      
      this.selectedFile = file;
      this.showMessage(`Selected: ${file.name}`, 'info');
    }
  }

  formatFileSize(bytes: number): string {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  }

  async uploadFile() {
    if (!this.selectedFile) {
      this.showMessage('Vui lòng chọn file', 'error');
      return;
    }
    
    if (this.fileForm.invalid) {
      this.showMessage('Vui lòng nhập tên chương trình/ngành học', 'error');
      return;
    }

    this.isUploading = true;
    this.showMessage('Đang upload và xử lý file...', 'info');

    try {
      const formData = new FormData();
      formData.append('file', this.selectedFile);
      
      const formValues = this.fileForm.value;
      if (formValues.title) formData.append('title', formValues.title);
      if (formValues.tags) formData.append('tags', formValues.tags);
      if (formValues.collection) formData.append('collection', formValues.collection);
      if (formValues.chunk_size) formData.append('chunk_size', formValues.chunk_size);
      if (formValues.parsing_mode) formData.append('parsing_mode', formValues.parsing_mode);

      const response = await fetch(`${this.apiUrl}/upload-file`, {
        method: 'POST',
        body: formData
      });

      const result = await response.json();

      if (!response.ok || !result.success) {
        throw new Error(result.error || 'Upload failed');
      }

      this.showMessage(
        `Success! ${result.chunks_created} chunks created from ${result.filename}`,
        'success'
      );
      
      // Reset form
      this.selectedFile = null;
      this.fileForm.reset({ chunk_size: 500, parsing_mode: 'chunk' });
      
      // Reset file input
      const fileInput = document.getElementById('file') as HTMLInputElement;
      if (fileInput) fileInput.value = '';
      
    } catch (error: any) {
      console.error('Upload error:', error);
      this.showMessage(error.message || 'Upload failed. Please try again.', 'error');
    } finally {
      this.isUploading = false;
    }
  }

  async uploadFromUrl() {
    if (!this.urlForm.url.trim()) {
      this.showMessage('Please enter a URL', 'error');
      return;
    }

    this.isUploading = true;
    this.showMessage('Uploading data from URL...', 'info');

    try {
      const response = await fetch(`${this.apiUrl}/data/insert-url`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(this.urlForm)
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Upload failed');
      }

      this.showMessage(result.message || 'Data uploaded successfully!', 'success');
      this.urlForm = { url: '', title: '', query_selector: '.content', collection: '' };
    } catch (error: any) {
      console.error('Upload error:', error);
      this.showMessage(error.message || 'Upload failed. Please try again.', 'error');
    } finally {
      this.isUploading = false;
    }
  }

  async crawlSitemap() {
    if (!this.sitemapForm.sitemap_url.trim()) {
      this.showMessage('Please enter a sitemap URL', 'error');
      return;
    }

    this.isUploading = true;
    this.showMessage('Starting sitemap crawl...', 'info');

    try {
      const response = await fetch(`${this.apiUrl}/data/crawl-sitemap`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(this.sitemapForm)
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Crawl failed');
      }

      this.showMessage(result.message || 'Sitemap crawl started successfully!', 'success');
      this.sitemapForm = { sitemap_url: '', collection: '' };
    } catch (error: any) {
      console.error('Crawl error:', error);
      this.showMessage(error.message || 'Crawl failed. Please try again.', 'error');
    } finally {
      this.isUploading = false;
    }
  }

  async crawlProduct() {
    if (!this.productForm.product_url.trim()) {
      this.showMessage('Please enter a product URL', 'error');
      return;
    }

    this.isUploading = true;
    this.showMessage('Crawling product data...', 'info');

    try {
      const response = await fetch(`${this.apiUrl}/data/crawl-product`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(this.productForm)
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Crawl failed');
      }

      this.showMessage(result.message || 'Product data crawled successfully!', 'success');
      this.productForm = { product_url: '', collection: '' };
    } catch (error: any) {
      console.error('Crawl error:', error);
      this.showMessage(error.message || 'Crawl failed. Please try again.', 'error');
    } finally {
      this.isUploading = false;
    }
  }

  showMessage(message: string, type: 'success' | 'error' | 'info') {
    this.uploadStatus = message;
    this.statusType = type;
    
    if (type !== 'info') {
      setTimeout(() => {
        this.uploadStatus = '';
      }, 5000);
    }
  }
}
