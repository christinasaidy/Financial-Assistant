import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getContainer } from '@/container';
import { formatMoney } from '@/shared/format/money';
import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, DashedLine, LineIcon, PaperSheet, TextLink } from '@/shared/ui';

import type { TrendsService } from '../application/trendsService';
import type { PriceRise, TrendMonth, Trends } from '../domain';
import {
  EMPTY_SENTENCE,
  FAILED_SENTENCE,
  PRICE_ROWS_SHOWN,
  barAmount,
  barShare,
  isEmpty,
  lbpPercent,
  liraSentence,
  monthLabel,
  monthSpeech,
  percentLabel,
  periodLine,
  pricesSentence,
  spentSentence,
  splitLabel,
} from './trendsText';

type Props = { service?: TrendsService };

type State = { status: 'loading' } | { status: 'failed' } | { status: 'loaded'; data: Trends };

/** The height of the tallest bar in "Spent per month". */
const CHART_HEIGHT = 120;

/**
 * The Trends page behind Home's header button (D097): three paper panels on the grey, each opening with one plain
 * sentence that says what it found. Spent per month: one bar a month, this month in cobalt, a dashed line at the
 * average of the complete months. Prices: the items that cost at least 10% more at the same shop than the first time
 * in this period, in a ruled table. Paid in lira vs dollars: one split bar a month. All in USD.
 */
export function TrendsScreen({ service }: Props) {
  const trends = useMemo(() => service ?? getContainer().trends, [service]);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<State>({ status: 'loading' });
  const mounted = useRef(true);

  const load = useCallback(async () => {
    mounted.current = true;
    try {
      const data = await trends.load();
      if (mounted.current) setState({ status: 'loaded', data });
    } catch {
      if (mounted.current) setState({ status: 'failed' });
    }
  }, [trends]);

  useFocusEffect(
    useCallback(() => {
      void load();
      return () => {
        mounted.current = false;
      };
    }, [load]),
  );

  const data = state.status === 'loaded' ? state.data : null;
  const empty = data !== null && isEmpty(data);

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]} testID="trends">
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton} testID="trends-back">
          <LineIcon name="back" />
        </Pressable>
        <AppText cap color="ink" accessibilityRole="header">
          Trends
        </AppText>
        <View style={styles.iconButton} />
      </View>

      {state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
      {state.status === 'failed' ? (
        <View style={styles.message}>
          <AppText size={14} color="inkMuted">
            {FAILED_SENTENCE}
          </AppText>
          <TextLink label="Try again" onPress={() => void load()} />
        </View>
      ) : null}
      {data && empty ? (
        <AppText size={14} color="inkMuted" style={styles.message} testID="trends-empty">
          {EMPTY_SENTENCE}
        </AppText>
      ) : null}
      {data && !empty ? (
        <ScrollView style={styles.fill} contentContainerStyle={styles.scroll} testID="trends-scroll">
          <AppText size={13} color="inkMuted" style={styles.period}>
            {periodLine(data.months)}
          </AppText>
          <SpentPanel data={data} />
          <PricesPanel rises={data.priceRises} />
          <LiraPanel data={data} />
        </ScrollView>
      ) : null}
    </View>
  );
}

function Panel({ label, sentence, testID, children }: { label: string; sentence: string; testID: string; children?: React.ReactNode }) {
  return (
    <PaperSheet tear={null} outerStyle={styles.panelPlace} style={styles.panel} testID={testID}>
      <AppText cap accessibilityRole="header">
        {label}
      </AppText>
      <AppText size={15} style={styles.sentence} testID={`${testID}-sentence`}>
        {sentence}
      </AppText>
      {children}
    </PaperSheet>
  );
}

