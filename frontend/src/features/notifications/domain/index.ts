/**
 * The in-app notifications behind the bell (D065): budget alerts, receipts read, and subscription reminders and
 * questions. Plain types and rules: no React, no HTTP.
 */

export type AppNotification = {
  id: number;
  kind: string;
  title: string;
  body: string;
  /** e.g. {"receipt_id": 42}, {"category_id": 5, "month": "2026-11"}, {"subscription_id": 3, "payment_date": "2026-12-02"}. */
  data: Record<string, unknown>;
  read: boolean;
  /** A date-time. */
  createdAt: string;
};

export type NotificationList = { items: AppNotification[]; unreadCount: number };

export class NotificationsError extends Error {
  readonly code: 'network' | 'rejected' | 'unexpected';

  constructor(code: 'network' | 'rejected' | 'unexpected', message: string) {
    super(message);
    this.name = 'NotificationsError';
    this.code = code;
  }
}

/** A "Did Netflix renew?" question with what is needed to answer it, or null for any other notification. */
export type RenewalQuestion = {
  subscriptionId: number;
  paymentDate: string;
  amount: string;
  currency: 'USD' | 'LBP';
  /** How it was answered, once it was. */
  answer: 'paid' | 'skipped' | null;
};

export function renewalQuestion(item: AppNotification): RenewalQuestion | null {
  if (item.kind !== 'subscription_renewal') return null;
  const { subscription_id: id, payment_date: day, amount, currency, answer } = item.data;
  if (typeof id !== 'number' || typeof day !== 'string' || typeof amount !== 'string') return null;
  return {
    subscriptionId: id,
    paymentDate: day,
    amount,
    currency: currency === 'LBP' ? 'LBP' : 'USD',
    answer: answer === 'paid' || answer === 'skipped' ? answer : null,
  };
}

/** The cap label over a notification (D065): what kind it is, in a word or two. */
export function kindLabel(item: AppNotification): string {
  switch (item.kind) {
    case 'subscription_due':
      return 'Due soon';
    case 'subscription_renewal': {
      const answer = renewalQuestion(item)?.answer;
      return answer === 'paid' ? 'Added' : answer === 'skipped' ? 'Not this time' : 'Due';
    }
    case 'budget_near':
      return 'Near limit';
    case 'budget_limit_reached':
      return 'Over budget';
    case 'pace_warning':
      return 'Spending fast';
    case 'receipt_ready':
      return 'Receipt read';
    case 'receipt_failed':
      return 'Could not read';
    default:
      return 'Fatourati';
  }
}

/** Today's notifications apart from the earlier ones (D065), each newest first. */
export function groupByDay(items: readonly AppNotification[], now: Date): { today: AppNotification[]; earlier: AppNotification[] } {
  const isToday = (value: string) => {
    const day = new Date(value);
    return day.getFullYear() === now.getFullYear() && day.getMonth() === now.getMonth() && day.getDate() === now.getDate();
  };
  return { today: items.filter((item) => isToday(item.createdAt)), earlier: items.filter((item) => !isToday(item.createdAt)) };
}
