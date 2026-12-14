/** The "waiting for review" line on the Receipts tab (D092). Today is Thursday 26 November 2026. */

import { fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { Text } from 'react-native';

import { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { waitingForReview } from '@/features/receipts/domain';
import { ReceiptsScreen } from '@/features/receipts/ui/ReceiptsScreen';

import { FakeSubscriptionsRepository, subscriptionsService } from '../subscriptions/fakes';
import { FakeReceiptsRepository, receipt, spinneys } from './fakes';

jest.setTimeout(30_000);

const today = () => new Date(2026, 10, 26, 10);

function pending(id: number, createdAt: string, status = 'needs_review') {
  return receipt(id, 'Shop', '2026-11-20', '1.00', 'USD', 1, [], { status, createdAt });
}

describe('waitingForReview', () => {
  it('is null with no receipts or none waiting', () => {
    expect(waitingForReview([])).toBeNull();
    expect(waitingForReview([spinneys, pending(2, '2026-11-01T10:00:00Z', 'failed'), pending(3, '2026-11-01T10:00:00Z', 'processing')])).toBeNull();
  });

  it('counts one', () => {
    expect(waitingForReview([spinneys, pending(5, '2026-11-24T10:00:00Z')])).toEqual({ count: 1, oldestId: 5 });
  });

  it('counts several and picks the oldest by created date, not by id or list order', () => {
    const list = [pending(9, '2026-11-25T10:00:00Z'), pending(3, '2026-11-24T10:00:00Z'), pending(7, '2026-11-20T08:00:00Z'), spinneys, pending(1, '2026-11-01T10:00:00Z', 'failed')];
    expect(waitingForReview(list)).toEqual({ count: 3, oldestId: 7 });
  });
});

async function renderReceipts(extra: ReturnType<typeof receipt>[]) {
  const repository = new FakeReceiptsRepository();
  for (const item of extra) repository.byId.set(item.id, item);
  const subs = new FakeSubscriptionsRepository();
  subs.items = [];
  const router = await renderRouter(
    {
      index: () => <ReceiptsScreen service={new ReceiptsService(repository)} subscriptions={subscriptionsService(subs).service} today={today} />,
      'scan/review': () => <Text>Review screen</Text>,
    },
    { initialUrl: '/' },
  );
  await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
  return { router, repository };
}

describe('the line above the list', () => {
  it('is not shown when nothing is waiting', async () => {
    await renderReceipts([pending(60, '2026-11-24T10:00:00Z', 'failed')]);
    expect(screen.queryByTestId('waiting-for-review')).toBeNull();
  });

  it('says 1 receipt waiting for review', async () => {
    await renderReceipts([pending(60, '2026-11-24T10:00:00Z')]);
    await waitFor(() => expect(screen.getByText('1 receipt waiting for review')).toBeTruthy());
  });

  it('says N receipts and opens the review of the oldest', async () => {
    const { router } = await renderReceipts([pending(61, '2026-11-25T10:00:00Z'), pending(60, '2026-11-22T10:00:00Z'), pending(62, '2026-11-24T10:00:00Z')]);
    await waitFor(() => expect(screen.getByText('3 receipts waiting for review')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('waiting-for-review'));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/review'));
    expect(router.getSearchParams()).toEqual({ id: '60' });
  });
});
