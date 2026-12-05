/**
 * Adding a receipt by hand (D069): the link on the camera, and the form, with its items (D080) and its category row
 * that opens the Category page (D081).
 */
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';

import { ScanService } from '@/features/scan/application/scanService';
import { CameraScreen } from '@/features/scan/ui/CameraScreen';
import { FiledScreen } from '@/features/scan/ui/FiledScreen';
import { ManualReceiptScreen } from '@/features/scan/ui/ManualReceiptScreen';

import { categories, receipt } from '../receipts/fakes';
import { FakeScanRepository } from './fakes';

jest.setTimeout(30_000);

jest.mock('expo-camera', () => {
  const { View } = jest.requireActual('react-native');
  return {
    CameraView: (props: object) => <View {...props} />,
    useCameraPermissions: () => [{ granted: true, canAskAgain: true }, jest.fn()],
  };
});
jest.mock('expo-image-picker', () => ({ launchImageLibraryAsync: jest.fn() }));

const today = () => new Date(2026, 10, 26, 10);

async function renderManual(repository = new FakeScanRepository(), initialUrl = '/scan/manual') {
  const service = new ScanService(repository);
  const router = await renderRouter(
    {
      'scan/index': () => <CameraScreen />,
      'scan/manual': () => <ManualReceiptScreen service={service} today={today} />,
      'scan/filed': () => <FiledScreen service={service} />,
    },
    { initialUrl },
  );
  return { router, repository };
}

async function openForm(repository = new FakeScanRepository()) {
  const result = await renderManual(repository);
  await waitFor(() => expect(screen.getByLabelText('Shop')).toBeTruthy());
  return result;
}

/** What the category row says: "Category, Transport", or "Choose a category". */
const row = () => screen.getByTestId('category-row').props.accessibilityLabel as string;

/** Opens the Category page from the row and taps a category there. */
async function pick(name: string) {
  await fireEvent.press(screen.getByTestId('category-row'));
  await fireEvent.press(within(screen.getByTestId('category-page')).getByRole('radio', { name }));
}

