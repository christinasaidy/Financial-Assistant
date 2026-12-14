import { resultTable } from '@/features/assistant/ui/resultTable';

describe('the fallback table, laid out for reading (her choice of 2026-12-14: merge money)', () => {
  it('turns her "december vs september" result into month + one amount cell, with a USD total', () => {
    const table = resultTable({
      columns: ['month', 'currency', 'total_spent', 'total_spent_usd'],
      rows: [
        ['2026-12-01T00:00:00+02:00', 'LBP', '12400094.00', '138.5485363128491313'],
        ['2026-12-01T00:00:00+02:00', 'USD', '98.81', '98.81'],
      ],
    });
    expect(table.headers).toEqual(['Month', 'Total']);
    expect(table.numeric).toEqual([false, true]);
    expect(table.rows).toEqual([
      [{ text: 'December 2026', sub: null }, { text: '12,400,094 LBP', sub: '≈ $138.55' }],
      [{ text: 'December 2026', sub: null }, { text: '$98.81', sub: null }],
    ]);
    expect(table.total).toBe('$237.36'); // 138.5485... + 98.81 = 237.3585...
  });

  it('shows whole years as the year and plain dates as a day', () => {
    const years = resultTable({ columns: ['year', 'total_spent_usd'], rows: [['2025-01-01T00:00:00+02:00', '10'], ['2026-01-01T00:00:00+02:00', '20.5']] });
    expect(years.rows.map((row) => row[0]!.text)).toEqual(['2025', '2026']);
    expect(years.rows.map((row) => row[1]!.text)).toEqual(['$10.00', '$20.50']);
    expect(years.total).toBe('$30.50');
    const days = resultTable({ columns: ['receipt_date', 'vendor'], rows: [['2026-01-01', 'Spinneys'], ['2026-12-07', 'Zara']] });
    expect(days.headers).toEqual(['Date', 'Shop']);
    expect(days.rows.map((row) => row[0]!.text)).toEqual(['1 January 2026', '7 December 2026']);
    expect(days.total).toBeNull();
  });

  it('never adds up prices, and keeps counts and words as they are', () => {
    const prices = resultTable({
      columns: ['vendor', 'times', 'average_price_usd'],
      rows: [['Zara', '2', '39.995'], ['Bershka', '1', '25']],
    });
    expect(prices.headers).toEqual(['Shop', 'Times', 'Average price']);
    expect(prices.rows[0]!.map((cell) => cell.text)).toEqual(['Zara', '2', '$40.00']);
    expect(prices.total).toBeNull();
  });

  it('keeps a count named like a total as a number, and an amount with no twin in its own currency', () => {
    const table = resultTable({
      columns: ['item_name', 'currency', 'line_total', 'total_receipts'],
      rows: [['monster drink', 'LBP', '402753.00', '1'], ['monster pink', 'USD', '5.00', '1']],
    });
    expect(table.headers).toEqual(['Item', 'Amount', 'Total receipts']);
    expect(table.rows.map((row) => row.map((cell) => cell.text))).toEqual([
      ['monster drink', '402,753 LBP', '1'],
      ['monster pink', '$5.00', '1'],
    ]);
    expect(table.total).toBeNull(); // no USD figure for every row
  });

  it('leaves a result without a currency column as it is, formatted', () => {
    const table = resultTable({ columns: ['category', 'receipts'], rows: [['Groceries', '7'], ['Eating out', null]] });
    expect(table.headers).toEqual(['Category', 'Receipts']);
    expect(table.rows[1]![1]).toEqual({ text: '—', sub: null });
    expect(table.total).toBeNull();
  });
});
