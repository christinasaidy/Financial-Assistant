import { TrendsService, type TrendsRepository } from '@/features/trends/application/trendsService';
import { TrendsError, type PriceRise, type TrendMonth, type Trends } from '@/features/trends/domain';

/** The window of Monday 14 December 2026: July to December, the current month last. */
export function month(index: number, totalUsd: string, lbpShare: string | null): TrendMonth {
  return { year: 2026, month: 7 + index, totalUsd, lbpShare };
}

export function rise(itemName: string, shopName: string, wasUsd: string, nowUsd: string, percent: number): PriceRise {
  return { itemName, shopName, wasUsd, nowUsd, percent, firstDate: '2026-07-02', lastDate: '2026-12-08' };
}

export const sixMonths: TrendMonth[] = [
  month(0, '316.61', '0.5100'),
  month(1, '301.67', '0.7000'),
  month(2, '528.36', '0.2600'),
  month(3, '391.14', '0.2500'),
  month(4, '480.34', '0.3000'),
  month(5, '308.65', '0.2600'),
];

/** Eight rises, biggest first, like the backend sends them. */
export const eightRises: PriceRise[] = [
  rise('Ice cream', 'Kadri', '1.20', '4.50', 275),
  rise('Strawberries', 'Happy', '1.43', '4.25', 197),
  rise('Juice', 'Happy', '0.65', '1.75', 169),
  rise('Onion', 'Abou Jihad', '0.67', '1.47', 120),
  rise('Laundry detergent', 'Happy', '14.45', '23.70', 64),
  rise('Almonds', 'Happy', '10.65', '16.10', 51),
  rise('Tea', 'Happy', '2.00', '2.60', 30),
  rise('Salt', 'Kadri', '1.00', '1.10', 10),
];

export const fullTrends: Trends = { months: sixMonths, averageUsd: '387.80', priceRises: eightRises };

export class FakeTrendsRepository implements TrendsRepository {
  trends: Trends = fullTrends;
  failure: TrendsError | null = null;
  loads = 0;

  async load(): Promise<Trends> {
    this.loads += 1;
    if (this.failure) throw this.failure;
    return this.trends;
  }
}

export function trendsService(repository = new FakeTrendsRepository()) {
  return { repository, service: new TrendsService(repository) };
}
