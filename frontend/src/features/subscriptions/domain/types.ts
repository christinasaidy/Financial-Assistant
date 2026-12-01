/**
 * Subscriptions entered by hand (D065). Plain types: no React, no HTTP. Amounts stay decimal strings as the
 * backend sends them; dates are the API's "2026-12-02".
 */

export type Currency = 'USD' | 'LBP';
export type Repeats = 'weekly' | 'monthly' | 'yearly';
/** Days before a payment to be reminded: on the day, 1 or 2 days before; null for no reminder. */
export type RemindDays = 0 | 1 | 2 | null;
/** The answer to "Did it renew?": paid saves the payment as a receipt, skipped adds nothing. */
export type Answer = 'paid' | 'skipped';

export type Subscription = {
  id: number;
  name: string;
  amount: string;
  currency: Currency;
  repeats: Repeats;
  /** "2026-12-02". */
  nextPayment: string;
  categoryId: number | null;
  remindDays: RemindDays;
  /** What it costs a month, in its own currency. */
  monthlyShare: string;
  /** The catalogue merchant, for its logo (D078). */
  merchant?: string | null;
};

export type SubscriptionList = {
  /** By next payment. */
  subscriptions: Subscription[];
  /** The shared Subscriptions category, which a new subscription starts in. */
  categoryId: number | null;
  /** Today's LBP per USD, for "≈ $" and the monthly total. */
  lbpPerUsd: string;
};

/** What the form sends. */
export type SubscriptionDraft = {
  name: string;
  amount: string;
  currency: Currency;
  repeats: Repeats;
  nextPayment: string;
  categoryId: number | null;
  remindDays: RemindDays;
};

export type Category = { id: number; name: string };

/** One phone notification to schedule (D065): the reminder before a payment, or the question on the day. */
export type PlannedReminder = {
  /** Stable per subscription, payment and kind, so rescheduling replaces it. */
  key: string;
  at: Date;
  title: string;
  body: string;
  data: { subscriptionId: number; paymentDate: string; kind: 'due' | 'renewal' };
};

/** One answered payment date, on the subscription's page (D072). */
export type SubscriptionPayment = {
  /** "2026-11-02". */
  paymentDate: string;
  answer: Answer;
  /** The receipt a paid one was saved as. */
  receiptId: number | null;
  /** What it cost that time (the price may have changed); null for a skipped one. */
  amount: string | null;
  currency: Currency | null;
};

/** A subscription with what its own page shows (D072). */
export type SubscriptionDetail = {
  subscription: Subscription;
  categoryName: string | null;
  /** Newest first. */
  payments: SubscriptionPayment[];
  lbpPerUsd: string;
};
