/**
 * The Scan flow's types and rules (design/screens/09-12): a photo goes up, the backend reads it, the user checks
 * the details, and the receipt is filed into the month's invoice. Plain TypeScript: no React, no HTTP.
 *
 * A scanned receipt is the same Receipt the Receipts feature shows, so its types are reused.
 */
import type { BudgetLine, Category, ConfirmPayload, Currency, Receipt, ReceiptLine, ReceiptSummary } from '@/features/receipts/domain';

export type { BudgetLine, Category, ConfirmPayload, Currency, Receipt, ReceiptLine, ReceiptSummary };

/** A photo to send: a local file from the camera or the photo library. */
export type Photo = { uri: string; mimeType: string };

/** Where reading a receipt stands: the backend reads it in the background. */
export type ReadingState = 'reading' | 'ready' | 'failed';

export function readingState(status: string): ReadingState {
  if (status === 'needs_review' || status === 'confirmed') return 'ready';
  if (status === 'failed') return 'failed';
  return 'reading';
}

/** The backend's review flags (backend/app/domain/receipts/flags.py). */
export const FLAGS = {
  missingVendor: 'missing_vendor',
  missingDate: 'missing_date',
  futureDate: 'future_date',
  missingCurrency: 'missing_currency',
  missingTotal: 'missing_total',
  totalMismatch: 'total_mismatch',
  lineWithoutName: 'line_without_name',
  /** On a failed receipt: the reader said the photo is not a receipt. */
  notAReceipt: 'not_a_receipt',
} as const;

/** What Review marks CHECK THIS (D051): the fields a flag is about, and the items the reader could not name. */
export type Checks = { store: boolean; date: boolean; total: boolean; lines: number[] };

export function checksFor(receipt: Receipt): Checks {
  const has = (flag: string) => receipt.flags.includes(flag);
  return {
    store: has(FLAGS.missingVendor),
    date: has(FLAGS.missingDate) || has(FLAGS.futureDate),
    total: has(FLAGS.missingTotal),
    lines: receipt.lines.flatMap((line, index) => (line.normalizedName === null || !line.description.trim() ? [index] : [])),
  };
}

/** What the user can change on Review, as typed. */
export type Draft = {
  shopName: string;
  /** "18/11/2026", as on Lebanese receipts. */
  date: string;
  currency: Currency;
  /** The total as typed: "38.40". */
  total: string;
  categoryId: number | null;
  /** The category the receipt had when Review opened (none for a fresh scan). */
  openedCategoryId: number | null;
  lines: ReceiptLine[];
};

function two(value: number): string {
  return String(value).padStart(2, '0');
}

/** "2026-11-18" -> "18/11/2026". */
export function displayDate(apiDate: string): string {
  const [year, month, day] = apiDate.split('-');
  return `${day}/${month}/${year}`;
}

/** "18/11/2026" (or 18-11-2026, 18.11.26) -> "2026-11-18"; null when it is not a real date. */
export function parseDate(typed: string): string | null {
  const match = /^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})\s*$/.exec(typed);
  if (!match) return null;
  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = match[3]!.length === 2 ? 2000 + Number(match[3]) : Number(match[3]);
  const date = new Date(year, month - 1, day);
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;
  return `${year}-${two(month)}-${two(day)}`;
}

/** "130000.00" -> "130000": the backend keeps two decimals on every amount, and pounds have none. */
function wholePounds(value: string): string {
  return value.replace(/\.0+$/, '');
}

/**
 * The draft Review starts from: what the backend read, today's date when it read none, dollars by default.
 * Pound amounts lose the backend's ".00", so a pound receipt can be saved as it was read.
 */
export function draftFrom(receipt: Receipt, today: Date): Draft {
  const date = receipt.receiptDate ?? `${today.getFullYear()}-${two(today.getMonth() + 1)}-${two(today.getDate())}`;
  const currency = receipt.currency ?? 'USD';
  const tidy = (value: string) => (currency === 'LBP' ? wholePounds(value) : value);
  return {
    shopName: receipt.shopName ?? '',
    date: displayDate(date),
    currency,
    total: tidy(receipt.total ?? ''),
    categoryId: receipt.categoryId,
    openedCategoryId: receipt.categoryId,
    lines: receipt.lines.map((line) => ({ ...line, lineTotal: tidy(line.lineTotal), unitPrice: line.unitPrice === null ? null : tidy(line.unitPrice) })),
  };
}

