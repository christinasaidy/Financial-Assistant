import { useRouter } from 'expo-router';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, Button, DoubleRule, LineIcon, PaperSheet, TextLink } from '@/shared/ui';

import type { SubscriptionsService } from '../application/subscriptionsService';
import { isDueSoon, type Subscription, type SubscriptionList } from '../domain';
import { amountText, approxText, countLabel, dayBlock, errorSentence, subline, totalTexts } from './subscriptionsText';
import { useSubscriptionList, useSubscriptionsService } from './useSubscriptions';

type Props = { service?: SubscriptionsService; today?: () => Date };

/**
 * The Subscriptions page (D065): Back, SUBSCRIPTIONS, the black +; one creased sheet with what they cost a month,
 * the NEXT / NAME / AMOUNT table (those due soon tinted cobalt), the double rule and the total; Add a subscription
 * at the bottom. Tapping a row edits it.
 */
export function SubscriptionsScreen({ service, today = () => new Date() }: Props) {
  const subscriptions = useSubscriptionsService(service);
  const { state, retry } = useSubscriptionList(subscriptions);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const openForm = (id?: number) => router.navigate({ pathname: '/subscription-form', params: id === undefined ? {} : { id: String(id) } });

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]} testID="subscriptions">
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton}>
          <LineIcon name="back" />
        </Pressable>
        <AppText cap color="ink" accessibilityRole="header">
          Subscriptions
        </AppText>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Add a subscription"
          onPress={() => openForm()}
          style={({ pressed }) => [styles.add, { opacity: pressed ? 0.8 : 1 }]}
          testID="subscription-new"
        >
          <LineIcon name="plus" size={18} color="white" />
        </Pressable>
      </View>

      {state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
      {state.status === 'failed' ? (
        <View style={styles.message}>
          <AppText size={14} color="inkMuted">
            {errorSentence(state.error, 'load')}
          </AppText>
          <TextLink label="Try again" onPress={retry} />
        </View>
      ) : null}
      {state.status === 'loaded' ? (
        <>
          <ScrollView style={styles.fill} contentContainerStyle={styles.scroll}>
            <Sheet list={state.data} today={today()} onOpen={(id) => router.navigate({ pathname: '/subscription/[id]', params: { id: String(id) } })} />
          </ScrollView>
          <View style={styles.button}>
            <Button label="Add a subscription" onPress={() => openForm()} testID="subscription-add" />
          </View>
        </>
      ) : null}
    </View>
  );
}

function Sheet({ list, today, onOpen }: { list: SubscriptionList; today: Date; onOpen: (id: number) => void }) {
  const { subscriptions, lbpPerUsd } = list;
  if (subscriptions.length === 0) {
    return (
      <PaperSheet on="bg" outerStyle={styles.sheetPlace} style={styles.sheet} testID="subscriptions-sheet">
        <AppText cap color="cobalt">
          Subscriptions
        </AppText>
        <AppText weight={500} font="mono" size={40} tracking={-0.04} color="inkMuted" style={styles.total}>
          $0.00
        </AppText>
        <AppText size={14} color="noteText" style={styles.empty}>
          Nothing yet. Add what you pay for regularly, like Netflix or the generator, and Fatourati reminds you before
          each payment.
        </AppText>
      </PaperSheet>
    );
  }
  const totals = totalTexts(subscriptions, lbpPerUsd);
  return (
    <PaperSheet on="bg" outerStyle={styles.sheetPlace} style={styles.sheet} testID="subscriptions-sheet">
      <View style={styles.between}>
        <AppText cap color="cobalt">
          {countLabel(subscriptions.length)}
        </AppText>
        <AppText cap>Every month</AppText>
      </View>
      <View style={styles.totalLine}>
        <AppText font="mono" weight={500} size={40} tracking={-0.04} style={styles.total} testID="subscriptions-total">
          {totals.total}
        </AppText>
        <AppText size={14} color="noteText">
          a month
        </AppText>
      </View>
      {totals.line ? (
        <AppText font="mono" size={12} color="inkSoft" style={styles.line}>
          {totals.line}
        </AppText>
      ) : null}

      <View style={styles.table}>
        <View style={[styles.tr, styles.headRow]}>
          <AppText cap style={styles.dateCol}>
            Next
          </AppText>
          <AppText cap style={styles.nameCol}>
            Name
          </AppText>
          <AppText cap>Amount</AppText>
        </View>
        {subscriptions.map((item) => (
          <Row key={item.id} item={item} today={today} lbpPerUsd={lbpPerUsd} onOpen={onOpen} />
        ))}
        <DoubleRule style={styles.double} />
        <View style={styles.totalRow}>
          <AppText cap color="ink">
            Total a month
          </AppText>
          <AppText font="mono" weight={600} size={17}>
            {totals.total}
          </AppText>
        </View>
      </View>
    </PaperSheet>
  );
}

