/**
 * The Subscriptions page, its form and the Notifications page (D065) with fake backends, inside expo-router's test
 * router. Today is Monday 30 November 2026.
 */
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { Alert, StyleSheet, Text } from 'react-native';

import { NotificationsScreen } from '@/features/notifications/ui/NotificationsScreen';
import { SubscriptionFormScreen } from '@/features/subscriptions/ui/SubscriptionFormScreen';
import { SubscriptionScreen } from '@/features/subscriptions/ui/SubscriptionScreen';
import { SubscriptionsScreen } from '@/features/subscriptions/ui/SubscriptionsScreen';
import { colors } from '@/shared/theme';

import { FakeNotificationsRepository, FakeSubscriptionsRepository, MONDAY, notification, notificationsService, SUBSCRIPTIONS_CATEGORY, subscriptionsService } from './fakes';

jest.setTimeout(30_000);

function flat(style: unknown) {
  return StyleSheet.flatten(style as never) as Record<string, unknown>;
}

async function renderSubscriptions(repository = new FakeSubscriptionsRepository(), notes = new FakeNotificationsRepository(), initialUrl = '/subscriptions') {
  const { service } = subscriptionsService(repository);
  const notifications = notificationsService(notes).service;
  const router = await renderRouter(
    {
      subscriptions: () => <SubscriptionsScreen service={service} today={() => MONDAY} />,
      'subscription-form': () => <SubscriptionFormScreen service={service} today={() => MONDAY} />,
      'subscription/[id]': () => <SubscriptionScreen service={service} today={() => MONDAY} />,
      'receipt/[id]': () => <Text>Receipt page</Text>,
      notifications: () => <NotificationsScreen service={notifications} subscriptions={service} now={() => MONDAY} />,
    },
    { initialUrl },
  );
  return { router, repository, notes };
}

describe('the Subscriptions page', () => {
  it('shows what they cost a month, each by its next payment, the due ones tinted', async () => {
    await renderSubscriptions();
    await waitFor(() => expect(screen.getByTestId('subscriptions-sheet')).toBeTruthy());
    const sheet = within(screen.getByTestId('subscriptions-sheet'));
    expect(sheet.getByText('Subscriptions · 5')).toBeTruthy();
    expect(screen.getByTestId('subscriptions-total').props.children).toBe('$59.91');
    expect(sheet.getByText('$50.97 + 800,000 LBP · 89,500')).toBeTruthy();
    expect(sheet.getByText('Tomorrow · every month')).toBeTruthy();
    expect(sheet.getByText('≈ $8.94')).toBeTruthy();
    expect(flat(screen.getByTestId('subscription-2').props.style).backgroundColor).toBe(colors.cobaltTint); // Netflix, in 2 days
    expect(flat(screen.getByTestId('subscription-5').props.style).backgroundColor).toBeUndefined(); // the gym, on the 20th
    expect(sheet.getAllByText('$59.91')).toHaveLength(2); // the big total, and TOTAL A MONTH under the double rule
  });

  it('invites the first one when there are none', async () => {
    const repository = new FakeSubscriptionsRepository();
    repository.items = [];
    await renderSubscriptions(repository);
    await waitFor(() => expect(screen.getByText(/Nothing yet\. Add what you pay for regularly/)).toBeTruthy());
  });

  it('says why it could not load, and loads on Try again', async () => {
    const repository = new FakeSubscriptionsRepository();
    repository.offline = true;
    await renderSubscriptions(repository);
    await waitFor(() => expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy());
    repository.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByTestId('subscriptions-sheet')).toBeTruthy());
  });
});

