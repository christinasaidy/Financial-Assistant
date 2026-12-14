/**
 * The Trends page (D097): six months of spending, the items that got dearer at the same shop, and how much was paid in
 * lira. Plain types: no React, no HTTP. Everything is in USD; amounts are decimal strings, as the backend sends them.
 */

export type TrendMonth = {
  year: number;
  /** 1 to 12. */
  month: number;
  totalUsd: string;
  /** "0.2600": the part of the month's spending paid on receipts in pounds; null in a month with no spending. */
  lbpShare: string | null;
};

export type PriceRise = {
  /** First letter in capitals, e.g. "Ice cream". */
  itemName: string;
  shopName: string;
  wasUsd: string;
  nowUsd: string;
  /** Whole percent, e.g. 275 for "+275%". */
  percent: number;
  firstDate: string;
  lastDate: string;
};

export type Trends = {
  /** The current month and the 5 before it, oldest first. */
  months: TrendMonth[];
  /** Over the complete months with spending; null when there is none. */
  averageUsd: string | null;
  /** Biggest percentage first. */
  priceRises: PriceRise[];
};

export class TrendsError extends Error {
  readonly code: 'network' | 'rejected' | 'unexpected';

  constructor(code: 'network' | 'rejected' | 'unexpected', message: string) {
    super(message);
    this.name = 'TrendsError';
    this.code = code;
  }
}
