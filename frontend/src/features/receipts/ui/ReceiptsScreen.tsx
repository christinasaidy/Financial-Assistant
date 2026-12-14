import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getContainer } from '@/container';
import type { SubscriptionsService } from '@/features/subscriptions/application/subscriptionsService';
import { isDueSoon, type SubscriptionList } from '@/features/subscriptions/domain';
import { amountText, approxText, dayBlock as subscriptionDay, subline } from '@/features/subscriptions/ui/subscriptionsText';
import { monthName } from '@/shared/format/dates';
import { colors, fonts, radius, touchTarget } from '@/shared/theme';
import { AppText, Chip, LineIcon, PaperSheet, ReceiptRow, TextLink, type LineIconName } from '@/shared/ui';

import type { ReceiptsService } from '../application/receiptsService';
import { filterReceipts, filtersFor, groupByMonth, groupReceipts, sameFilter, type Filter, type ReceiptMonth } from '../domain';
import { dayBlock, errorSentence, listAmount, listApprox, listSubline, matchLines, monthLabel, monthTitle, searchTotal, totalOrShown, waitingText } from './receiptsText';
import { useReceiptMonth, useReceiptSearch, useReceiptsService, useWaitingForReview } from './useReceipts';

type Props = {
  service?: ReceiptsService;
  /** The user's subscriptions, for the Subscriptions chip (D072); the app's from the container unless a test passes one. */
  subscriptions?: SubscriptionsService;
  /** Today, for "This week" and the current month; tests fix it. */
  today?: () => Date;
};

/** The roll's shadow (design/reference/13). */
const ROLL_SHADOW = {
  shadowColor: 'rgb(40,35,25)',
  shadowOpacity: 0.14,
  shadowRadius: 14,
  shadowOffset: { width: 0, height: 10 },
} as const;

/**
 * The Receipts tab (design/screens/13-receipts.png): the title with the month switcher (‹ Nov 2026 ›, always shown,
 * as on Budgets: D067) and the search button, the month and its total, filter chips, and one long creased roll of
 * the month's receipts grouped by week. Typing in search replaces the month with matches from every month (D054),
 * and the month switcher hides meanwhile. With subscriptions, a Subscriptions chip after All (D072) lists them, each
 * opening its own page, over the month's subscription payments.
 */