function SpentPanel({ data }: { data: Trends }) {
  const totals = data.months.map((month) => Number(month.totalUsd));
  const average = data.averageUsd === null ? null : Number(data.averageUsd);
  const tallest = Math.max(0, ...totals, average ?? 0);
  const lastIndex = data.months.length - 1;
  return (
    <Panel label="Spent per month" sentence={spentSentence(data)} testID="trends-spent">
      <View style={styles.chart}>
        {data.months.map((month, index) => {
          const current = index === lastIndex;
          return (
            <View key={`${month.year}-${month.month}`} style={styles.column} accessible accessibilityLabel={monthSpeech(month)} testID={`trends-month-${index}`}>
              <AppText font="mono" size={11} weight={current ? 600 : 400} color={current ? 'cobalt' : 'inkSoft'} numberOfLines={1} style={styles.amount}>
                {barAmount(month)}
              </AppText>
              <View style={styles.well}>
                <View
                  style={[styles.bar_, { height: Math.max(barShare(month.totalUsd, tallest) * CHART_HEIGHT, Number(month.totalUsd) > 0 ? 2 : 0), backgroundColor: current ? colors.cobalt : colors.ink }]}
                  testID={`trends-bar-${index}`}
                />
              </View>
              <AppText cap style={styles.monthName}>
                {monthLabel(month)}
              </AppText>
            </View>
          );
        })}
        {average !== null ? (
          <View style={[styles.average, { bottom: barShare(data.averageUsd as string, tallest) * CHART_HEIGHT + AVERAGE_OFFSET }]} pointerEvents="none" testID="trends-average-line">
            <DashedLine color="ink" />
          </View>
        ) : null}
      </View>
      {average !== null ? (
        <View style={styles.legendRow}>
          <View style={styles.dash} />
          <AppText size={12} color="inkSoft">
            Dashed line: your average
          </AppText>
        </View>
      ) : null}
    </Panel>
  );
}

/** Space under a bar for the month's name: the dashed line is measured from the bars' base, above it. */
const AVERAGE_OFFSET = 22;

