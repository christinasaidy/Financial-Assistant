import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { CategoriesRepository } from '../application/categoriesService';
import { CategoriesError, type Category } from '../domain';

type CategoryDto = { id: number; name: string; is_shared: boolean };

/** HTTP failure -> the error the sheet understands. A 4xx carries the backend's own sentence. */
export function toCategoriesError(error: unknown): CategoriesError {
  if (error instanceof CategoriesError) return error;
  if (error instanceof NetworkError) return new CategoriesError('network', error.message);
  if (error instanceof ApiError) {
    return error.status >= 400 && error.status < 500 && error.status !== 401
      ? new CategoriesError('rejected', error.detail)
      : new CategoriesError('unexpected', error.detail);
  }
  return new CategoriesError('unexpected', error instanceof Error ? error.message : String(error));
}

/** CategoriesRepository against the Fatourati backend: POST /categories. */
export class ApiCategoriesRepository implements CategoriesRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  async create(name: string): Promise<Category> {
    try {
      const dto = await this.http.request<CategoryDto>('/categories', { method: 'POST', body: { name } });
      return { id: dto.id, name: dto.name };
    } catch (error) {
      throw toCategoriesError(error);
    }
  }
}
