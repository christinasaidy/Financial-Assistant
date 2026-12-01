/**
 * Adding a receipt by hand (D069): the link on the camera, and the form.
 */
import { fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';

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

const selected = (id: number) => screen.getByTestId(`category-${id}`).props.accessibilityState?.checked === true;

describe('the camera link', () => {
  it('opens the form from "No receipt? Add it by hand"', async () => {
    const { router } = await renderManual(new FakeScanRepository(), '/scan');
    await fireEvent.press(screen.getByRole('link', { name: 'No receipt? Add it by hand' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/manual'));
    await waitFor(() => expect(screen.getByLabelText('Shop')).toBeTruthy());
  });
});

describe('the add-by-hand form', () => {
  it('opens with today date, dollars, nothing chosen and an optional "What was it?"', async () => {
    await openForm();
    expect(screen.getByText('Add without a receipt')).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Cancel' })).toBeTruthy();
    expect(screen.getByLabelText('Date').props.value).toBe('26/11/2026');
    expect(screen.getByTestId('currency-USD').props.accessibilityState).toMatchObject({ checked: true });
    expect(screen.getByLabelText('What was it? (optional)')).toBeTruthy();
    for (const id of [1, 2, 3, 4]) expect(selected(id)).toBe(false);
  });

  it('picks the category of an earlier receipt from the same shop while the shop is typed', async () => {
    const repository = new FakeScanRepository();
    repository.older = [receipt(1, 'Kiosk', '2026-11-01', '2.00', 'USD', 2)];
    await openForm(repository);
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'kiosk');
    expect(selected(2)).toBe(true);
    expect(screen.getByText('Suggested from the store')).toBeTruthy();
  });

  it('picks Transport for Bolt, and a category the user taps stays when the shop changes', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    expect(selected(3)).toBe(true);
    await fireEvent.press(screen.getByTestId('category-4'));
    expect(selected(4)).toBe(true);
    expect(screen.queryByText('Suggested from the store')).toBeNull();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Uber');
    expect(selected(4)).toBe(true);
  });

  it('chooses nothing for an unknown shop', async () => {
    await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Kiosk');
    for (const id of [1, 2, 3, 4]) expect(selected(id)).toBe(false);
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

  it('saves one item and opens Filed, as a scan does', async () => {
    const { router, repository } = await openForm();
    await fireEvent.changeText(screen.getByLabelText('Shop'), 'Bolt');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '4.50');
    await fireEvent.changeText(screen.getByLabelText('What was it? (optional)'), 'Ride');
    await fireEvent.press(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ shopName: 'Bolt', receiptDate: '2026-11-26', currency: 'USD', total: '4.50', categoryId: 3 });
    expect(repository.saved?.lines).toHaveLength(1);
    expect(repository.saved?.lines[0]).toMatchObject({ description: 'Ride', lineTotal: '4.50', normalizedName: null });
    await waitFor(() => expect(screen.getByText('Filed under Transport')).toBeTruthy());
  });

  it('names the item after the shop when "What was it?" is empty, and saves pounds', async () => {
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
    await fireEvent.press(screen.getByRole('radio', { name: 'Eating out' }));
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
    expect(screen.getByRole('radio', { name: 'Subscriptions' }).props.accessibilityState.checked).toBe(true);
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
    await fireEvent.press(screen.getByRole('radio', { name: 'Eating out' }));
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