function number(value: string): number {
  const parsed = Number.parseFloat(value.replace(/,/g, ''));
  return Number.isFinite(parsed) ? parsed : Number.NaN;
}

/** The items added up: "38.40". */
export function linesTotal(lines: readonly ReceiptLine[]): number {
  return lines.reduce((sum, line) => sum + (number(line.lineTotal) || 0), 0); // "1,200" is 1200
}

/** "✓ Items add up to the total", or a warning (D051); nothing to say for a receipt saved without items. */
export function addsUp(draft: Draft): boolean | null {
  if (draft.lines.length === 0) return null;
  const total = number(draft.total);
  if (Number.isNaN(total)) return false;
  return Math.abs(linesTotal(draft.lines) - total) < (draft.currency === 'USD' ? 0.005 : 0.5);
}

/** An amount converted and written for its currency: dollars with cents, pounds whole. */
function converted(value: string | null, from: Currency, to: Currency, lbpPerUsd: number): string | null {
  if (value === null || value.trim() === '') return value;
  const amount = number(value);
  if (Number.isNaN(amount)) return value;
  const result = convert(amount, from, to, lbpPerUsd);
  return to === 'USD' ? (Math.round(result * 100) / 100).toFixed(2) : String(Math.round(result));
}

/**
 * The USD / LBP switch (D052): the receipt shown and saved in the other currency, the total and every item
 * converted at the rate. If the items added up before, the total becomes the converted items' sum, so rounding
 * never makes them disagree.
 */
export function convertDraft(draft: Draft, to: Currency, lbpPerUsd: number): Draft {
  if (draft.currency === to || lbpPerUsd <= 0) return { ...draft, currency: to };
  const fitted = addsUp(draft) === true;
  const lines = draft.lines.map((line) => ({
    ...line,
    lineTotal: converted(line.lineTotal, draft.currency, to, lbpPerUsd) ?? line.lineTotal,
    unitPrice: converted(line.unitPrice, draft.currency, to, lbpPerUsd),
  }));
  const sum = linesTotal(lines);
  const total = fitted ? (to === 'USD' ? sum.toFixed(2) : String(Math.round(sum))) : (converted(draft.total, draft.currency, to, lbpPerUsd) ?? draft.total);
  return { ...draft, currency: to, lines, total };
}

export type DraftProblems = {
  store?: string;
  date?: string;
  total?: string;
  category?: string;
  /** The first item to fix (its index) and what is wrong with it. */
  item?: { index: number; message: string };
};

/** Digits after the point that count: "450000.00" has none, "38.4" has one. */
function decimalsOf(value: string): number {
  return (value.replace(/,/g, '').split('.')[1] ?? '').replace(/0+$/, '').length;
}

export function tooPrecise(value: string, currency: Currency): string | null {
  if (decimalsOf(value) <= (currency === 'USD' ? 2 : 0)) return null;
  return currency === 'USD' ? 'Use at most two decimals.' : 'Pounds have no decimals.';
}

/** An item's problem, as the backend checks it: a name, and an amount from 0 up ("6.20", "1,200"). */
export function lineProblem(line: ReceiptLine, currency: Currency): string | null {
  if (!line.description.trim()) return 'Enter the item’s name.';
  if (!/^\d[\d,]*(\.\d+)?$/.test(line.lineTotal.trim())) return 'Enter the item’s amount, like 6.20.';
  return tooPrecise(line.lineTotal, currency);
}

/** What must be fixed before saving: a store, a real date, a positive total, a category, and each item. */
export function checkDraft(draft: Draft): DraftProblems {
  const problems: DraftProblems = {};
  if (!draft.shopName.trim()) problems.store = 'Enter the store.';
  if (parseDate(draft.date) === null) problems.date = 'Enter the date like 18/11/2026.';
  const total = number(draft.total);
  if (Number.isNaN(total) || total <= 0) problems.total = 'Enter the total.';
  else {
    const precise = tooPrecise(draft.total, draft.currency);
    if (precise) problems.total = precise;
  }
  if (draft.categoryId === null) problems.category = 'Choose a category.';
  for (const [index, line] of draft.lines.entries()) {
    const message = lineProblem(line, draft.currency);
    if (message) {
      problems.item = { index, message };
      break;
    }
  }
  return problems;
}

