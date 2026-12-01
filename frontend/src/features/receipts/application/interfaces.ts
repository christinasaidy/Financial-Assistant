import type { BudgetLine, Category, ConfirmPayload, PhotoSource, Receipt, ReceiptLine, ReceiptSummary } from '../domain';

/** A receipt as GET /receipts/search sends it, before its category is named. */
export type SearchHit = ReceiptSummary & { itemCount: number; matchedLines: ReceiptLine[]; amount: string };

export type SearchPage = { query: string; count: number; spentUsd: string; suggestion: string | null; hits: SearchHit[] };

/**
 * The port of the Receipts feature: what ReceiptsService needs from the backend. The data layer implements it
 * (apiReceiptsRepository.ts); tests use a fake. Implementations throw ReceiptsError.
 *
 * `month` is the API's month format, "2026-11".
 */
export interface ReceiptsRepository {
  /** All the user's receipts, without their items. */
  receipts(): Promise<ReceiptSummary[]>;
  /** One receipt with its items and review flags. */
  receipt(id: number): Promise<Receipt>;
  categories(): Promise<Category[]>;
  /** The month's total in dollars and today's LBP per USD. */
  monthTotal(month: string): Promise<{ total: string; lbpPerUsd: string }>;
  /** The month's budgets, by category id. */
  budgets(month: string): Promise<Map<number, BudgetLine>>;
  /** The confirmed receipts matching `query` in every month: shop, category and items (D054). */
  search(query: string): Promise<SearchPage>;
  /** Saves the receipt's values (also corrects a confirmed receipt). */
  confirm(id: number, payload: ConfirmPayload): Promise<Receipt>;
  /** Where the receipt's photo loads from (only for a receipt with `hasPhoto`). */
  photo(id: number): Promise<PhotoSource>;
  /** Deletes the receipt and its photo (D074); it comes off the month's totals and budgets. */
  remove(id: number): Promise<void>;
}
