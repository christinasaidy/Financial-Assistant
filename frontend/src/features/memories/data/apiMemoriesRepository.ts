import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { MemoriesRepository } from '../application/memoriesService';
import { MemoriesError, type Memory } from '../domain';

/** The backend's shape (backend/app/api/assistant/memory_routes.py), snake_case. */
export type MemoryDto = { id: number; text: string; origin?: string; updated_at: string };

export function toMemory(dto: MemoryDto): Memory {
  return { id: dto.id, text: dto.text, origin: dto.origin === 'noticed' ? 'noticed' : 'asked', savedAt: dto.updated_at };
}

/** HTTP failure -> the error the page understands. */
export function toMemoriesError(error: unknown): MemoriesError {
  if (error instanceof MemoriesError) return error;
  if (error instanceof NetworkError) return new MemoriesError('network', error.message);
  if (error instanceof ApiError) return new MemoriesError('unexpected', error.detail);
  return new MemoriesError('unexpected', error instanceof Error ? error.message : String(error));
}

/** MemoriesRepository against the Fatourati backend: GET and DELETE /assistant/memories, DELETE /assistant/memories/{id}. */
export class ApiMemoriesRepository implements MemoriesRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  async list(): Promise<Memory[]> {
    try {
      return (await this.http.request<MemoryDto[]>('/assistant/memories')).map(toMemory);
    } catch (error) {
      throw toMemoriesError(error);
    }
  }

  async forget(id: number): Promise<void> {
    try {
      await this.http.request<void>(`/assistant/memories/${id}`, { method: 'DELETE' });
    } catch (error) {
      throw toMemoriesError(error);
    }
  }

  async forgetAll(): Promise<void> {
    try {
      await this.http.request<void>('/assistant/memories', { method: 'DELETE' });
    } catch (error) {
      throw toMemoriesError(error);
    }
  }
}
