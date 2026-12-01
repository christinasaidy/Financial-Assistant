import { Pressable, StyleSheet, View } from 'react-native';

import { inkTint, type ColorName } from '../theme';

import { AppText } from './AppText';
import { MerchantLogo } from './MerchantLogo';
import { DashedLine } from './paper';

export type ReceiptRowProps = {
  /** "18" over "Nov". */
  day: string;
  month: string;
  name: string;
  /** "Groceries · 9 items". */
  sub: string | null;
  /** "$38.40", "450,000 LBP". */
  amount: string;
  /** "≈ $5.03" under a pound amount. */
  approx: string | null;
  /** Search results only (D054): the items that matched, under the subline ("Labneh · 6.20"). */
  matches?: readonly string[];
  /** On the grey background (Home) or on the paper roll (Receipts): their greys and dashes differ in the design. */
  on: 'bg' | 'paper';
  /** The subline in cobalt and medium weight: a subscription due soon (D065). */
  subStrong?: boolean;
  /** Home (D070): the category word at the start of the subline, in its ink ("Groceries" · 9 items). */
  subLead?: string | null;
  subInk?: ColorName;
  /** Home (D070): a 32 px tile with the shop's first letter, in this ink on its light tint, after the date. */
  tileInk?: ColorName;
  /** The catalogue merchant (D078): its logo on a paper tile, in the tile's place; the initial tile if it cannot load. */
  logo?: string | null;
  /** The Receipts tab (D078): keep the tile's space empty when there is no logo, so every shop name lines up. */
  tileSlot?: boolean;
  /** What VoiceOver says a tap does; "Opens the receipt" unless given. */
  hint?: string;
  onPress?: () => void;
  testID?: string;
};

/**
 * A receipt in a list (design/reference/03 and 13): the date block, the shop over "Category · N items", the
 * amount on the right with "≈ $" under pounds. On Home the dashed rule is under each row; on the roll above it.
 */
export function ReceiptRow({
  day,
  month,
  name,
  sub,
  amount,
  approx,
  matches = [],
  on,
  subStrong = false,
  subLead = null,
  subInk = 'ink',
  tileInk,
  logo = null,
  tileSlot = false,
  hint = 'Opens the receipt',
  onPress,
  testID,
}: ReceiptRowProps) {
  const soft = on === 'paper' ? 'inkSoft' : 'inkMuted';
  const subline = [subLead, sub].filter(Boolean).join(' · ') || null;
  // The shop's initial in its ink (Home, D070), or an empty space that keeps names aligned (Receipts tab, D078).
  const initialTile = tileInk ? (
    <View style={[styles.tile, { backgroundColor: inkTint(tileInk) }]} accessibilityElementsHidden importantForAccessibility="no-hide-descendants" testID={testID ? `${testID}-tile` : undefined}>
      <AppText weight={600} size={14} color={tileInk}>
        {initial(name)}
      </AppText>
    </View>
  ) : tileSlot ? (
    <View style={styles.slot} testID={testID ? `${testID}-slot` : undefined} />
  ) : null;
  const row = (
    <View style={[styles.row, tileInk || logo || tileSlot ? styles.withTile : null, on === 'paper' ? styles.paperRow : null, matches.length > 0 ? styles.withMatches : null]}>
      <View style={styles.date}>
        <AppText font="mono" weight={500} size={18} style={styles.day}>
          {day}
        </AppText>
        <AppText cap size={9.5}>
          {month}
        </AppText>
      </View>
      {logo ? (
        <MerchantLogo merchant={logo} size={32} fallback={initialTile} testID={testID ? `${testID}-logo` : undefined} />
      ) : (
        initialTile
      )}
      <View style={styles.middle}>
        <AppText weight={500} size={15} numberOfLines={1}>
          {name}
        </AppText>
        {subline ? (
          <AppText size={12.5} weight={subStrong ? 500 : undefined} color={subStrong ? 'cobalt' : soft} numberOfLines={1}>
            {subLead ? (
              <AppText size={12.5} weight={500} color={subInk}>
                {subLead}
              </AppText>
            ) : null}
            {subLead && sub ? ' · ' : null}
            {sub}
          </AppText>
        ) : null}
        {matches.map((match) => (
          <AppText key={match} size={12.5} numberOfLines={1}>
            {match}
          </AppText>
        ))}
      </View>
      <View style={styles.amount}>
        <AppText font="mono" weight={500} size={15}>
          {amount}
        </AppText>
        {approx ? (
          <AppText font="mono" size={11.5} color={soft}>
            {approx}
          </AppText>
        ) : null}
      </View>
    </View>
  );
  const content =
    on === 'paper' ? (
      <>
        <DashedLine />
        {row}
      </>
    ) : (
      <>
        {row}
        <DashedLine color="dashedBg" />
      </>
    );
  if (!onPress) return <View testID={testID}>{content}</View>;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[name, amount, subline, ...matches].filter(Boolean).join(', ')}
      accessibilityHint={hint}
      onPress={onPress}
      style={({ pressed }) => ({ opacity: pressed ? 0.6 : 1 })}
      testID={testID}
    >
      {content}
    </Pressable>
  );
}

/** The shop's first letter or digit, in capitals ("Spinneys Achrafieh" is S). */
function initial(name: string): string {
  const first = name.match(/[\p{L}\p{N}]/u)?.[0] ?? '·';
  return first.toLocaleUpperCase();
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, minHeight: 58 },
  withTile: { gap: 12 },
  tile: { width: 32, height: 32, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  slot: { width: 32, height: 32 },
  withMatches: { paddingVertical: 10 },
  paperRow: { minHeight: 60 },
  date: { width: 36, alignItems: 'center', gap: 3 },
  day: { lineHeight: 18 },
  middle: { flex: 1, minWidth: 0, gap: 3 },
  amount: { alignItems: 'flex-end', gap: 3 },
});
