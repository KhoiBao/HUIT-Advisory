import { Component } from '@angular/core';

@Component({
  selector: 'app-data-upload',
  templateUrl: './data-upload.component.html',
  styleUrls: ['./data-upload.component.scss']
})
export class DataUploadComponent {
  uploadForm = {
    url: '',
    collectionName: 'huit_knowledge',
    chunkSize: 1000
  };
  
  uploadStatus = {
    isUploading: false,
    message: '',
    type: '' // success, error, info
  };

  async uploadFromUrl() {
    if (!this.uploadForm.url.trim()) {
      this.showMessage('Please enter a URL', 'error');
      return;
    }

    this.uploadStatus.isUploading = true;
    this.showMessage('Uploading data...', 'info');

    try {
      const response = await fetch('http://localhost:5000/api/admin/upload-from-url', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          url: this.uploadForm.url,
          collection_name: this.uploadForm.collectionName,
          chunk_size: this.uploadForm.chunkSize
        })
      });

      const data = await response.json();

      if (data.success) {
        this.showMessage(`Successfully uploaded ${data.data.points_added} points`, 'success');
        this.uploadForm.url = '';
      } else {
        this.showMessage(data.message || 'Upload failed', 'error');
      }
    } catch (error) {
      this.showMessage('Network error: ' + error, 'error');
    } finally {
      this.uploadStatus.isUploading = false;
    }
  }

  showMessage(message: string, type: string) {
    this.uploadStatus.message = message;
    this.uploadStatus.type = type;
    
    if (type === 'success' || type === 'error') {
      setTimeout(() => {
        this.uploadStatus.message = '';
        this.uploadStatus.type = '';
      }, 5000);
    }
  }
}
