/** Subscriptions (D065): the rules, the service and the API repository. Today is Monday 30 November 2026. */
import { ApiSubscriptionsRepository } from '@/features/subscriptions/data/apiSubscriptionsRepository';
import { longDay } from '@/features/subscriptions/application/subscriptionsService';
import {
  checkAmount,
  checkNextPayment,
  comingUp,
  daysUntil,
  isDueSoon,
  monthlyTotal,
  reminderPlan,
  typedDate,
  whenWords,
} from '@/features/subscriptions/domain';
import { subline, totalTexts } from '@/features/subscriptions/ui/subscriptionsText';
import { createHttpClient } from '@/shared/api/httpClient';
import { formatMoney } from '@/shared/format/money';

import { fetchMock } from '../../fetchMock';
import { designSubscriptions, FakeReminders, FakeSubscriptionsRepository, MONDAY, subscription, subscriptionsService } from './fakes';

describe('the rules', () => {
  it('says when a payment is due, and which are due soon', () => {
    expect(daysUntil('2026-12-02', MONDAY)).toBe(2);
    expect([whenWords('2026-11-30', MONDAY), whenWords('2026-12-01', MONDAY), whenWords('2026-12-02', MONDAY), whenWords('2026-12-08', MONDAY)]).toEqual([
      'Today',
      'Tomorrow',
      'In 2 days',
      null,
    ]);
    expect(isDueSoon({ nextPayment: '2026-12-02', remindDays: 2 }, MONDAY)).toBe(true);
    expect(isDueSoon({ nextPayment: '2026-12-02', remindDays: 1 }, MONDAY)).toBe(false);
    expect(isDueSoon({ nextPayment: '2026-11-30', remindDays: null }, MONDAY)).toBe(true); // on the day
    expect(subline(subscription(1, 'Gym', '35.00', '2026-12-20'), MONDAY)).toBe('Every month');
    expect(subline(subscription(1, 'Gym', '35.00', '2026-12-01', { repeats: 'yearly' }), MONDAY)).toBe('Tomorrow · every year');
  });

  it('adds up what they cost a month, dollars and pounds, and picks the next two', () => {
    const items = designSubscriptions();
    const total = monthlyTotal(items, '89500.00');
    expect(total.usd).toBeCloseTo(50.97);
    expect(total.lbp).toBe(800000);
    expect(total.inUsd).toBeCloseTo(59.91, 2);
    expect(totalTexts(items, '89500.00')).toEqual({ total: '$59.91', line: '$50.97 + 800,000 LBP · 89,500' });
    expect(totalTexts([subscription(1, 'Netflix', '9.99', '2026-12-02')], '89500.00')).toEqual({ total: '$9.99', line: null });
    expect(comingUp(items).map((item) => item.name)).toEqual(['Generator (ishtirak)', 'Netflix']);
  });

  it('checks the amount and the date as typed', () => {
    expect(checkAmount(' 1,200 ', 'LBP')).toEqual({ amount: '1200' });
    expect(checkAmount('9.99', 'USD')).toEqual({ amount: '9.99' });
    expect(checkAmount('', 'USD')).toEqual({ problem: 'amount-missing' });
    expect(checkAmount('nine', 'USD')).toEqual({ problem: 'amount-not-a-number' });
    expect(checkAmount('0', 'USD')).toEqual({ problem: 'amount-not-positive' });
    expect(checkAmount('9.999', 'USD')).toEqual({ problem: 'amount-too-precise' });
    expect(checkAmount('800000.5', 'LBP')).toEqual({ problem: 'amount-too-precise' });
    expect(checkNextPayment('02/12/2026', MONDAY)).toEqual({ nextPayment: '2026-12-02' });
    expect(checkNextPayment('30/11/2026', MONDAY)).toEqual({ nextPayment: '2026-11-30' }); // today is fine
    expect(checkNextPayment('29/11/2026', MONDAY)).toEqual({ problem: 'date-past' });
    expect(checkNextPayment('31/02/2027', MONDAY)).toEqual({ problem: 'date-unreadable' });
    expect(typedDate('2026-12-02')).toBe('02/12/2026');
  });

  it('plans the phone reminders: before, at 9, and the question on the day', () => {
    const plan = reminderPlan(designSubscriptions().slice(0, 2), MONDAY, (amount, currency) => formatMoney(amount, currency), longDay);
    expect(plan.map((item) => [item.key, item.at.toString(), item.title, item.body])).toEqual([
      // The generator's reminder (Sunday 9:00) has passed; its question tomorrow at 9 is still to come.
      ['subscription:1:2026-12-01:renewal', new Date(2026, 11, 1, 9).toString(), 'Did Generator (ishtirak) renew today?', '800,000 LBP · every month. Open Fatourati to add it.'],
      // Netflix's reminder was due at 9 this morning (it is 10): passed too.
      ['subscription:2:2026-12-02:renewal', new Date(2026, 11, 2, 9).toString(), 'Did Netflix renew today?', '$9.99 · every month. Open Fatourati to add it.'],
    ]);
    const early = reminderPlan([subscription(5, 'Gym', '35.00', '2026-12-20', { remindDays: 1 })], MONDAY, (amount, currency) => formatMoney(amount, currency), longDay);
    expect(early.map((item) => [item.at.toString(), item.title, item.body])).toEqual([
      [new Date(2026, 11, 19, 9).toString(), 'Your Gym is due tomorrow', '$35.00 on Sunday, 20 December.'],
      [new Date(2026, 11, 20, 9).toString(), 'Did Gym renew today?', '$35.00 · every month. Open Fatourati to add it.'],
    ]);
    expect(reminderPlan([subscription(5, 'Gym', '35.00', '2026-12-20', { remindDays: null })], MONDAY, (a, c) => formatMoney(a, c), longDay)).toHaveLength(1);
  });
});

