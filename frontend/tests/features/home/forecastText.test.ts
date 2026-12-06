/**
 * The forecast's words and figures (D088, design canvas Z1). 22 November: $447.80 spent, $15.40 a usual day from
 * August to October, 8 days left, Netflix $9.99 due on the 25th: November should end at $580.99, shown "≈ $581".
 */
import {
  daysRow,
  dueRows,
  endAmount,
  endLabel,
  firstForecastLine,
  forecastBy,
  spentRow,
  usualDayNote,
} from '@/features/home/ui/forecastText';

import { november22 } from './fakes';

it('writes the sum out as the design does', () => {
  expect(forecastBy(november22)).toBe('By 30 Nov');
  expect(spentRow(november22)).toEqual({ label: 'Spent so far', sub: '1–22 Nov', amount: '$447.80' });
  expect(daysRow(november22)).toEqual({ label: '8 more days', sub: 'at your usual $15.40 a day', amount: '$123.20' });
  expect(dueRows(november22)).toEqual([{ label: 'Netflix', sub: 'due 25 Nov', amount: '$9.99' }]);
  expect(endLabel(november22)).toBe('November should end at');
  expect(endAmount(november22)).toBe('≈ $581');
  expect(usualDayNote(november22)).toBe('Usual day: what you spent a day in Aug–Oct');
});

it('says one more day, and has no days row on the last day', () => {
  expect(daysRow({ ...november22, daysLeft: 1 })?.label).toBe('1 more day');
  expect(daysRow({ ...november22, daysLeft: 0 })).toBeNull();
  expect(spentRow({ ...november22, daysLeft: 29 }).sub).toBe('1 Nov');
});

it('puts a weekly subscription’s payments on one row', () => {
  const due = [
    { name: 'Gym', paymentDate: '2026-12-14', amount: '5.00' },
    { name: 'Netflix', paymentDate: '2026-12-20', amount: '9.99' },
    { name: 'Gym', paymentDate: '2026-12-21', amount: '5.00' },
    { name: 'Gym', paymentDate: '2026-12-28', amount: '5.00' },
  ];
  expect(dueRows({ ...november22, month: '2026-12-01', due })).toEqual([
    { label: 'Gym', sub: 'due 14, 21 and 28 Dec', amount: '$15.00' },
    { label: 'Netflix', sub: 'due 20 Dec', amount: '$9.99' },
  ]);
});

it('says where the usual day comes from for a newer user', () => {
  expect(usualDayNote({ ...november22, historyFrom: '2026-10-01', historyMonths: 1 })).toBe(
    'Usual day: what you spent a day in October',
  );
  expect(usualDayNote({ ...november22, historyFrom: '2026-09-01', historyMonths: 2 })).toBe(
    'Usual day: what you spent a day in Sep–Oct',
  );
  expect(usualDayNote({ ...november22, historyFrom: '2026-10-20', historyMonths: 1 })).toBe(
    'Usual day: what you spent a day since 20 Oct',
  );
});

it('rounds the end to whole dollars, and names the first forecast’s day in a first month', () => {
  expect(endAmount({ ...november22, monthEnd: '1580.50' })).toBe('≈ $1,581');
  expect(firstForecastLine(new Date(2026, 11, 6))).toBe('Your first forecast comes on 1 January');
});
