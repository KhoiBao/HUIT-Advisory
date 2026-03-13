import { Injectable } from '@angular/core';
import { ApiService } from './api.service';

export interface StatisticsResponse {
  success: boolean;
  data: {
    total_collections: number;
    total_points: number;
    total_vectors: number;
    memory_usage: string;
  };
}

export interface UploadResponse {
  success: boolean;
  message: string;
  data?: {
    points_added: number;
  };
}

@Injectable({
  providedIn: 'root'
})
export class QdrantService {
  constructor(private api: ApiService) {}

  async getStatistics(): Promise<StatisticsResponse> {
    return this.api.get<StatisticsResponse>('/admin/stats');
  }

  async uploadFromUrl(url: string, _collectionName: string, chunkSize: number): Promise<UploadResponse> {
    return this.api.post<UploadResponse>('/admin/data/insert-url', {
      url,
      chunk_size: chunkSize
    });
  }

  async searchData(query: string, _collectionName: string, limit: number = 5): Promise<any> {
    return this.api.post('/admin/data/search', {
      query,
      limit
    });
  }

  async getCollections(): Promise<any> {
    return this.api.get('/admin/collections');
  }

  async deletePoint(pointId: string, _collectionName: string): Promise<any> {
    return this.api.delete(`/admin/data/delete/${pointId}`);
  }

  async clearCollection(_collectionName: string): Promise<any> {
    return this.api.delete('/admin/data/clear');
  }
}
