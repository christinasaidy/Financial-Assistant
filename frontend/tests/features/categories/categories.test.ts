import { CategoriesService } from '@/features/categories/application/categoriesService';
import { ApiCategoriesRepository } from '@/features/categories/data/apiCategoriesRepository';
import { CategoriesError } from '@/features/categories/domain';
import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import { FakeCategoriesRepository } from './fakes';

function client(request: jest.Mock): HttpClient {
  return { request, source: jest.fn() } as unknown as HttpClient;
}

describe('ApiCategoriesRepository', () => {
  it('posts the name and reads the new category', async () => {
    const request = jest.fn().mockResolvedValue({ id: 12, name: 'Pets', is_shared: false });
    expect(await new ApiCategoriesRepository(client(request)).create('Pets')).toEqual({ id: 12, name: 'Pets' });
    expect(request).toHaveBeenCalledWith('/categories', { method: 'POST', body: { name: 'Pets' } });
  });

  it.each([
    [new ApiError(409, 'There is already a category called Pets', null), 'rejected', 'There is already a category called Pets'],
    [new ApiError(422, 'A category name can have at most 40 characters', null), 'rejected', 'A category name can have at most 40 characters'],
    [new ApiError(500, 'Internal Server Error', null), 'unexpected', 'Internal Server Error'],
    [new NetworkError(new Error('offline')), 'network', 'Could not reach the server: offline'],
  ])('turns %s into a %s error', async (failure, code, message) => {
    const repository = new ApiCategoriesRepository(client(jest.fn().mockRejectedValue(failure)));
    await expect(repository.create('Pets')).rejects.toMatchObject({ name: 'CategoriesError', code, message });
  });
});

describe('CategoriesService', () => {
  it('sends the name trimmed, and nothing at all for an empty one', async () => {
    const repository = new FakeCategoriesRepository();
    const service = new CategoriesService(repository);
    expect(await service.create('  Pets  ')).toEqual({ id: 100, name: 'Pets' });
    await expect(service.create('   ')).rejects.toBeInstanceOf(CategoriesError);
    expect(repository.created).toEqual(['Pets']);
  });
});