describe('the camera link', () => {
  it('opens the form from "No receipt? Add it by hand"', async () => {
    const { router } = await renderManual(new FakeScanRepository(), '/scan');
    await fireEvent.press(screen.getByRole('link', { name: 'No receipt? Add it by hand' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/manual'));
    await waitFor(() => expect(screen.getByLabelText('Shop')).toBeTruthy());
  });
});

describe('the add-by-hand form', () => {
  it('opens with today date, dollars, no category and no items', async () => {
    await openForm();
    expect(screen.getByText('Add without a receipt')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Cancel' })).toBeTruthy();
    expect(screen.getByLabelText('Date').props.value).toBe('26/11/2026');
    expect(screen.getByTestId('currency-USD').props.accessibilityState).toMatchObject({ checked: true });
    expect(screen.getByText('Items (optional)', { includeHiddenElements: true })).toBeTruthy();
    expect(screen.getByText('None for a ride? It is saved as one item named after the shop.')).toBeTruthy();
    expect(row()).toBe('Choose a category');
    expect(screen.queryByLabelText('What was it? (optional)')).toBeNull();
  });

  it('picks the category of an earlier receipt from the same shop while the shop is typed', async () => {
    const repository = new FakeScanRepository();
    repository.older = [receipt(1, 'Kiosk', '2026-11-01', '2.00', 'USD', 2)];
    await openForm(repository);
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'kiosk');
    expect(row()).toBe('Category, Eating out');
    expect(screen.getByText('Suggested from the store')).toBeTruthy();
  });

  it('picks Transport for Bolt, and a category the user taps stays when the shop changes', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    expect(row()).toBe('Category, Transport');
    await pick('Pharmacy');
    await waitFor(() => expect(screen.queryByTestId('category-page')).toBeNull()); // back on the form
    expect(row()).toBe('Category, Pharmacy');
    expect(screen.queryByText('Suggested from the store')).toBeNull();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Uber');
    expect(row()).toBe('Category, Pharmacy');
  });

  it('chooses nothing for an unknown shop', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Kiosk');
    expect(row()).toBe('Choose a category');
  });

  it('says what is missing and saves nothing', async () => {
    const { repository } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Date'), '31/02/2026');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByText('Enter the shop.')).toBeTruthy();
    expect(screen.getByText('Enter the date like 18/11/2026.')).toBeTruthy();
    expect(screen.getByText('Enter the amount.')).toBeTruthy();
    expect(screen.getByText('Choose a category.')).toBeTruthy();
    expect(repository.calls).not.toContain('createManual');
  });

  it('saves the items typed, each with its price, and opens Filed, as a scan does', async () => {
    const { router, repository } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.50');
    await fireEvent.press(screen.getByRole('link', { name: '+ Add an item' }));
    await fireEvent.changeText(screen.getByLabelText('Item 1 name'), 'Ride');
    await fireEvent.changeText(screen.getByLabelText('Item 1 price'), '4.00');
    await fireEvent.press(screen.getByRole('link', { name: '+ Add an item' }));
    await fireEvent.changeText(screen.getByLabelText('Item 2 name'), 'Tip');
    await fireEvent.changeText(screen.getByLabelText('Item 2 price'), '0.50');
    expect(screen.getByText('Items add up to the amount')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ shopName: 'Bolt', receiptDate: '2026-11-26', currency: 'USD', total: '4.50', categoryId: 3 });
    expect(repository.saved?.lines.map((line) => [line.description, line.lineTotal, line.normalizedName])).toEqual([
      ['Ride', '4.00', null],
      ['Tip', '0.50', null],
    ]);
    await waitFor(() => expect(screen.getByText('Filed under Transport')).toBeTruthy());
  });

  it('warns when the items do not add up but still saves, and a removed item is gone', async () => {
    const { router, repository } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Zaatar w Zeit');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '9.50');
    await pick('Eating out');
    for (const [index, name, price] of [[1, 'Manakish', '2.50'], [2, 'Ayran', '1.00'], [3, 'Typo', '9.00']] as const) {
      await fireEvent.press(screen.getByRole('link', { name: '+ Add an item' }));
      await fireEvent.changeText(screen.getByLabelText(`Item ${index} name`), name);
      await fireEvent.changeText(screen.getByLabelText(`Item ${index} price`), price);
    }
    await fireEvent.press(screen.getByRole('button', { name: 'Remove Typo' }));
    expect(screen.queryByLabelText('Item 3 name')).toBeNull();
    expect(screen.getByTestId('manual-items-mismatch').props.children.join('')).toBe('The items add up to $3.50, not the amount. Check the amount.');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved?.total).toBe('9.50');
    expect(repository.saved?.lines.map((line) => line.description)).toEqual(['Manakish', 'Ayran']);
  });

  it('asks an item for its price and saves nothing until it has one; an empty row is ignored', async () => {
    const { repository, router } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.50');
    await fireEvent.press(screen.getByRole('link', { name: '+ Add an item' }));
    await fireEvent.changeText(screen.getByLabelText('Item 1 name'), 'Ride');
    await fireEvent.press(screen.getByRole('link', { name: '+ Add an item' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByText('Enter the price, like 2.50.')).toBeTruthy();
    expect(repository.calls).not.toContain('createManual');
    await fireEvent.changeText(screen.getByLabelText('Item 1 price'), '4.50');
    expect(screen.queryByText('Enter the price, like 2.50.')).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved?.lines.map((line) => line.description)).toEqual(['Ride']);
  });

  it('names the item after the shop when there are no items, and saves pounds', async () => {
    const { repository, router } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Service');
    await fireEvent.press(screen.getByTestId('currency-LBP'));
    await fireEvent.changeText(screen.getByLabelText('Amount'), '400,000');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ currency: 'LBP', total: '400000' });
    expect(repository.saved?.lines[0]?.description).toBe('Service');
  });

  it('says so when it cannot save, and keeps what was typed', async () => {
    const repository = new FakeScanRepository();
    const { router } = await openForm(repository);
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.50');
    repository.createManual = async () => {
      throw Object.assign(new Error('offline'), { code: 'network' });
    };
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.getByText(/Can't reach Fatourati/)).toBeTruthy());
    expect(router.getPathname()).toBe('/scan/manual');
    expect(screen.getByLabelText('Shop').props.value).toBe('Bolt');
  });

  it('sends the same one-time key when Save is tried again after a lost answer (D072)', async () => {
    const repository = new FakeScanRepository();
    await openForm(repository);
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Uber Eats');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '14.50');
    await pick('Eating out');
    const save = repository.createManual.bind(repository);
    let first = true;
    repository.createManual = async (payload, key) => {
      if (first) {
        first = false;
        repository.requestKeys.push(key);
        throw Object.assign(new Error('offline'), { code: 'network' });
      }
      return save(payload, key);
    };
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.getByText(/Can't reach Fatourati/)).toBeTruthy());
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(repository.requestKeys).toHaveLength(2));
    expect(repository.requestKeys[0]).toBeTruthy();
    expect(repository.requestKeys[1]).toBe(repository.requestKeys[0]);
  });

  it('saves something that repeats as paid and as a subscription, in Subscriptions unless chosen (D072)', async () => {
    const repository = new FakeScanRepository();
    repository.categories = async () => [...categories, { id: 9, name: 'Subscriptions' }];
    const { router } = await openForm(repository);
    expect(screen.getByRole('radio', { name: 'Just once' }).props.accessibilityState.checked).toBe(true);
    expect(screen.queryByTestId('repeats-note')).toBeNull();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Netflix');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '9.99');
    await fireEvent.press(screen.getByRole('radio', { name: 'Every month' }));
    expect(screen.getByTestId('repeats-note')).toBeTruthy();
    expect(row()).toBe('Category, Subscriptions');
    expect(screen.queryByTestId('manual-items')).toBeNull(); // a payment that repeats is named after itself
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.paid).toMatchObject({ name: 'Netflix', amount: '9.99', repeats: 'monthly', firstPayment: '2026-11-26', categoryId: 9 });
    expect(repository.calls).not.toContain('createManual');
  });

  it('refuses a repeating payment dated after today', async () => {
    const repository = new FakeScanRepository();
    await openForm(repository);
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Netflix');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '9.99');
    await fireEvent.changeText(screen.getByLabelText('Date'), '30/11/2026');
    await fireEvent.press(screen.getByRole('radio', { name: 'Every month' }));
    await pick('Eating out');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(screen.getByText('Add a payment that repeats on the day you pay it.')).toBeTruthy());
    expect(repository.paid).toBeNull();
  });

  it('saves nothing on Cancel', async () => {
    const { router, repository } = await renderManual(new FakeScanRepository(), '/scan');
    await fireEvent.press(screen.getByRole('link', { name: 'No receipt? Add it by hand' }));
    await waitFor(() => expect(screen.getByLabelText('Shop')).toBeTruthy());
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.press(screen.getByRole('link', { name: 'Cancel' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan'));
    expect(repository.calls).not.toContain('createManual');
    expect(repository.saved).toBeNull();
  });
});

describe('the Category page (D081)', () => {
  it('lists every category, ticks the chosen one, marks the guess and says what is being filed', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.50');
    await fireEvent.press(screen.getByTestId('category-row'));
    const page = within(screen.getByTestId('category-page'));
    expect(page.getByRole('header', { name: 'What was it for?' })).toBeTruthy();
    expect(page.getByText('Bolt · $4.50')).toBeTruthy();
    expect(page.getAllByRole('radio').map((node) => node.props.accessibilityLabel)).toEqual(['Groceries', 'Eating out', 'Transport', 'Pharmacy']);
    expect(page.getByRole('radio', { name: 'Transport' }).props.accessibilityState).toMatchObject({ checked: true });
    expect(within(page.getByTestId('category-3')).getByText('Suggested')).toBeTruthy();
    expect(page.getByRole('link', { name: '+ New category' })).toBeTruthy();
  });

  it('goes back without changing anything', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.press(screen.getByTestId('category-row'));
    await fireEvent.press(screen.getByTestId('category-page-back'));
    await waitFor(() => expect(screen.queryByTestId('category-page')).toBeNull());
    expect(row()).toBe('Category, Transport');
  });

  it('asks for a category on the row when Save finds none', async () => {
    await openForm();
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    expect(screen.getByText('Choose a category.')).toBeTruthy();
    await pick('Groceries');
    await waitFor(() => expect(screen.queryByText('Choose a category.')).toBeNull());
  });
});
