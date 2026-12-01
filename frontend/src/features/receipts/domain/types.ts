/**
 * What the Receipts tab and a receipt's page work with (design/screens/13-receipts.png, 05-receipt-detail.png).
 * Plain types: no React, no HTTP. Amounts stay decimal strings as the backend sends them.
 */

export type Currency = 'USD' | 'LBP';

/** One item on a receipt, with everything the backend keeps, so saving a change never loses a field. */
export type ReceiptLine = {
  id: number | null;
  description: string;
  lineTotal: string;
  quantity: string;
  unitPrice: string | null;
  normalizedName: string | null;
  sizeAmount: string | null;
  sizeUnit: string | null;
  /** The item's own category; null follows the receipt's. */
  categoryId: number | null;
  brand: string | null;
  /** Its general group ("soda", "tobacco"), for the assistants; null on items scanned before 2026-11-30. */
  kind: string | null;
  /** Words the user may type for it ("argeele"), for the assistants and search. */
  searchWords: string[];
  /** An Arabic printed text in Latin letters ("tfe7tein argile"), for search; null otherwise. */
  printedLatin: string | null;
};

/** A receipt as the list gives it (GET /receipts). */
export type ReceiptSummary = {
  id: number;
  status: string;
  shopName: string | null;
  /** The date printed on it, "2026-11-18". */
  receiptDate: string | null;
  currency: Currency | null;
  total: string | null;
  categoryId: number | null;
  /** LBP per USD saved with it. */
  lbpPerUsd: string | null;
  /** When it was added (a date-time). */
  createdAt: string;
  /** It was scanned from a photo the app can show (not typed in by hand, not a PDF). */
  hasPhoto: boolean;
  /** A file was kept for it (a photo or a PDF); none for a receipt added by hand (D069). */
  hasFile: boolean;
  /** The catalogue merchant the shop is, for its logo (D078); null keeps the initials. */
  merchant?: string | null;
};

/** Where a receipt's photo loads from: an address and the headers to send with it. */
export type PhotoSource = { uri: string; headers: Record<string, string> };

/** A receipt with its items (GET /receipts/{id}). */
export type Receipt = ReceiptSummary & { lines: ReceiptLine[]; flags: string[] };

export type Category = { id: number; name: string };

/** A confirmed receipt in the list, ready to show. */
export type ListedReceipt = {
  id: number;
  shopName: string | null;
  receiptDate: string;
  currency: Currency;
  total: string;
  categoryId: number | null;
  category: string | null;
  itemCount: number;
  /** The rate for "≈ $": the receipt's own, else today's. */
  lbpPerUsd: string;
  /** The catalogue merchant, for its logo (D078). */
  merchant?: string | null;
};

/** A receipt the search found (GET /receipts/search), ready to show. */
export type FoundReceipt = ListedReceipt & {
  /** The items that matched; empty when the shop or category matched the whole receipt. */
  matchedLines: ReceiptLine[];
  /** What it adds to the search's total, in its own currency. */
  amount: string;
};

/** What a search found in every month (D054). */
export type ReceiptSearchResult = {
  query: string;
  /** Every match; at most the newest 100 are in `receipts`. */
  count: number;
  /** Every match added up in dollars: the matching items, or whole receipts for a shop or category. */
  spentUsd: string;
  /** With no match: a similar name the user has ("terea" for "terrea"). */
  suggestion: string | null;
  /** Newest first. */
  receipts: FoundReceipt[];
};

/** A month of receipts for the Receipts tab. */
export type ReceiptMonth = {
  /** The first day of the month, local. */
  month: Date;
  /** The month's total in dollars (GET /spending/summary). */
  total: string;
  /** Newest first. */
  receipts: ListedReceipt[];
};

/** A budget as "Groceries after this" shows it. */
export type BudgetLine = { name: string; currency: Currency; limit: string; spent: string };

/** Everything a receipt's page shows. */
export type ReceiptPage = {
  receipt: Receipt;
  categories: Category[];
  /** The budget of the receipt's category in the receipt's month, if there is one. */
  budget: BudgetLine | null;
};

/** What saving a receipt sends (POST /receipts/{id}/confirm), every field kept. */
export type ConfirmPayload = {
  shopName: string | null;
  receiptDate: string;
  currency: Currency;
  total: string;
  categoryId: number | null;
  lines: ReceiptLine[];
};

/** A repeating payment as POST /subscriptions/paid takes it (D072): the subscription, from this payment on. */
export type PaidSubscriptionPayload = {
  name: string;
  amount: string;
  currency: Currency;
  repeats: 'weekly' | 'monthly' | 'yearly';
  /** The day of this first payment. */
  firstPayment: string;
  categoryId: number | null;
  /** The receipt's line: what it was, or the name. */
  description: string | null;
};