export function ReceiptsScreen({ service, subscriptions, today = () => new Date() }: Props) {
  const receiptsService = useReceiptsService(service);
  const receipts = useReceiptMonth(receiptsService, today);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [filter, setFilter] = useState<Filter>({ key: 'all' });
  const [search, setSearch] = useState<string | null>(null);
  const now = today();
  const current = receipts.month.getFullYear() === now.getFullYear() && receipts.month.getMonth() === now.getMonth();
  const searching = search !== null && search.trim() !== '';
  const open = (id: number) => router.navigate({ pathname: '/receipt/[id]', params: { id: String(id) } });
  const subscriptionList = useSubscriptionList(subscriptions);
  const waiting = useWaitingForReview(receiptsService);

  const changeMonth = (by: number) => {
    setFilter({ key: 'all' });
    if (by < 0) receipts.previous();
    else receipts.next();
  };

  return (
    <View style={styles.screen}>
      <ScrollView contentContainerStyle={[styles.scroll, { paddingTop: insets.top }]} keyboardShouldPersistTaps="handled" testID="receipts-scroll">
        <View style={styles.header}>
          <AppText weight={600} size={20} tracking={-0.01} accessibilityRole="header">
            Receipts
          </AppText>
          <View style={styles.row}>
            {searching ? null : (
              <>
                <IconButton icon="chevronLeft" label="Previous month" onPress={() => changeMonth(-1)} size={18} />
                <AppText font="mono" weight={500} size={13} testID="receipts-month">
                  {monthLabel(receipts.month)}
                </AppText>
                <IconButton icon="chevronRight" label="Next month" onPress={() => changeMonth(1)} size={18} disabled={current} />
              </>
            )}
            <IconButton icon="search" label="Search receipts" active={search !== null} onPress={() => setSearch((value) => (value === null ? '' : null))} />
          </View>
        </View>

        {waiting && !searching ? (
          // Receipts read but not saved (D092): one line, in the cobalt tint of the review's CHECK THIS and the renewal question.
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={waitingText(waiting.count)}
            onPress={() => router.push({ pathname: '/scan/review', params: { id: String(waiting.oldestId) } })}
            style={styles.waiting}
            testID="waiting-for-review"
          >
            <AppText size={14} weight={500} color="cobalt">
              {waitingText(waiting.count)}
            </AppText>
            <LineIcon name="chevronRight" size={16} color="cobalt" />
          </Pressable>
        ) : null}

        {search !== null ? (
          <View style={styles.search}>
            <TextInput
              value={search}
              onChangeText={setSearch}
              placeholder="Search shops, items and categories"
              placeholderTextColor={colors.placeholder}
              selectionColor={colors.cobalt}
              accessibilityLabel="Search shops, items and categories"
              autoFocus
              returnKeyType="search"
              style={styles.searchInput}
            />
          </View>
        ) : null}

        {searching ? <SearchResults service={receiptsService} query={search} onSuggest={setSearch} onOpen={open} /> : null}
        {searching ? null : receipts.state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
        {!searching && receipts.state.status === 'failed' ? (
          <View style={styles.message}>
            <AppText size={14} color="inkMuted">
              {errorSentence(receipts.state.error, 'load')}
            </AppText>
            <TextLink label="Try again" onPress={receipts.retry} />
          </View>
        ) : null}
        {!searching && receipts.state.status === 'loaded' ? (
          <MonthRoll
            data={receipts.state.data}
            filter={filter}
            onFilter={setFilter}
            today={now}
            onOpen={open}
            subscriptions={subscriptionList}
            onOpenSubscription={(id) => router.navigate({ pathname: '/subscription/[id]', params: { id: String(id) } })}
            onSeeSubscriptions={() => router.navigate('/subscriptions')}
          />
        ) : null}
      </ScrollView>
    </View>
  );
}

function IconButton({
  icon,
  label,
  onPress,
  active = false,
  disabled = false,
  size = 20,
}: {
  icon: LineIconName;
  label: string;
  onPress: () => void;
  active?: boolean;
  disabled?: boolean;
  size?: number;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled, expanded: active || undefined }}
      disabled={disabled}
      onPress={onPress}
      style={[styles.iconButton, active ? styles.iconActive : null, disabled ? styles.disabled : null]}
    >
      <LineIcon name={icon} size={size} />
    </Pressable>
  );
}

/** The user's subscriptions, loaded each time the tab comes into view; null until then, or when they cannot load. */
function useSubscriptionList(service?: SubscriptionsService): SubscriptionList | null {
  const subscriptions = useMemo(() => service ?? getContainer().subscriptions, [service]);
  const [list, setList] = useState<SubscriptionList | null>(null);
  useFocusEffect(
    useCallback(() => {
      let active = true;
      subscriptions.load().then(
        (loaded) => active && setList(loaded),
        () => undefined,
      );
      return () => {
        active = false;
      };
    }, [subscriptions]),
  );
  return list;
}

type RollProps = {
  data: ReceiptMonth;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  today: Date;
  onOpen: (id: number) => void;
  subscriptions: SubscriptionList | null;
  onOpenSubscription: (id: number) => void;
  onSeeSubscriptions: () => void;
};

