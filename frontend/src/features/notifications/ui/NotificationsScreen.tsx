import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getContainer } from '@/container';
import type { ReceiptsService } from '@/features/receipts/application/receiptsService';
import { ReceiptsError } from '@/features/receipts/domain';
import { errorSentence as receiptErrorSentence } from '@/features/receipts/ui/receiptsText';
import type { SubscriptionsService } from '@/features/subscriptions/application/subscriptionsService';
import { checkAmount, SubscriptionsError } from '@/features/subscriptions/domain';
import { errorSentence as subscriptionErrorSentence, problemSentence } from '@/features/subscriptions/ui/subscriptionsText';
import { formatTime } from '@/shared/format/dates';
import { formatMoney } from '@/shared/format/money';
import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, Button, DashedLine, LineIcon, PaperSheet, TextField, TextLink } from '@/shared/ui';

import type { NotificationsService } from '../application/notificationsService';
import { groupByDay, kindLabel, needsReceiptStatus, notificationTarget, receiptIdOf, renewalQuestion, type AppNotification, type NotificationList, type RenewalQuestion } from '../domain';

type Props = { service?: NotificationsService; subscriptions?: SubscriptionsService; receipts?: ReceiptsService; now?: () => Date };

type State = { status: 'loading' } | { status: 'failed' } | { status: 'loaded'; data: NotificationList };

/** "18:00" today, "Sun" this week, "18 Nov" before. */
function when(createdAt: string, now: Date): string {
  const day = new Date(createdAt);
  const days = Math.floor((new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() - new Date(day.getFullYear(), day.getMonth(), day.getDate()).getTime()) / 86_400_000);
  if (days <= 0) return formatTime(day);
  if (days < 7) return day.toLocaleDateString('en-GB', { weekday: 'short' });
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
}

/**
 * The Notifications page behind the bell (D065): TODAY and EARLIER on one paper roll, a cap label per kind, the time
 * on the right, a cobalt dot on unread ones. "Did Netflix renew today?" carries Not this time and Yes, add it, and
 * the amount can be changed first. Opening the page marks the others read.
 */
export function NotificationsScreen({ service, subscriptions, receipts, now = () => new Date() }: Props) {
  const notifications = useMemo(() => service ?? getContainer().notifications, [service]);
  const subs = useMemo(() => subscriptions ?? getContainer().subscriptions, [subscriptions]);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<State>({ status: 'loading' });
  const [problem, setProblem] = useState<string | null>(null);
  const mounted = useRef(true);

  const load = useCallback(async () => {
    mounted.current = true;
    try {
      const data = await notifications.load();
      if (!mounted.current) return;
      setState({ status: 'loaded', data });
      if (data.unreadCount > 0) void notifications.markAllRead();
    } catch {
      if (mounted.current) setState({ status: 'failed' });
    }
  }, [notifications]);

  useFocusEffect(
    useCallback(() => {
      void load();
      return () => {
        mounted.current = false;
      };
    }, [load]),
  );

  /**
   * A receipt notification opens its receipt (D092): the review for one read or failed, its page for one already
   * saved, price up and check total. The receipt's status decides the first; a receipt that is gone shows the
   * server's sentence and opens nothing.
   */
  const open = async (item: AppNotification) => {
    if (!item.read) void notifications.markRead(item.id);
    setProblem(null);
    let status: string | undefined;
    if (needsReceiptStatus(item)) {
      try {
        status = await (receipts ?? getContainer().receipts).statusOf(receiptIdOf(item) as number);
      } catch (error) {
        setProblem(receiptErrorSentence(error instanceof ReceiptsError ? error : new ReceiptsError('unexpected', String(error)), 'load'));
        return;
      }
    }
    const target = notificationTarget(item, status);
    if (!target) return;
    const params = { id: String(target.receiptId) };
    if (target.screen === 'review') router.push({ pathname: '/scan/review', params });
    else router.push({ pathname: '/receipt/[id]', params });
  };

  const groups = state.status === 'loaded' ? groupByDay(state.data.items, now()) : null;

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]} testID="notifications">
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton}>
          <LineIcon name="back" />
        </Pressable>
        <AppText cap color="ink" accessibilityRole="header">
          Notifications
        </AppText>
        <View style={styles.iconButton} />
      </View>

      {state.status === 'loading' ? <ActivityIndicator style={styles.message} color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
      {state.status === 'failed' ? (
        <View style={styles.message}>
          <AppText size={14} color="inkMuted">
            The server could not send your notifications.
          </AppText>
          <TextLink label="Try again" onPress={() => void load()} />
        </View>
      ) : null}
      {groups ? (
        <ScrollView style={styles.fill} contentContainerStyle={styles.scroll}>
          <PaperSheet on="bg" tear={null} outerStyle={styles.rollPlace} style={styles.roll} testID="notifications-roll">
            {problem ? (
              <AppText size={13} color="redText" style={styles.problem} accessibilityLiveRegion="polite" testID="notifications-problem">
                {problem}
              </AppText>
            ) : null}
            {groups.today.length === 0 && groups.earlier.length === 0 ? (
              <AppText size={14} color="noteText" style={styles.empty}>
                Nothing yet. Reminders for your subscriptions and budgets show up here.
              </AppText>
            ) : null}
            {groups.today.length > 0 ? <Group title="Today" items={groups.today} now={now()} subscriptions={subs} onAnswered={() => void load()} onOpen={open} /> : null}
            {groups.earlier.length > 0 ? <Group title="Earlier" items={groups.earlier} now={now()} subscriptions={subs} onAnswered={() => void load()} onOpen={open} /> : null}
          </PaperSheet>
        </ScrollView>
      ) : null}
    </View>
  );
}

