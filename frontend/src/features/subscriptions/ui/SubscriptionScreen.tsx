import { useFocusEffect, useLocalSearchParams, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { formatMoney } from '@/shared/format/money';
import { categoryInk, colors, radius, touchTarget } from '@/shared/theme';
import { AppText, Button, DashedLine, LineIcon, MerchantLogo, PaperSheet, ReceiptRow, TextLink } from '@/shared/ui';

import type { SubscriptionsService } from '../application/subscriptionsService';
import { longDay } from '../application/subscriptionsService';
import { isDueSoon, repeatsWords, SubscriptionsError, whenWords, type SubscriptionDetail, type SubscriptionPayment } from '../domain';
import { amountText, approxText, dayBlock, errorSentence, remindWords } from './subscriptionsText';
import { useSubscriptionsService } from './useSubscriptions';

type Props = { service?: SubscriptionsService; today?: () => Date };

type PageState = { status: 'loading' } | { status: 'failed'; error: SubscriptionsError } | { status: 'loaded'; detail: SubscriptionDetail };

/**
 * A subscription's own page (D072), like a receipt's: Back, SUBSCRIPTION; one creased slip with its category and
 * how often in the category's ink, the name and amount, NEXT PAYMENT, REMINDER (and what it costs a month when
 * it is weekly or yearly), then its PAYMENTS, each paid one opening its receipt. Edit opens the form; Remove asks
 * first. Opened from Coming up, the Subscriptions page and the Receipts tab; it reloads when it comes back into view.
 */
export function SubscriptionScreen({ service, today = () => new Date() }: Props) {
  const subscriptions = useSubscriptionsService(service);
  const { id: idParam } = useLocalSearchParams<{ id: string }>();
  const id = Number(idParam);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<PageState>({ status: 'loading' });
  const [removing, setRemoving] = useState(false);

  const load = useCallback(() => {
    let active = true;
    subscriptions.detail(id).then(
      (detail) => active && setState({ status: 'loaded', detail }),
      (error: unknown) => active && setState({ status: 'failed', error: error instanceof SubscriptionsError ? error : new SubscriptionsError('unexpected', String(error)) }),
    );
    return () => {
      active = false;
    };
  }, [subscriptions, id]);
  useFocusEffect(load);

  const remove = (detail: SubscriptionDetail) => {
    Alert.alert(`Remove ${detail.subscription.name}?`, 'Payments already added stay on your invoices.', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Remove',
        style: 'destructive',
        onPress: async () => {
          setRemoving(true);
          try {
            await subscriptions.remove(id);
            router.back();
          } catch (error) {
            setRemoving(false);
            Alert.alert(errorSentence(error instanceof SubscriptionsError ? error : new SubscriptionsError('unexpected', String(error)), 'remove'));
          }
        },
      },
    ]);
  };

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]}>
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton} testID="subscription-back">
          <LineIcon name="back" />
        </Pressable>
        <AppText cap color="ink" accessibilityRole="header">
          Subscription
        </AppText>
        <View style={styles.iconButton} />
      </View>

      {state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
      {state.status === 'failed' ? (
        <View style={styles.message}>
          <AppText size={14} color="inkMuted">
            {errorSentence(state.error, 'load')}
          </AppText>
          <TextLink
            label="Try again"
            onPress={() => {
              setState({ status: 'loading' });
              load();
            }}
          />
        </View>
      ) : null}
      {state.status === 'loaded' ? (
        <>
          <ScrollView style={styles.fill} contentContainerStyle={styles.scroll}>
            <Slip detail={state.detail} today={today()} onReceipt={(receiptId) => router.navigate({ pathname: '/receipt/[id]', params: { id: String(receiptId) } })} />
          </ScrollView>
          <View style={styles.buttons}>
            <View style={styles.half}>
              <Button kind="secondary" label="Remove" onPress={() => remove(state.detail)} disabled={removing} testID="subscription-remove" />
            </View>
            <View style={styles.half}>
              <Button label="Edit" onPress={() => router.navigate({ pathname: '/subscription-form', params: { id: String(id) } })} testID="subscription-edit" />
            </View>
          </View>
        </>
      ) : null}
    </View>
  );
}

