/** Subscriptions as text (D065), always through shared/format (DESIGN.md §5). */
import { shortMonthName } from '@/shared/format/dates';
import { formatApproxUsd, formatInvoiceLine, formatMoney, formatUsd } from '@/shared/format/money';

import { localDate, monthlyTotal, repeatsWords, whenWords, type DraftProblem, type Subscription, type SubscriptionsError } from '../domain';

/** The date block: "2" over "Dec". */
export function dayBlock(nextPayment: string): { day: string; month: string } {
  const day = localDate(nextPayment);
  return { day: String(day.getDate()), month: shortMonthName(day) };
}

export function amountText(item: Pick<Subscription, 'amount' | 'currency'>): string {
  return formatMoney(item.amount, item.currency);
}

/** "≈ $8.94" under a pound amount, at today's rate. */
export function approxText(item: Pick<Subscription, 'amount' | 'currency'>, lbpPerUsd: string): string | null {
  return item.currency === 'LBP' && Number.parseFloat(lbpPerUsd) > 0 ? formatApproxUsd(item.amount, lbpPerUsd) : null;
}

/** "Tomorrow · every month", "In 2 days · every month", or "Every month" further off. */
export function subline(item: Pick<Subscription, 'nextPayment' | 'repeats'>, today: Date): string {
  const when = whenWords(item.nextPayment, today);
  const repeats = repeatsWords(item.repeats);
  return when ? `${when} · ${repeats}` : repeats.charAt(0).toUpperCase() + repeats.slice(1);
}

/** The page's big total ("$59.91") and the line under it ("$50.97 + 800,000 LBP · 89,500"); pounds alone show only pounds. */
export function totalTexts(subscriptions: readonly Subscription[], lbpPerUsd: string): { total: string; line: string | null } {
  const { usd, lbp, inUsd } = monthlyTotal(subscriptions, lbpPerUsd);
  if (lbp === 0) return { total: formatUsd(inUsd.toFixed(2)), line: null };
  return { total: formatUsd(inUsd.toFixed(2)), line: formatInvoiceLine(usd.toFixed(2), lbp.toFixed(0), lbpPerUsd) };
}

export function countLabel(count: number): string {
  return `Subscriptions · ${count}`;
}

export function problemSentence(problem: DraftProblem, currency: 'USD' | 'LBP'): string {
  switch (problem) {
    case 'name-missing':
      return 'Give it a name, like Netflix.';
    case 'amount-missing':
      return 'Enter the amount.';
    case 'amount-not-a-number':
      return 'Enter the amount as a number, like 9.99.';
    case 'amount-not-positive':
      return 'The amount must be more than 0.';
    case 'amount-too-precise':
      return currency === 'USD' ? 'Use at most two decimals.' : 'Pounds have no decimals.';
    case 'date-unreadable':
      return 'Write the date as day/month/year, like 02/12/2026.';
    case 'date-past':
      return 'The next payment cannot be in the past.';
  }
}

export function errorSentence(error: SubscriptionsError, doing: 'load' | 'save' | 'remove' | 'answer'): string {
  if (error.code === 'network') return "Can't reach Fatourati. Check your connection and try again.";
  if (error.code === 'rejected') return error.message;
  if (doing === 'load') return 'The server could not send your subscriptions.';
  if (doing === 'answer') return 'Fatourati could not save that. Try again in a moment.';
  return `Fatourati could not ${doing} this subscription. Try again in a moment.`;
}

/** The REMINDER line on a subscription's page (D072), in the form's own words. */
export function remindWords(days: 0 | 1 | 2 | null): string {
  if (days === null) return 'No reminder';
  if (days === 0) return 'On the day';
  return days === 1 ? '1 day before' : '2 days before';
}
