import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { TrendsRepository } from '../application/trendsService';
import { TrendsError, type Trends } from '../domain';

/** The backend's shape (backend/app/api/spending/schemas.py, TrendsOut); decimals arrive as strings. */
export type TrendsDto = {
  months: { year: number; month: number; total_usd: string; lbp_share: string | null }[];
  average_usd: string | null;
  price_rises: {
    item_name: string;
    shop_name: string;
    was_usd: string;
    now_usd: string;
    percent: number;
    first_date: string;
    last_date: string;
  }[];
};

function toError(error: unknown): TrendsError {
  if (error instanceof NetworkError) return new TrendsError('network', error.message);
  if (error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 401) return new TrendsError('rejected', error.detail);
  if (error instanceof ApiError) return new TrendsError('unexpected', error.detail);
  return new TrendsError('unexpected', error instanceof Error ? error.message : String(error));
}

export function trendsFrom(dto: TrendsDto): Trends {
  return {
    months: dto.months.map((item) => ({ year: item.year, month: item.month, totalUsd: item.total_usd, lbpShare: item.lbp_share })),
    averageUsd: dto.average_usd,
    priceRises: dto.price_rises.map((item) => ({
      itemName: item.item_name,
      shopName: item.shop_name,
      wasUsd: item.was_usd,
      nowUsd: item.now_usd,
      percent: item.percent,
      firstDate: item.first_date,
      lastDate: item.last_date,
    })),
  };
}

/** TrendsRepository against GET /spending/trends. */
export class ApiTrendsRepository implements TrendsRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  async load(): Promise<Trends> {
    try {
      return trendsFrom(await this.http.request<TrendsDto>('/spending/trends'));
    } catch (error) {
      throw toError(error);
    }
  }
}
