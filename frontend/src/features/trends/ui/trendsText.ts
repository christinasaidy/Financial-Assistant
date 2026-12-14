import { monthName, shortMonthName } from '@/shared/format/dates';
import { formatMoney } from '@/shared/format/money';

import type { PriceRise, TrendMonth, Trends } from '../domain';

/** The words and numbers on the Trends page (D097), apart from the screen so they can be tested alone. */

export const EMPTY_SENTENCE = 'Trends appear once you have receipts.';
export const NO_RISES_SENTENCE = 'No item got more expensive at the same shop in this period.';
export const FAILED_SENTENCE = 'The server could not send your trends.';

/** Rows of the price table shown before "See all". */
export const PRICE_ROWS_SHOWN = 6;

const firstOfMonth = (month: TrendMonth) => new Date(month.year, month.month - 1, 1);

/** True when no month has any spending: the page shows only the empty sentence. */
export function isEmpty(trends: Trends): boolean {
  return trends.months.every((month) => Number(month.totalUsd) <= 0);
}

/** "July to December 2026, in USD", or "September 2026 to February 2027, in USD" across a new year. */
export function periodLine(months: readonly TrendMonth[]): string {
  const first = months[0];
  const last = months[months.length - 1];
  if (!first || !last) return 'In USD';
  const from = monthName(firstOfMonth(first));
  const to = monthName(firstOfMonth(last));
  return first.year === last.year ? `${from} to ${to} ${last.year}, in USD` : `${from} ${first.year} to ${to} ${last.year}, in USD`;
}

/** "JUL" in the cap style: the short name; the cap label draws it in capitals. */
export function monthLabel(month: TrendMonth): string {
  return shortMonthName(firstOfMonth(month));
}

/** "December so far: $308.65. Your monthly average is $387.80." With no average, only the first sentence. */
export function spentSentence(trends: Trends): string {
  const current = trends.months[trends.months.length - 1];
  if (!current) return '';
  const soFar = `${monthName(firstOfMonth(current))} so far: ${formatMoney(current.totalUsd, 'USD')}.`;
  return trends.averageUsd === null ? soFar : `${soFar} Your monthly average is ${formatMoney(trends.averageUsd, 'USD')}.`;
}

/** "8 items cost more than the first time you bought them in this period." (singular for 1) */
export function pricesSentence(rises: readonly PriceRise[]): string {
  if (rises.length === 0) return NO_RISES_SENTENCE;
  return rises.length === 1
    ? '1 item cost more than the first time you bought it in this period.'
    : `${rises.length} items cost more than the first time you bought them in this period.`;
}

/** Whole percent of a month that was paid in lira ("0.2600" is 26), or null with no spending. */
export function lbpPercent(month: TrendMonth): number | null {
  return month.lbpShare === null ? null : Math.round(Number(month.lbpShare) * 100);
}

/** "This month 26% was paid in lira." about the current month; nothing to say yet in a month with no spending. */
export function liraSentence(trends: Trends): string {
  const current = trends.months[trends.months.length - 1];
  const percent = current ? lbpPercent(current) : null;
  return percent === null ? 'Nothing spent yet this month.' : `This month ${percent}% was paid in lira.`;
}

/** "26% LBP" beside a month's split bar, "–" when the month has no spending. */
export function splitLabel(month: TrendMonth): string {
  const percent = lbpPercent(month);
  return percent === null ? '–' : `${percent}% LBP`;
}

/** "+275%". */
export function percentLabel(rise: PriceRise): string {
  return `+${rise.percent}%`;
}

/** A bar's height as a share of the tallest (0 to 1). */
export function barShare(totalUsd: string, tallestUsd: number): number {
  return tallestUsd > 0 ? Math.max(0, Number(totalUsd)) / tallestUsd : 0;
}

/** The figure over a bar, in whole dollars so six fit in a row: "$309". The exact amount is in the sentence. */
export function barAmount(month: TrendMonth): string {
  return `$${Math.round(Number(month.totalUsd)).toLocaleString('en-US')}`;
}

/** What a screen reader says for one month's bar: "July, $150.00". */
export function monthSpeech(month: TrendMonth): string {
  return `${monthName(firstOfMonth(month))}, ${formatMoney(month.totalUsd, 'USD')}`;
}
