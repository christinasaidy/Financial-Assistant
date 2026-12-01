import { Pressable, StyleSheet, View } from 'react-native';

import { categoryInk, colors, radius, touchTarget } from '@/shared/theme';
import { formatUsd } from '@/shared/format/money';
import { AppText, LineIcon, PaperSheet } from '@/shared/ui';

import { barWidthPercent, isOver, withinLimitPercent, type Budget, type SheetPart, type SheetSummary } from '../domain';
import { daysLeftLabel, leftAcross, monthLabel, perDayLine, remainderLine, roundDollars, spentOfLimit } from './budgetsText';

/** The budgets' sheets have a slightly softer shadow than Home's invoice (design/reference/06: .sh). */
const SHEET_SHADOW = {
  shadowColor: 'rgb(40,35,25)',
  shadowOpacity: 0.12,
  shadowRadius: 12,
  shadowOffset: { width: 0, height: 8 },
} as const;

/** A budget's bar (D073): its category's ink, and over the limit the ink for the limit's share then red (D071). */
export function BudgetBar({ budget, testID }: { budget: Budget; testID?: string }) {
  const over = isOver(budget);
  const width = over ? withinLimitPercent(budget) : barWidthPercent(budget.spent, budget.limit);
  return (
    <View style={[styles.track, styles.row]}>
      <View style={[styles.fill, { width: `${width}%`, backgroundColor: colors[categoryInk(budget.name)] }]} testID={testID} />
      {over ? <View style={[styles.fill, styles.overFill]} testID={testID ? `${testID}-over` : undefined} /> : null}
    </View>
  );
}

/** The budget sheet's bar (D073): each budget's spending in its ink, the rest empty. */
function SheetBar({ parts }: { parts: SheetPart[] }) {
  return (
    <View style={[styles.track, styles.row, styles.gapped]} testID="budget-sheet-bar">
      {parts.map((part) => (
        <View
          key={part.categoryId}
          style={[styles.fill, { width: `${part.percent}%`, backgroundColor: colors[categoryInk(part.name)] }]}
          testID={`budget-sheet-part-${part.categoryId}`}
        />
      ))}
    </View>
  );
}

/**
 * The budget sheet (screen 06): BUDGET SHEET · NOV 2026 and the days left, the dollars spent "of $390
 * budgeted", a 4 px bar of each budget's spending in its ink (D073), and what is left across the budgets with
 * the percentage. With no budgets, a blank sheet with a grey $0.00 and one sentence (D046).
 */
export function SummarySheet({ month, summary, parts, days }: { month: Date; summary: SheetSummary; parts: SheetPart[]; days: number | null }) {
  const blank = summary.count === 0;
  return (
    <PaperSheet on="bg" shadow={SHEET_SHADOW} outerStyle={styles.summaryPlace} style={styles.summary} testID="budget-sheet">
      <View style={styles.between}>
        <AppText cap color="cobalt">
          Budget sheet · {monthLabel(month)}
        </AppText>
        <AppText cap>{daysLeftLabel(days)}</AppText>
      </View>
      <View style={styles.totalRow}>
        <AppText font="mono" weight={500} size={40} tracking={-0.04} color={blank ? 'zeroAmount' : 'ink'} style={styles.total} testID="budget-sheet-spent">
          {formatUsd(summary.spent)}
        </AppText>
        {blank ? null : (
          <AppText size={14} color="noteText">
            of {roundDollars(summary.budgeted)} budgeted
          </AppText>
        )}
      </View>
      {blank ? (
        <AppText size={13} color="inkSoft" style={styles.blankLine}>
          No budgets yet. Set a monthly limit for a category.
        </AppText>
      ) : (
        <>
          <View style={styles.summaryBar}>
            <SheetBar parts={parts} />
          </View>
          <View style={[styles.between, styles.summaryFoot]}>
            <AppText size={12.5} color="noteText">
              {leftAcross(summary)}
            </AppText>
            <AppText font="mono" size={12.5} color="noteText">
              {summary.percent}%
            </AppText>
          </View>
        </>
      )}
    </PaperSheet>
  );
}

/**
 * One creased slip per budget (screen 06): the category's ink square and name, spent / limit and a pencil that
 * edits it, a 4 px bar in the ink, what is left and the pace (D073). Tapping the slip opens the budget's page.
 */