describe('SubscriptionsService', () => {
  it('reschedules the phone reminders whenever it loads or a change is saved', async () => {
    const { service, repository, reminders } = subscriptionsService();
    await service.load();
    expect(reminders.plans).toHaveLength(1);
    await service.save({ name: 'Anghami Plus', amount: '4.99', currency: 'USD', repeats: 'monthly', nextPayment: '2026-12-08', categoryId: 9, remindDays: 2 }, null);
    expect(repository.calls).toContain('create');
    expect(reminders.plans).toHaveLength(2);
    await service.answer(2, '2026-11-30', 'paid', '12.99');
    expect(repository.answers).toEqual([{ id: 2, paymentDate: '2026-11-30', answer: 'paid', amount: '12.99' }]);
    expect(reminders.plans).toHaveLength(3);
  });

  it('still lists them when the phone refuses the reminders', async () => {
    const refusing = new FakeReminders();
    refusing.replaceAll = async () => {
      throw new Error('no permission');
    };
    const { service } = subscriptionsService(new FakeSubscriptionsRepository(), refusing);
    expect((await service.load()).subscriptions).toHaveLength(5);
  });

  it('says the server could not be reached', async () => {
    const repository = new FakeSubscriptionsRepository();
    repository.offline = true;
    await expect(subscriptionsService(repository).service.load()).rejects.toMatchObject({ code: 'network' });
  });
});

describe('ApiSubscriptionsRepository', () => {
  const dto = { id: 7, name: 'Netflix', amount: '9.99', currency: 'USD', repeats: 'monthly', next_payment: '2026-12-02', category_id: 9, remind_days: 2, monthly_share: '9.99', created_at: '2026-11-30T10:00:00Z' };

  it('lists, creates and answers through the backend', async () => {
    const { fetchFn, requests } = fetchMock(
      { status: 200, body: { subscriptions: [dto], category_id: 9, lbp_per_usd: '89500.000000' } },
      { status: 201, body: dto },
      { status: 200, body: { receipt_id: 41 } },
    );
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    const repository = new ApiSubscriptionsRepository(http);

    const list = await repository.list();
    expect(list.subscriptions[0]).toEqual({ id: 7, name: 'Netflix', amount: '9.99', currency: 'USD', repeats: 'monthly', nextPayment: '2026-12-02', categoryId: 9, remindDays: 2, monthlyShare: '9.99', merchant: null });
    expect([list.categoryId, list.lbpPerUsd]).toEqual([9, '89500.000000']);

    await repository.create({ name: 'Netflix', amount: '9.99', currency: 'USD', repeats: 'monthly', nextPayment: '2026-12-02', categoryId: 9, remindDays: null });
    expect(requests[1]).toMatchObject({
      url: 'http://192.0.2.23:8000/subscriptions',
      method: 'POST',
      body: { name: 'Netflix', amount: '9.99', currency: 'USD', repeats: 'monthly', next_payment: '2026-12-02', category_id: 9, remind_days: null },
    });

    expect(await repository.answer(7, '2026-12-02', 'paid')).toEqual({ receiptId: 41 });
    expect(requests[2]).toMatchObject({ url: 'http://192.0.2.23:8000/subscriptions/7/payments', method: 'POST', body: { payment_date: '2026-12-02', answer: 'paid' } });
  });

  it('passes on why the backend refused', async () => {
    const { fetchFn } = fetchMock({ status: 409, body: { detail: 'This payment was already answered' } });
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    await expect(new ApiSubscriptionsRepository(http).answer(7, '2026-12-02', 'paid')).rejects.toMatchObject({ code: 'rejected', message: 'This payment was already answered' });
  });
});
