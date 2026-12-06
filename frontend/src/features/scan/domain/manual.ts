/**
 * A receipt added by hand (D069): a Bolt or Uber ride has no paper receipt, so the user types the shop, the date, the
 * amount and a category, and, if they want, its items with their prices (D080). It is saved as a confirmed receipt:
 * with the items typed, or one line named after the shop. Plain TypeScript.
 */
import type { Category, ConfirmPayload, Currency, PaidSubscriptionPayload, ReceiptSummary } from '@/features/receipts/domain';

import { displayDate, parseDate, tooPrecise } from './scan';

/** One item typed on the form (D080): its name and its price, in the form's currency. */
export type ManualItem = { name: string; price: string };

/**
 * The words that make a shop a ride app or a taxi: Bolt, Uber, Careem, "taxi", and "service", which is what the
 * Lebanese shared taxi is called. Matched as whole words, ignoring case, so "Bolt" and "Uber ride" count and
 * "Boltz" does not. The list is kept short on purpose.
 */
export const RIDE_WORDS: readonly string[] = ['bolt', 'uber', 'careem', 'taxi', 'service'];

/** The category a ride app or taxi is filed under; it is a shared category every user has. */
export const RIDE_CATEGORY = 'Transport';

/** Words that make a ride app's name a delivery service instead ("Bolt Food", "Uber Eats"): not a ride. */
export const DELIVERY_WORDS: readonly string[] = ['food', 'eats', 'delivery'];

/** Whether the shop's name has one of RIDE_WORDS in it, and none of DELIVERY_WORDS. */
export function isRideShop(shopName: string): boolean {
  const words = shopWords(shopName);
  return words.some((word) => RIDE_WORDS.includes(word)) && !words.some((word) => DELIVERY_WORDS.includes(word));
}

/** A shop's name for comparing: lower case, no spaces ("Bolt " and "bolt" and "BO LT" are the same shop). */
function shopKey(shopName: string): string {
  return shopName.toLowerCase().replace(/\s+/g, '');
}

