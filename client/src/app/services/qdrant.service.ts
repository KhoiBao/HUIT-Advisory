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
    return this.api.get<StatisticsResponse>('/admin/statistics');
  }

  async uploadFromUrl(url: string, collectionName: string, chunkSize: number): Promise<UploadResponse> {
    return this.api.post<UploadResponse>('/admin/upload-from-url', {
      url,
      collection_name: collectionName,
      chunk_size: chunkSize
    });
  }

  async searchData(query: string, collectionName: string, limit: number = 5): Promise<any> {
    return this.api.post('/admin/search', {
      query,
      collection_name: collectionName,
      limit
    });
  }

  async getCollections(): Promise<any> {
    return this.api.get('/admin/collections');
  }

  async deletePoint(pointId: string, collectionName: string): Promise<any> {
    return this.api.delete(`/admin/delete/${pointId}?collection=${collectionName}`);
  }

  async clearCollection(collectionName: string): Promise<any> {
    return this.api.delete(`/admin/clear?collection=${collectionName}`);
  }
}
