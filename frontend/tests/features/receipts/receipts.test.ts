import { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { ApiReceiptsRepository, toConfirmBody } from '@/features/receipts/data/apiReceiptsRepository';
import {
  filterReceipts,
  filtersFor,
  groupByMonth,
  groupReceipts,
  itemName,
  quantityLabel,
  withCategory,
  withItemCategories,
  type ListedReceipt,
} from '@/features/receipts/domain';
import { listApprox, listSubline, matchLines, photoWhen, receiptApprox, receiptWhen, searchTotal, totalOrShown } from '@/features/receipts/ui/receiptsText';
import { createHttpClient } from '@/shared/api/httpClient';

import { fetchMock } from '../../fetchMock';
import { FakeReceiptsRepository, line, spinneys, zaatar } from './fakes';

const NOV_26 = new Date(2026, 10, 26, 10);

function listed(id: number, receiptDate: string, categoryId: number | null, category: string | null, shopName = 'Shop'): ListedReceipt {
  return { id, shopName, receiptDate, currency: 'USD', total: '1.00', categoryId, category, itemCount: 1, lbpPerUsd: '89500' };
}

describe('the Receipts roll (design/screens/13-receipts.png)', () => {
  it('groups this week (since Monday) apart from earlier in the month', () => {
    const groups = groupReceipts([listed(1, '2026-11-25', 1, 'Groceries'), listed(2, '2026-11-23', 1, 'Groceries'), listed(3, '2026-11-18', 2, 'Eating out')], 'November', NOV_26);
    expect(groups.map((group) => [group.title, group.receipts.map((item) => item.id)])).toEqual([
      ['This week', [1, 2]],
      ['Earlier in November', [3]],
    ]);
    expect(groupReceipts([listed(4, '2026-10-15', 3, 'Transport')], 'October', NOV_26).map((group) => group.title)).toEqual(['In October']);
  });

  it('offers All, the month’s categories (most receipts first) and Other', () => {
    const receipts = [listed(1, '2026-11-25', 2, 'Eating out'), listed(2, '2026-11-24', 1, 'Groceries'), listed(3, '2026-11-23', 1, 'Groceries'), listed(4, '2026-11-22', null, null)];
    expect(filtersFor(receipts).map((filter) => (filter.key === 'category' ? filter.name : filter.key))).toEqual(['all', 'Groceries', 'Eating out', 'other']);
    expect(filterReceipts(receipts, { key: 'category', id: 1, name: 'Groceries' }).map((item) => item.id)).toEqual([2, 3]);
    expect(filterReceipts(receipts, { key: 'other' }).map((item) => item.id)).toEqual([4]);
    expect(filterReceipts([listed(5, '2026-11-20', 1, 'Groceries', 'Spinneys Achrafieh'), listed(6, '2026-11-20', 2, 'Eating out', 'Barbar')], { key: 'all' }, 'spin').map((item) => item.id)).toEqual([5]);
  });

  it('writes the totals, the rows and the receipt’s corner like the design', () => {
    expect(totalOrShown('447.80', null)).toBe('Total $447.80');
    expect(totalOrShown('447.80', 2)).toBe('2 receipts shown');
    expect(listSubline({ category: 'Groceries', itemCount: 9 })).toBe('Groceries · 9 items');
    expect(listApprox({ total: '450000', currency: 'LBP', lbpPerUsd: '89500' })).toBe('≈ $5.03');
    const local = { ...spinneys, createdAt: new Date(2026, 10, 18, 18, 42).toISOString() };
    expect(receiptWhen(local)).toBe('18 Nov · 18:42');
  });
});

describe('search results (D054)', () => {
  it('groups them by month, newest first', () => {
    const groups = groupByMonth([listed(1, '2026-11-25', 1, 'Groceries'), listed(2, '2026-11-02', 1, 'Groceries'), listed(3, '2026-09-30', 2, 'Eating out')]);
    expect(groups.map((group) => [group.month.getMonth(), group.receipts.map((item) => item.id)])).toEqual([
      [10, [1, 2]],
      [8, [3]],
    ]);
  });

  it('writes the total and the matching items under a row', () => {
    expect(searchTotal(3, '18.6')).toBe('3 receipts · $18.60');
    expect(searchTotal(1, '3.02')).toBe('1 receipt · $3.02');
    const terea = line('TEREA Oasis', '3.02', { normalizedName: 'tobacco', brand: 'terea' });
    expect(matchLines({ currency: 'USD', matchedLines: [terea] })).toEqual(['TEREA Oasis · 3.02']) // printed as on the receipt page (D053);
    expect(matchLines({ currency: 'LBP', matchedLines: [line('FALAFEL', '450000')] })).toEqual(['Falafel · 450,000']);
    const four = ['A', 'B', 'C', 'D'].map((name) => line(name, '1.00'));
    expect(matchLines({ currency: 'USD', matchedLines: four })).toEqual(['A · 1.00', 'B · 1.00', '+ 2 more items']);
    expect(matchLines({ currency: 'USD', matchedLines: [] })).toEqual([]);
  });

  it('names each result’s category and leaves out one with no date or total', async () => {
    const repository = new FakeReceiptsRepository();
    const found = await new ReceiptsService(repository).search('  labneh ');
    expect(repository.calls).toContain('search labneh');
    expect(found.receipts.map((item) => [item.shopName, item.category, item.itemCount, item.amount])).toEqual([['Spinneys Achrafieh', 'Groceries', 5, '6.20']]);

    repository.byId.set(99, { ...spinneys, id: 99, receiptDate: null });
    expect((await new ReceiptsService(repository).search('labneh')).receipts.map((item) => item.id)).toEqual([31]);
  });

  it('asks the backend with the query, and reads its answer', async () => {
    const { fetchFn, requests } = fetchMock({
      status: 200,
      body: {
        query: 'terea',
        count: 1,
        spent_usd: '3.02',
        suggestion: null,
        receipts: [
          {
            id: 7,
            status: 'confirmed',
            vendor_name: 'New Foodies',
            receipt_date: '2026-11-27',
            currency: 'USD',
            total: '3.57',
            primary_category_id: 1,
            lbp_per_usd: '89500.000000',
            has_file: true,
            created_at: '2026-11-27T10:00:00Z',
            item_count: 2,
            amount: '3.02',
            matched_lines: [
              { id: 1, description: 'TEREA Oasis', line_total: '3.02', quantity: '1.000', unit_price: null, normalized_name: 'tobacco', size_amount: null, size_unit: null, category_id: null, brand: 'terea' },
            ],
          },
        ],
      },
    });
    const http = createHttpClient({ baseUrl: 'http://192.168.1.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    const page = await new ApiReceiptsRepository(http).search('terea oasis');
    expect(requests[0]?.url).toBe('http://192.168.1.23:8000/receipts/search?q=terea%20oasis');
    expect(page).toMatchObject({ count: 1, spentUsd: '3.02', suggestion: null });
    expect(page.hits[0]).toMatchObject({ shopName: 'New Foodies', itemCount: 2, amount: '3.02' });
    expect(page.hits[0]?.matchedLines[0]).toMatchObject({ description: 'TEREA Oasis', brand: 'terea' });
  });
});

describe('a receipt’s items', () => {
  it('names them cleanly and shows sizes as QTY', () => {
    // The printed name, not the generic clean name the assistant uses (D053).
    expect(itemName(line('RIM SPARKLING WATER', '0.60', { normalizedName: 'water' }))).toBe('Rim sparkling water');
    expect(itemName(line('TEREA', '5.00', { normalizedName: 'tobacco' }))).toBe('Terea');
    expect(itemName(line('LABNEH 1KG', '6.20', { normalizedName: 'labneh' }))).toBe('Labneh');
    expect(itemName(line('TOMATOES 1.5KG', '2.85'))).toBe('Tomatoes');
    expect(itemName(line('EGGS X12', '3.95'))).toBe('Eggs');
    expect(itemName(line('PEPSI 330ML', '0.80'))).toBe('Pepsi');
    expect(itemName(line('MINT BUNCH', '0.90'))).toBe('Mint bunch');
    expect(itemName(line('Pain au chocolat', '1.20'))).toBe('Pain au chocolat');
    expect(itemName(line('خبز عربي', '1.10', { normalizedName: 'bread' }))).toBe('خبز عربي');
    expect(itemName(line('7UP', '0.50'))).toBe('7up');
    expect(itemName(line('', '1.00', { normalizedName: 'bread' }))).toBe('Bread');
    expect(quantityLabel(line('x', '1', { sizeAmount: '1.500', sizeUnit: 'kg' }))).toBe('1.5 kg');
    expect(quantityLabel(line('x', '1', { sizeAmount: '1', sizeUnit: 'l' }))).toBe('1 L');
    expect(quantityLabel(line('x', '1', { quantity: '12.000' }))).toBe('12');
    expect(quantityLabel(line('x', '1', { quantity: '2', sizeAmount: '250', sizeUnit: 'g' }))).toBe('2 × 250 g');
  });

  it('changes the category with every item following it, keeping every other value (D050)', () => {
    const split = { ...spinneys, lines: spinneys.lines.map((item, index) => (index === 0 ? { ...item, categoryId: 4 } : item)) };
    const payload = withCategory(split, 2);
    expect(payload.categoryId).toBe(2);
    expect(payload.lines.map((item) => item.categoryId)).toEqual([null, null, null, null, null]);
    expect(payload.lines[0]?.normalizedName).toBe('labneh');
    expect(payload.total).toBe('38.40');
  });

  it('splits items, saving those in the receipt’s own category as following it', () => {
    const payload = withItemCategories(spinneys, [4, 1, 1, 2, 1]);
    expect(payload.categoryId).toBe(1);
    expect(payload.lines.map((item) => item.categoryId)).toEqual([4, null, null, 2, null]);
  });

  it('sends every field to the backend, and keeps the saved rate by leaving it out', () => {
    const body = toConfirmBody(withCategory(spinneys, 2));
    expect(body).toMatchObject({ vendor_name: 'Spinneys Achrafieh', receipt_date: '2026-11-18', currency: 'USD', total: '38.40', primary_category_id: 2 });
    expect(body.lines[0]).toEqual({
      description: 'LABNEH 1KG',
      line_total: '6.20',
      quantity: '1',
      unit_price: null,
      normalized_name: 'labneh',
      size_amount: '1',
      size_unit: 'kg',
      category_id: null,
      brand: null,
      kind: null,
      search_words: [],
      printed_latin: null,
    });
    expect(body).not.toHaveProperty('lbp_per_usd');
    // The kind and search words come back as they were read, so a correction never erases them (2026-11-30).
    const argileh = { ...spinneys.lines[0]!, kind: 'tobacco', searchWords: ['argileh', 'argeele'], printedLatin: 'tfe7tein argile' };
    expect(toConfirmBody({ ...withCategory(spinneys, 2), lines: [argileh] }).lines[0]).toMatchObject({ kind: 'tobacco', search_words: ['argileh', 'argeele'], printed_latin: 'tfe7tein argile' });
  });
});

describe('ReceiptsService', () => {
  it('loads a month: confirmed receipts only, newest first, with category names and item counts', async () => {
    const month = await new ReceiptsService(new FakeReceiptsRepository()).loadMonth(new Date(2026, 10, 1));
    expect(month.total).toBe('447.80');
    expect(month.receipts.map((item) => [item.shopName, item.category, item.itemCount])).toEqual([
      ['Barbar Hamra', 'Eating out', 1],
      ['Bolt', 'Transport', 0],
      ['Kiosk', null, 0],
      ['Spinneys Achrafieh', 'Groceries', 5],
      ['Zaatar w Zeit', 'Eating out', 2],
    ]);
  });

  it('loads a receipt with its category’s budget for that month', async () => {
    const page = await new ReceiptsService(new FakeReceiptsRepository()).loadReceipt(31);
    expect(page.receipt.shopName).toBe('Spinneys Achrafieh');
    expect(page.budget).toEqual({ name: 'Groceries', currency: 'USD', limit: '250.00', spent: '186.40' });
    const none = await new ReceiptsService(new FakeReceiptsRepository()).loadReceipt(41);
    expect(none.budget).toBeNull();
  });

  it('saves a new category through confirm', async () => {
    const repository = new FakeReceiptsRepository();
    await new ReceiptsService(repository).changeCategory(spinneys, 2);
    expect(repository.saved[0]?.payload.categoryId).toBe(2);
  });
});

describe('ApiReceiptsRepository', () => {
  it('posts the corrected receipt to confirm', async () => {
    const { fetchFn, requests } = fetchMock({
      status: 200,
      body: {
        id: 31,
        status: 'confirmed',
        vendor_name: 'Spinneys Achrafieh',
        receipt_date: '2026-11-18',
        currency: 'USD',
        total: '38.40',
        primary_category_id: 2,
        lbp_per_usd: null,
        has_file: true,
        created_at: '2026-11-18T16:42:00Z',
        lines: [],
        lines_total: '0',
        flags: [],
      },
    });
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    const saved = await new ApiReceiptsRepository(http).confirm(31, withCategory(spinneys, 2));
    expect(requests[0]).toMatchObject({ url: 'http://192.0.2.23:8000/receipts/31/confirm', method: 'POST' });
    expect(saved.categoryId).toBe(2);
    expect(saved.hasPhoto).toBe(false); // an older backend without has_photo: no photo
  });

  it('posts a receipt added by hand to /receipts/manual, asking for its untitled item to be named (D069)', async () => {
    const { fetchFn, requests } = fetchMock({
      status: 201,
      body: {
        id: 77,
        status: 'confirmed',
        vendor_name: 'Bolt',
        receipt_date: '2026-11-25',
        currency: 'USD',
        total: '4.50',
        primary_category_id: 3,
        lbp_per_usd: null,
        has_file: false,
        has_photo: false,
        created_at: '2026-11-25T16:42:00Z',
        lines: [],
        lines_total: '4.50',
        flags: [],
      },
    });
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    const saved = await new ApiReceiptsRepository(http).createManual({
      shopName: 'Bolt',
      receiptDate: '2026-11-25',
      currency: 'USD',
      total: '4.50',
      categoryId: 3,
      lines: [line('Ride', '4.50')],
    });
    expect(requests[0]).toMatchObject({ url: 'http://192.0.2.23:8000/receipts/manual', method: 'POST' });
    expect(requests[0]?.body).toMatchObject({ vendor_name: 'Bolt', primary_category_id: 3, name_untitled_lines: true });
    expect(requests[0]?.body).toMatchObject({ lines: [{ description: 'Ride', line_total: '4.50', normalized_name: null }] });
    expect(saved.hasFile).toBe(false);
  });

  it('reads has_photo and gives the photo’s address with the session’s token (D064)', async () => {
    const noLink = { status: 200, body: { url: null, expires_at: null } };
    const { fetchFn } = fetchMock(
      {
        status: 200,
        body: [
          { id: 31, status: 'confirmed', vendor_name: 'Spinneys', receipt_date: '2026-11-18', currency: 'USD', total: '38.40', primary_category_id: 1, lbp_per_usd: null, has_file: true, has_photo: true, created_at: '2026-11-18T16:42:00Z' },
        ],
      },
      noLink,
      noLink,
      noLink,
    );
    let token: string | null | Promise<string | null> = 'jwt';
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000/', getToken: () => token, onUnauthorized: jest.fn(), fetchFn });
    const repository = new ApiReceiptsRepository(http);
    expect((await repository.receipts())[0]?.hasPhoto).toBe(true);
    expect(await repository.photo(31)).toEqual({ uri: 'http://192.0.2.23:8000/receipts/31/photo', headers: { Authorization: 'Bearer jwt' } });
    // A token about to expire is refreshed first: the address waits for the new one.
    token = Promise.resolve('fresh-jwt');
    expect((await repository.photo(31)).headers).toEqual({ Authorization: 'Bearer fresh-jwt' });
    token = null;
    expect((await repository.photo(31)).headers).toEqual({});
  });

  it('loads an archived photo from its cloud link, without the token, and falls back to the backend (D083)', async () => {
    const url = 'https://fatourati.blob.core.windows.net/receipts/7/abc.jpg?sv=2022-11-02&sig=x';
    const { fetchFn, requests } = fetchMock(
      { status: 200, body: { url, expires_at: '2026-12-06T00:00:00Z' } },
      { status: 404, body: { detail: 'Not Found' } }, // a backend from before D083
      { networkError: 'Network request failed' },
    );
    const http = createHttpClient({ baseUrl: 'http://192.0.2.23:8000/', getToken: () => 'jwt', onUnauthorized: jest.fn(), fetchFn });
    const repository = new ApiReceiptsRepository(http);

    expect(await repository.photo(31)).toEqual({ uri: url, headers: {} });
    expect(requests[0]).toMatchObject({ url: 'http://192.0.2.23:8000/receipts/31/photo-link', method: 'GET' });
    const backend = { uri: 'http://192.0.2.23:8000/receipts/31/photo', headers: { Authorization: 'Bearer jwt' } };
    expect(await repository.photo(31)).toEqual(backend);
    expect(await repository.photo(31)).toEqual(backend);
  });
});

describe('the receipt page’s header and photo (D064)', () => {
  it('shows ≈ dollars under a pound total only', () => {
    expect(receiptApprox(zaatar)).toBe('≈ $5.03');
    expect(receiptApprox(spinneys)).toBeNull();
    expect(receiptApprox({ ...zaatar, lbpPerUsd: null })).toBeNull();
  });

  it('dates the photo viewer with the year', () => {
    expect(photoWhen(spinneys)).toMatch(/^18 Nov 2026 · \d{1,2}:\d{2}$/);
  });
});