/** A shop name's words, lower case, without punctuation: "Jnah - Dunkin" is ["jnah", "dunkin"]. */
function shopWords(shopName: string): string[] {
  return shopName
    .toLowerCase()
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

/** Whether the words of `part` appear in `words` as a run of whole words, in order. */
function hasRun(words: readonly string[], part: readonly string[]): boolean {
  return part.length > 0 && words.some((_, start) => part.every((word, index) => words[start + index] === word));
}

/**
 * Whether two spellings name the same shop (D087): one name is the other with words added, as a branch ("Spinneys"
 * and "Spinneys Achrafieh", "Dunkin" and "Jnah - Dunkin"). Whole words only, so "Sp" names nothing. Not when the
 * added words make it a delivery service: "Uber Eats" is not "Uber".
 */
function sameShop(typed: string, earlier: string): boolean {
  const a = shopWords(typed);
  const b = shopWords(earlier);
  const [short, long] = a.length <= b.length ? [a, b] : [b, a];
  if (short.length === long.length || !hasRun(long, short)) return false;
  return !long.some((word) => !short.includes(word) && DELIVERY_WORDS.includes(word));
}

/** Where the category guess came from: an earlier receipt from the same shop, or the shop being a ride app or taxi. */
export type CategoryGuess = { categoryId: number; source: 'history' | 'ride' };

/**
 * The category to pre-select for a shop: the one of the user's latest confirmed receipt from the same shop, else
 * Transport for a ride app or taxi, else the latest receipt from the shop spelled with words more or fewer
 * ("Spinneys" for "Spinneys Achrafieh", D087), else nothing (the user must choose). The ride rule comes before that
 * looser match, so "Uber" never takes the category of an "Uber Eats" order. A category that no longer exists is never
 * guessed.
 */
export function guessCategory(shopName: string, receipts: readonly ReceiptSummary[], categories: readonly Category[]): CategoryGuess | null {
  const key = shopKey(shopName);
  if (!key) return null;
  const exists = (id: number | null): id is number => id !== null && categories.some((category) => category.id === id);
  // The user's filed receipts, latest first.
  const filed = receipts
    .filter((receipt): receipt is ReceiptSummary & { shopName: string } => receipt.status === 'confirmed' && receipt.shopName !== null && exists(receipt.categoryId))
    .sort((a, b) => (b.receiptDate ?? '').localeCompare(a.receiptDate ?? '') || b.createdAt.localeCompare(a.createdAt) || b.id - a.id);
  const earlier = filed.find((receipt) => shopKey(receipt.shopName) === key);
  if (earlier) return { categoryId: earlier.categoryId as number, source: 'history' };
  if (isRideShop(shopName)) {
    const transport = categories.find((category) => category.name.toLowerCase() === RIDE_CATEGORY.toLowerCase());
    if (transport) return { categoryId: transport.id, source: 'ride' };
  }
  const branch = filed.find((receipt) => sameShop(shopName, receipt.shopName));
  if (branch) return { categoryId: branch.categoryId as number, source: 'history' };
  return null;
}

/** How often it is paid (D072): just this once, or a subscription from today's payment on. */
export type ManualRepeats = 'once' | 'weekly' | 'monthly' | 'yearly';

/** The form's REPEATS row (D072), in order. */
export const REPEATS_CHOICES: readonly { value: ManualRepeats; label: string }[] = [
  { value: 'once', label: 'Just once' },
  { value: 'weekly', label: 'Every week' },
  { value: 'monthly', label: 'Every month' },
  { value: 'yearly', label: 'Every year' },
];

/** The shared category a repeating payment is guessed into when nothing else is known (D065). */
export const REPEATING_CATEGORY = 'Subscriptions';

/** What the form holds, as typed. */
export type ManualDraft = {
  shopName: string;
  /** "18/11/2026". */
  date: string;
  currency: Currency;
  amount: string;
  categoryId: number | null;
  /** The items, optional (D080); a row left blank is ignored. Not asked for a payment that repeats. */
  items: ManualItem[];
  /** Just once, or a subscription from this payment on (D072). */
  repeats: ManualRepeats;
};

/** The form as it opens: today's date, dollars, nothing else. */
export function emptyManualDraft(today: Date): ManualDraft {
  const two = (value: number) => String(value).padStart(2, '0');
  return {
    shopName: '',
    date: displayDate(`${today.getFullYear()}-${two(today.getMonth() + 1)}-${two(today.getDate())}`),
    currency: 'USD',
    amount: '',
    categoryId: null,
    items: [],
    repeats: 'once',
  };
}

export type ManualProblems = {
  shop?: string;
  date?: string;
  amount?: string;
  category?: string;
  /** An item's problem, by its row (D080). */
  items?: Record<number, string>;
};

/** Whether a row was left completely blank: it is ignored rather than refused. */
function blank(item: ManualItem): boolean {
  return !item.name.trim() && !item.price.trim();
}

/** A positive amount, "4.50" or "1,200". */
function amountOf(value: string): number | null {
  const cleaned = value.replace(/,/g, '').trim();
  if (!/^\d+(\.\d+)?$/.test(cleaned)) return null;
  const parsed = Number.parseFloat(cleaned);
  return parsed > 0 ? parsed : null;
}

/** The items the form saves: the rows that are not blank, for a payment made once (a repeating one has none). */
export function filledItems(draft: ManualDraft): ManualItem[] {
  return draft.repeats === 'once' ? draft.items.filter((item) => !blank(item)) : [];
}

/** An item's problem: a name, and a positive price the currency allows. */
export function itemProblem(item: ManualItem, currency: Currency): string | null {
  if (!item.name.trim()) return 'Enter the item’s name.';
  if (amountOf(item.price) === null) return 'Enter the price, like 2.50.';
  return tooPrecise(item.price.replace(/,/g, '').trim(), currency);
}

/** The items' prices added up, or null when there is no item with a price. */
export function itemsTotal(draft: ManualDraft): number | null {
  const prices = filledItems(draft)
    .map((item) => amountOf(item.price))
    .filter((price): price is number => price !== null);
  return prices.length ? prices.reduce((sum, price) => sum + price, 0) : null;
}

/**
 * "Items add up to the amount", or a warning that never stops Save, as on Review (D051, D080); nothing to say
 * without items or before an amount is typed.
 */
export function itemsAddUp(draft: ManualDraft): boolean | null {
  const total = itemsTotal(draft);
  const amount = amountOf(draft.amount);
  if (total === null || amount === null) return null;
  return Math.abs(total - amount) < (draft.currency === 'USD' ? 0.005 : 0.5);
}

/**
 * What must be fixed before saving: a shop, a real date, a positive amount the currency allows, and a category.
 * Something that repeats is added once it is paid, so its date is today or before (D072).
 */
export function checkManual(draft: ManualDraft, today: Date = new Date()): ManualProblems {
  const problems: ManualProblems = {};
  if (!draft.shopName.trim()) problems.shop = 'Enter the shop.';
  const date = parseDate(draft.date);
  if (date === null) problems.date = 'Enter the date like 18/11/2026.';
  else if (draft.repeats !== 'once' && date > isoDay(today)) problems.date = 'Add a payment that repeats on the day you pay it.';
  const cleaned = draft.amount.replace(/,/g, '').trim();
  if (!/^\d+(\.\d+)?$/.test(cleaned) || Number.parseFloat(cleaned) <= 0) problems.amount = 'Enter the amount.';
  else {
    const precise = tooPrecise(cleaned, draft.currency);
    if (precise) problems.amount = precise;
  }
  if (draft.categoryId === null) problems.category = 'Choose a category.';
  const items: Record<number, string> = {};
  if (draft.repeats === 'once') {
    draft.items.forEach((item, index) => {
      const problem = blank(item) ? null : itemProblem(item, draft.currency);
      if (problem) items[index] = problem;
    });
  }
  if (Object.keys(items).length) problems.items = items;
  return problems;
}

/** A line as the backend saves it: no item name, so the backend gives it the user's own spelling of the same name. */
function line(description: string, lineTotal: string): ConfirmPayload['lines'][number] {
  return {
    id: null,
    description,
    lineTotal,
    quantity: '1',
    unitPrice: null,
    normalizedName: null,
    sizeAmount: null,
    sizeUnit: null,
    categoryId: null,
    brand: null,
    kind: null,
    searchWords: [],
    printedLatin: null,
  };
}

/**
 * The checked form as the backend saves it: the items typed, each with its price (D080), or, with none, one item
 * named after the shop with the whole amount. Lines have no item name, so the backend gives each the user's own
 * spelling of the same name ("Ride" becomes "ride" when they already have "ride"). The amount is the receipt's total
 * even when the items add up to something else, as on Review.
 */
export function manualPayload(draft: ManualDraft): ConfirmPayload {
  const shopName = draft.shopName.trim();
  const amount = draft.amount.replace(/,/g, '').trim();
  const items = filledItems(draft);
  return {
    shopName,
    receiptDate: parseDate(draft.date) as string,
    currency: draft.currency,
    total: amount,
    categoryId: draft.categoryId,
    lines: items.length ? items.map((item) => line(item.name.trim(), item.price.replace(/,/g, '').trim())) : [line(shopName, amount)],
  };
}

function isoDay(day: Date): string {
  const two = (value: number) => String(value).padStart(2, '0');
  return `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())}`;
}

/** The checked form as a repeating payment (D072); null when it is paid just once. A reminder 2 days before, as the subscription form's default. */
export function paidSubscriptionPayload(draft: ManualDraft): PaidSubscriptionPayload | null {
  if (draft.repeats === 'once') return null;
  return {
    name: draft.shopName.trim(),
    amount: draft.amount.replace(/,/g, '').trim(),
    currency: draft.currency,
    repeats: draft.repeats,
    firstPayment: parseDate(draft.date) as string,
    categoryId: draft.categoryId,
    description: null, // the payment is named after the subscription, as each later one is
  };
}
