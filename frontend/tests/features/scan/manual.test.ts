/**
 * Adding a receipt by hand (D069): the category guess, the ride-app rule, the checks and the one-line payload.
 */
import { ScanService } from '@/features/scan/application/scanService';
import {
  checkManual,
  emptyManualDraft,
  guessCategory,
  isRideShop,
  itemsAddUp,
  itemsTotal,
  manualPayload,
  RIDE_WORDS,
  type ManualDraft,
} from '@/features/scan/domain';
import { addedByHand } from '@/features/receipts/domain';

import { categories, receipt } from '../receipts/fakes';
import { FakeScanRepository } from './fakes';

const TRANSPORT = 3;

describe('which shops are ride apps or taxis', () => {
  it('knows Bolt, Uber, Careem, taxi and service, in any case, as whole words', () => {
    expect(RIDE_WORDS).toEqual(['bolt', 'uber', 'careem', 'taxi', 'service']);
    for (const shop of ['Bolt', 'BOLT', ' uber ', 'Careem', 'Taxi', 'Uber ride', 'Beirut Taxi', 'service', 'Service Hamra']) {
      expect(isRideShop(shop)).toBe(true);
    }
  });

  it('does not match part of a word, or other shops', () => {
    for (const shop of ['Boltz', 'Rubber', 'Taxidermy', 'Servicemaster', 'Spinneys', '']) expect(isRideShop(shop)).toBe(false);
  });

  it('does not take a delivery service for a ride', () => {
    for (const shop of ['Bolt Food', 'Uber Eats', 'UBER EATS', 'Careem delivery']) expect(isRideShop(shop)).toBe(false);
  });
});

describe('the category guess', () => {
  const spinneys = receipt(1, 'Spinneys Achrafieh', '2026-11-18', '38.40', 'USD', 1);

  it('takes the category of an earlier confirmed receipt from the same shop, ignoring case and spaces', () => {
    const earlier = [receipt(2, 'Kiosk', '2026-11-01', '2.00', 'USD', 2)];
    expect(guessCategory('kiosk', earlier, categories)).toEqual({ categoryId: 2, source: 'history' });
    expect(guessCategory('  K I O S K', earlier, categories)).toEqual({ categoryId: 2, source: 'history' });
    expect(guessCategory('Kiosks', earlier, categories)).toBeNull();
  });

  it('takes the latest receipt category when the shop was filed differently over time', () => {
    const history = [receipt(5, 'Bolt', '2026-10-01', '3.00', 'USD', 4), receipt(6, 'Bolt', '2026-11-10', '4.00', 'USD', 2), receipt(4, 'Bolt', '2026-09-01', '3.00', 'USD', 1)];
    expect(guessCategory('Bolt', history, categories)).toEqual({ categoryId: 2, source: 'history' });
  });

  it('puts a ride app or taxi in Transport when the user has no receipt from it', () => {
    expect(guessCategory('Bolt', [spinneys], categories)).toEqual({ categoryId: TRANSPORT, source: 'ride' });
    expect(guessCategory('Uber', [], categories)).toEqual({ categoryId: TRANSPORT, source: 'ride' });
    expect(guessCategory('Service', [], categories)).toEqual({ categoryId: TRANSPORT, source: 'ride' });
  });

  it('prefers the user own history over the ride rule', () => {
    expect(guessCategory('Bolt', [receipt(7, 'Bolt', '2026-11-02', '5.00', 'USD', 4)], categories)).toEqual({ categoryId: 4, source: 'history' });
  });

  it('ignores receipts that are not confirmed, have no category, or a category that is gone', () => {
    const drafts = [
      receipt(8, 'Kiosk', '2026-11-02', '5.00', 'USD', 2, [], { status: 'needs_review' }),
      receipt(9, 'Kiosk', '2026-11-03', '5.00', 'USD', null),
      receipt(10, 'Kiosk', '2026-11-04', '5.00', 'USD', 99),
    ];
    expect(guessCategory('Kiosk', drafts, categories)).toBeNull();
  });

  it('knows a shop spelled with a branch added or left out, by whole words (D087)', () => {
    const dunkin = receipt(3, 'Jnah - Dunkin', '2026-11-10', '4.00', 'USD', 2);
    expect(guessCategory('Spinneys', [spinneys], categories)).toEqual({ categoryId: 1, source: 'history' });
    expect(guessCategory('spinneys achrafieh dbayeh', [spinneys], categories)).toEqual({ categoryId: 1, source: 'history' });
    expect(guessCategory('Dunkin', [dunkin], categories)).toEqual({ categoryId: 2, source: 'history' });
    const plain = receipt(4, 'Spinneys', '2026-11-12', '9.00', 'USD', 1);
    expect(guessCategory('Spinneys Dbayeh', [plain], categories)).toEqual({ categoryId: 1, source: 'history' });
    // Part of a word, or the words in another order, is not the same shop.
    expect(guessCategory('Sp', [spinneys], categories)).toBeNull();
    expect(guessCategory('Achrafieh Spinneys', [spinneys], categories)).toBeNull();
  });

  it('prefers the exact shop to a branch, and the latest receipt among branches', () => {
    const hamra = receipt(5, 'Spinneys Hamra', '2026-11-20', '12.00', 'USD', 4);
    const exact = receipt(6, 'Spinneys', '2026-10-01', '9.00', 'USD', 2);
    expect(guessCategory('Spinneys', [spinneys, hamra, exact], categories)).toEqual({ categoryId: 2, source: 'history' });
    expect(guessCategory('Spinneys', [spinneys, hamra], categories)).toEqual({ categoryId: 4, source: 'history' }); // 20 Nov is after 18 Nov
  });

  it('never mixes up a ride and a delivery order from the same app', () => {
    const eats = receipt(7, 'Uber Eats', '2026-11-15', '14.00', 'USD', 2);
    const ride = receipt(8, 'Uber', '2026-11-15', '6.00', 'USD', TRANSPORT);
    expect(guessCategory('Uber', [eats], categories)).toEqual({ categoryId: TRANSPORT, source: 'ride' }); // the ride rule comes first
    expect(guessCategory('Uber Eats', [ride], categories)).toBeNull();
  });

  it('guesses nothing for an unknown shop, an empty name, or when Transport does not exist', () => {
    expect(guessCategory('Kiosk', [spinneys], categories)).toBeNull();
    expect(guessCategory('   ', [spinneys], categories)).toBeNull();
    expect(guessCategory('Bolt', [], categories.filter((category) => category.name !== 'Transport'))).toBeNull();
  });
});

