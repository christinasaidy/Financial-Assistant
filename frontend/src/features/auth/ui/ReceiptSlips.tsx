import { StyleSheet, View } from 'react-native';

import type { ColorName } from '@/shared/theme';
import { AppText, PaperSheet, ShopTile, tears } from '@/shared/ui';

type Slip = {
  left: number;
  top: number;
  width: number;
  rotate: string;
  /** The shop ("Spinneys"), with its letter tile; or a budget ("Groceries"), written in its ink, no tile. */
  title: string;
  tile: boolean;
  titleColor: ColorName;
  /** The category word in its ink, as on Home's rows, or "Over budget" in red. */
  sub: string;
  subColor: ColorName;
  amount: string;
  amountSize: number;
  /** Where the crease tiling starts on this slip, so the four do not look alike. */
  crease: { x: number; y: number };
};

/** The four slips of the design canvas's S1 (D089), with their places, angles and sample receipts. */
const slips: readonly Slip[] = [
  { left: 14, top: 90, width: 150, rotate: '-9deg', title: 'Spinneys', tile: true, titleColor: 'ink', sub: 'Groceries', subColor: 'inkGroceries', amount: '$38.40', amountSize: 17, crease: { x: 0.5, y: 0.5 } },
  { left: 150, top: 58, width: 176, rotate: '6deg', title: 'Zaatar w Zeit', tile: true, titleColor: 'ink', sub: 'Dining', subColor: 'inkDining', amount: '450,000 LBP', amountSize: 16, crease: { x: 0.4, y: 0.2 } },
  { left: 240, top: 154, width: 136, rotate: '-4deg', title: 'Bolt', tile: true, titleColor: 'ink', sub: 'Over budget', subColor: 'redText', amount: '$63 / $60', amountSize: 17, crease: { x: 0.7, y: 0.5 } },
  { left: 60, top: 184, width: 150, rotate: '11deg', title: 'Groceries', tile: false, titleColor: 'inkGroceries', sub: 'November', subColor: 'inkSoft', amount: '$186.40', amountSize: 17, crease: { x: 0.1, y: 0.8 } },
];

/**
 * The crumpled receipt slips scattered above the sign-in form, drawn with Home's pieces (D089): the shop's letter
 * tile and name, the category word in its ink (D070), the amount in mono. `paper` with the heavier crease (0.69,
 * 360 px tiles) and a 10 × 5 torn edge, at −9°, 6°, −4° and 11°. Decoration only, so VoiceOver skips them.
 */
export function ReceiptSlips({ top }: { top: number }) {
  return (
    <View style={StyleSheet.absoluteFill} accessibilityElementsHidden importantForAccessibility="no-hide-descendants" pointerEvents="none">
      {slips.map((slip) => (
        <PaperSheet
          key={slip.title}
          crease={0.69}
          creaseTileWidth={360}
          creasePosition={slip.crease}
          tear={tears.slip}
          shadow={styles.shadow}
          outerStyle={[styles.place, { left: slip.left, top: slip.top + top, width: slip.width, transform: [{ rotate: slip.rotate }] }]}
          style={styles.slip}
          testID="receipt-slip"
        >
          <View style={styles.head}>
            {slip.tile ? <ShopTile name={slip.title} merchant={null} size={26} /> : null}
            <AppText weight={600} size={13} color={slip.titleColor} numberOfLines={1} style={styles.title}>
              {slip.title}
            </AppText>
          </View>
          <AppText weight={500} size={12} color={slip.subColor} numberOfLines={1}>
            {slip.sub}
          </AppText>
          <AppText font="mono" weight={600} size={slip.amountSize} numberOfLines={1} style={styles.amount}>
            {slip.amount}
          </AppText>
        </PaperSheet>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  place: { position: 'absolute' },
  shadow: {
    shadowColor: 'rgb(30,30,35)',
    shadowOpacity: 0.22,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 6 },
  },
  slip: { paddingTop: 12, paddingHorizontal: 12, paddingBottom: 16, gap: 5 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { flexShrink: 1 },
  amount: { marginTop: 6 },
});
