/**
 * Adding a receipt by hand (D069): the category guess, the ride-app rule, the checks and the one-line payload.
 */
import { ScanService } from '@/features/scan/application/scanService';
import { checkManual, emptyManualDraft, guessCategory, isRideShop, manualPayload, RIDE_WORDS, type ManualDraft } from '@/features/scan/domain';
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

  it('guesses nothing for an unknown shop, an empty name, or when Transport does not exist', () => {
    expect(guessCategory('Kiosk', [spinneys], categories)).toBeNull();
    expect(guessCategory('   ', [spinneys], categories)).toBeNull();
    expect(guessCategory('Bolt', [], categories.filter((category) => category.name !== 'Transport'))).toBeNull();
  });
});

describe('the form defaults, checks and payload', () => {
  const NOV_26 = new Date(2026, 10, 26, 10);
  const filled: ManualDraft = { shopName: ' Bolt ', date: '25/11/2026', currency: 'USD', amount: '4.50', categoryId: TRANSPORT, what: '', repeats: 'once' };

  it('starts with today date, dollars and nothing chosen', () => {
    expect(emptyManualDraft(NOV_26)).toEqual({ shopName: '', date: '26/11/2026', currency: 'USD', amount: '', categoryId: null, what: '', repeats: 'once' });
  });

  it('accepts a filled form, with an empty "What was it?"', () => {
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

  it('makes one item named by "What was it?", else by the shop, with the amount as its total', () => {
    const named = manualPayload({ ...filled, what: ' Ride to work ' });
    expect(named).toMatchObject({ shopName: 'Bolt', receiptDate: '2026-11-25', currency: 'USD', total: '4.50', categoryId: TRANSPORT });
    expect(named.lines).toHaveLength(1);
    expect(named.lines[0]).toMatchObject({ description: 'Ride to work', lineTotal: '4.50', quantity: '1', normalizedName: null });
    expect(manualPayload(filled).lines[0]?.description).toBe('Bolt');
    expect(manualPayload({ ...filled, currency: 'LBP', amount: '400,000' }).total).toBe('400000');
  });
});

describe('ScanService for a receipt added by hand', () => {
  it('gives the form the categories and the user receipts, and saves one item', async () => {
    const repository = new FakeScanRepository();
    const service = new ScanService(repository);
    const loaded = await service.loadManual();
    expect(loaded.categories).toBe(categories);
    expect(loaded.receipts).toHaveLength(1);
    const id = await service.saveManual({ shopName: 'Bolt', date: '25/11/2026', currency: 'USD', amount: '4.50', categoryId: TRANSPORT, what: '', repeats: 'once' }, 'key-1');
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
  const netflix: ManualDraft = { shopName: 'Netflix', date: '26/11/2026', currency: 'USD', amount: '9.99', categoryId: 9, what: '', repeats: 'monthly' };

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
