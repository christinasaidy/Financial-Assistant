import { colors, type ColorName } from './tokens';

/** The shared categories' inks (D070), by their exact names. */
const SHARED_INKS: Readonly<Record<string, ColorName>> = {
  Groceries: 'inkGroceries',
  Dining: 'inkDining',
  Transport: 'inkTransport',
  Subscriptions: 'inkSubscriptions',
  Utilities: 'inkUtilities',
  Health: 'inkHealth',
  Shopping: 'inkShopping',
  Entertainment: 'inkEntertainment',
  Household: 'inkHousehold',
};

/** The nine inks a user's own category is given one of, in a fixed order. */
export const CATEGORY_INKS: readonly ColorName[] = Object.values(SHARED_INKS);

/**
 * A category's ink (D070): a shared category's own; a user's own category one of the nine, always the same for
 * the same name (whatever its capitals or spaces), so it does not change between screens or months; no
 * category, grey.
 */
export function categoryInk(name: string | null | undefined): ColorName {
  if (!name) return 'inkOther';
  const shared = SHARED_INKS[name];
  if (shared) return shared;
  const key = name.trim().toLowerCase().replace(/\s+/g, ' ');
  let hash = 0;
  for (const char of key) hash = (hash * 31 + (char.codePointAt(0) ?? 0)) >>> 0;
  return CATEGORY_INKS[hash % CATEGORY_INKS.length] ?? 'inkOther';
}

/** An ink as a light tint behind a shop's letter: rgba of its hex at `alpha` (0.13 on Home, D070). */
export function inkTint(ink: ColorName, alpha = 0.13): string {
  const hex = colors[ink].replace('#', '');
  const [r, g, b] = [0, 2, 4].map((at) => Number.parseInt(hex.slice(at, at + 2), 16));
  return `rgba(${r},${g},${b},${alpha})`;
}
