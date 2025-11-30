import { Component } from '@angular/core';
import { environment } from '../../../environments/environment';

@Component({
  selector: 'app-data-upload',
  templateUrl: './data-upload.component.html',
  styleUrls: ['./data-upload.component.scss']
})
export class DataUploadComponent {
  apiUrl = `${environment.apiUrl}/admin/data`;
  activeTab: 'url' | 'sitemap' | 'product' = 'url';
  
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

  setTab(tab: 'url' | 'sitemap' | 'product') {
    this.activeTab = tab;
    this.uploadStatus = '';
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
