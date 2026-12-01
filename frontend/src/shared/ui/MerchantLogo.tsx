import { useState, type ReactNode } from 'react';
import { Image, StyleSheet, View } from 'react-native';

import { colors } from '../theme';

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
