/**
 * The scan screens with a fake backend, inside expo-router's test router (design/screens/09-12).
 */
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import * as ImagePicker from 'expo-image-picker';
import { Alert, Text } from 'react-native';

import { ScanService } from '@/features/scan/application/scanService';
import { CameraScreen } from '@/features/scan/ui/CameraScreen';
import { FiledScreen } from '@/features/scan/ui/FiledScreen';
import { ReadingScreen } from '@/features/scan/ui/ReadingScreen';
import { ReviewScreen } from '@/features/scan/ui/ReviewScreen';

import { FakeScanRepository, readSpinneys } from './fakes';

jest.setTimeout(30_000);

jest.mock('expo-camera', () => {
  const { View } = jest.requireActual('react-native');
  return {
    CameraView: (props: object) => <View {...props} />,
    useCameraPermissions: () => [globalThis.__cameraPermission, jest.fn()],
  };
});
jest.mock('expo-image-picker', () => ({
  launchImageLibraryAsync: jest.fn(),
  UIImagePickerPreferredAssetRepresentationMode: { Automatic: 'automatic', Compatible: 'compatible', Current: 'current' },
}));

declare global {
  var __cameraPermission: { granted: boolean; canAskAgain: boolean } | null;
}

const today = () => new Date(2026, 10, 26, 10);

async function renderScan(initialUrl: string, repository = new FakeScanRepository()) {
  const service = new ScanService(repository);
  const router = await renderRouter(
    {
      'scan/index': () => <Text>Camera</Text>,
      'scan/reading': () => <ReadingScreen service={service} rowMs={1} />,
      'scan/review': () => <ReviewScreen service={service} today={today} />,
      'scan/filed': () => <FiledScreen service={service} />,
      'receipt/[id]': () => <Text>Receipt page</Text>,
    },
    { initialUrl },
  );
  return { router, repository };
}

