import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { monthName } from '@/shared/format/dates';
import { colors, fonts, radius, touchTarget } from '@/shared/theme';
import { AppText, Chip, DoubleRule, LineIcon, PaperSheet, ReceiptRow, TextLink, type LineIconName } from '@/shared/ui';

import type { ReceiptsService } from '../application/receiptsService';
import { filterReceipts, filtersFor, groupByMonth, groupReceipts, sameFilter, type Filter, type ReceiptMonth } from '../domain';
import { dayBlock, errorSentence, listAmount, listApprox, listSubline, matchLines, monthTitle, searchTotal, totalOrShown } from './receiptsText';
import { useReceiptMonth, useReceiptSearch, useReceiptsService } from './useReceipts';

type Props = {
  service?: ReceiptsService;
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
 * The Receipts tab (design/screens/13-receipts.png): title with search and month buttons, the month and its
 * total, filter chips, and one long creased roll of receipts grouped by week, ending with the month before.
 * The month switcher is a simple version built from the design's parts (D050). Typing in search replaces the
 * month with matches from every month (D054).
 */
export function ReceiptsScreen({ service, today = () => new Date() }: Props) {
  const receiptsService = useReceiptsService(service);
  const receipts = useReceiptMonth(receiptsService, today);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [filter, setFilter] = useState<Filter>({ key: 'all' });
  const [search, setSearch] = useState<string | null>(null);
  const [switching, setSwitching] = useState(false);
  const now = today();
  const current = receipts.month.getFullYear() === now.getFullYear() && receipts.month.getMonth() === now.getMonth();
  const searching = search !== null && search.trim() !== '';
  const open = (id: number) => router.navigate({ pathname: '/receipt/[id]', params: { id: String(id) } });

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
            <IconButton icon="search" label="Search receipts" active={search !== null} onPress={() => setSearch((value) => (value === null ? '' : null))} />
            <IconButton icon="calendar" label="Change month" active={switching} onPress={() => setSwitching((value) => !value)} />
          </View>
        </View>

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

        {switching && !searching ? (
          <View style={styles.switcher}>
            <IconButton icon="chevronLeft" label="Previous month" onPress={() => changeMonth(-1)} size={18} />
            <AppText font="mono" weight={500} size={13}>
              {monthTitle(receipts.month)}
            </AppText>
            <IconButton icon="chevronRight" label="Next month" onPress={() => changeMonth(1)} size={18} disabled={current} />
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
          <MonthRoll data={receipts.state.data} filter={filter} onFilter={setFilter} today={now} onOpen={open} onOlder={() => changeMonth(-1)} />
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

type RollProps = {
  data: ReceiptMonth;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  today: Date;
  onOpen: (id: number) => void;
  onOlder: () => void;
};

function MonthRoll({ data, filter, onFilter, today, onOpen, onOlder }: RollProps) {
  const filters = filtersFor(data.receipts);
  const shown = filterReceipts(data.receipts, filter);
  const narrowed = filter.key !== 'all';
  const groups = groupReceipts(shown, monthName(data.month), today);
  const before = new Date(data.month.getFullYear(), data.month.getMonth() - 1, 1);
  const empty =
    data.receipts.length === 0 ? `No receipts in ${monthName(data.month)} yet. Tap Scan to add one.` : 'No receipts in this category yet.';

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

      {data.receipts.length > 0 ? (
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow} contentContainerStyle={styles.chips} accessibilityRole="radiogroup">
          {filters.map((item) => (
            <Chip
              key={item.key === 'category' ? `c${item.id}` : item.key}
              compact
              label={item.key === 'all' ? 'All' : item.key === 'other' ? 'Other' : item.name}
              selected={sameFilter(item, filter)}
              onPress={() => onFilter(item)}
            />
          ))}
        </ScrollView>
      ) : (
        <View style={styles.chipsSpace} />
      )}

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
                    testID={`receipt-${receipt.id}`}
                  />
                );
              })}
            </View>
          ))
        )}
        {data.hasOlder ? (
          <View style={styles.older}>
            <DoubleRule />
            <Pressable accessibilityRole="link" accessibilityLabel={`Older receipts, ${monthTitle(before)}`} onPress={onOlder} style={styles.olderRow} testID="older-receipts">
              <AppText cap color="ink">
                {monthTitle(before)}
              </AppText>
              <AppText weight={500} size={14} color="cobalt">
                Older receipts →
              </AppText>
            </Pressable>
          </View>
        ) : (
          <View style={styles.rollEnd} />
        )}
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
  row: { flexDirection: 'row' },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  iconActive: { backgroundColor: colors.segmentTrack },
  disabled: { opacity: 0.35 },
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
  switcher: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', marginTop: 4 },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', marginTop: 6, marginHorizontal: 20 },
  // A horizontal row inside the page's scroll: it must not grow with the page.
  chipRow: { flexGrow: 0 },
  chips: { gap: 8, paddingTop: 12, paddingHorizontal: 16, paddingBottom: 14, alignItems: 'center' },
  chipsSpace: { height: 14 },
  rollPlace: { flexGrow: 1, marginHorizontal: 14 },
  roll: { flexGrow: 1, paddingTop: 4, paddingHorizontal: 16 },
  groupTitle: { paddingTop: 16, paddingBottom: 10 },
  empty: { paddingVertical: 20 },
  gap: { gap: 8 },
  searchTitle: { flexShrink: 1, marginRight: 12 },
  older: { marginTop: 6 },
  olderRow: { minHeight: 52, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  rollEnd: { height: 16 },
});