type Open = (item: AppNotification) => Promise<void>;

function Group({ title, items, now, subscriptions, onAnswered, onOpen }: { title: string; items: AppNotification[]; now: Date; subscriptions: SubscriptionsService; onAnswered: () => void; onOpen: Open }) {
  return (
    <View>
      <View style={styles.groupHead}>
        <AppText cap color="ink" accessibilityRole="header">
          {title}
        </AppText>
      </View>
      {items.map((item) => {
        const question = renewalQuestion(item);
        return question && question.answer === null ? (
          <Question key={item.id} item={item} question={question} now={now} subscriptions={subscriptions} onAnswered={onAnswered} />
        ) : (
          <Item key={item.id} item={item} now={now} onOpen={onOpen} />
        );
      })}
    </View>
  );
}

function labelColor(item: AppNotification): 'cobalt' | 'redText' | 'capLabel' {
  if (item.kind === 'budget_limit_reached') return 'redText';
  if (item.kind.startsWith('subscription')) return 'cobalt';
  return 'capLabel';
}

function Item({ item, now, onOpen }: { item: AppNotification; now: Date; onOpen: Open }) {
  // Only a notification about a receipt opens something; the others stay as they were.
  const opens = receiptIdOf(item) !== null;
  return (
    <Pressable
      accessibilityRole={opens ? 'button' : undefined}
      disabled={!opens}
      onPress={() => void onOpen(item)}
      style={styles.item}
      testID={`notification-${item.id}`}
    >
      <View style={styles.between}>
        <View style={styles.label}>
          {!item.read ? <View style={styles.dot} accessibilityLabel="New" /> : null}
          <AppText cap color={labelColor(item)}>
            {kindLabel(item)}
          </AppText>
        </View>
        <AppText font="mono" size={11.5} color="inkSoft">
          {when(item.createdAt, now)}
        </AppText>
      </View>
      <AppText size={15} weight={600} style={styles.title}>
        {item.title}
      </AppText>
      <AppText size={14} color="noteText">
        {item.body}
      </AppText>
      <DashedLine style={styles.rule} />
    </Pressable>
  );
}

