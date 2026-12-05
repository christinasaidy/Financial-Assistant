import { getContainer } from '@/container';

import type { MemoriesService } from '../application/memoriesService';

/** The app's MemoriesService from the container, unless a test passes one. Looked up when used, not on render. */
export function memoriesServiceOf(service?: MemoriesService): MemoriesService {
  return service ?? getContainer().memories;
}
