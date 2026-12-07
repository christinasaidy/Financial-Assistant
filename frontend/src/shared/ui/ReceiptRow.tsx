import { Pressable, StyleSheet, View } from 'react-native';

import { type ColorName } from '../theme';

import { AppText } from './AppText';
import { ShopTile } from './MerchantLogo';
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
  /** Home and the Receipts tab (D078, look B): a 32 px shop tile after the date, the logo or the first letter. */
  tile?: boolean;
  /** The catalogue merchant (D078): its logo on the tile; the first letter when null or when it cannot load. */
  logo?: string | null;
  /** What VoiceOver says a tap does; "Opens the receipt" unless given. */
  hint?: string;
  /** On paper, the dashed rule above the row; the first row of a ruled list leaves it out (D088). */
  ruleAbove?: boolean;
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
  tile = false,
  logo = null,
  hint = 'Opens the receipt',
  ruleAbove = true,
  onPress,
  testID,
}: ReceiptRowProps) {
  const soft = on === 'paper' ? 'inkSoft' : 'inkMuted';
  const subline = [subLead, sub].filter(Boolean).join(' · ') || null;
  const row = (
    <View style={[styles.row, tile ? styles.withTile : null, on === 'paper' ? styles.paperRow : null, matches.length > 0 ? styles.withMatches : null]}>
      <View style={styles.date}>
        <AppText font="mono" weight={500} size={18} style={styles.day}>
          {day}
        </AppText>
        <AppText cap size={9.5}>
          {month}
        </AppText>
      </View>
      {tile ? <ShopTile name={name} merchant={logo} size={32} testID={testID} /> : null}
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
        {ruleAbove ? <DashedLine /> : null}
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

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, minHeight: 58 },
  withTile: { gap: 12 },
  withMatches: { paddingVertical: 10 },
  paperRow: { minHeight: 60 },
  date: { width: 36, alignItems: 'center', gap: 3 },
  day: { lineHeight: 18 },
  middle: { flex: 1, minWidth: 0, gap: 3 },
  amount: { alignItems: 'flex-end', gap: 3 },
});
