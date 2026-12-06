/**
 * The words and figures of the forecast on Home (D088, design canvas Z1): the sum written out, row by row. Today is
 * worked out from the forecast itself (the month and the days left), so it is the server's day, as the figures are.
 */
import { monthName, parseApiDate, shortMonthName } from '@/shared/format/dates';
import { formatUsd } from '@/shared/format/money';

import type { Forecast } from '../domain/types';

export type ForecastRow = { label: string; sub: string; amount: string };

function cents(amount: string): number {
  return Math.round(Number.parseFloat(amount) * 100);
}

function dollars(totalCents: number): string {
  return formatUsd((totalCents / 100).toFixed(2));
}

function lastDay(forecast: Forecast): number {
  const month = parseApiDate(forecast.month);
  return new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
}

/** "By 30 Nov". */
export function forecastBy(forecast: Forecast): string {
  return `By ${lastDay(forecast)} ${shortMonthName(forecast.month)}`;
}

/** Spent so far, "1–22 Nov" (just "1 Nov" on the first). */
export function spentRow(forecast: Forecast): ForecastRow {
  const today = lastDay(forecast) - forecast.daysLeft;
  const short = shortMonthName(forecast.month);
  return { label: 'Spent so far', sub: today === 1 ? `1 ${short}` : `1–${today} ${short}`, amount: formatUsd(forecast.spent) };
}

/** "8 more days at your usual $15.40 a day"; none on the month's last day. */
export function daysRow(forecast: Forecast): ForecastRow | null {
  const days = forecast.daysLeft;
  if (days <= 0) return null;
  return {
    label: days === 1 ? '1 more day' : `${days} more days`,
    sub: `at your usual ${formatUsd(forecast.usualDay)} a day`,
    amount: dollars(cents(forecast.usualDay) * days),
  };
}

function andList(items: string[]): string {
  return items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`;
}

/** One row per subscription still due, in date order: "Netflix, due 25 Nov"; a weekly one "due 14, 21 and 28 Dec". */
export function dueRows(forecast: Forecast): ForecastRow[] {
  const groups = new Map<string, { days: number[]; cents: number }>();
  for (const payment of forecast.due) {
    const group = groups.get(payment.name) ?? { days: [], cents: 0 };
    group.days.push(parseApiDate(payment.paymentDate).getDate());
    group.cents += cents(payment.amount);
    groups.set(payment.name, group);
  }
  const short = shortMonthName(forecast.month);
  return [...groups].map(([name, group]) => ({
    label: name,
    sub: `due ${andList(group.days.map(String))} ${short}`,
    amount: dollars(group.cents),
  }));
}

/** "November should end at". */
export function endLabel(forecast: Forecast): string {
  return `${monthName(forecast.month)} should end at`;
}

/** "≈ $581": a guess, so whole dollars. */
export function endAmount(forecast: Forecast): string {
  return `≈ ${formatUsd(Math.round(Number.parseFloat(forecast.monthEnd)).toFixed(2)).replace(/\.00$/, '')}`;
}

/** Where the usual day comes from: "in Aug–Oct", "in October", or "since 20 Oct" for a newer user. */
export function usualDayNote(forecast: Forecast): string {
  const from = parseApiDate(forecast.historyFrom);
  const lead = 'Usual day: what you spent a day';
  if (from.getDate() !== 1) return `${lead} since ${from.getDate()} ${shortMonthName(from)}`;
  if (forecast.historyMonths <= 1) return `${lead} in ${monthName(from)}`;
  const month = parseApiDate(forecast.month);
  const before = new Date(month.getFullYear(), month.getMonth() - 1, 1);
  return `${lead} in ${shortMonthName(from)}–${shortMonthName(before)}`;
}

/** In a first month: "Your first forecast comes on 1 December". */
export function firstForecastLine(today: Date): string {
  return `Your first forecast comes on 1 ${monthName(new Date(today.getFullYear(), today.getMonth() + 1, 1))}`;
}

export const FIRST_FORECAST_REASON = 'It needs a month of your receipts to learn what you usually spend a day.';
