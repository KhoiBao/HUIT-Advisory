import { Component, OnInit } from '@angular/core';
import { FormBuilder, FormGroup, Validators } from '@angular/forms';
import { environment } from '../../../environments/environment';

@Component({
  standalone: false,
  selector: 'app-data-upload',
  templateUrl: './data-upload.component.html',
  styleUrls: ['./data-upload.component.scss']
})
export class DataUploadComponent implements OnInit {
  apiUrl = `${environment.apiUrl}/admin/data`;
  activeTab: 'file' | 'url' | 'sitemap' | 'product' = 'file';

  collections: string[] = ['HUIT_COLL'];
  isLoadingCollections = false;

  // File upload
  selectedFile: File | null = null;
  fileForm: FormGroup;

  urlForm = {
    url: '',
    title: '',
    query_selector: '.content',
    collection: 'HUIT_COLL'
  };

  sitemapForm = {
    sitemap_url: '',
    collection: 'HUIT_COLL'
  };

  productForm = {
    product_url: '',
    collection: 'HUIT_COLL'
  };

  uploadStatus: string = '';
  statusType: 'success' | 'error' | 'info' = 'info';
  isUploading: boolean = false;

  constructor(private fb: FormBuilder) {
    this.fileForm = this.fb.group({
      title: [''],
      tags: [''],
      collection: ['HUIT_COLL'],
      program: [''],
      curriculum_year: ['', [Validators.min(1900), Validators.max(2100)]],
      cohort: ['', Validators.pattern(/^K\d{1,2}$/i)],
      issued_date: [''],
      version: [''],
      chunk_size: [500, [Validators.min(100), Validators.max(5000)]],
      parsing_mode: ['chunk'] // 'chunk', 'structured', or 'full'
    });
  }

  ngOnInit() {
    this.loadCollections();
  }

  async loadCollections() {
    this.isLoadingCollections = true;
    try {
      const response = await fetch(`${environment.apiUrl}/admin/collections`, {
        credentials: 'include'
      });

      if (response.ok) {
        const data = await response.json();
        if (data.collections && data.collections.length > 0) {
          this.collections = data.collections;

          // Ensure HUIT_COLL is first if it exists
          const fitIndex = this.collections.indexOf('HUIT_COLL');
          if (fitIndex > 0) {
            this.collections.splice(fitIndex, 1);
            this.collections.unshift('HUIT_COLL');
          }

          const selectedCollection = this.fileForm.get('collection')?.value;
          if (!this.collections.includes(selectedCollection)) {
            this.fileForm.patchValue({ collection: this.collections[0] });
          }
        }
      }
    } catch (error) {
      console.error('Error loading collections:', error);
    } finally {
      this.isLoadingCollections = false;
    }
  }

  setTab(tab: 'file' | 'url' | 'sitemap' | 'product') {
    this.activeTab = tab;
    this.uploadStatus = '';
  }

   onFileSelected(event: any) {
     const file = event.target.files[0];
     if (file) {
       // Validate file type
       const allowedTypes = ['.txt', '.docx', '.pdf', '.xls', '.xlsx'];
       const fileName = file.name.toLowerCase();
       const isAllowed = allowedTypes.some(ext => fileName.endsWith(ext));

       if (!isAllowed) {
         this.showMessage('File type not allowed. Please upload .txt, .docx, .xls, .xlsx or .pdf files.', 'error');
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
      for (const key of ['program', 'curriculum_year', 'cohort', 'issued_date', 'version']) {
        if (formValues[key]) formData.append(key, String(formValues[key]));
      }
      if (formValues.title) formData.append('title', formValues.title);
      if (formValues.tags) formData.append('tags', formValues.tags);
      if (formValues.collection) formData.append('collection', formValues.collection);
      if (formValues.chunk_size) formData.append('chunk_size', formValues.chunk_size);
      if (formValues.parsing_mode) formData.append('parsing_mode', formValues.parsing_mode);

      const response = await fetch(`${this.apiUrl}/upload-file`, {
        method: 'POST',
        credentials: 'include',
        body: formData
      });

      const result = await response.json();

      if (!response.ok || !result.success) {
        throw new Error(result.error || 'Upload failed');
      }

      const createdUnits = result?.processing_stats?.num_chunks
        ?? result?.processing_stats?.num_points
        ?? result?.upsert_stats?.total_points
        ?? 0;

      const unitLabel = result?.processing_stats?.num_points === 1 ? 'point' : 'points';

      this.showMessage(
        `Success! Created ${createdUnits} ${unitLabel} from ${result.filename}`,
        'success'
      );

      // Reset form
      this.selectedFile = null;
      this.fileForm.reset({
        title: '',
        tags: '',
        collection: this.collections[0] || 'HUIT_COLL',
        chunk_size: 500,
        parsing_mode: 'chunk'
      });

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
      const response = await fetch(`${this.apiUrl}/insert-url`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: this.urlForm.url,
          title: this.urlForm.title,
          query_selector: this.urlForm.query_selector
        })
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Upload failed');
      }

      this.showMessage(result.message || 'Data uploaded successfully!', 'success');
      this.urlForm = {
        url: '',
        title: '',
        query_selector: '.content',
        collection: this.collections[0] || 'HUIT_COLL'
      };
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
      const response = await fetch(`${this.apiUrl}/crawl-sitemap`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sitemap_url: this.sitemapForm.sitemap_url
        })
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Crawl failed');
      }

      this.showMessage(result.message || 'Sitemap crawl started successfully!', 'success');
      this.sitemapForm = {
        sitemap_url: '',
        collection: this.collections[0] || 'HUIT_COLL'
      };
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
      const response = await fetch(`${this.apiUrl}/crawl-product`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_url: this.productForm.product_url
        })
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Crawl failed');
      }

      this.showMessage(result.message || 'Product data crawled successfully!', 'success');
      this.productForm = {
        product_url: '',
        collection: this.collections[0] || 'HUIT_COLL'
      };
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
