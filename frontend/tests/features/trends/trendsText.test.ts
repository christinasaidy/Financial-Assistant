import {
  barAmount,
  barShare,
  isEmpty,
  lbpPercent,
  liraSentence,
  monthLabel,
  monthSpeech,
  percentLabel,
  periodLine,
  pricesSentence,
  spentSentence,
  splitLabel,
} from '@/features/trends/ui/trendsText';

import { eightRises, fullTrends, month, rise, sixMonths } from './fakes';

describe('the three sentences (D097)', () => {
  it('says where the month stands and the average', () => {
    expect(spentSentence(fullTrends)).toBe('December so far: $308.65. Your monthly average is $387.80.');
  });

  it('says only where the month stands when there is no average', () => {
    expect(spentSentence({ ...fullTrends, averageUsd: null })).toBe('December so far: $308.65.');
  });

  it('counts the items that cost more, and is singular for one', () => {
    expect(pricesSentence(eightRises)).toBe('8 items cost more than the first time you bought them in this period.');
    expect(pricesSentence([rise('Tea', 'Happy', '2.00', '3.00', 50)])).toBe('1 item cost more than the first time you bought it in this period.');
  });

  it('says so when no item got dearer', () => {
    expect(pricesSentence([])).toBe('No item got more expensive at the same shop in this period.');
  });

  it("gives this month's share paid in lira", () => {
    expect(liraSentence(fullTrends)).toBe('This month 26% was paid in lira.');
  });

  it('has nothing to say about lira in a month with no spending', () => {
    const quiet = { ...fullTrends, months: [...sixMonths.slice(0, 5), month(5, '0.00', null)] };
    expect(liraSentence(quiet)).toBe('Nothing spent yet this month.');
  });
});

describe('numbers and labels', () => {
  it('writes the percent share of lira, rounded, and "–" for a month with no spending', () => {
    expect(lbpPercent(month(0, '10', '0.5051'))).toBe(51);
    expect(lbpPercent(month(0, '10', '0.0000'))).toBe(0);
    expect(lbpPercent(month(0, '0.00', null))).toBeNull();
    expect(splitLabel(month(0, '10', '0.2600'))).toBe('26% LBP');
    expect(splitLabel(month(0, '0.00', null))).toBe('–');
  });

  it('writes a rise with a plus sign', () => {
    expect(percentLabel(rise('Ice cream', 'Kadri', '1.20', '4.50', 275))).toBe('+275%');
  });

  it('names the months, in short and in speech', () => {
    expect(monthLabel(month(0, '1', null))).toBe('Jul');
    expect(monthSpeech(month(5, '308.65', null))).toBe('December, $308.65');
  });

  it('names the period, across a new year too', () => {
    expect(periodLine(sixMonths)).toBe('July to December 2026, in USD');
    const across = [
      { year: 2026, month: 9, totalUsd: '1', lbpShare: null },
      { year: 2027, month: 2, totalUsd: '1', lbpShare: null },
    ];
    expect(periodLine(across)).toBe('September 2026 to February 2027, in USD');
  });

  it('draws a bar as its share of the tallest, and the figure over it in whole dollars', () => {
    expect(barShare('264.18', 528.36)).toBe(0.5);
    expect(barShare('5', 0)).toBe(0);
    expect(barAmount(month(0, '308.65', null))).toBe('$309');
    expect(barAmount(month(0, '1234.50', null))).toBe('$1,235');
  });

  it('is empty only when every month is 0', () => {
    expect(isEmpty({ months: sixMonths.map((m, i) => month(i, '0.00', null)), averageUsd: null, priceRises: [] })).toBe(true);
    expect(isEmpty(fullTrends)).toBe(false);
  });
});