function Slip({ detail, today, onReceipt }: { detail: SubscriptionDetail; today: Date; onReceipt: (id: number) => void }) {
  const { subscription, categoryName, payments, lbpPerUsd } = detail;
  const approx = approxText(subscription, lbpPerUsd);
  const soon = isDueSoon(subscription, today);
  const when = whenWords(subscription.nextPayment, today);
  const next = `${longDay(subscription.nextPayment)}${when ? ` · ${when}` : ''}`;
  return (
    <PaperSheet on="bg" outerStyle={styles.sheetPlace} style={styles.sheet} testID="subscription-sheet">
      <AppText cap color={categoryInk(categoryName)} testID="subscription-label">
        {`${categoryName ?? 'No category'} · ${repeatsWords(subscription.repeats)}`}
      </AppText>
      <View style={styles.head}>
        {subscription.merchant ? <MerchantLogo merchant={subscription.merchant} size={40} testID="subscription-logo" /> : null}
        <AppText weight={600} size={24} tracking={-0.02} numberOfLines={2} style={styles.name}>
          {subscription.name}
        </AppText>
      </View>
      <View style={styles.totalBlock}>
        <AppText font="mono" weight={500} size={34} tracking={-0.03} numberOfLines={1} adjustsFontSizeToFit style={styles.amount} testID="subscription-amount">
          {amountText(subscription)}
        </AppText>
        {approx ? (
          <AppText font="mono" size={12} color="inkSoft" style={styles.approx}>
            {approx}
          </AppText>
        ) : null}
      </View>

      <View style={styles.facts}>
        <Fact label="Next payment" value={next} strong={soon} testID="subscription-next" />
        <Fact label="Reminder" value={remindWords(subscription.remindDays)} testID="subscription-reminder" />
        {subscription.repeats !== 'monthly' ? <Fact label="A month" value={formatMoney(subscription.monthlyShare, subscription.currency)} testID="subscription-monthly" /> : null}
      </View>

      <View style={styles.payments}>
        <AppText cap color="ink" accessibilityRole="header">
          Payments
        </AppText>
        {payments.length === 0 ? (
          <AppText size={14} color="inkSoft" style={styles.none} testID="subscription-no-payments">
            {`None yet. The first is on ${longDay(subscription.nextPayment)}.`}
          </AppText>
        ) : (
          <View style={styles.paymentList}>
            {payments.map((payment) => (
              <PaymentRow key={payment.paymentDate} name={subscription.name} payment={payment} lbpPerUsd={lbpPerUsd} onReceipt={onReceipt} />
            ))}
            <DashedLine />
          </View>
        )}
      </View>
    </PaperSheet>
  );
}

function Fact({ label, value, strong = false, testID }: { label: string; value: string; strong?: boolean; testID: string }) {
  return (
    <View style={styles.fact} testID={testID}>
      <AppText cap>{label}</AppText>
      <AppText size={14} weight={strong ? 500 : undefined} color={strong ? 'cobalt' : 'ink'} style={styles.factValue}>
        {value}
      </AppText>
    </View>
  );
}

/** A paid one opens its receipt; a skipped one just says so. */
function PaymentRow({ name, payment, lbpPerUsd, onReceipt }: { name: string; payment: SubscriptionPayment; lbpPerUsd: string; onReceipt: (id: number) => void }) {
  const { day, month } = dayBlock(payment.paymentDate);
  const paid = payment.answer === 'paid';
  const priced = paid && payment.amount !== null && payment.currency !== null ? { amount: payment.amount, currency: payment.currency } : null;
  const sub = !paid ? 'Not this time' : payment.receiptId === null ? 'Paid · receipt deleted' : 'Paid';
  return (
    <ReceiptRow
      on="paper"
      day={day}
      month={month}
      name={name}
      sub={sub}
      amount={priced ? amountText(priced) : '—'}
      approx={priced ? approxText(priced, lbpPerUsd) : null}
      onPress={paid && payment.receiptId !== null ? () => onReceipt(payment.receiptId as number) : undefined}
      testID={`payment-${payment.paymentDate}`}
    />
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  scroll: { paddingBottom: 16 },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  message: { marginTop: 14, marginHorizontal: 20, gap: 8 },
  sheetPlace: { marginTop: 6, marginHorizontal: 14 },
  sheet: { paddingTop: 18, paddingHorizontal: 18, paddingBottom: 24 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12, marginTop: 14 },
  name: { flex: 1, lineHeight: 26.5 },
  totalBlock: { alignItems: 'flex-end', marginTop: 12 },
  amount: { lineHeight: 36, textAlign: 'right' },
  approx: { marginTop: 4 },
  facts: { marginTop: 16, borderTopWidth: 1, borderTopColor: colors.ink },
  fact: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12, minHeight: 40, borderBottomWidth: 1, borderBottomColor: colors.ruleSoft },
  factValue: { flexShrink: 1, textAlign: 'right' },
  payments: { marginTop: 20 },
  paymentList: { marginTop: 6 },
  none: { marginTop: 8 },
  buttons: { flexDirection: 'row', gap: 10, marginHorizontal: 16, marginTop: 8, marginBottom: 28 },
  half: { flex: 1 },
});
