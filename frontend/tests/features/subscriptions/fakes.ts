import type { NotificationsRepository } from '@/features/notifications/application/notificationsService';
import { NotificationsService } from '@/features/notifications/application/notificationsService';
import type { AppNotification, NotificationList } from '@/features/notifications/domain';
import type { Reminders, SubscriptionsRepository } from '@/features/subscriptions/application/interfaces';
import { SubscriptionsService } from '@/features/subscriptions/application/subscriptionsService';
import {
  SubscriptionsError,
  type Answer,
  type Category,
  type PlannedReminder,
  type Subscription,
  type SubscriptionDetail,
  type SubscriptionDraft,
  type SubscriptionList,
  type SubscriptionPayment,
} from '@/features/subscriptions/domain';

/** Monday 30 November 2026, 10:00. */
export const MONDAY = new Date(2026, 10, 30, 10);
export const SUBSCRIPTIONS_CATEGORY = 9;

export const categories: Category[] = [
  { id: 1, name: 'Groceries' },
  { id: 2, name: 'Dining' },
  { id: SUBSCRIPTIONS_CATEGORY, name: 'Subscriptions' },
];

export function subscription(id: number, name: string, amount: string, nextPayment: string, extra: Partial<Subscription> = {}): Subscription {
  return {
    id,
    name,
    amount,
    currency: 'USD',
    repeats: 'monthly',
    nextPayment,
    categoryId: SUBSCRIPTIONS_CATEGORY,
    remindDays: 2,
    monthlyShare: amount,
    ...extra,
  };
}

/** The design's five (D065 canvas). */
export function designSubscriptions(): Subscription[] {
  return [
    subscription(1, 'Generator (ishtirak)', '800000.00', '2026-12-01', { currency: 'LBP', monthlyShare: '800000.00' }),
    subscription(2, 'Netflix', '9.99', '2026-12-02'),
    subscription(3, 'Anghami Plus', '4.99', '2026-12-08'),
    subscription(4, 'iCloud+', '0.99', '2026-12-15'),
    subscription(5, 'Gym', '35.00', '2026-12-20'),
  ];
}

/** An in-memory subscriptions backend. */
export class FakeSubscriptionsRepository implements SubscriptionsRepository {
  items: Subscription[] = designSubscriptions();
  offline = false;
  calls: string[] = [];
  answers: { id: number; paymentDate: string; answer: Answer; amount?: string }[] = [];
  private nextId = 100;

  async list(): Promise<SubscriptionList> {
    this.record('list');
    return { subscriptions: [...this.items].sort((a, b) => a.nextPayment.localeCompare(b.nextPayment)), categoryId: SUBSCRIPTIONS_CATEGORY, lbpPerUsd: '89500.00' };
  }

  /** Each subscription's answered payments for its page (D072), newest first; none unless a test sets them. */
  payments = new Map<number, SubscriptionPayment[]>();

  async detail(id: number): Promise<SubscriptionDetail> {
    this.record(`detail ${id}`);
    const subscription = this.items.find((item) => item.id === id);
    if (!subscription) throw new SubscriptionsError('rejected', 'No such subscription');
    const categoryName = categories.find((category) => category.id === subscription.categoryId)?.name ?? null;
    return { subscription, categoryName, payments: this.payments.get(id) ?? [], lbpPerUsd: '89500.00' };
  }

  async categories(): Promise<Category[]> {
    this.record('categories');
    return categories;
  }

  async create(draft: SubscriptionDraft): Promise<Subscription> {
    this.record('create');
    const created = { ...draft, id: this.nextId++, monthlyShare: draft.amount };
    this.items.push(created);
    return created;
  }

  async update(id: number, draft: SubscriptionDraft): Promise<Subscription> {
    this.record(`update ${id}`);
    const updated = { ...draft, id, monthlyShare: draft.amount };
    this.items = this.items.map((item) => (item.id === id ? updated : item));
    return updated;
  }

  async remove(id: number): Promise<void> {
    this.record(`remove ${id}`);
    this.items = this.items.filter((item) => item.id !== id);
  }

  async answer(id: number, paymentDate: string, answer: Answer, amount?: string): Promise<{ receiptId: number | null }> {
    this.record(`answer ${id}`);
    this.answers.push({ id, paymentDate, answer, ...(amount ? { amount } : {}) });
    return { receiptId: answer === 'paid' ? 500 : null };
  }

  private record(call: string) {
    this.calls.push(call);
    if (this.offline) throw new SubscriptionsError('network', 'Could not reach the server');
  }
}

export class FakeReminders implements Reminders {
  plans: PlannedReminder[][] = [];

  async replaceAll(plan: readonly PlannedReminder[]): Promise<void> {
    this.plans.push([...plan]);
  }
}

export function subscriptionsService(repository = new FakeSubscriptionsRepository(), reminders = new FakeReminders()) {
  return { service: new SubscriptionsService(repository, reminders, () => MONDAY), repository, reminders };
}

export function notification(id: number, kind: string, title: string, body: string, data: Record<string, unknown> = {}, extra: Partial<AppNotification> = {}): AppNotification {
  return { id, kind, title, body, data, read: false, createdAt: '2026-11-30T16:00:00Z', ...extra };
}

/** An in-memory notifications backend. */
export class FakeNotificationsRepository implements NotificationsRepository {
  items: AppNotification[] = [];
  readAll = 0;
  readOne: number[] = [];

  async list(): Promise<NotificationList> {
    return { items: this.items, unreadCount: this.items.filter((item) => !item.read).length };
  }

  async unreadCount(): Promise<number> {
    return this.items.filter((item) => !item.read).length;
  }

  async markRead(id: number): Promise<void> {
    this.readOne.push(id);
  }

  async markAllRead(): Promise<void> {
    this.readAll += 1;
  }
}

export function notificationsService(repository = new FakeNotificationsRepository()) {
  return { service: new NotificationsService(repository), repository };
}
