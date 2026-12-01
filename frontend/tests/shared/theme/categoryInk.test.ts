/**
 * The category inks (D070): every shared category has its own, a user's own category one of the same nine.
 */
import { CATEGORY_INKS, categoryInk, colors, inkTint } from '@/shared/theme';

describe('category inks', () => {
  it('gives each shared category its ink, and Transport the cobalt', () => {
    expect(categoryInk('Groceries')).toBe('inkGroceries');
    expect(categoryInk('Dining')).toBe('inkDining');
    expect(categoryInk('Subscriptions')).toBe('inkSubscriptions');
    expect(colors[categoryInk('Transport')]).toBe(colors.cobalt);
    expect(new Set(CATEGORY_INKS).size).toBe(9);
  });

  it('gives a user’s own category one of the nine, the same one whatever its capitals or spaces', () => {
    const ink = categoryInk('Streaming platforms');
    expect(CATEGORY_INKS).toContain(ink);
    expect(categoryInk('  streaming   PLATFORMS ')).toBe(ink);
  });

  it('is grey for spending with no category', () => {
    expect(categoryInk(null)).toBe('inkOther');
    expect(categoryInk('')).toBe('inkOther');
  });

  it('never uses the over-budget red', () => {
    for (const ink of CATEGORY_INKS) expect(colors[ink]).not.toBe(colors.red);
  });

  it('makes the tile tint from the ink', () => {
    expect(inkTint('inkGroceries')).toBe('rgba(29,107,63,0.13)');
  });
});
