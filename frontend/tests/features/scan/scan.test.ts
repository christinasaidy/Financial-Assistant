import { ScanError, ScanService } from '@/features/scan/application/scanService';
import { ApiScanUploader, UPLOAD_TIMEOUT_MS } from '@/features/scan/data/apiScanUploader';
import { addsUp, checkDraft, checksFor, convertDraft, draftFrom, editLine, filedNumbers, lineProblem, parseDate, payloadFrom, readingState, removeLine } from '@/features/scan/domain';
import { readingRows, saveLabel } from '@/features/scan/ui/scanText';
import { createHttpClient } from '@/shared/api/httpClient';

import { fetchMock, xhrMock } from '../../fetchMock';
import { line, receipt } from '../receipts/fakes';
import { FakeScanRepository, readSpinneys } from './fakes';

const NOV_26 = new Date(2026, 10, 26, 10);
const instant = async () => undefined;

describe('reading a receipt', () => {
  it('knows when it has been read', () => {
    expect(readingState('uploaded')).toBe('reading');
    expect(readingState('processing')).toBe('reading');
    expect(readingState('needs_review')).toBe('ready');
    expect(readingState('failed')).toBe('failed');
  });

  it('lists what was found for the checklist (screen 10)', () => {
    expect(readingRows(readSpinneys())).toEqual([
      { label: 'Store', value: 'Spinneys Achrafieh', mono: false },
      { label: 'Date', value: '18 Nov 2026', mono: true },
      { label: 'Items', value: '9 found', mono: true },
      { label: 'Total', value: '$38.40', mono: true },
    ]);
  });
});

