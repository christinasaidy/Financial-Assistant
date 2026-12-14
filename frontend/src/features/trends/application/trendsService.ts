import { TrendsError, type Trends } from '../domain';

/** What TrendsService needs from the backend (data/apiTrendsRepository.ts). Throws TrendsError. */
export interface TrendsRepository {
  load(): Promise<Trends>;
}

/** The Trends page (D097). */
export class TrendsService {
  private readonly repository: TrendsRepository;

  constructor(repository: TrendsRepository) {
    this.repository = repository;
  }

  async load(): Promise<Trends> {
    try {
      return await this.repository.load();
    } catch (error) {
      if (error instanceof TrendsError) throw error;
      throw new TrendsError('unexpected', error instanceof Error ? error.message : String(error));
    }
  }
}