/**
 * One item changed on Review (D055). A name typed for an item the reader could not name also becomes its generic
 * name, so the assistant can find it; correcting a name keeps the generic one ("TEREA" stays "tobacco").
 */
export function editLine(draft: Draft, index: number, patch: Pick<Partial<ReceiptLine>, 'description' | 'lineTotal'>): Draft {
  return {
    ...draft,
    lines: draft.lines.map((line, at) => {
      if (at !== index) return line;
      const next = { ...line, ...patch };
      if (patch.description !== undefined && line.normalizedName === null && patch.description.trim()) {
        next.normalizedName = patch.description.trim().toLowerCase();
      }
      return next;
    }),
  };
}

export function removeLine(draft: Draft, index: number): Draft {
  return { ...draft, lines: draft.lines.filter((_, at) => at !== index) };
}

/**
 * The checked draft as the backend saves it. Review shows one category for the whole receipt, so a category picked
 * there moves every line to it: a line's own category counts before the receipt's (D094), and a line left on the
 * reader's guess would put the money somewhere the user never chose. Untouched, the lines keep their categories.
 */
export function payloadFrom(draft: Draft): ConfirmPayload {
  const picked = draft.categoryId !== draft.openedCategoryId ? draft.categoryId : undefined;
  return {
    shopName: draft.shopName.trim(),
    receiptDate: parseDate(draft.date) as string,
    currency: draft.currency,
    total: draft.total.replace(/,/g, '').trim(),
    categoryId: draft.categoryId,
    lines: draft.lines.map((line) => ({
      ...line,
      ...(picked === undefined ? {} : { categoryId: picked }),
      description: line.description.trim(),
      lineTotal: line.lineTotal.replace(/,/g, '').trim(),
    })),
  };
}

/** Review shows the first four items, then "+ 5 more items · 13.75" (screen 11). */
export const FIRST_ITEMS = 4;

/** Everything the Filed screen shows (screen 12): the category's line before and after, and the total. */
export type Filed = {
  receipt: Receipt;
  category: string | null;
  /** The receipt's amount in its budget's currency (or its own, with no budget). */
  added: number;
  budget: { limit: string; currency: Currency; before: number; after: number } | null;
  totalBefore: number;
  totalAfter: number;
  invoiceNumber: number;
  /** The first day of the receipt's month. */
  month: Date;
};

/** A receipt's amount in another currency, at its own rate. */
export function convert(amount: number, from: Currency, to: Currency, lbpPerUsd: number): number {
  if (from === to || lbpPerUsd <= 0) return amount;
  return from === 'LBP' ? amount / lbpPerUsd : amount * lbpPerUsd;
}

/**
 * The Filed screen's numbers: what the budget and the month's total were before this receipt, from what they
 * are after it (the backend has already counted it).
 */
export function filedNumbers(
  receipt: Receipt,
  budget: BudgetLine | null,
  monthTotalUsd: number,
  lbpPerUsd: number,
): Pick<Filed, 'added' | 'budget' | 'totalBefore' | 'totalAfter'> {
  const amount = Number.parseFloat(receipt.total ?? '0') || 0;
  const own = receipt.currency ?? 'USD';
  const rate = Number.parseFloat(receipt.lbpPerUsd ?? '') || lbpPerUsd;
  const inUsd = convert(amount, own, 'USD', rate);
  const round = (value: number) => Math.round(value * 100) / 100;
  if (!budget) {
    return { added: amount, budget: null, totalBefore: round(monthTotalUsd - inUsd), totalAfter: monthTotalUsd };
  }
  const added = convert(amount, own, budget.currency, rate);
  const after = Number.parseFloat(budget.spent) || 0;
  return {
    added: round(added),
    budget: { limit: budget.limit, currency: budget.currency, before: round(Math.max(after - added, 0)), after },
    totalBefore: round(monthTotalUsd - inUsd),
    totalAfter: monthTotalUsd,
  };
}