describe('Review’s checks (D051)', () => {
  it('marks CHECK THIS from the backend’s flags: unnamed items, a missing store, date or total', () => {
    expect(checksFor(readSpinneys())).toEqual({ store: false, date: false, total: false, lines: [3] });
    const bare = readSpinneys({ shopName: null, receiptDate: null, total: null, flags: ['missing_vendor', 'missing_date', 'missing_total'] });
    expect(checksFor(bare)).toMatchObject({ store: true, date: true, total: true });
    expect(checksFor(readSpinneys({ flags: ['future_date'] })).date).toBe(true);
  });

  it('reads dates as on Lebanese receipts, and refuses impossible ones', () => {
    expect(parseDate('18/11/2026')).toBe('2026-11-18');
    expect(parseDate('8-1-26')).toBe('2026-01-08');
    expect(parseDate('31/02/2026')).toBeNull();
    expect(parseDate('2026-11-18')).toBeNull();
  });

  it('starts from what was read, today when no date was, dollars by default', () => {
    expect(draftFrom(readSpinneys(), NOV_26)).toMatchObject({ shopName: 'Spinneys Achrafieh', date: '18/11/2026', currency: 'USD', total: '38.40', categoryId: 1 });
    expect(draftFrom(readSpinneys({ receiptDate: null, currency: null, shopName: null }), NOV_26)).toMatchObject({ shopName: '', date: '26/11/2026', currency: 'USD' });
  });

  it('saves a pound receipt as read, and after switching to dollars and back (2026-11-29)', () => {
    // The backend sends every amount with two decimals: 130,000 LBP comes as "130000.00".
    const read = receipt(1, 'New Foodies', '2026-11-27', '130000.00', 'LBP', 1, [line('RIGATONI', '130000.00', { unitPrice: '130000.00' })]);
    const start = draftFrom(read, NOV_26);
    expect(start).toMatchObject({ currency: 'LBP', total: '130000' });
    expect(start.lines[0]).toMatchObject({ lineTotal: '130000', unitPrice: '130000' });
    expect(checkDraft(start)).toEqual({});
    expect(checkDraft(convertDraft(start, 'USD', 89500))).toEqual({});
    expect(checkDraft(draftFrom(read, NOV_26))).toEqual({}); // back to pounds: the printed amounts again
    expect(draftFrom(readSpinneys(), NOV_26).total).toBe('38.40'); // dollars keep their cents
  });

  it('corrects an item: a name for an unnamed one becomes its generic name, a corrected name keeps it (D055)', () => {
    const draft = draftFrom(readSpinneys(), NOV_26);
    const named = editLine(draft, 3, { description: 'Olive Oil 1L' });
    expect(named.lines[3]).toMatchObject({ description: 'Olive Oil 1L', normalizedName: 'olive oil 1l' });
    expect(checksFor({ ...readSpinneys(), lines: named.lines }).lines).toEqual([]); // no more CHECK THIS
    const fixed = editLine(draft, 0, { description: 'LABNEH 1 KG' });
    expect(fixed.lines[0]).toMatchObject({ description: 'LABNEH 1 KG', normalizedName: 'labneh' });
    const cheaper = editLine(draft, 0, { lineTotal: '5.20' });
    expect(addsUp(cheaper)).toBe(false);
    expect(addsUp({ ...cheaper, total: '37.40' })).toBe(true);
    const removed = removeLine(draft, 8);
    expect(removed.lines).toHaveLength(8);
    expect(addsUp({ ...removed, total: '37.50' })).toBe(true);
    expect(draft.lines).toHaveLength(9); // the draft itself is never changed
  });

  it('checks each item as the backend does, before saving', () => {
    const named = (description: string, lineTotal: string) => line(description, lineTotal);
    expect(lineProblem(named('Labneh', '6.20'), 'USD')).toBeNull();
    expect(lineProblem(named('Labneh', '1,200'), 'USD')).toBeNull();
    expect(lineProblem(named('Free bag', '0'), 'USD')).toBeNull();
    expect(lineProblem(named(' ', '6.20'), 'USD')).toBe('Enter the item’s name.');
    expect(lineProblem(named('Labneh', ''), 'USD')).toBe('Enter the item’s amount, like 6.20.');
    expect(lineProblem(named('Labneh', '6.2a'), 'USD')).toBe('Enter the item’s amount, like 6.20.');
    expect(lineProblem(named('Labneh', '-1'), 'USD')).toBe('Enter the item’s amount, like 6.20.');
    expect(lineProblem(named('Labneh', '6.205'), 'USD')).toBe('Use at most two decimals.');
    expect(lineProblem(named('Falafel', '450000.5'), 'LBP')).toBe('Pounds have no decimals.');
    expect(lineProblem(named('Falafel', '450000.00'), 'LBP')).toBeNull();

    const draft = draftFrom(readSpinneys(), NOV_26);
    expect(checkDraft(editLine(draft, 5, { lineTotal: 'x' })).item).toEqual({ index: 5, message: 'Enter the item’s amount, like 6.20.' });
    const commas = { ...editLine(draft, 0, { lineTotal: '1,206.20' }), total: '1,238.40' };
    expect(addsUp(commas)).toBe(true); // "1,206.20" is 1206.20, not 1
    expect(payloadFrom(commas).lines[0]?.lineTotal).toBe('1206.20');
  });

  it('says whether the items add up to the total', () => {
    const draft = draftFrom(readSpinneys(), NOV_26);
    expect(addsUp(draft)).toBe(true);
    expect(addsUp({ ...draft, total: '40.00' })).toBe(false);
    expect(addsUp({ ...draft, lines: [] })).toBeNull();
  });

  it('asks for a store, a real date, a total and a category before saving', () => {
    const draft = draftFrom(readSpinneys(), NOV_26);
    expect(checkDraft(draft)).toEqual({});
    expect(checkDraft({ ...draft, shopName: ' ', date: '40/11/2026', total: '', categoryId: null })).toEqual({
      store: 'Enter the store.',
      date: 'Enter the date like 18/11/2026.',
      total: 'Enter the total.',
      category: 'Choose a category.',
    });
    expect(checkDraft({ ...draft, currency: 'LBP', total: '450000.5' }).total).toBe('Pounds have no decimals.');
    expect(checkDraft({ ...draft, currency: 'LBP', total: '450000.00', lines: [] })).toEqual({}); // zeros are not decimals
    expect(payloadFrom({ ...draft, shopName: ' Spinneys ', total: '1,234.50' })).toMatchObject({ shopName: 'Spinneys', receiptDate: '2026-11-18', total: '1234.50' });
  });

  it('moves every line to a category picked on Review, and leaves the lines alone when it is untouched (D094)', () => {
    const lines = [line('Labneh', '4.00', { categoryId: 1 }), line('Shampoo', '6.00', { categoryId: 7 }), line('Bread', '1.00')];
    const categories = (draft: Parameters<typeof payloadFrom>[0]) => payloadFrom(draft).lines.map((item) => item.categoryId);

    const fresh = draftFrom(readSpinneys({ categoryId: null, lines }), NOV_26); // a new scan: no category yet
    expect(categories({ ...fresh, categoryId: 9 })).toEqual([9, 9, 9]);

    const opened = draftFrom(readSpinneys({ categoryId: 5, lines }), NOV_26);
    expect(categories(opened)).toEqual([1, 7, null]); // the receipt's category kept: the reader's split stays
    expect(categories({ ...opened, categoryId: 9 })).toEqual([9, 9, 9]);
  });

  it('converts the whole receipt with the USD / LBP switch, keeping the items adding up (D052)', () => {
    const lbp = { ...draftFrom(readSpinneys(), NOV_26), currency: 'LBP' as const, total: '450000', lines: [line('Manakish', '300000'), line('Ayran', '150000')] };
    const usd = convertDraft(lbp, 'USD', 89500);
    expect(usd.currency).toBe('USD');
    expect(usd.lines.map((item) => item.lineTotal)).toEqual(['3.35', '1.68']);
    expect(usd.total).toBe('5.03');
    expect(addsUp(usd)).toBe(true);
    // Items that did not add up keep their own total, converted.
    expect(convertDraft({ ...lbp, total: '500000' }, 'USD', 89500).total).toBe('5.59');
    expect(convertDraft(usd, 'USD', 89500)).toEqual(usd);
  });

  it('names the invoice the receipt is saved to', () => {
    expect(saveLabel('2026-11-18', NOV_26)).toBe('Save to November invoice');
    expect(saveLabel(null, NOV_26)).toBe('Save to November invoice');
  });
});

