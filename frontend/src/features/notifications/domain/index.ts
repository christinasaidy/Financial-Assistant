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
    case 'price_rise':
      return 'Price up';
    case 'unusual_receipt':
      return 'Check total';
    default:
      return 'Fatourati';
  }
}

/** What tapping a notification opens: the scan flow's Review of a receipt, or a receipt's own page. */
export type NotificationTarget = { screen: 'review' | 'receipt'; receiptId: number };

const RECEIPT_KINDS = ['receipt_ready', 'receipt_failed', 'price_rise', 'unusual_receipt'];

/** The receipt a notification is about, or null for any other kind or when its id is missing. */
export function receiptIdOf(item: AppNotification): number | null {
  if (!RECEIPT_KINDS.includes(item.kind)) return null;
  const id = item.data.receipt_id;
  return typeof id === 'number' && Number.isInteger(id) && id > 0 ? id : null;
}

/** True when the receipt's status decides where a tap goes (read or failed: review, unless it was saved since). */
export function needsReceiptStatus(item: AppNotification): boolean {
  return receiptIdOf(item) !== null && (item.kind === 'receipt_ready' || item.kind === 'receipt_failed');
}

/**
 * Which screen a notification opens (D092). "Receipt read" and "Could not read" open the receipt's review, unless
 * it was saved meanwhile (`receiptStatus` is "confirmed"): then its page. "Price up" and "Check total" open the
 * page. Budget and subscription notifications, and any without a receipt id, open nothing (null).
 */
export function notificationTarget(item: AppNotification, receiptStatus?: string): NotificationTarget | null {
  const receiptId = receiptIdOf(item);
  if (receiptId === null) return null;
  if (needsReceiptStatus(item)) return { screen: receiptStatus === 'confirmed' ? 'receipt' : 'review', receiptId };
  return { screen: 'receipt', receiptId };
}

/** Today's notifications apart from the earlier ones (D065), each newest first. */
export function groupByDay(items: readonly AppNotification[], now: Date): { today: AppNotification[]; earlier: AppNotification[] } {
  const isToday = (value: string) => {
    const day = new Date(value);
    return day.getFullYear() === now.getFullYear() && day.getMonth() === now.getMonth() && day.getDate() === now.getDate();
  };
  return { today: items.filter((item) => isToday(item.createdAt)), earlier: items.filter((item) => !isToday(item.createdAt)) };
}