describe('the form defaults, checks and payload', () => {
  const NOV_26 = new Date(2026, 10, 26, 10);
  const filled: ManualDraft = { shopName: ' Bolt ', date: '25/11/2026', currency: 'USD', amount: '4.50', categoryId: TRANSPORT, items: [], repeats: 'once' };

  it('starts with today date, dollars and nothing chosen', () => {
    expect(emptyManualDraft(NOV_26)).toEqual({ shopName: '', date: '26/11/2026', currency: 'USD', amount: '', categoryId: null, items: [], repeats: 'once' });
  });

  it('accepts a filled form, with no items', () => {
    expect(checkManual(filled)).toEqual({});
  });

  it('asks for the shop, a real date, the amount and a category', () => {
    expect(checkManual(emptyManualDraft(NOV_26))).toEqual({ shop: 'Enter the shop.', amount: 'Enter the amount.', category: 'Choose a category.' });
    expect(checkManual({ ...filled, date: '31/02/2026' }).date).toBe('Enter the date like 18/11/2026.');
    expect(checkManual({ ...filled, amount: '0' }).amount).toBe('Enter the amount.');
    expect(checkManual({ ...filled, amount: 'abc' }).amount).toBe('Enter the amount.');
  });

  it('allows two decimals in dollars and none in pounds', () => {
    expect(checkManual({ ...filled, amount: '4.555' }).amount).toBe('Use at most two decimals.');
    expect(checkManual({ ...filled, currency: 'LBP', amount: '400,000' })).toEqual({});
    expect(checkManual({ ...filled, currency: 'LBP', amount: '400000.5' }).amount).toBe('Pounds have no decimals.');
  });

  it('without items, makes one named after the shop with the amount as its total', () => {
    const payload = manualPayload(filled);
    expect(payload).toMatchObject({ shopName: 'Bolt', receiptDate: '2026-11-25', currency: 'USD', total: '4.50', categoryId: TRANSPORT });
    expect(payload.lines).toHaveLength(1);
    expect(payload.lines[0]).toMatchObject({ description: 'Bolt', lineTotal: '4.50', quantity: '1', normalizedName: null });
    expect(manualPayload({ ...filled, currency: 'LBP', amount: '400,000' }).total).toBe('400000');
  });
});

