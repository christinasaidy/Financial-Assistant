import { MemoriesError, newestFirst, type Memory } from '../domain';

/** What MemoriesService needs from the backend (data/apiMemoriesRepository.ts). Throws MemoriesError. */
export interface MemoriesRepository {
  /** Every memory of the user's, in any order. */
  list(): Promise<Memory[]>;
  /** Forgets one for good. */
  forget(id: number): Promise<void>;
  /** Forgets every memory for good. */
  forgetAll(): Promise<void>;
}

/** The Memories page in Settings (D082): list them, forget one, forget everything. */
export class MemoriesService {
  private readonly repository: MemoriesRepository;

  constructor(repository: MemoriesRepository) {
    this.repository = repository;
  }

  /** Newest first. */
  async list(): Promise<Memory[]> {
    return newestFirst(await this.guard(() => this.repository.list()));
  }

  async forget(id: number): Promise<void> {
    await this.guard(() => this.repository.forget(id));
  }

  async forgetAll(): Promise<void> {
    await this.guard(() => this.repository.forgetAll());
  }

  private async guard<T>(run: () => Promise<T>): Promise<T> {
    try {
      return await run();
    } catch (error) {
      throw error instanceof MemoriesError ? error : new MemoriesError('unexpected', error instanceof Error ? error.message : String(error));
    }
  }
}
