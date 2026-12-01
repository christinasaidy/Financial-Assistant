/**
 * The Receipts tab, a receipt's page and its two sheets with a fake backend, inside expo-router's test router.
 * Today is Thursday 26 November 2026.
 */

import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { Alert, Share, Text } from 'react-native';

import { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { ReceiptPhotoScreen } from '@/features/receipts/ui/ReceiptPhotoScreen';
import { ReceiptScreen } from '@/features/receipts/ui/ReceiptScreen';
import { ChangeCategoryScreen, SplitItemsScreen } from '@/features/receipts/ui/ReceiptSheets';
import { ReceiptsScreen } from '@/features/receipts/ui/ReceiptsScreen';

import { FakeSubscriptionsRepository, subscriptionsService } from '../subscriptions/fakes';
import { FakeReceiptsRepository, receipt } from './fakes';

jest.setTimeout(30_000);

const today = () => new Date(2026, 10, 26, 10);

/** No subscriptions unless a test passes them, so the Subscriptions chip (D072) stays out of the other tests. */
function noSubscriptions() {
  const repository = new FakeSubscriptionsRepository();
  repository.items = [];
  return repository;
}

async function renderReceipts(repository = new FakeReceiptsRepository(), initialUrl = '/', subs = noSubscriptions()) {
  const service = new ReceiptsService(repository);
  const subscriptions = subscriptionsService(subs).service;
  const router = await renderRouter(
    {
      index: () => <ReceiptsScreen service={service} subscriptions={subscriptions} today={today} />,
      'subscription/[id]': () => <Text>A subscription page</Text>,
      subscriptions: () => <Text>Subscriptions page</Text>,
      'receipt/[id]': () => <ReceiptScreen service={service} />,
      'receipt-photo': () => <ReceiptPhotoScreen service={service} />,
      'receipt-category': () => <ChangeCategoryScreen service={service} />,
      'receipt-split': () => <SplitItemsScreen service={service} />,
    },
    { initialUrl },
  );
  return { router, repository };
}

afterEach(() => jest.restoreAllMocks());

describe('the Receipts tab (screen 13)', () => {
  it('shows the month, its total, the chips and the roll grouped by week', async () => {
    await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
    expect(screen.getByText('November 2026')).toBeTruthy();
    expect(screen.getByTestId('receipts-total').props.children).toBe('Total $447.80');
    expect(screen.getByText('This week')).toBeTruthy();
    expect(screen.getByText('Earlier in November')).toBeTruthy();
    expect(screen.getByText('Barbar Hamra')).toBeTruthy();
    expect(screen.getByText('Groceries · 5 items')).toBeTruthy();
    expect(screen.getByText('≈ $5.03')).toBeTruthy();
    // Only confirmed receipts.
    expect(screen.queryByText('Still reading')).toBeNull();
    expect(screen.getAllByRole('radio').map((chip) => chip.props.accessibilityLabel)).toEqual(['All', 'Eating out', 'Groceries', 'Transport', 'Other']);
  });

  it('narrows the roll with a chip and says how many are shown', async () => {
    await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
    await fireEvent.press(screen.getByRole('radio', { name: 'Eating out' }));
    expect(screen.getByTestId('receipts-total').props.children).toBe('2 receipts shown');
    expect(screen.queryByText('Spinneys Achrafieh')).toBeNull();
    await fireEvent.press(screen.getByRole('radio', { name: 'Other' }));
    expect(screen.getByText('Kiosk')).toBeTruthy();
  });

  async function openSearch() {
    const rendered = await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
    await fireEvent.press(screen.getByRole('button', { name: 'Search receipts' }));
    return rendered;
  }

  const type = (text: string) => fireEvent.changeText(screen.getByLabelText('Search shops, items and categories'), text);

  it('searches items in every month, showing what matched and what it adds up to (D054)', async () => {
    const { repository } = await openSearch();
    await type('labneh');
    await waitFor(() => expect(screen.getByTestId('found-31')).toBeTruthy());
    expect(screen.queryByTestId('receipts-roll')).toBeNull(); // the month is replaced by the results
    expect(screen.getByText('Labneh · 6.20')).toBeTruthy();
    expect(screen.getByTestId('search-total').props.children).toBe('1 receipt · $6.20');
    expect(repository.calls).toContain('search labneh');

    await type('medco'); // an October receipt, under its own month
    await waitFor(() => expect(screen.getByText('Medco station')).toBeTruthy());
    expect(screen.getByText('October 2026')).toBeTruthy();
  });

  it('sends one search once typing pauses, not one per letter', async () => {
    const { repository } = await openSearch();
    await type('l');
    await type('la');
    await type('lab');
    await waitFor(() => expect(screen.getByTestId('found-31')).toBeTruthy());
    expect(repository.calls.filter((call) => call.startsWith('search'))).toEqual(['search lab']);
  });

  it('offers a close name when nothing matches, and goes back to the month when cleared', async () => {
    const { repository } = await openSearch();
    repository.suggestions = { lebneh: 'labneh' };
    await type('lebneh');
    await waitFor(() => expect(screen.getByText('No receipts match “lebneh”.')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('search-suggestion'));
    await waitFor(() => expect(screen.getByTestId('found-31')).toBeTruthy());
    expect(screen.getByLabelText('Search shops, items and categories').props.value).toBe('labneh');

    await type('');
    await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
  });

  it('says when search cannot reach the server, with Try again', async () => {
    const { repository } = await openSearch();
    repository.offline = true;
    await type('labneh');
    await waitFor(() => expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy());
    repository.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByTestId('found-31')).toBeTruthy());
  });

  it('switches months with the header switcher, always shown, and has no other way (D067)', async () => {
    const { repository } = await renderReceipts();
    await waitFor(() => expect(screen.getByText('Barbar Hamra')).toBeTruthy());
    expect(screen.getByTestId('receipts-month').props.children).toBe('Nov 2026');
    expect(screen.queryByRole('button', { name: 'Change month' })).toBeNull();
    expect(screen.queryByTestId('older-receipts')).toBeNull();
    expect(screen.queryByText('Older receipts →')).toBeNull();
    expect(screen.getByRole('button', { name: 'Next month' }).props.accessibilityState).toMatchObject({ disabled: true });

    await fireEvent.press(screen.getByRole('button', { name: 'Previous month' }));
    await waitFor(() => expect(screen.getByText('Medco station')).toBeTruthy());
    expect(repository.calls).toContain('total 2026-10');
    expect(screen.getByTestId('receipts-month').props.children).toBe('Oct 2026');
    await fireEvent.press(screen.getByRole('button', { name: 'Next month' }));
    await waitFor(() => expect(screen.getByText('Barbar Hamra')).toBeTruthy());
  });

  it('hides the month switcher while searching', async () => {
    await openSearch();
    await type('labneh');
    await waitFor(() => expect(screen.getByTestId('found-31')).toBeTruthy());
    expect(screen.queryByTestId('receipts-month')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Previous month' })).toBeNull();
  });

  it('opens a receipt from its row', async () => {
    const { router } = await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipt-31')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('receipt-31'));
    await waitFor(() => expect(router.getPathname()).toBe('/receipt/31'));
  });
});

describe('a receipt’s page (screen 05)', () => {
  async function openSpinneys(repository = new FakeReceiptsRepository()) {
    const result = await renderReceipts(repository, '/receipt/31');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    return result;
  }

  it('shows the receipt: category, shop, total, the item table and the budget after it', async () => {
    await openSpinneys();
    const sheet = within(screen.getByTestId('receipt-sheet'));
    expect(sheet.getByText('Receipt · Groceries')).toBeTruthy();
    expect(sheet.getByText('Spinneys Achrafieh')).toBeTruthy();
    expect(sheet.getByTestId('receipt-total').props.children).toBe('$38.40');
    expect(sheet.getByText('Labneh')).toBeTruthy();
    expect(sheet.getAllByText('1 kg')).toHaveLength(1);
    expect(sheet.getByText('12')).toBeTruthy();
    expect(sheet.getByText('Total · 5 items')).toBeTruthy();
    expect(sheet.getByText('Groceries after this')).toBeTruthy();
    expect(sheet.getByText('186.40 / 250')).toBeTruthy();
    expect(sheet.getByText('$63.60 left this month')).toBeTruthy();
  });

  it('shares the receipt as text', async () => {
    const share = jest.spyOn(Share, 'share').mockResolvedValue({ action: 'sharedAction', activityType: undefined });
    await openSpinneys();
    await fireEvent.press(screen.getByRole('button', { name: 'Share receipt' }));
    expect(share.mock.calls[0]?.[0]).toMatchObject({ message: expect.stringContaining('Spinneys Achrafieh · Groceries') });
  });

  it('changes the category: every item follows it', async () => {
    const { repository, router } = await openSpinneys();
    await fireEvent.press(screen.getByRole('button', { name: 'Change category' }));
    await waitFor(() => expect(screen.getByRole('header', { name: 'Which category?' })).toBeTruthy());
    expect(screen.getByRole('radio', { name: 'Groceries' }).props.accessibilityState).toMatchObject({ checked: true });
    await fireEvent.press(screen.getByRole('radio', { name: 'Eating out' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save category' }));
    await waitFor(() => expect(router.getPathname()).toBe('/receipt/31'));
    expect(repository.saved[0]?.payload.categoryId).toBe(2);
    await waitFor(() => expect(screen.getByText('Receipt · Eating out')).toBeTruthy());
  });

  it('splits items into their own categories', async () => {
    const { repository } = await openSpinneys();
    await fireEvent.press(screen.getByRole('button', { name: 'Split items' }));
    await waitFor(() => expect(screen.getByRole('header', { name: 'Give items their own category.' })).toBeTruthy());
    expect(screen.getByText('The rest stay in Groceries.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('split-3-4'));
    await fireEvent.press(screen.getByRole('button', { name: 'Save split' }));
    await waitFor(() => expect(repository.saved).toHaveLength(1));
    expect(repository.saved[0]?.payload.lines.map((item) => item.categoryId)).toEqual([null, null, null, 4, null]);
    // Back on the page, the split item is marked with its own category.
    await waitFor(() => expect(within(screen.getByTestId('line-3')).getByText('Pharmacy')).toBeTruthy());
  });

  it('says why it could not load, and loads on Try again', async () => {
    const repository = new FakeReceiptsRepository();
    repository.offline = true;
    await renderReceipts(repository, '/receipt/31');
    await waitFor(() => expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy());
    repository.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
  });
});

describe('a receipt’s photo (D064, D075)', () => {
  it('switches between the details and the photo, as Review does, keeping the buttons', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/31');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.getByTestId('receipt-shop').props.numberOfLines).toBe(2);
    expect(screen.queryByTestId('receipt-total-approx')).toBeNull(); // dollars: no ≈ line
    expect(screen.getByRole('tab', { name: 'Details' }).props.accessibilityState).toMatchObject({ selected: true });
    expect(screen.queryByTestId('receipt-photo-thumb')).toBeNull(); // the thumbnail is gone

    await fireEvent.press(screen.getByRole('tab', { name: 'Photo' }));
    await waitFor(() => expect(screen.getByTestId('receipt-photo-view')).toBeTruthy());
    expect(screen.queryByTestId('receipt-sheet')).toBeNull();
    expect(screen.getByRole('button', { name: 'Change category' })).toBeTruthy();

    await fireEvent.press(screen.getByRole('tab', { name: 'Details' }));
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
  });

  it('has no switch for a receipt with no photo, and shows ≈ dollars under pounds', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/30');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.queryByRole('tab', { name: 'Photo' })).toBeNull();
    expect(screen.getByTestId('receipt-total').props.children).toBe('450,000 LBP');
    expect(screen.getByTestId('receipt-total-approx').props.children).toBe('≈ $5.03');
  });

  it('says "Added by hand" for a receipt with no file behind it (D069)', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/41');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.getByText('Added by hand')).toBeTruthy();
    expect(screen.queryByRole('tab', { name: 'Photo' })).toBeNull();
  });

  it('does not say it for a receipt with a photo (D069)', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/31');
    await waitFor(() => expect(screen.getByRole('tab', { name: 'Photo' })).toBeTruthy());
    expect(screen.queryByText('Added by hand')).toBeNull();
  });

  it('does not say it for a scanned receipt whose file is a PDF, which has no photo to show (D069)', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/30');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.queryByRole('tab', { name: 'Photo' })).toBeNull();
    expect(screen.queryByText('Added by hand')).toBeNull();
  });

  it('says when the photo cannot load, and on Try again asks for its address again (a fresh token)', async () => {
    const repository = new FakeReceiptsRepository();
    await renderReceipts(repository, '/receipt-photo?id=31&shop=Spinneys');
    await waitFor(() => expect(screen.getByTestId('photo-view')).toBeTruthy());
    await fireEvent(screen.getByTestId('photo-view'), 'layout', { nativeEvent: { layout: { width: 360, height: 640 } } });
    await waitFor(() => expect(screen.getByTestId('photo-view-image')).toBeTruthy());
    expect(screen.getByTestId('photo-view-image').props.source).toMatchObject({ uri: 'http://192.0.2.23:8000/receipts/31/photo', headers: { Authorization: 'Bearer jwt' } });
    expect(repository.photoAddresses).toBe(1);
    await fireEvent(screen.getByTestId('photo-view-image'), 'error');
    await waitFor(() => expect(screen.getByText('The photo could not be loaded.')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('photo-view-retry'));
    expect(screen.queryByText('The photo could not be loaded.')).toBeNull();
    await waitFor(() => expect(repository.photoAddresses).toBe(2));
    await fireEvent(screen.getByTestId('photo-view-image'), 'load');
    expect(screen.queryByLabelText('Loading the photo')).toBeNull();
  });

  it('says so when even the address cannot be had (the server is unreachable)', async () => {
    const repository = new FakeReceiptsRepository();
    jest.spyOn(repository, 'photo').mockRejectedValue(new Error('offline'));
    await renderReceipts(repository, '/receipt-photo?id=31&shop=Spinneys');
    await waitFor(() => expect(screen.getByText('The photo could not be loaded.')).toBeTruthy());
  });
});

describe('the Subscriptions chip (D072)', () => {
  it('is not there without subscriptions', async () => {
    await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipts-roll')).toBeTruthy());
    expect(screen.queryByRole('radio', { name: 'Subscriptions' })).toBeNull();
  });

  it('comes after All, lists the subscriptions and shows only their payments, each opening its page', async () => {
    const repository = new FakeReceiptsRepository();
    const netflixPaid = receipt(50, 'Netflix', '2026-11-02', '9.99', 'USD', 2, [], { hasFile: false });
    repository.byId.set(50, netflixPaid);
    const { router } = await renderReceipts(repository, '/', new FakeSubscriptionsRepository());
    await waitFor(() => expect(screen.getByRole('radio', { name: 'Subscriptions' })).toBeTruthy());
    const chips = screen.getAllByRole('radio').map((chip) => chip.props.accessibilityLabel);
    expect(chips.slice(0, 2)).toEqual(['All', 'Subscriptions']);

    await fireEvent.press(screen.getByRole('radio', { name: 'Subscriptions' }));
    const list = within(screen.getByTestId('receipts-subscriptions'));
    expect(list.getByText('Netflix')).toBeTruthy();
    expect(list.getByText('Paid in November')).toBeTruthy();
    const roll = within(screen.getByTestId('receipts-roll'));
    expect(roll.getByText('Netflix')).toBeTruthy(); // paid as "Netflix", whatever its category
    expect(roll.queryByText('Spinneys Achrafieh')).toBeNull();
    expect(screen.getByTestId('receipts-total').props.children).toBe('1 receipt shown');

    await fireEvent.press(screen.getByTestId('receipts-subscription-2'));
    await waitFor(() => expect(router.getPathname()).toBe('/subscription/2'));
  });
});

describe('deleting a receipt (D074)', () => {
  it('asks first, then deletes it and goes back; it is gone from the month', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation((_title, _message, buttons) => {
      void buttons?.find((button) => button.style === 'destructive')?.onPress?.();
    });
    const { router, repository } = await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipt-31')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('receipt-31'));
    await waitFor(() => expect(screen.getByTestId('receipt-delete')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('receipt-delete'));
    await waitFor(() => expect(repository.calls).toContain('remove 31'));
    expect(alert.mock.calls[0]?.[0]).toBe('Delete this receipt?');
    await waitFor(() => expect(router.getPathname()).toBe('/'));
    await waitFor(() => expect(screen.queryByTestId('receipt-31')).toBeNull());
  });

  it('keeps it on Cancel', async () => {
    jest.spyOn(Alert, 'alert').mockImplementation((_title, _message, buttons) => {
      void buttons?.find((button) => button.style === 'cancel')?.onPress?.();
    });
    const { router, repository } = await renderReceipts();
    await waitFor(() => expect(screen.getByTestId('receipt-31')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('receipt-31'));
    await waitFor(() => expect(screen.getByTestId('receipt-delete')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('receipt-delete'));
    expect(repository.calls).not.toContain('remove 31');
    expect(router.getPathname()).toBe('/receipt/31');
  });
});

describe('merchant logos (D078)', () => {
  beforeEach(() => {
    process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN = 'pk_test_key';
  });
  afterEach(() => {
    delete process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN;
  });

  it('puts a matched shop’s logo beside its name on its page, and the paper letter tile for an unmatched one', async () => {
    const repository = new FakeReceiptsRepository();
    const spinneys = repository.byId.get(31);
    if (spinneys) spinneys.merchant = 'Spinneys Lebanon';
    await renderReceipts(repository, '/receipt/31');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.getByTestId('receipt-logo', { includeHiddenElements: true })).toBeTruthy();
  });

  it('has no logo on the page of a shop that is not in the catalogue', async () => {
    await renderReceipts(new FakeReceiptsRepository(), '/receipt/30');
    await waitFor(() => expect(screen.getByTestId('receipt-sheet')).toBeTruthy());
    expect(screen.queryByTestId('receipt-logo', { includeHiddenElements: true })).toBeNull();
    expect(screen.getByTestId('receipt-tile', { includeHiddenElements: true })).toBeTruthy();
  });

  it('shows a matched shop’s logo on the Receipts tab, and the paper letter tile for the others (look B)', async () => {
    const repository = new FakeReceiptsRepository();
    const spinneys = repository.byId.get(31);
    if (spinneys) spinneys.merchant = 'Spinneys Lebanon';
    await renderReceipts(repository);
    await waitFor(() => expect(screen.getByTestId('receipt-31')).toBeTruthy());
    expect(screen.getByTestId('receipt-31-logo', { includeHiddenElements: true })).toBeTruthy();
    expect(screen.queryByTestId('receipt-30-logo', { includeHiddenElements: true })).toBeNull();
    expect(screen.getByTestId('receipt-30-tile', { includeHiddenElements: true })).toBeTruthy();
  });
});