function MonthRoll({ data, filter, onFilter, today, onOpen, subscriptions, onOpenSubscription, onSeeSubscriptions }: RollProps) {
  const items = subscriptions?.subscriptions ?? [];
  const names = items.map((item) => item.name);
  const filters = filtersFor(data.receipts, items.length > 0);
  const shown = filterReceipts(data.receipts, filter, '', names);
  const narrowed = filter.key !== 'all';
  const groups = groupReceipts(shown, monthName(data.month), today);
  const empty =
    data.receipts.length === 0
      ? `No receipts in ${monthName(data.month)} yet. Tap Scan to add one.`
      : filter.key === 'subscriptions'
        ? `No subscription payments in ${monthName(data.month)} yet.`
        : 'No receipts in this category yet.';

  return (
    <>
      <View style={styles.totalRow}>
        <AppText cap color="ink">
          {monthTitle(data.month)}
        </AppText>
        <AppText font="mono" size={13} color="inkSoft" testID="receipts-total">
          {totalOrShown(data.total, narrowed ? shown.length : null)}
        </AppText>
      </View>

      {data.receipts.length > 0 || items.length > 0 ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow} contentContainerStyle={styles.chips} accessibilityRole="radiogroup">
          {filters.map((item) => (
            <Chip
              key={item.key === 'category' ? `c${item.id}` : item.key}
              compact
              label={item.key === 'all' ? 'All' : item.key === 'other' ? 'Other' : item.key === 'subscriptions' ? 'Subscriptions' : item.name}
              selected={sameFilter(item, filter)}
              onPress={() => onFilter(item)}
            />
          ))}
        </ScrollView>
      ) : (
        <View style={styles.chipsSpace} />
      )}

      {filter.key === 'subscriptions' && subscriptions ? (
        <View testID="receipts-subscriptions">
          <View style={styles.subsHead}>
            <AppText cap color="ink" accessibilityRole="header">
              Your subscriptions
            </AppText>
            <TextLink label="See all" onPress={onSeeSubscriptions} align="center" testID="receipts-subscriptions-see-all" />
          </View>
          <View style={styles.subsList}>
            {items.map((item) => {
              const { day, month } = subscriptionDay(item.nextPayment);
              return (
                <ReceiptRow
                  key={item.id}
                  on="bg"
                  day={day}
                  month={month}
                  name={item.name}
                  sub={subline(item, today)}
                  subStrong={isDueSoon(item, today)}
                  amount={amountText(item)}
                  approx={approxText(item, subscriptions.lbpPerUsd)}
                  hint="Opens the subscription"
                  onPress={() => onOpenSubscription(item.id)}
                  tile
                  logo={item.merchant}
                  testID={`receipts-subscription-${item.id}`}
                />
              );
            })}
          </View>
          <AppText cap color="ink" style={styles.paidHead}>
            {`Paid in ${monthName(data.month)}`}
          </AppText>
        </View>
      ) : null}

      <PaperSheet tear={null} shadow={ROLL_SHADOW} outerStyle={styles.rollPlace} style={styles.roll} testID="receipts-roll">
        {groups.length === 0 ? (
          <AppText size={15} color="inkSoft" style={styles.empty}>
            {empty}
          </AppText>
        ) : (
          groups.map((group) => (
            <View key={group.title}>
              <AppText cap style={styles.groupTitle}>
                {group.title}
              </AppText>
              {group.receipts.map((receipt) => {
                const { day, month } = dayBlock(receipt.receiptDate);
                return (
                  <ReceiptRow
                    key={receipt.id}
                    on="paper"
                    day={day}
                    month={month}
                    name={receipt.shopName ?? 'Receipt'}
                    sub={listSubline(receipt)}
                    amount={listAmount(receipt)}
                    approx={listApprox(receipt)}
                    onPress={() => onOpen(receipt.id)}
                    tile
                    logo={receipt.merchant}
                    testID={`receipt-${receipt.id}`}
                  />
                );
              })}
            </View>
          ))
        )}
        {/* The roll just ends: months change only at the top (D067). */}
        <View style={styles.rollEnd} />
      </PaperSheet>
    </>
  );
}

type SearchProps = {
  service: ReceiptsService;
  query: string;
  /** Searches for the offered name instead. */
  onSuggest: (name: string) => void;
  onOpen: (id: number) => void;
};

/**
 * Search results (D054): what was typed and what the matches add up to, then the same roll as the month with a
 * heading per month and, under each row, the items that matched. With nothing found, a close name is offered.
 */
