import { ApiError, NetworkError, type HttpClient } from '@/shared/api/httpClient';

import type { SubscriptionsRepository } from '../application/interfaces';
import { SubscriptionsError, type Answer, type Category, type Currency, type RemindDays, type Repeats, type Subscription, type SubscriptionDraft, type SubscriptionList } from '../domain';

/** The backend's shapes (backend/app/api/subscriptions/schemas.py), snake_case; decimals as strings. */
export type SubscriptionDto = {
  id: number;
  name: string;
  amount: string;
  currency: string;
  repeats: string;
  next_payment: string;
  category_id: number | null;
  remind_days: number | null;
  monthly_share: string;
  created_at: string;
};

export type SubscriptionListDto = { subscriptions: SubscriptionDto[]; category_id: number | null; lbp_per_usd: string };

function currency(value: string): Currency {
  return value === 'LBP' ? 'LBP' : 'USD';
}

function repeats(value: string): Repeats {
  return value === 'weekly' || value === 'yearly' ? value : 'monthly';
}

function remindDays(value: number | null): RemindDays {
  return value === 0 || value === 1 || value === 2 ? value : null;
}

export function toSubscription(dto: SubscriptionDto): Subscription {
  return {
    id: dto.id,
    name: dto.name,
    amount: String(dto.amount),
    currency: currency(dto.currency),
    repeats: repeats(dto.repeats),
    nextPayment: dto.next_payment,
    categoryId: dto.category_id,
    remindDays: remindDays(dto.remind_days),
    monthlyShare: String(dto.monthly_share),
  };
}

export function toBody(draft: SubscriptionDraft) {
  return {
    name: draft.name,
    amount: draft.amount,
    currency: draft.currency,
    repeats: draft.repeats,
    next_payment: draft.nextPayment,
    category_id: draft.categoryId,
    remind_days: draft.remindDays,
  };
}

export function toSubscriptionsError(error: unknown): SubscriptionsError {
  if (error instanceof SubscriptionsError) return error;
  if (error instanceof NetworkError) return new SubscriptionsError('network', error.message);
  if (error instanceof ApiError && error.status >= 400 && error.status < 500 && error.status !== 401) {
    return new SubscriptionsError('rejected', error.detail);
  }
  if (error instanceof ApiError) return new SubscriptionsError('unexpected', error.detail);
  return new SubscriptionsError('unexpected', error instanceof Error ? error.message : String(error));
}

/** SubscriptionsRepository against the Fatourati backend: /subscriptions and its payments, and GET /categories. */
export class ApiSubscriptionsRepository implements SubscriptionsRepository {
  private readonly http: HttpClient;

  constructor(http: HttpClient) {
    this.http = http;
  }

  list(): Promise<SubscriptionList> {
    return this.call(async () => {
      const dto = await this.http.request<SubscriptionListDto>('/subscriptions');
      return { subscriptions: dto.subscriptions.map(toSubscription), categoryId: dto.category_id, lbpPerUsd: String(dto.lbp_per_usd) };
    });
  }

  categories(): Promise<Category[]> {
    return this.call(async () => (await this.http.request<{ id: number; name: string }[]>('/categories')).map(({ id, name }) => ({ id, name })));
  }

  create(draft: SubscriptionDraft): Promise<Subscription> {
    return this.call(async () => toSubscription(await this.http.request<SubscriptionDto>('/subscriptions', { method: 'POST', body: toBody(draft) })));
  }

  update(id: number, draft: SubscriptionDraft): Promise<Subscription> {
    return this.call(async () => toSubscription(await this.http.request<SubscriptionDto>(`/subscriptions/${id}`, { method: 'PUT', body: toBody(draft) })));
  }

  remove(id: number): Promise<void> {
    return this.call(async () => {
      await this.http.request(`/subscriptions/${id}`, { method: 'DELETE' });
    });
  }

  answer(id: number, paymentDate: string, answer: Answer, amount?: string): Promise<{ receiptId: number | null }> {
    return this.call(async () => {
      const body = { payment_date: paymentDate, answer, ...(amount ? { amount } : {}) };
      const dto = await this.http.request<{ receipt_id: number | null }>(`/subscriptions/${id}/payments`, { method: 'POST', body });
      return { receiptId: dto.receipt_id };
    });
  }

  private async call<T>(run: () => Promise<T>): Promise<T> {
    try {
      return await run();
    } catch (error) {
      throw toSubscriptionsError(error);
    }
  }
}
