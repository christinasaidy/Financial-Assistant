import { useState, type ReactNode } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { colors } from '../theme';
import { AppText } from './AppText';

/** logo.dev's publishable key (D078): made to ship in an app; without it no logo is fetched and the fallback shows. */
function token(): string {
  return process.env.EXPO_PUBLIC_LOGO_DEV_TOKEN ?? '';
}

/**
 * A merchant's logo from logo.dev, by the catalogue name the backend matched (D078): a PNG (so a logo keeps its own
 * transparency) at twice the drawn size for sharp screens, and `fallback=404` so a name logo.dev has no logo for
 * fails instead of showing a made-up monogram.
 */
export function logoAddress(merchant: string, drawn: number): string {
  const size = Math.round(drawn);
  return `https://img.logo.dev/name/${encodeURIComponent(merchant)}?token=${encodeURIComponent(token())}&format=png&size=${size}&retina=true&fallback=404`;
}

type Props = {
  /** The catalogue merchant (`merchant` on a receipt or subscription). */
  merchant: string;
  /** The tile's side: 32 in rows, 40 beside a receipt's shop name. */
  size?: number;
  /** What shows when there is no key or the logo cannot load: the initial tile, an empty space, or nothing. */
  fallback?: ReactNode;
  testID?: string;
};

/**
 * The merchant's logo on a paper tile (D078): the clean paper colour, a hairline edge, corners like the initial tile,
 * and the logo inside with a margin, so a wide logo and a square one both fit and every row keeps the same shape.
 * Decorative: VoiceOver reads the shop's name beside it.
 */
export function MerchantLogo({ merchant, size = 32, fallback = null, testID }: Props) {
  const [failed, setFailed] = useState(false);
  if (!token() || failed) return <>{fallback}</>;
  const inner = Math.round(size * 0.7);
  return (
    <View
      style={[styles.tile, { width: size, height: size, borderRadius: size / 4 }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      testID={testID}
    >
      <Image
        source={{ uri: logoAddress(merchant, inner) }}
        style={{ width: inner, height: inner }}
        resizeMode="contain"
        onError={() => setFailed(true)}
        accessibilityIgnoresInvertColors
        testID={testID ? `${testID}-image` : undefined}
      />
    </View>
  );
}

/** The shop's first letter or digit, in capitals ("Spinneys Achrafieh" is S). */
export function initial(name: string): string {
  const first = name.match(/[\p{L}\p{N}]/u)?.[0] ?? '·';
  return first.toLocaleUpperCase();
}

type ShopTileProps = {
  /** The shop's name as shown beside the tile; its first letter is the fallback. */
  name: string;
  /** The catalogue merchant, or null when the shop is not in the catalogue. */
  merchant: string | null | undefined;
  /** 32 in rows, 40 beside a receipt's or subscription's name. */
  size?: number;
  /** `${testID}-logo` on the logo's tile, `${testID}-tile` on the letter's. */
  testID?: string;
};

/**
 * A shop's tile (D078, look B): the merchant's logo on the paper tile, or, when the shop is not in the catalogue or
 * its logo cannot load, the shop's first letter in grey on the same paper tile, so every shop has a tile of one kind.
 */
export function ShopTile({ name, merchant, size = 32, testID }: ShopTileProps) {
  const letter = (
    <View
      style={[styles.tile, { width: size, height: size, borderRadius: size / 4 }]}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      testID={testID ? `${testID}-tile` : undefined}
    >
      <AppText weight={600} size={size > 32 ? 18 : 14} color="capLabel">
        {initial(name)}
      </AppText>
    </View>
  );
  if (!merchant) return letter;
  return <MerchantLogo merchant={merchant} size={size} fallback={letter} testID={testID ? `${testID}-logo` : undefined} />;
}

const styles = StyleSheet.create({
  tile: {
    backgroundColor: colors.paperClean,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.chipBorder,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
});
