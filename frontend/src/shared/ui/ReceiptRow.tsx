import { Pressable, StyleSheet, View } from 'react-native';

import { AppText } from './AppText';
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
  /** What VoiceOver says a tap does; "Opens the receipt" unless given. */
  hint?: string;
  onPress?: () => void;
  testID?: string;
};

/**
 * A receipt in a list (design/reference/03 and 13): the date block, the shop over "Category · N items", the
 * amount on the right with "≈ $" under pounds. On Home the dashed rule is under each row; on the roll above it.
 */
export function ReceiptRow({ day, month, name, sub, amount, approx, matches = [], on, subStrong = false, hint = 'Opens the receipt', onPress, testID }: ReceiptRowProps) {
  const soft = on === 'paper' ? 'inkSoft' : 'inkMuted';
  const row = (
    <View style={[styles.row, on === 'paper' ? styles.paperRow : null, matches.length > 0 ? styles.withMatches : null]}>
      <View style={styles.date}>
        <AppText font="mono" weight={500} size={18} style={styles.day}>
          {day}
        </AppText>
        <AppText cap size={9.5}>
          {month}
        </AppText>
      </View>
      <View style={styles.middle}>
        <AppText weight={500} size={15} numberOfLines={1}>
          {name}
        </AppText>
        {sub ? (
          <AppText size={12.5} weight={subStrong ? 500 : undefined} color={subStrong ? 'cobalt' : soft} numberOfLines={1}>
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
      accessibilityLabel={[name, amount, sub, ...matches].filter(Boolean).join(', ')}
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
  withMatches: { paddingVertical: 10 },
  paperRow: { minHeight: 60 },
  date: { width: 36, alignItems: 'center', gap: 3 },
  day: { lineHeight: 18 },
  middle: { flex: 1, minWidth: 0, gap: 3 },
  amount: { alignItems: 'flex-end', gap: 3 },
});
