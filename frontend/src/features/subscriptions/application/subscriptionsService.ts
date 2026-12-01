import { formatMoney } from '@/shared/format/money';

import { localDate, reminderPlan, SubscriptionsError, type Answer, type Category, type Subscription, type SubscriptionDetail, type SubscriptionDraft, type SubscriptionList } from '../domain';
import type { Reminders, SubscriptionsRepository } from './interfaces';

function asSubscriptionsError(error: unknown): SubscriptionsError {
  if (error instanceof SubscriptionsError) return error;
  return new SubscriptionsError('unexpected', error instanceof Error ? error.message : String(error));
}

const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

/** "Wednesday, 2 December", as the backend writes it in the in-app reminder. */
export function longDay(apiValue: string): string {
  const day = localDate(apiValue);
  return `${WEEKDAYS[day.getDay()]}, ${day.getDate()} ${MONTHS[day.getMonth()]}`;
}

/**
 * The Subscriptions use cases (D065): list them (and keep the phone's reminders in step), add, change and remove
 * one, and answer "Did it renew?". Depends only on its ports. Throws SubscriptionsError.
 */
export class SubscriptionsService {
  private readonly repository: SubscriptionsRepository;
  private readonly reminders: Reminders;
  private readonly now: () => Date;

  constructor(repository: SubscriptionsRepository, reminders: Reminders, now: () => Date = () => new Date()) {
    this.repository = repository;
    this.reminders = reminders;
    this.now = now;
  }

  /** The subscriptions by next payment. Reschedules the phone's reminders from them; that failing never fails the list. */
  async load(): Promise<SubscriptionList> {
    const list = await this.call(() => this.repository.list());
    await this.schedule(list.subscriptions);
    return list;
  }

  /** The categories for the form, and the Subscriptions one to start in. */
  async formData(): Promise<{ categories: Category[]; list: SubscriptionList }> {
    return this.call(async () => {
      const [categories, list] = await Promise.all([this.repository.categories(), this.repository.list()]);
      return { categories, list };
    });
  }

  async save(draft: SubscriptionDraft, id: number | null): Promise<Subscription> {
    const saved = await this.call(() => (id === null ? this.repository.create(draft) : this.repository.update(id, draft)));
    await this.reschedule();
    return saved;
  }

  /** One subscription's page (D072). Throws SubscriptionsError. */
  async detail(id: number): Promise<SubscriptionDetail> {
    return this.call(() => this.repository.detail(id));
  }

  async remove(id: number): Promise<void> {
    await this.call(() => this.repository.remove(id));
    await this.reschedule();
  }

  /** Yes, add it (`paid`, at `amount` when the price changed) or Not this time (`skipped`). */
  async answer(id: number, paymentDate: string, answer: Answer, amount?: string): Promise<{ receiptId: number | null }> {
    const result = await this.call(() => this.repository.answer(id, paymentDate, answer, amount));
    await this.reschedule();
    return result;
  }

  private async reschedule(): Promise<void> {
    try {
      await this.schedule((await this.repository.list()).subscriptions);
    } catch {
      // The change is saved; the reminders catch up the next time the list loads.
    }
  }

  private async schedule(subscriptions: Subscription[]): Promise<void> {
    try {
      await this.reminders.replaceAll(reminderPlan(subscriptions, this.now(), (amount, currency) => formatMoney(amount, currency), longDay));
    } catch {
      // No permission, or the phone refused: the in-app notifications still come.
    }
  }

  private async call<T>(run: () => Promise<T>): Promise<T> {
    try {
      return await run();
    } catch (error) {
      throw asSubscriptionsError(error);
    }
  }
}