function Row({ item, today, lbpPerUsd, onOpen }: { item: Subscription; today: Date; lbpPerUsd: string; onOpen: (id: number) => void }) {
  const { day, month } = dayBlock(item.nextPayment);
  const soon = isDueSoon(item, today);
  const approx = approxText(item, lbpPerUsd);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${item.name}, ${amountText(item)}, ${subline(item, today)}`}
      accessibilityHint="Opens the subscription"
      onPress={() => onOpen(item.id)}
      style={({ pressed }) => [styles.tr, styles.bodyRow, soon ? styles.soon : null, { opacity: pressed ? 0.6 : 1 }]}
      testID={`subscription-${item.id}`}
    >
      <View style={[styles.dateCol, styles.dateBlock]}>
        <AppText font="mono" weight={500} size={17}>
          {day}
        </AppText>
        <AppText cap size={9.5}>
          {month}
        </AppText>
      </View>
      <View style={styles.nameCol}>
        <AppText weight={500} size={15} numberOfLines={1}>
          {item.name}
        </AppText>
        <AppText size={12.5} weight={soon ? 500 : undefined} color={soon ? 'cobalt' : 'inkSoft'} numberOfLines={1}>
          {subline(item, today)}
        </AppText>
      </View>
      <View style={styles.amount}>
        <AppText font="mono" size={14}>
          {amountText(item)}
        </AppText>
        {approx ? (
          <AppText font="mono" size={11} color="inkSoft">
            {approx}
          </AppText>
        ) : null}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  scroll: { paddingBottom: 16 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  add: { width: 40, height: 40, marginRight: 2, borderRadius: radius.button, backgroundColor: colors.ink, alignItems: 'center', justifyContent: 'center' },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  sheetPlace: { marginTop: 6, marginHorizontal: 14 },
  sheet: { paddingTop: 16, paddingHorizontal: 18, paddingBottom: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  totalLine: { flexDirection: 'row', alignItems: 'baseline', gap: 8, marginTop: 12 },
  total: { lineHeight: 42 },
  line: { marginTop: 4 },
  empty: { marginTop: 10, lineHeight: 20 },
  table: { marginTop: 14, borderTopWidth: 1, borderTopColor: colors.ink },
  tr: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  headRow: { minHeight: 26 },
  bodyRow: { minHeight: 54, borderTopWidth: 1, borderTopColor: colors.ruleSoft },
  soon: { backgroundColor: colors.cobaltTint, marginHorizontal: -8, paddingHorizontal: 8 },
  dateCol: { width: 34 },
  dateBlock: { alignItems: 'center', gap: 3 },
  nameCol: { flex: 1, minWidth: 0, gap: 3 },
  amount: { alignItems: 'flex-end', gap: 2 },
  double: { marginTop: 2 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 9 },
  button: { marginHorizontal: 16, marginTop: 8, marginBottom: 28 },
});