describe('the Filed numbers (screen 12)', () => {
  it('works out the budget and total before the receipt from after it: 148.00 -> 186.40, 409.40 -> 447.80', () => {
    const numbers = filedNumbers(readSpinneys(), { name: 'Groceries', currency: 'USD', limit: '250.00', spent: '186.40' }, 447.8, 89500);
    expect(numbers).toEqual({ added: 38.4, budget: { limit: '250.00', currency: 'USD', before: 148, after: 186.4 }, totalBefore: 409.4, totalAfter: 447.8 });
  });

  it('converts a pound receipt for a dollar budget and the dollar total, at the receipt’s rate', () => {
    const zaatar = receipt(30, 'Zaatar w Zeit', '2026-11-17', '450000.00', 'LBP', 2);
    const numbers = filedNumbers(zaatar, { name: 'Eating out', currency: 'USD', limit: '80.00', spent: '71.50' }, 447.8, 89500);
    expect(numbers.added).toBe(5.03);
    expect(numbers.budget?.before).toBe(66.47);
    expect(numbers.totalBefore).toBe(442.77);
  });
});

describe('ScanService', () => {
  it('sends the photo and asks until it has been read', async () => {
    const repository = new FakeScanRepository();
    repository.readAfter = 3;
    const service = new ScanService(repository);
    const id = await service.upload({ uri: 'file:///receipt.jpg', mimeType: 'image/jpeg' });
    const read = await service.waitUntilRead(id, { sleep: instant });
    expect(read.status).toBe('needs_review');
    expect(repository.calls.filter((call) => call.startsWith('receipt'))).toHaveLength(3);
  });

  it('stops when it could not be read, or takes too long', async () => {
    const failing = new FakeScanRepository();
    failing.failReading = true;
    await expect(new ScanService(failing).waitUntilRead(100, { sleep: instant })).rejects.toEqual(new ScanError('failed', 'Fatourati could not read this photo.'));
    const notReceipt = new FakeScanRepository();
    notReceipt.failReading = true;
    notReceipt.read = readSpinneys({ shopName: null, total: null, lines: [], flags: ['not_a_receipt', 'missing_vendor'] });
    await expect(new ScanService(notReceipt).waitUntilRead(100, { sleep: instant })).rejects.toMatchObject({ code: 'not_receipt' });
    const slow = new FakeScanRepository();
    slow.readAfter = 1000;
    await expect(new ScanService(slow).waitUntilRead(100, { sleep: instant, intervalMs: 1000, timeoutMs: 5000 })).rejects.toMatchObject({ code: 'timeout' });
  });

  it('gives Review the receipt, the categories and the invoice it goes into (Nº 0003 from September)', async () => {
    const review = await new ScanService(new FakeScanRepository()).loadReview(100, NOV_26);
    expect(review.invoiceNumber).toBe(3);
    expect(review.categories.map((category) => category.name)).toContain('Groceries');
  });

  it('saves, then shows what changed', async () => {
    const repository = new FakeScanRepository();
    const filed = await new ScanService(repository).save(100, draftFrom(readSpinneys(), NOV_26));
    expect(repository.saved).toMatchObject({ shopName: 'Spinneys Achrafieh', receiptDate: '2026-11-18', categoryId: 1 });
    expect(filed).toMatchObject({ category: 'Groceries', added: 38.4, totalBefore: 409.4, totalAfter: 447.8, invoiceNumber: 3 });
    expect(filed.budget).toMatchObject({ before: 148, after: 186.4 });
  });

  it('deletes an unsaved scan quietly, even when that fails', async () => {
    const repository = new FakeScanRepository();
    await new ScanService(repository).discard(100);
    expect(repository.calls).toContain('remove 100');
    repository.offline = true;
    await expect(new ScanService(repository).discard(100)).resolves.toBeUndefined();
  });
});

