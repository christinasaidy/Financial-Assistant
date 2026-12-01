import type { CategoriesRepository } from '@/features/categories/application/categoriesService';
import { CategoriesError, type Category } from '@/features/categories/domain';

/** An in-memory backend for creating categories. */
export class FakeCategoriesRepository implements CategoriesRepository {
  created: string[] = [];
  nextId = 100;
  offline = false;
  /** Set to make creating fail with the backend's own sentence (a clash, too long, too many). */
  rejectWith: string | null = null;

  async create(name: string): Promise<Category> {
    if (this.offline) throw new CategoriesError('network', 'Could not reach the server');
    if (this.rejectWith) throw new CategoriesError('rejected', this.rejectWith);
    this.created.push(name);
    return { id: this.nextId++, name };
  }
}
