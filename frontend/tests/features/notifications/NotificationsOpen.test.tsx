/** Tapping a receipt notification on the Notifications page, inside expo-router's test router. */

import { fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { Text } from 'react-native';

import { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { NotificationsScreen } from '@/features/notifications/ui/NotificationsScreen';

import { FakeNotificationsRepository, FakeSubscriptionsRepository, MONDAY, notification, notificationsService, subscriptionsService } from '../subscriptions/fakes';
import { FakeReceiptsRepository, receipt, spinneys } from '../receipts/fakes';

jest.setTimeout(30_000);

async function renderNotifications(notes: FakeNotificationsRepository, receipts = new FakeReceiptsRepository()) {
  const router = await renderRouter(
    {
      index: () => <Text>Home</Text>,
      notifications: () => (
        <NotificationsScreen
          service={notificationsService(notes).service}
          subscriptions={subscriptionsService(new FakeSubscriptionsRepository()).service}
          receipts={new ReceiptsService(receipts)}
          now={() => MONDAY}
        />
      ),
      'scan/review': () => <Text>Review screen</Text>,
      'receipt/[id]': () => <Text>Receipt page</Text>,
    },
    { initialUrl: '/notifications' },
  );
  await waitFor(() => expect(screen.getByTestId('notifications-roll')).toBeTruthy());
  return router;
}

function repoWith(...extra: ReturnType<typeof receipt>[]) {
  const repository = new FakeReceiptsRepository();
  for (const item of extra) repository.byId.set(item.id, item);
  return repository;
}

const waiting = receipt(60, 'Kiosk', '2026-11-25', '3.00', 'USD', null, [], { status: 'needs_review' });

describe('tapping a receipt notification', () => {
  it('opens the review of a receipt that was read, and marks the notification read', async () => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(8, 'receipt_ready', 'Receipt read', 'Kiosk', { receipt_id: 60 })];
    const router = await renderNotifications(notes, repoWith(waiting));
    await fireEvent.press(screen.getByTestId('notification-8'));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/review'));
    expect(router.getSearchParams()).toEqual({ id: '60' });
    expect(notes.readOne).toEqual([8]);
  });

  it('opens the receipt page when the receipt was saved meanwhile', async () => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(8, 'receipt_ready', 'Receipt read', 'Spinneys', { receipt_id: spinneys.id })];
    const router = await renderNotifications(notes);
    await fireEvent.press(screen.getByTestId('notification-8'));
    await waitFor(() => expect(router.getPathname()).toBe(`/receipt/${spinneys.id}`));
  });

  it('shows the error sentence and stays when the receipt no longer exists', async () => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(8, 'receipt_failed', 'Could not read', 'x', { receipt_id: 999 })];
    const router = await renderNotifications(notes);
    await fireEvent.press(screen.getByTestId('notification-8'));
    await waitFor(() => expect(screen.getByTestId('notifications-problem')).toBeTruthy());
    expect(screen.getByText('Receipt not found')).toBeTruthy();
    expect(router.getPathname()).toBe('/notifications');
  });

  it.each(['price_rise', 'unusual_receipt'])('%s opens the receipt page', async (kind) => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(8, kind, 'Title', 'Body', { receipt_id: spinneys.id })];
    const router = await renderNotifications(notes);
    await fireEvent.press(screen.getByTestId('notification-8'));
    await waitFor(() => expect(router.getPathname()).toBe(`/receipt/${spinneys.id}`));
  });

  it('leaves budget notifications as they were: nothing opens', async () => {
    const notes = new FakeNotificationsRepository();
    notes.items = [notification(8, 'budget_limit_reached', 'Transport is over its limit', 'You have spent $63 of $60.')];
    const router = await renderNotifications(notes);
    await fireEvent.press(screen.getByTestId('notification-8'));
    expect(router.getPathname()).toBe('/notifications');
    expect(notes.readOne).toEqual([]);
  });
});
