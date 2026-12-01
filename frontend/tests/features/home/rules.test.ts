import {
  barWidthPercent,
  billedTo,
  budgetRemainder,
  closestToLimit,
  everythingElse,
  invoiceNumber,
  isMonthEmpty,
  isOver,
  itemCountWords,
  newestConfirmed,
  olderMonths,
  lastMonthToDate,
  receiptSubline,
  spendingSplit,
  withinLimitPercent,
} from '@/features/home/domain/rules';

import { awaiting, eatingOut, emptyMonth, fuel, groceries, listing, november, septemberReceipt, spinneys, transport, zaatar } from './fakes';

const nov = new Date(2026, 10, 25);

describe('the invoice header', () => {
  it('bills the user by first name, or "you"', () => {
    expect(billedTo('Christina')).toBe('Billed to Christina');
    expect(billedTo('  ')).toBe('Billed to you');
    expect(billedTo(null)).toBe('Billed to you');
  });

  it('numbers one invoice a month from the first receipt: Nº 0001 for a new user', () => {
    expect(invoiceNumber(nov, [])).toBe(1);
    expect(invoiceNumber(nov, [spinneys, zaatar])).toBe(1);
    expect(invoiceNumber(nov, [spinneys, septemberReceipt])).toBe(3);
    // A receipt still being checked does not count.
    expect(invoiceNumber(nov, [{ ...septemberReceipt, status: 'needs_review' }, spinneys])).toBe(1);
  });

  it('peeks the two months before once there are older receipts, and none for a new user', () => {
    expect(olderMonths(nov, [spinneys, septemberReceipt])).toEqual(['2026-09-01', '2026-10-01']);
    expect(olderMonths(nov, [spinneys, zaatar])).toEqual([]);
    expect(olderMonths(new Date(2027, 0, 5), [spinneys])).toEqual(['2026-11-01', '2026-12-01']);
  });

  it('knows a month with nothing confirmed is blank', () => {
    expect(isMonthEmpty(emptyMonth)).toBe(true);
    expect(isMonthEmpty(november)).toBe(false);
  });
});

describe('the budget table', () => {
  it('lists every budget, over-budget first, then by % used, then by name (D048)', () => {
    expect(closestToLimit([groceries, fuel, transport, eatingOut]).map((budget) => budget.name)).toEqual([
      'Transport',
      'Eating out',
      'Groceries',
      'Fuel',
    ]);
    // Untouched budgets tie at 0% and keep every one of them, in name order (Transport is no longer left out).
    const unused = (id: number, name: string) => ({ ...fuel, categoryId: id, name, spent: '0.00', percentUsed: '0.0' });
    expect(closestToLimit([unused(1, 'Transport'), unused(2, 'Dining'), unused(3, 'Shopping'), unused(4, 'Health')]).map((budget) => budget.name)).toEqual([
      'Dining',
      'Health',
      'Shopping',
      'Transport',
    ]);
  });

  it('says what is left, or by how much a budget is over (DESIGN.md §4)', () => {
    expect(budgetRemainder(eatingOut)).toEqual({ kind: 'left', amount: '8.50' });
    expect(budgetRemainder(transport)).toEqual({ kind: 'over', amount: '3.00' });
    expect(isOver(transport)).toBe(true);
    expect(isOver(eatingOut)).toBe(false);
    expect(isOver({ spent: '60.00', limit: '60.00' })).toBe(false);
  });

  it('fills the bar up to its limit, never past it', () => {
    expect(barWidthPercent('89.4')).toBe(89.4);
    expect(barWidthPercent('105.0')).toBe(100);
    expect(barWidthPercent('nonsense')).toBe(0);
  });

  it('puts the rest of the total under "Everything else", so the rows add up to TOTAL', () => {
    const shown = [transport, eatingOut, groceries];
    expect(everythingElse(november.total, november.categories, shown)).toBe('126.90');
    // With fewer budgets, more of the total is Everything else.
    expect(everythingElse(november.total, november.categories, [transport])).toBe('384.80');
    expect(everythingElse('0.00', [], [])).toBe('0.00');
  });
});