function SearchResults({ service, query, onSuggest, onOpen }: SearchProps) {
  const { state, retry } = useReceiptSearch(service, query);
  const typed = query.trim();
  const result = state.status === 'loaded' ? state.data : null;

  return (
    <>
      <View style={styles.totalRow}>
        <AppText cap color="ink" numberOfLines={1} style={styles.searchTitle}>
          {`“${typed}”`}
        </AppText>
        {result && result.count > 0 ? (
          <AppText font="mono" size={13} color="inkSoft" testID="search-total">
            {searchTotal(result.count, result.spentUsd)}
          </AppText>
        ) : null}
      </View>
      <View style={styles.chipsSpace} />

      <PaperSheet tear={null} shadow={ROLL_SHADOW} outerStyle={styles.rollPlace} style={styles.roll} testID="search-roll">
        {state.status === 'loading' ? <ActivityIndicator style={styles.empty} color={colors.inkMuted} accessibilityLabel="Searching" /> : null}
        {state.status === 'failed' ? (
          <View style={[styles.empty, styles.gap]}>
            <AppText size={15} color="inkSoft">
              {errorSentence(state.error, 'load')}
            </AppText>
            <TextLink label="Try again" onPress={retry} />
          </View>
        ) : null}
        {result && result.count === 0 ? (
          <View style={[styles.empty, styles.gap]}>
            <AppText size={15} color="inkSoft">
              {`No receipts match “${typed}”.`}
            </AppText>
            {result.suggestion ? (
              <TextLink label={`Did you mean ${result.suggestion}? →`} onPress={() => onSuggest(result.suggestion ?? '')} testID="search-suggestion" />
            ) : null}
          </View>
        ) : null}
        {result
          ? groupByMonth(result.receipts).map((group) => (
              <View key={group.month.toISOString()}>
                <AppText cap style={styles.groupTitle}>
                  {monthTitle(group.month)}
                </AppText>
                {group.receipts.map((receipt) => {
                  const { day, month } = dayBlock(receipt.receiptDate);
                  return (
                    <ReceiptRow
                      key={receipt.id}
                      on="paper"
                      day={day}
                      month={month}
                      name={receipt.shopName ?? 'Receipt'}
                      sub={listSubline(receipt)}
                      amount={listAmount(receipt)}
                      approx={listApprox(receipt)}
                      matches={matchLines(receipt)}
                      onPress={() => onOpen(receipt.id)}
                      tile
                      logo={receipt.merchant}
                      testID={`found-${receipt.id}`}
                    />
                  );
                })}
              </View>
            ))
          : null}
        {result && result.count > result.receipts.length ? (
          <AppText size={13} color="inkSoft" style={styles.empty}>
            {`Showing the newest ${result.receipts.length}. Type more to narrow it down.`}
          </AppText>
        ) : null}
        <View style={styles.rollEnd} />
      </PaperSheet>
    </>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  scroll: { flexGrow: 1, paddingBottom: 14 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 12, paddingRight: 8, paddingLeft: 20 },
  row: { flexDirection: 'row', alignItems: 'center' },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  iconActive: { backgroundColor: colors.segmentTrack },
  disabled: { opacity: 0.35 },
  waiting: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: touchTarget, marginTop: 6, marginHorizontal: 20, paddingHorizontal: 10, backgroundColor: colors.cobaltTint },
  search: { marginTop: 6, marginHorizontal: 16 },
  searchInput: {
    minHeight: 44,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: colors.inputBorder,
    borderRadius: radius.input,
    backgroundColor: colors.paperClean,
    fontFamily: fonts.sans.regular,
    fontSize: 16,
    color: colors.ink,
  },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', marginTop: 6, marginHorizontal: 20 },
  // A horizontal row inside the page's scroll: it must not grow with the page.
  chipRow: { flexGrow: 0 },
  chips: { gap: 8, paddingTop: 12, paddingHorizontal: 16, paddingBottom: 14, alignItems: 'center' },
  chipsSpace: { height: 14 },
  rollPlace: { flexGrow: 1, marginHorizontal: 14 },
  subsHead: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginHorizontal: 20, marginBottom: 2, minHeight: 36 },
  subsList: { marginHorizontal: 20, borderTopWidth: 1, borderTopColor: colors.ink },
  paidHead: { marginTop: 18, marginBottom: 10, marginHorizontal: 20 },
  roll: { flexGrow: 1, paddingTop: 4, paddingHorizontal: 16 },
  groupTitle: { paddingTop: 16, paddingBottom: 10 },
  empty: { paddingVertical: 20 },
  gap: { gap: 8 },
  searchTitle: { flexShrink: 1, marginRight: 12 },
  rollEnd: { height: 16 },
});
