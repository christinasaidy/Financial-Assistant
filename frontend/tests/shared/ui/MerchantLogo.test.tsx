/**
 * Merchant logos from logo.dev (D078): the address asked for, the paper tile, and the fallbacks.
 */
import { fireEvent, render, screen } from '@testing-library/react-native';
import { StyleSheet, Text } from 'react-native';

import { colors } from '@/shared/theme';
import { MerchantLogo, ReceiptRow, logoAddress } from '@/shared/ui';

const KEY = 'pk_test_key';

beforeEach(() => {
  process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN = KEY;
});

afterEach(() => {
  delete process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN;
});

function image(testID: string) {
  return screen.getByTestId(`${testID}-image`, { includeHiddenElements: true });
}

describe('a merchant logo', () => {
  it('asks logo.dev by the catalogue name, as a PNG at twice the size, with no made-up monogram', () => {
    // An apostrophe is fine in a URL path, so encodeURIComponent leaves it.
    expect(logoAddress("McDonald's", 22)).toBe("https://img.logo.dev/name/McDonald's?token=pk_test_key&format=png&size=22&retina=true&fallback=404");
    expect(logoAddress('Pull&Bear', 22)).toContain('/name/Pull%26Bear?');
  });

  it('sits on a paper tile with a hairline edge, the logo inside with a margin', async () => {
    await render(<MerchantLogo merchant="Spinneys Lebanon" size={32} testID="logo" />);
    const tile = StyleSheet.flatten(screen.getByTestId('logo', { includeHiddenElements: true }).props.style);
    expect(tile).toMatchObject({ width: 32, height: 32, backgroundColor: colors.paperClean, borderColor: colors.chipBorder });
    expect(StyleSheet.flatten(image('logo').props.style)).toMatchObject({ width: 22, height: 22 });
    expect(image('logo').props.source.uri).toBe(logoAddress('Spinneys Lebanon', 22));
  });

  it('shows the fallback when the logo cannot load', async () => {
    await render(<MerchantLogo merchant="Barbar" fallback={<Text>B tile</Text>} testID="logo" />);
    await fireEvent(image('logo'), 'error');
    expect(screen.getByText('B tile')).toBeTruthy();
    expect(screen.queryByTestId('logo', { includeHiddenElements: true })).toBeNull();
  });

  it('asks for nothing without the key', async () => {
    delete process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN;
    await render(<MerchantLogo merchant="Barbar" fallback={<Text>B tile</Text>} />);
    expect(screen.getByText('B tile')).toBeTruthy();
  });
});

describe('a receipt row with a logo', () => {
  const row = { day: '18', month: 'Nov', name: 'Spinneys Achrafieh', sub: '9 items', amount: '$38.40', approx: null, on: 'bg' as const, testID: 'row' };

  it('shows the logo in the tile’s place, and the initial tile if it fails (Home)', async () => {
    await render(<ReceiptRow {...row} tileInk="inkGroceries" logo="Spinneys Lebanon" />);
    expect(screen.getByTestId('row-logo', { includeHiddenElements: true })).toBeTruthy();
    await fireEvent(image('row-logo'), 'error');
    expect(screen.getByTestId('row-tile', { includeHiddenElements: true })).toBeTruthy();
  });

  it('leaves no space on the Receipts tab when there is no logo', async () => {
    await render(<ReceiptRow {...row} on="paper" logo={null} />);
    expect(screen.queryByTestId('row-logo', { includeHiddenElements: true })).toBeNull();
    expect(screen.queryByTestId('row-tile', { includeHiddenElements: true })).toBeNull();
  });
});