describe('recent receipts', () => {
  it('lists only confirmed receipts, newest first', () => {
    expect(newestConfirmed([awaiting, spinneys, zaatar]).map((receipt) => receipt.id)).toEqual([31, 30]);
  });

  it('writes "Groceries · 9 items", with only the parts it knows', () => {
    expect(receiptSubline('Groceries', 9)).toBe('Groceries · 9 items');
    expect(receiptSubline(null, 1)).toBe('1 item');
    expect(receiptSubline('Groceries', 0)).toBe('Groceries');
    expect(receiptSubline(null, 0)).toBeNull();
    expect(itemCountWords(2)).toBe('2 items');
  });
});

describe('this month against last month (D070)', () => {
  const october = (day: string, total: string, currency: 'USD' | 'LBP' = 'USD', rate: string | null = null) =>
    listing(Number(day), 'Shop', `2026-10-${day}`, total, currency, `2026-10-${day}T10:00:00Z`, 'confirmed', null, rate);

  it('compares with last month up to the same day, each receipt at its own rate', () => {
    const receipts = [october('05', '100.00'), october('20', '895000.00', 'LBP', '89500.00'), october('24', '50.00')];
    expect(lastMonthToDate(new Date(2026, 10, 23), receipts, '447.80', '89500.00')).toEqual({
      difference: '337.80', // 447.80 - (100 + 10); the 24th is after the 23rd
      previousMonth: '2026-10-01',
      upToDay: 23,
    });
  });

  it('stops at the last day of a shorter month, and can be lower', () => {
    const february = listing(1, 'Shop', '2027-02-27', '500.00', 'USD', '2027-02-27T10:00:00Z');
    expect(lastMonthToDate(new Date(2027, 2, 31), [february], '120.00', '89500.00')).toEqual({
      difference: '-380.00',
      previousMonth: '2027-02-01',
      upToDay: 28,
    });
  });

  it('says nothing when last month has no confirmed receipt', () => {
    const waiting = listing(2, 'Shop', '2026-10-05', '9.00', 'USD', '2026-10-05T10:00:00Z', 'needs_review');
    expect(lastMonthToDate(new Date(2026, 10, 23), [spinneys, waiting], '447.80', '89500.00')).toBeNull();
  });
});

describe('where the money went (D070)', () => {
  it('names the three biggest categories, puts the rest and spending with no category in Other, and adds up to 100', () => {
    expect(spendingSplit(november.categories)).toEqual([
      { label: 'Groceries', category: 'Groceries', percent: 41 },
      { label: 'Pharmacy', category: 'Pharmacy', percent: 22 },
      { label: 'Eating out', category: 'Eating out', percent: 16 },
      { label: 'Other', category: null, percent: 21 }, // Transport 63.00 and no category 30.00
    ]);
  });

  it('has no Other when every category is named, and leaves out refunds', () => {
    const parts = spendingSplit([
      { categoryId: 1, name: 'Groceries', amount: '30.00' },
      { categoryId: 2, name: 'Dining', amount: '10.00' },
      { categoryId: null, name: 'Tax, discounts & rounding', amount: '-1.00' },
    ]);
    expect(parts).toEqual([
      { label: 'Groceries', category: 'Groceries', percent: 75 },
      { label: 'Dining', category: 'Dining', percent: 25 },
    ]);
  });

  it('is empty for a month with nothing spent', () => {
    expect(spendingSplit(emptyMonth.categories)).toEqual([]);
  });
});

describe('an over-budget bar (D071)', () => {
  it('gives the limit its share of the bar and the rest to what went past it', () => {
    expect(withinLimitPercent({ spent: '63.00', limit: '60.00' })).toBe(95.2);
    expect(withinLimitPercent({ spent: '240.00', limit: '120.00' })).toBe(50);
  });

  it('is the whole bar when not over', () => {
    expect(withinLimitPercent({ spent: '71.50', limit: '80.00' })).toBe(100);
    expect(withinLimitPercent({ spent: '0', limit: '80.00' })).toBe(100);
  });
});
