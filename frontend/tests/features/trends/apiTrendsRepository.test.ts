import { ApiTrendsRepository, type TrendsDto } from '@/features/trends/data/apiTrendsRepository';
import { TrendsError } from '@/features/trends/domain';
import { createHttpClient } from '@/shared/api/httpClient';

import { fetchMock } from '../../fetchMock';

function repositoryWith(...replies: Parameters<typeof fetchMock>) {
  const { fetchFn, requests } = fetchMock(...replies);
  const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
  return { repository: new ApiTrendsRepository(http), requests };
}

const dto: TrendsDto = {
  months: [{ year: 2026, month: 12, total_usd: '308.65', lbp_share: '0.2600' }],
  average_usd: '387.80',
  price_rises: [{ item_name: 'Ice cream', shop_name: 'Kadri', was_usd: '1.20', now_usd: '4.50', percent: 275, first_date: '2026-07-02', last_date: '2026-12-08' }],
};

describe('ApiTrendsRepository', () => {
  it('reads GET /spending/trends with the session token and keeps amounts as exact strings', async () => {
    const { repository, requests } = repositoryWith({ status: 200, body: dto });
    expect(await repository.load()).toEqual({
      months: [{ year: 2026, month: 12, totalUsd: '308.65', lbpShare: '0.2600' }],
      averageUsd: '387.80',
      priceRises: [{ itemName: 'Ice cream', shopName: 'Kadri', wasUsd: '1.20', nowUsd: '4.50', percent: 275, firstDate: '2026-07-02', lastDate: '2026-12-08' }],
    });
    expect(requests[0]?.url).toBe('http://192.0.2.23:8000/spending/trends');
    expect(requests[0]?.headers.Authorization).toBe('Bearer jwt');
  });

  it('turns a lost connection and a server error into a TrendsError', async () => {
    await expect(repositoryWith({ networkError: 'offline' }).repository.load()).rejects.toMatchObject({ code: 'network' });
    const failed = repositoryWith({ status: 500, body: { detail: 'boom' } });
    await expect(failed.repository.load()).rejects.toBeInstanceOf(TrendsError);
  });
});
