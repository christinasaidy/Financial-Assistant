import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { parseApiDate, shortMonthName } from '@/shared/format/dates';
import { formatApproxUsd, formatMoney } from '@/shared/format/money';
import { categoryInk, colors, radius, touchTarget } from '@/shared/theme';
import { AppText, DoubleRule, LineIcon, PaperSheet, ReceiptRow, TextLink } from '@/shared/ui';

import type { BudgetsService } from '../application/budgetsService';
import { BudgetsError, daysLeft, isOver, type BudgetPage, type BudgetPurchase } from '../domain';
import { BudgetBar, PencilButton } from './BudgetSheets';
import { errorSentence, longMonthLabel, monthLabel, perDayLine, remainderLine } from './budgetsText';
import { useBudgetsService } from './useBudgetMonth';

type Props = { service?: BudgetsService; today?: () => Date };

type PageState = { status: 'loading' } | { status: 'failed'; error: BudgetsError } | { status: 'loaded'; page: BudgetPage };

/** "2026-11" from the route, else this month. */
function parseMonth(value: string | undefined, today: Date): Date {
  const match = value?.match(/^(\d{4})-(\d{2})$/);
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, 1) : new Date(today.getFullYear(), today.getMonth(), 1);
}

/**
 * A budget's own page (D073), like a receipt's or a subscription's: Back, BUDGET and the pencil that edits it; one
 * creased slip with the category in its ink and the month, what was spent "of" the limit, its bar (ink, red past
 * the limit), what is left and the pace; then the month's PURCHASES in the category, each opening its receipt,
 * and a TOTAL that is the spent amount above. Reloads when it comes back into view (after an edit).
 */
export function BudgetScreen({ service, today = () => new Date() }: Props) {
  const budgets = useBudgetsService(service);
  const params = useLocalSearchParams<{ id: string; month?: string }>();
  const categoryId = Number(params.id);
  const month = parseMonth(params.month, today());
  const apiMonth = `${month.getFullYear()}-${String(month.getMonth() + 1).padStart(2, '0')}`;
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<PageState>({ status: 'loading' });

  const load = useCallback(() => {
    let active = true;
    budgets.loadBudget(categoryId, parseMonth(apiMonth, new Date())).then(
      (page) => active && setState({ status: 'loaded', page }),
      (error: unknown) => active && setState({ status: 'failed', error: error instanceof BudgetsError ? error : new BudgetsError('unexpected', String(error)) }),
    );
    return () => {
      active = false;
    };
  }, [budgets, categoryId, apiMonth]);
  useFocusEffect(load);

  const edit = () => router.navigate({ pathname: '/budget-form', params: { month: apiMonth, categoryId: String(categoryId) } });

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton} testID="budget-back">
          <LineIcon name="back" />
        </Pressable>
        <AppText cap color="ink" accessibilityRole="header">
          Budget
        </AppText>
        {state.status === 'loaded' ? <PencilButton label={`Edit the ${state.page.budget.name} budget`} onPress={edit} testID="budget-page-edit" /> : <View style={styles.iconButton} />}
      </View>

      {state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
      {state.status === 'failed' ? (
        <View style={styles.message} testID="budget-page-error">
          <AppText size={14} color="inkMuted">
            {state.error.code === 'not_found' ? `There is no budget for this category in ${longMonthLabel(month)}.` : errorSentence(state.error, 'load')}
          </AppText>
          {state.error.code === 'not_found' ? null : (
            <TextLink
              label="Try again"
              onPress={() => {
                setState({ status: 'loading' });
                load();
              }}
            />
          )}
        </View>
      ) : null}
      {state.status === 'loaded' ? (
        <ScrollView style={styles.fill} contentContainerStyle={styles.scroll}>
          <Slip page={state.page} days={daysLeft(state.page.month, today())} onReceipt={(id) => router.navigate({ pathname: '/receipt/[id]', params: { id: String(id) } })} />
        </ScrollView>
      ) : null}
    </View>
  );
}