describe('ApiScanUploader', () => {
  function uploaderWith(reply: Parameters<typeof xhrMock>[0]) {
    const { xhrFn, sent } = xhrMock(reply);
    const { fetchFn } = fetchMock();
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn, xhrFn });
    const shrunk: string[] = [];
    const shrink = async (photo: { uri: string; mimeType: string }) => {
      shrunk.push(photo.uri);
      return { uri: `${photo.uri}.small.jpg`, mimeType: 'image/jpeg' };
    };
    return { uploader: new ApiScanUploader(http, shrink), sent, fetchFn, shrunk };
  }

  it('posts the photo as multipart form data through XMLHttpRequest, with the token and a longer time limit', async () => {
    const { uploader, sent, fetchFn } = uploaderWith({ status: 202, body: { id: 55, status: 'uploaded' } });
    await expect(uploader.upload({ uri: 'file:///r.png', mimeType: 'image/png' })).resolves.toBe(55);
    expect(sent[0]).toMatchObject({ method: 'POST', url: 'http://192.0.2.23:8000/receipts', timeout: UPLOAD_TIMEOUT_MS });
    expect(sent[0]?.headers).toMatchObject({ Authorization: 'Bearer jwt', Accept: 'application/json' });
    expect(sent[0]?.headers['Content-Type']).toBeUndefined();
    expect(sent[0]?.body).toBeInstanceOf(FormData);
    // Expo's fetch cannot send React Native file parts, so a form never goes through it.
    expect(fetchFn).not.toHaveBeenCalled();
    expect(UPLOAD_TIMEOUT_MS).toBeGreaterThan(15_000);
  });

  it('shrinks the photo before sending it, and sends the original if shrinking fails', async () => {
    const append = jest.spyOn(FormData.prototype, 'append');
    const attached = () => (append.mock.calls.at(-1)?.[1] as unknown as { uri: string }).uri;

    const { uploader, shrunk } = uploaderWith({ status: 202, body: { id: 56 } });
    await uploader.upload({ uri: 'file:///big.jpg', mimeType: 'image/jpeg' });
    expect(shrunk).toEqual(['file:///big.jpg']);
    expect(attached()).toBe('file:///big.jpg.small.jpg');

    const { xhrFn } = xhrMock({ status: 202, body: { id: 57 } });
    const http = createHttpClient({ baseUrl: 'http://x', getToken: () => null, onUnauthorized: jest.fn(), xhrFn });
    const failing = new ApiScanUploader(http, async () => {
      throw new Error('no memory');
    });
    await expect(failing.upload({ uri: 'file:///big.jpg', mimeType: 'image/jpeg' })).resolves.toBe(57);
    expect(attached()).toBe('file:///big.jpg');
    append.mockRestore();
  });

  it('never names a HEIC that could not be shrunk a .jpg', async () => {
    const append = jest.spyOn(FormData.prototype, 'append');
    const { xhrFn } = xhrMock({ status: 202, body: { id: 58 } });
    const http = createHttpClient({ baseUrl: 'http://x', getToken: () => null, onUnauthorized: jest.fn(), xhrFn });
    const failing = new ApiScanUploader(http, async () => {
      throw new Error('no memory');
    });
    await failing.upload({ uri: 'file:///IMG.heic', mimeType: 'image/heic' });
    expect(append.mock.calls.at(-1)?.[1]).toMatchObject({ name: 'receipt.heic', type: 'image/heic' });
    append.mockRestore();
  });

  it('passes on the backend’s reason for refusing a photo', async () => {
    const { uploader } = uploaderWith({ status: 415, body: { detail: 'Only JPEG, PNG and WebP photos can be read' } });
    await expect(uploader.upload({ uri: 'file:///r.heic', mimeType: 'image/heic' })).rejects.toMatchObject({
      code: 'refused',
      message: 'Only JPEG, PNG and WebP photos can be read',
    });
  });

  it('says it cannot reach the backend when the upload fails', async () => {
    const { uploader } = uploaderWith({ networkError: true });
    await expect(uploader.upload({ uri: 'file:///r.jpg', mimeType: 'image/jpeg' })).rejects.toMatchObject({ code: 'network' });
  });
});