function PricesPanel({ rises }: { rises: PriceRise[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? rises : rises.slice(0, PRICE_ROWS_SHOWN);
  return (
    <Panel label="Prices · same item, same shop" sentence={pricesSentence(rises)} testID="trends-prices">
      {rises.length > 0 ? (
        <View style={styles.table} testID="trends-table">
          <View style={styles.headRow}>
            <AppText cap style={styles.itemCell}>
              Item · shop
            </AppText>
            <AppText cap style={[styles.moneyCell, styles.right]}>
              Was
            </AppText>
            <AppText cap style={[styles.moneyCell, styles.right]}>
              Now
            </AppText>
            <AppText cap style={[styles.percentCell, styles.right]}>
              %
            </AppText>
          </View>
          {shown.map((rise, index) => (
            <View
              key={`${rise.itemName}-${rise.shopName}`}
              style={[styles.row, index === shown.length - 1 && styles.lastRow]}
              accessible
              accessibilityLabel={`${rise.itemName}, ${rise.shopName}, was ${formatMoney(rise.wasUsd, 'USD')}, now ${formatMoney(rise.nowUsd, 'USD')}, up ${rise.percent} percent`}
              testID={`trends-rise-${index}`}
            >
              <View style={styles.itemCell}>
                <AppText size={14}>{rise.itemName}</AppText>
                <AppText size={12} color="inkSoft">
                  {rise.shopName}
                </AppText>
              </View>
              <AppText font="mono" size={13} color="inkSoft" style={[styles.moneyCell, styles.right]}>
                {formatMoney(rise.wasUsd, 'USD')}
              </AppText>
              <AppText font="mono" size={13} style={[styles.moneyCell, styles.right]}>
                {formatMoney(rise.nowUsd, 'USD')}
              </AppText>
              <AppText font="mono" size={13} weight={500} style={[styles.percentCell, styles.right]}>
                {percentLabel(rise)}
              </AppText>
            </View>
          ))}
        </View>
      ) : null}
      {rises.length > PRICE_ROWS_SHOWN && !all ? (
        <View testID="trends-see-all-row">
          <DashedLine />
          <View style={styles.seeAll}>
            <TextLink label={`See all ${rises.length}`} onPress={() => setAll(true)} testID="trends-see-all" />
          </View>
        </View>
      ) : null}
    </Panel>
  );
}

function LiraPanel({ data }: { data: Trends }) {
  return (
    <Panel label="Paid in lira vs dollars" sentence={liraSentence(data)} testID="trends-lira">
      <View style={styles.legend}>
        <View style={styles.legendItem}>
          <View style={[styles.swatch, { backgroundColor: colors.ink }]} />
          <AppText size={12} color="inkSoft">
            USD
          </AppText>
        </View>
        <View style={styles.legendItem}>
          <View style={[styles.swatch, { backgroundColor: colors.inkOther }]} />
          <AppText size={12} color="inkSoft">
            LBP
          </AppText>
        </View>
      </View>
      <View style={styles.splits}>
        {data.months.map((month, index) => (
          <SplitRow key={`${month.year}-${month.month}`} month={month} index={index} />
        ))}
      </View>
    </Panel>
  );
}

function SplitRow({ month, index }: { month: TrendMonth; index: number }) {
  const percent = lbpPercent(month);
  return (
    <View style={styles.splitRow} accessible accessibilityLabel={`${monthSpeech(month).split(',')[0]}, ${percent === null ? 'nothing spent' : `${percent} percent in lira`}`} testID={`trends-split-${index}`}>
      <AppText font="mono" size={11.5} color="inkSoft" style={styles.splitName}>
        {monthLabel(month)}
      </AppText>
      <View style={[styles.split, percent === null && styles.emptySplit]}>
        {percent !== null && percent < 100 ? <View style={[styles.usd, { flex: 100 - percent }]} testID={`trends-split-usd-${index}`} /> : null}
        {percent !== null && percent > 0 ? <View style={[styles.lbp, { flex: percent }]} testID={`trends-split-lbp-${index}`} /> : null}
      </View>
      <AppText font="mono" size={11.5} color="inkSoft" style={styles.splitLabel}>
        {splitLabel(month)}
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  scroll: { paddingBottom: 24 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  period: { marginHorizontal: 20, marginTop: 2 },
  panelPlace: { marginHorizontal: 14, marginTop: 14 },
  panel: { paddingTop: 18, paddingHorizontal: 18, paddingBottom: 16 },
  sentence: { marginTop: 8, lineHeight: 21 },
  chart: { flexDirection: 'row', marginTop: 16, gap: 6 },
  column: { flex: 1, alignItems: 'center' },
  amount: { marginBottom: 4 },
  well: { height: CHART_HEIGHT, width: '100%', alignItems: 'center', justifyContent: 'flex-end' },
  bar_: { width: 28 },
  monthName: { marginTop: 6, height: AVERAGE_OFFSET - 6 },
  average: { position: 'absolute', left: 0, right: 0 },
  legendRow: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 12 },
  dash: { height: 12, borderLeftWidth: 1, borderLeftColor: colors.ink },
  table: { marginTop: 12 },
  headRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 7, borderTopWidth: 1, borderBottomWidth: 1, borderColor: colors.ink },
  row: { flexDirection: 'row', alignItems: 'flex-start', paddingVertical: 9, borderBottomWidth: 1, borderBottomColor: colors.ruleSoft },
  lastRow: { borderBottomWidth: 0 },
  itemCell: { flex: 1, minWidth: 0 },
  moneyCell: { width: 62 },
  percentCell: { width: 58 },
  right: { textAlign: 'right' },
  seeAll: { minHeight: 44, justifyContent: 'center' },
  legend: { flexDirection: 'row', gap: 16, marginTop: 12 },
  legendItem: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  swatch: { width: 8, height: 8 },
  splits: { gap: 8, marginTop: 12 },
  splitRow: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 22 },
  splitName: { width: 30 },
  split: { flex: 1, flexDirection: 'row', gap: 2, height: 8 },
  emptySplit: { backgroundColor: colors.barTrack },
  usd: { backgroundColor: colors.ink },
  lbp: { backgroundColor: colors.inkOther },
  splitLabel: { width: 62, textAlign: 'right' },
});
