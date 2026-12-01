/**
 * Home's numbers and dates as text, always through shared/format (DESIGN.md §5). Written in normal case:
 * the cap style adds capitals.
 */
import { parseApiDate, shortMonthName } from '@/shared/format/dates';
import { formatApproxUsd, formatCell, formatCompactLbp, formatLbp, formatLimitCell, formatMixedLine, formatMoney, formatRateLine, formatUsd } from '@/shared/format/money';

import { budgetRemainder, isMonthEmpty } from '../domain/rules';
import type { MonthComparison, SplitPart } from '../domain/rules';
import type { BudgetUse, MonthSpending, RecentReceipt } from '../domain/types';

/** "Invoice Nº 0447". */
export function invoiceLabel(invoiceNumber: number): string {
  return `Invoice Nº ${String(invoiceNumber).padStart(4, '0')}`;
}

/** "Nov 2026", from the month the backend summed. */
export function monthLabel(spending: MonthSpending): string {
  const month = parseApiDate(spending.month);
  return `${shortMonthName(month)} ${month.getFullYear()}`;
}

/** "Sep", for a sheet peeking behind the invoice. */
export function olderMonthLabel(firstOfMonth: string): string {
  return shortMonthName(parseApiDate(firstOfMonth));
}

/** The total in dollars: "$447.80", "$0.00". */
export function monthTotal(spending: MonthSpending): string {
  return formatUsd(spending.total);
}

/**
 * The line under the total, with only the parts that exist (DESIGN.md §4, screen 04):
 * - nothing confirmed this month: the blank invoice's sentence;
 * - dollars and pounds: "$412.60 + 3,150,000 LBP";
 * - pounds only: "3,150,000 LBP";
 * the rate is the fine print under TOTAL since D071 (rateLine);
 * - dollars only: no line (the total already is the dollar amount).
 */
export function invoiceLine(spending: MonthSpending): { text: string; blank: boolean } | null {
  if (isMonthEmpty(spending)) return { text: 'A blank invoice. It fills itself in as you scan.', blank: true };
  const { usdPart, lbpPart } = spending;
  if (lbpPart === null) return null;
  if (usdPart === null) return { text: formatLbp(lbpPart), blank: false };
  return { text: formatMixedLine(usdPart, lbpPart), blank: false };
}

/** "1 $ = 89,500 LBP" under TOTAL (D071), when the month has pounds in it: the rate they were added up at. */
export function rateLine(spending: MonthSpending): string | null {
  if (isMonthEmpty(spending) || spending.lbpPart === null) return null;
  return formatRateLine(spending.lbpPerUsd);
}

/** A table cell in the budget's currency: dollars as cells ("63.00"), pounds short (D049: "150M", "450,000"). */
function cell(amount: string, budget: BudgetUse): string {
  return budget.currency === 'LBP' ? formatCompactLbp(amount) : formatCell(amount, 'USD');
}

/** A budget's LIMIT cell: "60", "62.50", "150M". */
export function limitCell(budget: BudgetUse): string {
  return budget.currency === 'LBP' ? formatCompactLbp(budget.limit) : formatLimitCell(budget.limit, 'USD');
}

/** "LBP" under a pound budget's limit, so a short amount is never mistaken for dollars (D049); nothing for dollars. */
export function limitCurrency(budget: BudgetUse): string | null {
  return budget.currency === 'LBP' ? 'LBP' : null;
}

/** A budget's SPENT cell: "63.00", "1.2M". */
export function spentCell(budget: BudgetUse): string {
  return cell(budget.spent, budget);
}

/** Under the spent amount: "8.50 left", "+3.00 over", "150M left". */
export function remainderText(budget: BudgetUse): string {
  const { kind, amount } = budgetRemainder(budget);
  return kind === 'over' ? `+${cell(amount, budget)} over` : `${cell(amount, budget)} left`;
}

/** The date block of a receipt row: "18" over "Nov". */
export function receiptDay(receipt: RecentReceipt): { day: string; month: string } {
  const date = parseApiDate(receipt.receiptDate);
  return { day: String(date.getDate()), month: shortMonthName(date) };
}

/** A receipt's amount: "$38.40", "450,000 LBP". */
export function receiptAmount(receipt: RecentReceipt): string {
  return formatMoney(receipt.total, receipt.currency);
}

/** Under a pound amount: "≈ $5.03" at the receipt's rate; nothing for dollars. */
export function receiptApproxUsd(receipt: RecentReceipt): string | null {
  return receipt.currency === 'LBP' ? formatApproxUsd(receipt.total, receipt.lbpPerUsd) : null;
}

/** "+$32.10" over "vs 1–23 Oct" beside the total (D070); "−$12.40" when this month is lower so far. */
export function comparisonText(comparison: MonthComparison): { amount: string; against: string } {
  const value = Number.parseFloat(comparison.difference);
  const size = formatUsd(Math.abs(value).toFixed(2));
  const amount = value > 0 ? `+${size}` : value < 0 ? `−${size}` : `±${size}`;
  return { amount, against: `vs 1–${comparison.upToDay} ${shortMonthName(parseApiDate(comparison.previousMonth))}` };
}

/** "Groceries 42%" in the colour bar's legend (D070). */
export function splitLabel(part: SplitPart): string {
  return `${part.label} ${part.percent}%`;
}
