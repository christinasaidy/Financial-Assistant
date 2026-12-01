import { parseDate } from '@/features/scan/domain';

import type { Currency, PlannedReminder, Repeats, Subscription } from './types';

/** "2026-12-02" -> 2 December 2026, local midnight. */
export function localDate(apiDate: string): Date {
  const [year, month, day] = apiDate.split('-').map(Number);
  return new Date(year ?? 1970, (month ?? 1) - 1, day ?? 1);
}

/** 2 December 2026 -> "2026-12-02". */
export function apiDate(date: Date): string {
  const two = (value: number) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

/** Whole days from today to the payment (0 on the day). */
export function daysUntil(nextPayment: string, today: Date): number {
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  return Math.round((localDate(nextPayment).getTime() - start.getTime()) / 86_400_000);
}

/** Due within its reminder, or today: drawn in cobalt (D065). A subscription with no reminder is only "due" on the day. */
export function isDueSoon(subscription: Pick<Subscription, 'nextPayment' | 'remindDays'>, today: Date): boolean {
  const days = daysUntil(subscription.nextPayment, today);
  return days >= 0 && days <= (subscription.remindDays ?? 0);
}

/** "every month". */
export function repeatsWords(repeats: Repeats): string {
  return repeats === 'weekly' ? 'every week' : repeats === 'yearly' ? 'every year' : 'every month';
}

/** "Today", "Tomorrow", "In 2 days" up to a week ahead; null further off. */
export function whenWords(nextPayment: string, today: Date): string | null {
  const days = daysUntil(nextPayment, today);
  if (days <= 0) return 'Today';
  if (days === 1) return 'Tomorrow';
  return days <= 7 ? `In ${days} days` : null;
}

/** What they all cost a month: dollars and pounds apart, and together in dollars at today's rate. */
export function monthlyTotal(subscriptions: readonly Subscription[], lbpPerUsd: string): { usd: number; lbp: number; inUsd: number } {
  const usd = subscriptions.filter((item) => item.currency === 'USD').reduce((sum, item) => sum + Number.parseFloat(item.monthlyShare), 0);
  const lbp = subscriptions.filter((item) => item.currency === 'LBP').reduce((sum, item) => sum + Number.parseFloat(item.monthlyShare), 0);
  const rate = Number.parseFloat(lbpPerUsd);
  return { usd, lbp, inUsd: usd + (rate > 0 ? lbp / rate : 0) };
}

/** The next payments for Home's Coming up (D065): the first `count`, by next payment. */
export function comingUp(subscriptions: readonly Subscription[], count = 2): Subscription[] {
  return [...subscriptions].sort((a, b) => a.nextPayment.localeCompare(b.nextPayment) || a.name.localeCompare(b.name)).slice(0, count);
}

export type DraftProblem = 'name-missing' | 'amount-missing' | 'amount-not-a-number' | 'amount-not-positive' | 'amount-too-precise' | 'date-unreadable' | 'date-past';

/** An amount as typed: "1,200" and " 9.99 " are fine; pounds have no decimals, dollars at most two. */
export function checkAmount(typed: string, currency: Currency): { amount: string } | { problem: DraftProblem } {
  const cleaned = typed.trim().replace(/,/g, '');
  if (cleaned === '') return { problem: 'amount-missing' };
  if (!/^\d+(\.\d+)?$/.test(cleaned)) return { problem: 'amount-not-a-number' };
  if (Number.parseFloat(cleaned) <= 0) return { problem: 'amount-not-positive' };
  const decimals = cleaned.split('.')[1]?.length ?? 0;
  if (decimals > (currency === 'USD' ? 2 : 0)) return { problem: 'amount-too-precise' };
  return { amount: cleaned };
}

/** The next payment as typed ("02/12/2026"), from today on. */
export function checkNextPayment(typed: string, today: Date): { nextPayment: string } | { problem: DraftProblem } {
  const parsed = parseDate(typed);
  if (!parsed) return { problem: 'date-unreadable' };
  return daysUntil(parsed, today) < 0 ? { problem: 'date-past' } : { nextPayment: parsed };
}

/** "02/12/2026" for the form's date field. */
export function typedDate(apiValue: string): string {
  const [year, month, day] = apiValue.split('-');
  return `${day}/${month}/${year}`;
}

/** When the phone's notifications go off: at 9 in the morning. */
export const REMINDER_HOUR = 9;

function at(apiValue: string, daysBefore: number): Date {
  const day = localDate(apiValue);
  return new Date(day.getFullYear(), day.getMonth(), day.getDate() - daysBefore, REMINDER_HOUR);
}

function dayWords(days: number): string {
  return days === 1 ? 'tomorrow' : `in ${days} days`;
}

/**
 * The phone notifications for each subscription's next payment (D065): "Your Netflix is due in 2 days" at 9 on the
 * chosen day before, and "Did Netflix renew today?" at 9 on the day. Only those still to come.
 * `money` writes the amount ("$9.99", "800,000 LBP"); `longDay` the date ("Wednesday, 2 December").
 */
export function reminderPlan(
  subscriptions: readonly Subscription[],
  now: Date,
  money: (amount: string, currency: Currency) => string,
  longDay: (apiValue: string) => string,
): PlannedReminder[] {
  const plan: PlannedReminder[] = [];
  for (const item of subscriptions) {
    const amount = money(item.amount, item.currency);
    const data = { subscriptionId: item.id, paymentDate: item.nextPayment };
    if (item.remindDays !== null && item.remindDays > 0) {
      const when = at(item.nextPayment, item.remindDays);
      if (when > now) {
        plan.push({
          key: `subscription:${item.id}:${item.nextPayment}:due`,
          at: when,
          title: `Your ${item.name} is due ${dayWords(item.remindDays)}`,
          body: `${amount} on ${longDay(item.nextPayment)}.`,
          data: { ...data, kind: 'due' },
        });
      }
    }
    const day = at(item.nextPayment, 0);
    if (day > now) {
      plan.push({
        key: `subscription:${item.id}:${item.nextPayment}:renewal`,
        at: day,
        title: `Did ${item.name} renew today?`,
        body: `${amount} · ${repeatsWords(item.repeats)}. Open Fatourati to add it.`,
        data: { ...data, kind: 'renewal' },
      });
    }
  }
  return plan;
}
