import { getContainer } from '@/container';

import type { CategoriesService } from '../application/categoriesService';

/** The app's CategoriesService from the container, unless a test passes one. Looked up when used, not on render. */
export function categoriesServiceOf(service?: CategoriesService): CategoriesService {
  return service ?? getContainer().categories;
}