describe('items on a receipt added by hand (D080)', () => {
  const delivery: ManualDraft = {
    shopName: 'Zaatar w Zeit',
    date: '02/12/2026',
    currency: 'USD',
    amount: '9.50',
    categoryId: 2,
    items: [
      { name: ' Manakish zaatar ', price: '2.50' },
      { name: 'Cheese manakish', price: '3.50' },
      { name: '', price: '' }, // a row left blank is ignored
      { name: 'Laban ayran', price: '1' },
      { name: 'Delivery', price: '2.50' },
    ],
    repeats: 'once',
  };

  it('saves each item with its price, the amount staying the total, and ignores a blank row', () => {
    const payload = manualPayload(delivery);
    expect(payload.total).toBe('9.50');
    expect(payload.lines.map((line) => [line.description, line.lineTotal, line.quantity, line.normalizedName])).toEqual([
      ['Manakish zaatar', '2.50', '1', null],
      ['Cheese manakish', '3.50', '1', null],
      ['Laban ayran', '1', '1', null],
      ['Delivery', '2.50', '1', null],
    ]);
  });

  it('says whether they add up to the amount, and says nothing without an item or an amount', () => {
    expect(itemsTotal(delivery)).toBe(9.5);
    expect(itemsAddUp(delivery)).toBe(true);
    expect(itemsAddUp({ ...delivery, items: delivery.items.slice(0, 4) })).toBe(false);
    expect(itemsAddUp({ ...delivery, items: [] })).toBeNull();
    expect(itemsAddUp({ ...delivery, items: [{ name: '', price: '' }] })).toBeNull();
    expect(itemsAddUp({ ...delivery, amount: '' })).toBeNull();
    expect(itemsAddUp({ ...delivery, currency: 'LBP', amount: '900,000', items: [{ name: 'Bread', price: '400,000' }, { name: 'Eggs', price: '500,000' }] })).toBe(true);
  });

  it('lets items that do not add up be saved, as Review does', () => {
    expect(checkManual({ ...delivery, items: delivery.items.slice(0, 2) })).toEqual({});
  });

  it('asks each item for a name and a price the currency allows, by its row', () => {
    const items = [
      { name: 'Bread', price: '' },
      { name: '', price: '2.00' },
      { name: 'Eggs', price: '0' },
      { name: 'Milk', price: '1.255' },
      { name: '', price: '' },
    ];
    expect(checkManual({ ...delivery, items }).items).toEqual({
      0: 'Enter the price, like 2.50.',
      1: 'Enter the item’s name.',
      2: 'Enter the price, like 2.50.',
      3: 'Use at most two decimals.',
    });
    expect(checkManual({ ...delivery, currency: 'LBP', amount: '400000', items: [{ name: 'Bread', price: '40000.5' }] }).items).toEqual({
      0: 'Pounds have no decimals.',
    });
  });

  it('has none for a payment that repeats: they are neither checked nor saved', () => {
    const repeating = { ...delivery, repeats: 'monthly' as const, date: '01/12/2026', items: [{ name: '', price: '2.00' }] };
    expect(checkManual(repeating, new Date(2026, 11, 2)).items).toBeUndefined();
    expect(itemsAddUp(repeating)).toBeNull();
  });
});

describe('ScanService for a receipt added by hand', () => {
  it('gives the form the categories and the user receipts, and saves one item', async () => {
    const repository = new FakeScanRepository();
    const service = new ScanService(repository);
    const loaded = await service.loadManual();
    expect(loaded.categories).toBe(categories);
    expect(loaded.receipts).toHaveLength(1);
    const id = await service.saveManual({ shopName: 'Bolt', date: '25/11/2026', currency: 'USD', amount: '4.50', categoryId: TRANSPORT, items: [], repeats: 'once' }, 'key-1');
    expect(id).toBe(200);
    expect(repository.saved?.lines).toHaveLength(1);
    expect(repository.requestKeys).toEqual(['key-1']);
  });
});

describe('"Added by hand" on a receipt', () => {
  it('is for a receipt with no file behind it, not a scanned photo or a PDF', () => {
    expect(addedByHand({ hasFile: false })).toBe(true);
    expect(addedByHand({ hasFile: true })).toBe(false);
  });
});

describe('a payment that repeats (D072)', () => {
  const NOV_26 = new Date(2026, 10, 26, 10);
  const netflix: ManualDraft = { shopName: 'Netflix', date: '26/11/2026', currency: 'USD', amount: '9.99', categoryId: 9, items: [], repeats: 'monthly' };

  it('is saved as a receipt and its subscription in one call, with the form’s key', async () => {
    const repository = new FakeScanRepository();
    const id = await new ScanService(repository).saveManual(netflix, 'key-2');
    expect(id).toBe(201);
    expect(repository.calls).toContain('createPaidSubscription');
    expect(repository.calls).not.toContain('createManual');
    expect(repository.paid).toEqual({ name: 'Netflix', amount: '9.99', currency: 'USD', repeats: 'monthly', firstPayment: '2026-11-26',
                                      categoryId: 9, description: null });
    expect(repository.requestKeys).toEqual(['key-2']);
  });

  it('must be dated today or before; a one-off may be dated later', () => {
    expect(checkManual({ ...netflix, date: '27/11/2026' }, NOV_26).date).toBe('Add a payment that repeats on the day you pay it.');
    expect(checkManual({ ...netflix, date: '26/11/2026' }, NOV_26)).toEqual({});
    expect(checkManual({ ...netflix, date: '27/11/2026', repeats: 'once' }, NOV_26)).toEqual({});
  });
});