function Question({ item, question, now, subscriptions, onAnswered }: { item: AppNotification; question: RenewalQuestion; now: Date; subscriptions: SubscriptionsService; onAnswered: () => void }) {
  const [amount, setAmount] = useState<string | null>(null); // null: the subscription's amount, unchanged
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<'paid' | 'skipped' | null>(null);
  const shown = formatMoney(question.amount, question.currency);

  async function answer(choice: 'paid' | 'skipped') {
    if (busy) return;
    let changed: string | undefined;
    if (choice === 'paid' && amount !== null) {
      const checked = checkAmount(amount, question.currency);
      if ('problem' in checked) {
        setProblem(problemSentence(checked.problem, question.currency));
        return;
      }
      changed = checked.amount;
    }
    setBusy(choice);
    try {
      await subscriptions.answer(question.subscriptionId, question.paymentDate, choice, changed);
      onAnswered();
    } catch (error) {
      setProblem(subscriptionErrorSentence(error instanceof SubscriptionsError ? error : new SubscriptionsError('unexpected', String(error)), 'answer'));
      setBusy(null);
    }
  }

  return (
    <View style={styles.question} testID={`question-${item.id}`}>
      <View style={styles.between}>
        <AppText cap color="cobalt">
          {kindLabel(item)}
        </AppText>
        <AppText font="mono" size={11.5} color="inkSoft">
          {when(item.createdAt, now)}
        </AppText>
      </View>
      <AppText size={17} weight={600} style={styles.title}>
        {item.title}
      </AppText>
      {amount === null ? (
        <Pressable accessibilityRole="button" accessibilityLabel={`${shown}. Change the amount`} onPress={() => setAmount(question.amount.replace(/\.00$/, ''))} testID={`question-amount-${item.id}`}>
          <AppText font="mono" size={14} color="noteText">
            {shown} · <AppText size={14} color="cobalt">Changed price?</AppText>
          </AppText>
        </Pressable>
      ) : (
        <TextField
          label="Amount this time"
          value={amount}
          onChangeText={(value) => {
            setAmount(value);
            setProblem(null);
          }}
          keyboardType="decimal-pad"
          autoFocus
        />
      )}
      {problem ? (
        <AppText size={13} color="redText" style={styles.problem} accessibilityLiveRegion="polite">
          {problem}
        </AppText>
      ) : null}
      <View style={styles.answers}>
        <View style={styles.half}>
          <Button kind="secondary" label="Not this time" onPress={() => void answer('skipped')} busy={busy === 'skipped'} disabled={busy === 'paid'} testID={`question-skip-${item.id}`} />
        </View>
        <View style={styles.half}>
          <Button label="Yes, add it" onPress={() => void answer('paid')} busy={busy === 'paid'} disabled={busy === 'skipped'} testID={`question-paid-${item.id}`} />
        </View>
      </View>
      <AppText size={12.5} color="noteText" style={styles.note}>
        Yes adds it to your invoice for that month, like a receipt.
      </AppText>
      <DashedLine style={styles.rule} />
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
  rollPlace: { marginTop: 6, marginHorizontal: 14 },
  roll: { paddingHorizontal: 18, paddingBottom: 10 },
  empty: { paddingVertical: 18, lineHeight: 20 },
  groupHead: { paddingTop: 16, paddingBottom: 8, borderBottomWidth: 1, borderBottomColor: colors.ink },
  item: { paddingTop: 12, gap: 3 },
  question: { paddingTop: 14, gap: 4, backgroundColor: colors.cobaltTint, marginHorizontal: -10, paddingHorizontal: 10 },
  between: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  label: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: colors.cobalt },
  title: { marginTop: 4 },
  answers: { flexDirection: 'row', gap: 10, marginTop: 10 },
  half: { flex: 1 },
  note: { marginTop: 8 },
  problem: { marginTop: 4 },
  rule: { marginTop: 12 },
});