describe('the camera (screen 09)', () => {
  it('asks for the camera before it can take a photo, and keeps Upload', async () => {
    globalThis.__cameraPermission = { granted: false, canAskAgain: true };
    await renderRouter({ index: () => <CameraScreen /> }, { initialUrl: '/' });
    expect(screen.getByText('Fatourati needs the camera to scan your receipts.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Allow the camera' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Take photo' }).props.accessibilityState).toMatchObject({ disabled: true });
    expect(screen.getByRole('button', { name: 'Upload a photo' })).toBeTruthy();
    expect(screen.queryByText('Long receipt')).toBeNull();
  });

  it('shows the viewfinder with the tip and a flash toggle once allowed', async () => {
    globalThis.__cameraPermission = { granted: true, canAskAgain: true };
    await renderRouter({ index: () => <CameraScreen /> }, { initialUrl: '/' });
    expect(screen.getByTestId('camera-view')).toBeTruthy();
    expect(screen.getByText('Hold the phone steady')).toBeTruthy();
    expect(screen.getByText('Fit the whole receipt inside the corners')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Flash off' }));
    expect(screen.getByRole('button', { name: 'Flash on' })).toBeTruthy();
  });
});

describe('the photo library hand-over', () => {
  const picker = ImagePicker.launchImageLibraryAsync as jest.Mock;
  const heic = { canceled: false, assets: [{ uri: 'file:///IMG_1.heic', mimeType: 'image/heic' }] };
  async function renderCamera() {
    globalThis.__cameraPermission = { granted: true, canAskAgain: true };
    return renderRouter(
      { index: () => <CameraScreen />, 'scan/reading': () => <Text>Reading</Text> },
      { initialUrl: '/' },
    );
  }

  beforeEach(() => picker.mockReset());

  it('asks for the original photo, with no quality, and passes its real type to Reading', async () => {
    picker.mockResolvedValue(heic);
    const router = await renderCamera();
    await fireEvent.press(screen.getByRole('button', { name: 'Upload a photo' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/reading'));
    const options = picker.mock.calls[0][0];
    expect(options.preferredAssetRepresentationMode).toBe('current');
    expect(options).not.toHaveProperty('quality');
    expect(router.getSearchParams()).toMatchObject({ uri: 'file:///IMG_1.heic', type: 'image/heic' });
  });

  it('disables Upload and the shutter while the picker answers, and a second tap does nothing', async () => {
    let finish!: (value: unknown) => void;
    picker.mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const router = await renderCamera();
    await fireEvent.press(screen.getByRole('button', { name: 'Upload a photo' }));
    expect(screen.getByRole('button', { name: 'Upload a photo' }).props.accessibilityState).toMatchObject({ disabled: true });
    expect(screen.getByRole('button', { name: 'Take photo' }).props.accessibilityState).toMatchObject({ disabled: true });
    await fireEvent.press(screen.getByRole('button', { name: 'Upload a photo' }));
    expect(picker).toHaveBeenCalledTimes(1);
    finish({ canceled: true, assets: null });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Upload a photo' }).props.accessibilityState).toMatchObject({ disabled: false }));
    expect(router.getPathname()).toBe('/');
  });
});

describe('reading (screen 10)', () => {
  it('sends the photo, ticks off what was found, then opens Review', async () => {
    const { router, repository } = await renderScan('/scan/reading?uri=file%3A%2F%2F%2Fr.jpg&type=image%2Fjpeg');
    expect(screen.getByText('Reading receipt')).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('step-Store')).toBeTruthy(), { timeout: 8000 });
    expect(repository.calls[0]).toBe('upload image/jpeg');
    await waitFor(() => expect(router.getPathname()).toBe('/scan/review'), { timeout: 8000 });
  });

  it('discards a receipt that arrives after Cancel was tapped, and does not open Review', async () => {
    const repository = new FakeScanRepository();
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const upload = repository.upload.bind(repository);
    repository.upload = async (photo) => {
      await gate;
      return upload(photo);
    };
    const { router } = await renderScan('/scan/reading?uri=file%3A%2F%2F%2Fr.jpg&type=image%2Fjpeg', repository);
    await fireEvent.press(screen.getByRole('button', { name: 'Cancel and go back to camera' }));
    expect(repository.calls).not.toContain('remove 100');
    release();
    await waitFor(() => expect(repository.calls.filter((call) => call === 'remove 100')).toHaveLength(1));
    expect(router.getPathname()).not.toBe('/scan/review');
    expect(repository.calls.some((call) => call.startsWith('receipt'))).toBe(false);
  });

  it('offers Retake and filling it in by hand when the photo could not be read', async () => {
    const repository = new FakeScanRepository();
    repository.failReading = true;
    await renderScan('/scan/reading?uri=file%3A%2F%2F%2Fr.jpg', repository);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Fill it in by hand' })).toBeTruthy(), { timeout: 8000 });
    expect(screen.getByRole('button', { name: 'Retake' })).toBeTruthy();
  });

  it('says when the photo is not a receipt, still offering Retake and filling it in by hand (2026-11-29)', async () => {
    const repository = new FakeScanRepository();
    repository.failReading = true;
    repository.read = readSpinneys({ shopName: null, total: null, lines: [], flags: ['not_a_receipt'] });
    const { router } = await renderScan('/scan/reading?uri=file%3A%2F%2F%2Fr.jpg', repository);
    await waitFor(() => expect(screen.getByText(/doesn’t look like a receipt/)).toBeTruthy(), { timeout: 8000 });
    expect(screen.getByRole('button', { name: 'Retake' })).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Fill it in by hand' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/review'));
  });
});

describe('review (screen 11)', () => {
  async function openReview(repository = new FakeScanRepository()) {
    const result = await renderScan('/scan/review?id=100', repository);
    await waitFor(() => expect(screen.getByTestId('review-sheet')).toBeTruthy());
    return result;
  }

  it('as part of a scan, Back and Retake throw the unsaved receipt away and return to the camera', async () => {
    const { router, repository } = await renderScan('/scan/review?id=100&fresh=1');
    await waitFor(() => expect(screen.getByTestId('review-sheet')).toBeTruthy());
    expect(screen.getByRole('button', { name: 'Back to the camera' })).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Retake' }));
    await waitFor(() => expect(repository.calls).toContain('remove 100'));
    expect(router.getPathname()).toBe('/scan');
  });

  it('opened from outside a scan (D092), Close keeps the receipt waiting and there is no Retake', async () => {
    const { repository } = await openReview();
    expect(screen.queryByRole('button', { name: 'Retake' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Back to the camera' })).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Close' }));
    expect(repository.calls).not.toContain('remove 100');
  });

  it('opened from outside a scan, Delete asks first and deletes only on Delete (D092)', async () => {
    const choose = (label: string) =>
      jest.spyOn(Alert, 'alert').mockImplementationOnce((title, _message, buttons) => {
        expect(title).toBe('Delete this receipt?');
        void buttons?.find((button) => button.text === label)?.onPress?.();
      });
    const { repository } = await openReview();
    expect(screen.queryByRole('button', { name: 'Delete receipt' })).toBeTruthy();

    choose('Cancel');
    await fireEvent.press(screen.getByRole('button', { name: 'Delete receipt' }));
    expect(repository.calls).not.toContain('remove 100');

    choose('Delete');
    await fireEvent.press(screen.getByRole('button', { name: 'Delete receipt' }));
    await waitFor(() => expect(repository.calls).toContain('remove 100'));
  });

  it('as part of a scan there is no Delete, only Retake', async () => {
    await renderScan('/scan/review?id=100&fresh=1');
    await waitFor(() => expect(screen.getByTestId('review-sheet')).toBeTruthy());
    expect(screen.queryByRole('button', { name: 'Delete receipt' })).toBeNull();
  });

  it('shows what was read to edit, four items then the rest, and that they add up', async () => {
    await openReview();
    const sheet = within(screen.getByTestId('review-sheet'));
    expect(sheet.getByText('New receipt · for Nº 0003')).toBeTruthy();
    expect(screen.getByLabelText('Store').props.value).toBe('Spinneys Achrafieh');
    expect(screen.getByLabelText('Date').props.value).toBe('18/11/2026');
    expect(screen.getByRole('radio', { name: 'USD' }).props.accessibilityState).toMatchObject({ checked: true });
    expect(sheet.getByText('Labneh')).toBeTruthy();
    expect(sheet.queryByText('Halloumi')).toBeNull();
    expect(sheet.getByText('+ 5 more items')).toBeTruthy();
    expect(sheet.getByText('Items add up to the total')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('more-items'));
    expect(sheet.getByText('Halloumi')).toBeTruthy();
  });

  it('marks the unnamed item CHECK THIS, and suggests the store’s category', async () => {
    await openReview();
    expect(within(screen.getByTestId('review-line-3')).getByText('Check this')).toBeTruthy();
    expect(screen.getByTestId('category-row').props.accessibilityLabel).toBe('Category, Groceries');
    expect(screen.getByText('Suggested from the store')).toBeTruthy();
    // The row opens the Category page (D081); picking there comes back with it.
    await fireEvent.press(screen.getByTestId('category-row'));
    expect(within(screen.getByTestId('category-page')).getByText('Spinneys Achrafieh · $38.40')).toBeTruthy();
    await fireEvent.press(screen.getByRole('radio', { name: 'Eating out' }));
    await waitFor(() => expect(screen.queryByTestId('category-page')).toBeNull());
    expect(screen.getByTestId('category-row').props.accessibilityLabel).toBe('Category, Eating out');
    expect(screen.queryByText('Suggested from the store')).toBeNull();
  });

  it('warns when the items do not add up, and checks the fields before saving', async () => {
    const { repository } = await openReview();
    await fireEvent.changeText(screen.getByLabelText('Total'), '40.00');
    expect(screen.getByTestId('mismatch')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Store'), '');
    await fireEvent.changeText(screen.getByLabelText('Date'), '31/02/2026');
    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    expect(screen.getByText('Enter the store.')).toBeTruthy();
    expect(screen.getByText('Enter the date like 18/11/2026.')).toBeTruthy();
    expect(repository.saved).toBeNull();
  });

  it('shows a pound total’s dollar value, and USD converts the receipt to dollars (D052)', async () => {
    const repository = new FakeScanRepository();
    repository.read = readSpinneys({ currency: 'LBP', total: '130000.00', lines: [], lbpPerUsd: '89500.00' });
    await openReview(repository);
    expect(screen.getByTestId('total-approx').props.children).toBe('≈ $1.45');
    await fireEvent.press(screen.getByRole('radio', { name: 'USD' }));
    expect(screen.getByLabelText('Total').props.value).toBe('1.45');
    expect(screen.queryByTestId('total-approx')).toBeNull();
    expect(screen.getByTestId('converted-note')).toBeTruthy();
    await fireEvent.press(screen.getByRole('radio', { name: 'LBP' }));
    // Back to pounds: the printed amount exactly, not a converted round trip (129,775).
    expect(screen.getByLabelText('Total').props.value).toBe('130000');
    expect(screen.queryByTestId('converted-note')).toBeNull();
  });

  it('saves a pound receipt after switching to dollars and back (2026-11-29)', async () => {
    const repository = new FakeScanRepository();
    repository.read = readSpinneys({ currency: 'LBP', total: '130000.00', lines: [], lbpPerUsd: '89500.00' });
    const { router } = await openReview(repository);
    await fireEvent.press(screen.getByRole('radio', { name: 'USD' }));
    await fireEvent.press(screen.getByRole('radio', { name: 'LBP' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    expect(screen.queryByText('Pounds have no decimals.')).toBeNull();
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ currency: 'LBP', total: '130000' });
  });

  it('opens an item to correct its name and amount, and saves the change (D055)', async () => {
    const { router, repository } = await openReview();
    await fireEvent.press(screen.getByTestId('review-line-0'));
    expect(screen.getByTestId('line-editor-0')).toBeTruthy();
    await fireEvent.changeText(screen.getByLabelText('Item name'), 'Labneh Taanayel 1KG');
    await fireEvent.changeText(screen.getByLabelText('Amount'), '5.20');
    expect(within(screen.getByTestId('review-line-0')).getByText('5.20')).toBeTruthy();
    expect(screen.getByTestId('mismatch')).toBeTruthy(); // the items no longer add up to 38.40
    await fireEvent.changeText(screen.getByLabelText('Total'), '37.40');
    expect(screen.queryByTestId('mismatch')).toBeNull();
    await fireEvent.press(screen.getByTestId('review-line-0')); // tapping it again closes it
    expect(screen.queryByTestId('line-editor-0')).toBeNull();

    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved?.total).toBe('37.40');
    expect(repository.saved?.lines[0]).toMatchObject({ description: 'Labneh Taanayel 1KG', lineTotal: '5.20', normalizedName: 'labneh' });
  });

  it('names an unnamed item, clearing CHECK THIS, and removes an item', async () => {
    await openReview();
    await fireEvent.press(screen.getByTestId('review-line-3'));
    await fireEvent.changeText(screen.getByLabelText('Item name'), 'Olive oil 1L');
    expect(within(screen.getByTestId('review-line-3')).queryByText('Check this')).toBeNull();

    await fireEvent.press(screen.getByTestId('review-line-0'));
    expect(screen.queryByTestId('line-editor-3')).toBeNull(); // one item open at a time
    await fireEvent.press(screen.getByTestId('remove-line-0'));
    expect(within(screen.getByTestId('review-sheet')).queryByText('Labneh')).toBeNull();
    expect(screen.getByTestId('mismatch')).toBeTruthy();
  });

  it('keeps corrected items through the USD / LBP switch', async () => {
    await openReview();
    await fireEvent.press(screen.getByTestId('review-line-0'));
    await fireEvent.changeText(screen.getByLabelText('Amount'), '5.20');
    await fireEvent.press(screen.getByRole('radio', { name: 'LBP' }));
    await fireEvent.press(screen.getByRole('radio', { name: 'USD' }));
    expect(within(screen.getByTestId('review-line-0')).getByText('5.20')).toBeTruthy(); // not the 6.20 read
  });

  it('opens the item to fix when saving finds a problem in it', async () => {
    const { repository } = await openReview();
    await fireEvent.press(screen.getByTestId('more-items'));
    await fireEvent.press(screen.getByTestId('review-line-6'));
    await fireEvent.changeText(screen.getByLabelText('Item name'), '');
    await fireEvent.press(screen.getByTestId('review-line-6'));
    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    expect(screen.getByTestId('line-editor-6')).toBeTruthy();
    expect(screen.getByText('Enter the item’s name.')).toBeTruthy();
    expect(repository.saved).toBeNull();
  });

  it('saves to the month’s invoice and opens Filed', async () => {
    const { router, repository } = await openReview();
    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ categoryId: 1, total: '38.40' });
  });

  it('swaps the sheet for the scanned photo and back, keeping edits, the category and Save (D064)', async () => {
    const { router, repository } = await openReview();
    expect(screen.getByRole('tab', { name: 'Details' }).props.accessibilityState).toMatchObject({ selected: true });
    await fireEvent.changeText(screen.getByLabelText('Store'), 'Spinneys Sassine');

    await fireEvent.press(screen.getByRole('tab', { name: 'Photo' }));
    expect(screen.queryByTestId('review-sheet')).toBeNull();
    expect(screen.getByTestId('review-photo')).toBeTruthy();
    expect(screen.getByTestId('category-row').props.accessibilityLabel).toBe('Category, Groceries');

    await fireEvent.press(screen.getByRole('tab', { name: 'Details' }));
    expect(screen.getByLabelText('Store').props.value).toBe('Spinneys Sassine');

    await fireEvent.press(screen.getByRole('tab', { name: 'Photo' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Save to November invoice' }));
    await waitFor(() => expect(router.getPathname()).toBe('/scan/filed'));
    expect(repository.saved).toMatchObject({ shopName: 'Spinneys Sassine' });
  });

  it('has no Details / Photo switch for a receipt without a photo', async () => {
    const repository = new FakeScanRepository();
    repository.read = readSpinneys({ hasPhoto: false });
    await openReview(repository);
    expect(screen.queryByRole('tab', { name: 'Photo' })).toBeNull();
  });
});

describe('filed (screen 12)', () => {
  it('shows the category, the change struck through, and the new total', async () => {
    const repository = new FakeScanRepository();
    repository.saved = { shopName: 'Spinneys Achrafieh', receiptDate: '2026-11-18', currency: 'USD', total: '38.40', categoryId: 1, lines: readSpinneys().lines };
    const { router } = await renderScan('/scan/filed?id=100', repository);
    await waitFor(() => expect(screen.getByRole('header', { name: 'Filed under Groceries' })).toBeTruthy());
    const invoice = within(screen.getByTestId('filed-invoice'));
    expect(invoice.getByText('Invoice Nº 0003')).toBeTruthy();
    expect(invoice.getByText('148.00')).toBeTruthy();
    expect(invoice.getByText('+38.40')).toBeTruthy();
    expect(invoice.getByText('63.60 left')).toBeTruthy();
    expect(invoice.getByText('409.40')).toBeTruthy();
    await fireEvent.press(screen.getByRole('link', { name: 'View receipt' }));
    await waitFor(() => expect(router.getPathname()).toBe('/receipt/100'));
  });
});