function Slip({ page, days, onReceipt }: { page: BudgetPage; days: number | null; onReceipt: (id: number) => void }) {
  const { budget, purchases, month } = page;
  const over = isOver(budget);
  const rest = remainderLine(budget);
  const pace = perDayLine(budget, days);
  return (
    <PaperSheet on="bg" outerStyle={styles.sheetPlace} style={styles.sheet} testID="budget-page-sheet">
      <View style={styles.between}>
        <AppText cap color={categoryInk(budget.name)}>
          {budget.name}
        </AppText>
        <AppText cap>{monthLabel(month)}</AppText>
      </View>
      <View style={styles.totalRow}>
        <AppText font="mono" weight={500} size={34} tracking={-0.03} color={over ? 'red' : 'ink'} style={styles.total} testID="budget-page-spent">
          {formatMoney(budget.spent, budget.currency)}
        </AppText>
        <AppText size={14} color="noteText">
          {`of ${formatMoney(budget.limit, budget.currency)}`}
        </AppText>
      </View>
      <View style={styles.barPlace}>
        <BudgetBar budget={budget} testID="budget-page-bar" />
      </View>
      <View style={[styles.between, styles.foot]}>
        <AppText size={12.5} weight={over ? 600 : 400} color={over ? 'redText' : 'noteText'}>
          {rest.text}
        </AppText>
        {pace ? (
          <AppText font="mono" size={12.5} color="noteText">
            {pace}
          </AppText>
        ) : null}
      </View>

      <View style={styles.purchases}>
        <AppText cap color="ink" accessibilityRole="header">
          Purchases
        </AppText>
        {purchases.length === 0 ? (
          <AppText size={14} color="inkSoft" style={styles.none} testID="budget-page-empty">
            {`Nothing in ${budget.name} in ${longMonthLabel(month)} yet.`}
          </AppText>
        ) : (
          <View style={styles.list}>
            {purchases.map((purchase) => (
              <PurchaseRow key={purchase.receiptId} purchase={purchase} lbpPerUsd={page.lbpPerUsd} onPress={() => onReceipt(purchase.receiptId)} />
            ))}
            <DoubleRule style={styles.double} />
            <View style={styles.totalLine}>
              <AppText cap color="ink">
                {purchases.length === 1 ? 'Total · 1 receipt' : `Total · ${purchases.length} receipts`}
              </AppText>
              <AppText font="mono" weight={600} size={17} testID="budget-page-total">
                {formatMoney(budget.spent, budget.currency)}
              </AppText>
            </View>
          </View>
        )}
      </View>
    </PaperSheet>
  );
}

/** A receipt with spending in the budget's category: its date, shop, items in the category, and that part. */
function PurchaseRow({ purchase, lbpPerUsd, onPress }: { purchase: BudgetPurchase; lbpPerUsd: string; onPress: () => void }) {
  const date = purchase.receiptDate ? parseApiDate(purchase.receiptDate) : null;
  const items = purchase.items === 0 ? null : purchase.items === 1 ? '1 item' : `${purchase.items} items`;
  return (
    <ReceiptRow
      on="paper"
      day={date ? String(date.getDate()) : '—'}
      month={date ? shortMonthName(date) : ''}
      name={purchase.shopName ?? 'Receipt'}
      sub={items}
      amount={formatMoney(purchase.amount, purchase.currency)}
      approx={purchase.currency === 'LBP' ? formatApproxUsd(purchase.amount, purchase.lbpPerUsd ?? lbpPerUsd) : null}
      onPress={onPress}
      testID={`purchase-${purchase.receiptId}`}
    />
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  scroll: { paddingBottom: 24 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  sheetPlace: { marginTop: 6, marginHorizontal: 14 },
  sheet: { paddingTop: 18, paddingHorizontal: 18, paddingBottom: 24 },
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  totalRow: { flexDirection: 'row', alignItems: 'baseline', gap: 8, marginTop: 12 },
  total: { lineHeight: 38 },
  barPlace: { marginTop: 12 },
  foot: { marginTop: 8 },
  purchases: { marginTop: 22 },
  list: { marginTop: 6 },
  none: { marginTop: 8 },
  double: { marginTop: 0 },
  totalLine: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 9 },
});