describe('adding and changing one', () => {
  it('adds one in the Subscriptions category, reminded 2 days before, unless changed', async () => {
    const { router, repository } = await renderSubscriptions();
    await waitFor(() => expect(screen.getByTestId('subscriptions-sheet')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('subscription-new'));
    await waitFor(() => expect(screen.getByRole('header', { name: 'Add something you pay for regularly.' })).toBeTruthy());
    expect(screen.getByTestId(`category-${SUBSCRIPTIONS_CATEGORY}`).props.accessibilityState).toMatchObject({ checked: true });
    expect(screen.getByTestId('remind-2').props.accessibilityState).toMatchObject({ checked: true });
    expect(screen.getByTestId('repeats-monthly').props.accessibilityState).toMatchObject({ checked: true });

    await fireEvent.changeText(screen.getByLabelText('Name'), '  Anghami Plus ');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.99');
    await fireEvent.changeText(screen.getByLabelText('Next payment'), '08/12/2026');
    await fireEvent.press(screen.getByTestId('repeats-yearly'));
    await fireEvent.press(screen.getByTestId('remind-1'));
    await fireEvent.press(screen.getByTestId('subscription-save'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscriptions'));
    expect(repository.items.at(-1)).toMatchObject({
      name: 'Anghami Plus',
      amount: '4.99',
      currency: 'USD',
      repeats: 'yearly',
      nextPayment: '2026-12-08',
      categoryId: SUBSCRIPTIONS_CATEGORY,
      remindDays: 1,
    });
  });

  it('says what is wrong before saving', async () => {
    const { repository } = await renderSubscriptions(new FakeSubscriptionsRepository(), new FakeNotificationsRepository(), '/subscription-form');
    await waitFor(() => expect(screen.getByTestId('subscription-save')).toBeTruthy());
    await fireEvent.press(screen.getByRole('radio', { name: 'LBP' }));
    await fireEvent.changeText(screen.getByLabelText('Amount'), '800000.5');
    await fireEvent.changeText(screen.getByLabelText('Next payment'), '29/11/2026');
    await fireEvent.press(screen.getByTestId('subscription-save'));
    expect(screen.getByText('Give it a name, like Netflix.')).toBeTruthy();
    expect(screen.getByText('Pounds have no decimals.')).toBeTruthy();
    expect(screen.getByText('The next payment cannot be in the past.')).toBeTruthy();
    expect(repository.calls).not.toContain('create');
  });

  it('opens a row on its own page, edits it from there, and removes it after asking (D072)', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation((_title, _message, buttons) => {
      void buttons?.find((button) => button.style === 'destructive')?.onPress?.();
    });
    const { router, repository } = await renderSubscriptions();
    await waitFor(() => expect(screen.getByTestId('subscription-1')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('subscription-1'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscription/1'));
    await waitFor(() => expect(screen.getByTestId('subscription-sheet')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('subscription-edit'));
    await waitFor(() => expect(screen.getByRole('header', { name: 'Generator (ishtirak)' })).toBeTruthy());
    expect(screen.getByLabelText('Amount').props.value).toBe('800000');
    expect(screen.getByRole('radio', { name: 'LBP' }).props.accessibilityState).toMatchObject({ checked: true });
    expect(screen.getByLabelText('Next payment').props.value).toBe('01/12/2026');

    await fireEvent.changeText(screen.getByLabelText('Amount'), '850,000');
    await fireEvent.press(screen.getByTestId('subscription-save'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscription/1')); // back on its page, reloaded
    expect(repository.items.find((item) => item.id === 1)?.amount).toBe('850000');
    await waitFor(() => expect(screen.getByTestId('subscription-amount').props.children).toBe('850,000 LBP'));

    await fireEvent.press(screen.getByTestId('subscription-remove'));
    await waitFor(() => expect(repository.calls).toContain('remove 1'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscriptions'));
    expect(alert.mock.calls[0]?.[0]).toBe('Remove Generator (ishtirak)?');
    alert.mockRestore();
  });
});

describe('a subscription’s own page (D072)', () => {
  it('shows its category and how often, the amount, next payment and reminder', async () => {
    await renderSubscriptions(new FakeSubscriptionsRepository(), new FakeNotificationsRepository(), '/subscription/2');
    await waitFor(() => expect(screen.getByTestId('subscription-sheet')).toBeTruthy());
    const sheet = within(screen.getByTestId('subscription-sheet'));
    expect(sheet.getByText('Netflix')).toBeTruthy();
    expect(screen.getByTestId('subscription-amount').props.children).toBe('$9.99');
    expect(within(screen.getByTestId('subscription-next')).getByText(/December/)).toBeTruthy();
    expect(within(screen.getByTestId('subscription-reminder')).getByText('2 days before')).toBeTruthy();
    expect(screen.queryByTestId('subscription-monthly')).toBeNull(); // monthly already
    expect(screen.getByTestId('subscription-no-payments')).toBeTruthy();
  });

  it('lists its payments, newest first: a paid one opens its receipt, a skipped one does not', async () => {
    const repository = new FakeSubscriptionsRepository();
    repository.payments.set(2, [
      { paymentDate: '2026-11-02', answer: 'skipped', receiptId: null, amount: null, currency: null },
      { paymentDate: '2026-10-02', answer: 'paid', receiptId: 77, amount: '8.99', currency: 'USD' },
      { paymentDate: '2026-09-02', answer: 'paid', receiptId: null, amount: null, currency: null }, // its receipt was deleted
    ]);
    const { router } = await renderSubscriptions(repository, new FakeNotificationsRepository(), '/subscription/2');
    await waitFor(() => expect(screen.getByTestId('payment-2026-10-02')).toBeTruthy());
    expect(within(screen.getByTestId('payment-2026-11-02')).getByText('Not this time')).toBeTruthy();
    expect(within(screen.getByTestId('payment-2026-10-02')).getByText('$8.99')).toBeTruthy(); // what it cost then
    expect(within(screen.getByTestId('payment-2026-09-02')).getByText('Paid · receipt deleted')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('payment-2026-10-02'));
    await waitFor(() => expect(router.getPathname()).toBe('/receipt/77'));
  });
});

describe('the Notifications page', () => {
  function notesWithQuestion() {
    const notes = new FakeNotificationsRepository();
    notes.items = [
      notification(3, 'subscription_renewal', 'Did Netflix renew today?', '$9.99 on Monday, 30 November.', {
        subscription_id: 2,
        payment_date: '2026-11-30',
        amount: '9.99',
        currency: 'USD',
      }),
      notification(2, 'subscription_due', 'Your Generator (ishtirak) is due tomorrow', '800,000 LBP on Tuesday, 1 December.', {}, { read: true }),
      notification(1, 'budget_limit_reached', 'Transport is over its limit', 'You have spent $63 of $60.', {}, { read: true, createdAt: '2026-11-27T09:00:00Z' }),
    ];
    return notes;
  }

  it('groups today apart from earlier, labels each kind, and marks them read', async () => {
    const { notes } = await renderSubscriptions(new FakeSubscriptionsRepository(), notesWithQuestion(), '/notifications');
    await waitFor(() => expect(screen.getByTestId('notifications-roll')).toBeTruthy());
    expect(screen.getByRole('header', { name: 'Today' })).toBeTruthy();
    expect(screen.getByRole('header', { name: 'Earlier' })).toBeTruthy();
    expect(screen.getByText('Due soon')).toBeTruthy();
    expect(screen.getByText('Over budget')).toBeTruthy();
    expect(screen.getByText('Transport is over its limit')).toBeTruthy();
    expect(notes.readAll).toBe(1);
  });

  it('answers yes at a changed price, adding it like a receipt', async () => {
    const { repository } = await renderSubscriptions(new FakeSubscriptionsRepository(), notesWithQuestion(), '/notifications');
    await waitFor(() => expect(screen.getByTestId('question-3')).toBeTruthy());
    expect(screen.getByText('Did Netflix renew today?')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('question-amount-3'));
    await fireEvent.changeText(screen.getByLabelText('Amount this time'), '12.99');
    await fireEvent.press(screen.getByTestId('question-paid-3'));
    await waitFor(() => expect(repository.answers).toEqual([{ id: 2, paymentDate: '2026-11-30', answer: 'paid', amount: '12.99' }]));
  });

  it('answers not this time, and refuses a wrong amount', async () => {
    const { repository } = await renderSubscriptions(new FakeSubscriptionsRepository(), notesWithQuestion(), '/notifications');
    await waitFor(() => expect(screen.getByTestId('question-3')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('question-amount-3'));
    await fireEvent.changeText(screen.getByLabelText('Amount this time'), 'twelve');
    await fireEvent.press(screen.getByTestId('question-paid-3'));
    expect(screen.getByText('Enter the amount as a number, like 9.99.')).toBeTruthy();
    expect(repository.answers).toEqual([]);
    await fireEvent.press(screen.getByTestId('question-skip-3'));
    await waitFor(() => expect(repository.answers).toEqual([{ id: 2, paymentDate: '2026-11-30', answer: 'skipped' }]));
  });

  it('shows an answered question without its buttons', async () => {
    const notes = notesWithQuestion();
    notes.items[0] = { ...notes.items[0]!, data: { ...notes.items[0]!.data, answer: 'paid' }, read: true };
    await renderSubscriptions(new FakeSubscriptionsRepository(), notes, '/notifications');
    await waitFor(() => expect(screen.getByText('Added')).toBeTruthy());
    expect(screen.queryByTestId('question-3')).toBeNull();
  });
});
