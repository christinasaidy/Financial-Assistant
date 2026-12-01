import { CategoriesError, type Category } from '../domain';

/** What CategoriesService needs from the backend (data/apiCategoriesRepository.ts). Throws CategoriesError. */
export interface CategoriesRepository {
  /** Creates a private category for the user. The backend checks the name (D068). */
  create(name: string): Promise<Category>;
}

/** Creating a category from the "+ New" chip (D068). Only create: no rename, no delete. */
export class CategoriesService {
  private readonly repository: CategoriesRepository;

  constructor(repository: CategoriesRepository) {
    this.repository = repository;
  }

  /** The new category. An empty name is refused here, before anything is sent; the rest is the backend's rules. */
  async create(name: string): Promise<Category> {
    const trimmed = name.trim();
    if (!trimmed) throw new CategoriesError('rejected', 'Enter a name for the category.');
    try {
      return await this.repository.create(trimmed);
    } catch (error) {
      throw error instanceof CategoriesError ? error : new CategoriesError('unexpected', error instanceof Error ? error.message : String(error));
    }
  }
}