export function BudgetSlip({ budget, days, onPress, onEdit }: { budget: Budget; days: number | null; onPress: () => void; onEdit: () => void }) {
  const over = isOver(budget);
  const amounts = spentOfLimit(budget);
  const rest = remainderLine(budget);
  const pace = perDayLine(budget, days);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${budget.name}, ${amounts.spent} of ${amounts.limit}, ${rest.text}`}
      accessibilityHint="Opens the budget and what was bought in it"
      onPress={onPress}
      style={({ pressed }) => ({ opacity: pressed ? 0.85 : 1 })}
      testID={`budget-slip-${budget.categoryId}`}
    >
      <PaperSheet on="bg" shadow={SHEET_SHADOW} style={styles.slip}>
        <View style={styles.slipHead}>
          <View style={[styles.square, { backgroundColor: colors[categoryInk(budget.name)] }]} testID={`budget-slip-ink-${budget.categoryId}`} />
          <AppText weight={600} size={16} style={styles.name} numberOfLines={1}>
            {budget.name}
          </AppText>
          <AppText font="mono" size={14}>
            <AppText font="mono" size={14} weight={over ? 600 : 400} color={over ? 'redText' : 'ink'}>
              {amounts.spent}
            </AppText>
            {` / ${amounts.limit}`}
          </AppText>
          <PencilButton label={`Edit the ${budget.name} budget`} onPress={onEdit} testID={`budget-edit-${budget.categoryId}`} />
        </View>
        <View style={styles.slipBar}>
          <BudgetBar budget={budget} testID={`budget-slip-bar-${budget.categoryId}`} />
        </View>
        <View style={[styles.between, styles.slipFoot]}>
          <AppText size={12.5} weight={over ? 600 : 400} color={over ? 'redText' : 'noteText'}>
            {rest.text}
          </AppText>
          {pace ? (
            <AppText font="mono" size={12.5} color="noteText">
              {pace}
            </AppText>
          ) : null}
        </View>
      </PaperSheet>
    </Pressable>
  );
}

/** The pencil that edits a budget (D073): the line icon in a 44 px button, on a slip and on the budget's page. */
export function PencilButton({ label, onPress, testID }: { label: string; onPress: () => void; testID: string }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.pencil, { opacity: pressed ? 0.6 : 1 }]}
      testID={testID}
    >
      <LineIcon name="pencil" size={18} />
    </Pressable>
  );
}

/** The dashed "Everything else · $126.90 / Not in any budget yet / Set budget" box at the end (screen 06). */
export function EverythingElseBox({ amount, onSetBudget }: { amount: string; onSetBudget: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`Everything else, ${formatUsd(amount)}, not in any budget yet. Set budget`}
      onPress={onSetBudget}
      style={({ pressed }) => [styles.else, { opacity: pressed ? 0.7 : 1 }]}
      testID="everything-else-box"
    >
      <View style={styles.elseText}>
        <AppText weight={500} size={15}>
          Everything else{' '}
          <AppText font="mono" size={15}>
            · {formatUsd(amount)}
          </AppText>
        </AppText>
        <AppText size={12.5} color="inkSoft">
          Not in any budget yet
        </AppText>
      </View>
      <AppText weight={600} size={14} color="cobalt">
        Set budget
      </AppText>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  baseline: { alignItems: 'baseline', gap: 12 },
  summaryPlace: { marginTop: 10, marginHorizontal: 14 },
  summary: { paddingTop: 14, paddingHorizontal: 16, paddingBottom: 20 },
  totalRow: { flexDirection: 'row', alignItems: 'baseline', gap: 8, marginTop: 10 },
  total: { lineHeight: 44 },
  blankLine: { marginTop: 8 },
  summaryBar: { marginTop: 12 },
  summaryFoot: { marginTop: 8 },
  track: { height: 4, backgroundColor: colors.barTrack },
  fill: { height: 4 },
  slip: { paddingTop: 4, paddingLeft: 14, paddingRight: 4, paddingBottom: 16 },
  slipHead: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  square: { width: 8, height: 8 },
  name: { flex: 1, minWidth: 0 },
  pencil: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  row: { flexDirection: 'row' },
  gapped: { gap: 2 },
  overFill: { flex: 1, backgroundColor: colors.red },
  slipBar: { marginTop: 1, marginRight: 10 },
  slipFoot: { marginTop: 7, marginRight: 10 },
  else: {
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: colors.dashedBg,
    borderRadius: 6,
    paddingVertical: 12,
    paddingHorizontal: 14,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  elseText: { flex: 1, gap: 3 },
});
