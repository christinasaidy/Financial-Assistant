import type { Answer, Category, PlannedReminder, Subscription, SubscriptionDetail, SubscriptionDraft, SubscriptionList } from '../domain';

/**
 * The port of the Subscriptions feature: what SubscriptionsService needs from the backend. The data layer
 * implements it (apiSubscriptionsRepository.ts); tests use a fake. Implementations throw SubscriptionsError.
 */
export interface SubscriptionsRepository {
  /** By next payment. The backend brings them up to date first (passed dates move on, due notifications are added). */
  list(): Promise<SubscriptionList>;
  /** One subscription for its own page (D072), brought up to date first, with its answered payments. */
  detail(id: number): Promise<SubscriptionDetail>;
  categories(): Promise<Category[]>;
  create(draft: SubscriptionDraft): Promise<Subscription>;
  update(id: number, draft: SubscriptionDraft): Promise<Subscription>;
  remove(id: number): Promise<void>;
  /** "Did it renew?" for one payment date; returns the receipt saved for a paid one. */
  answer(id: number, paymentDate: string, answer: Answer, amount?: string): Promise<{ receiptId: number | null }>;
}

/** The phone's own notifications (D065): replaces every scheduled subscription reminder with `plan`. */
export interface Reminders {
  replaceAll(plan: readonly PlannedReminder[]): Promise<void>;
}
