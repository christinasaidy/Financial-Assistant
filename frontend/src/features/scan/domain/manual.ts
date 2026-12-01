/**
 * A receipt added by hand (D069): a Bolt or Uber ride has no paper receipt, so the user types the shop, the date, the
 * amount and a category, and what it was. It is saved as a confirmed receipt with one line. Plain TypeScript.
 */
import type { Category, ConfirmPayload, Currency, PaidSubscriptionPayload, ReceiptSummary } from '@/features/receipts/domain';

import { displayDate, parseDate, tooPrecise } from './scan';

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
  const words = shopName.toLowerCase().split(/[^\p{L}\p{N}]+/u);
  return words.some((word) => RIDE_WORDS.includes(word)) && !words.some((word) => DELIVERY_WORDS.includes(word));
}

/** A shop's name for comparing: lower case, no spaces ("Bolt " and "bolt" and "BO LT" are the same shop). */
function shopKey(shopName: string): string {
  return shopName.toLowerCase().replace(/\s+/g, '');
}

/** Where the category guess came from: an earlier receipt from the same shop, or the shop being a ride app or taxi. */
export type CategoryGuess = { categoryId: number; source: 'history' | 'ride' };

/**
 * The category to pre-select for a shop: the one of the user's latest confirmed receipt from the same shop, else
 * Transport for a ride app or taxi, else nothing (the user must choose). A category that no longer exists is never
 * guessed.
 */
export function guessCategory(shopName: string, receipts: readonly ReceiptSummary[], categories: readonly Category[]): CategoryGuess | null {
  const key = shopKey(shopName);
  if (!key) return null;
  const exists = (id: number | null): id is number => id !== null && categories.some((category) => category.id === id);
  const earlier = receipts
    .filter((receipt) => receipt.status === 'confirmed' && receipt.shopName !== null && shopKey(receipt.shopName) === key && exists(receipt.categoryId))
    .sort((a, b) => (b.receiptDate ?? '').localeCompare(a.receiptDate ?? '') || b.createdAt.localeCompare(a.createdAt) || b.id - a.id)[0];
  if (earlier) return { categoryId: earlier.categoryId as number, source: 'history' };
  if (isRideShop(shopName)) {
    const transport = categories.find((category) => category.name.toLowerCase() === RIDE_CATEGORY.toLowerCase());
    if (transport) return { categoryId: transport.id, source: 'ride' };
  }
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
  /** "What was it?", optional. */
  what: string;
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
    what: '',
    repeats: 'once',
  };
}

export type ManualProblems = { shop?: string; date?: string; amount?: string; category?: string };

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
  return problems;
}

/**
 * The checked form as the backend saves it: one item. Its description is what the user said it was, or the shop's
 * name when they said nothing; it has no item name, so the backend gives it the user's own spelling of the same
 * name ("Ride" becomes "ride" when they already have "ride").
 */
export function manualPayload(draft: ManualDraft): ConfirmPayload {
  const shopName = draft.shopName.trim();
  const amount = draft.amount.replace(/,/g, '').trim();
  return {
    shopName,
    receiptDate: parseDate(draft.date) as string,
    currency: draft.currency,
    total: amount,
    categoryId: draft.categoryId,
    lines: [
      {
        id: null,
        description: draft.what.trim() || shopName,
        lineTotal: amount,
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
      },
    ],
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
    description: draft.what.trim() || null,
  };
}
