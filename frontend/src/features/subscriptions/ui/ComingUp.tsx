import { StyleSheet, View } from 'react-native';

import { categoryInk, colors } from '@/shared/theme';
import { AppText, DashedLine, ReceiptRow, TextLink } from '@/shared/ui';

import { comingUp, isDueSoon, type SubscriptionList } from '../domain';
import { amountText, approxText, dayBlock, subline } from './subscriptionsText';

type Props = {
  list: SubscriptionList;
  today: Date;
  onSeeAll: () => void;
  onOpen: (id: number) => void;
  /** Category names by id, for each row's tile ink (D070); without it every tile takes the Subscriptions ink. */
  categoryNames?: ReadonlyMap<number, string>;
  /** Opens the form for a new subscription, from the invite shown while there are none (D066). */
  onAdd: () => void;
};

/**
 * Home's COMING UP (D065), between the invoice and the recent receipts: the next two payments as rows like the
 * recent receipts, the subline in cobalt when one is due within its reminder. While there are none, a quiet invite
 * to add the first one (D066): without it the Subscriptions page could not be reached.
 */
export function ComingUp({ list, today, onSeeAll, onOpen, onAdd, categoryNames }: Props) {
  const next = comingUp(list.subscriptions);
  if (list.subscriptions.length === 0) return <Invite onAdd={onAdd} />;
  if (next.length === 0) return null;
  return (
    <View testID="coming-up">
      <View style={styles.head}>
        <AppText cap color="ink" accessibilityRole="header">
          Coming up
        </AppText>
        <TextLink label="See all" onPress={onSeeAll} align="center" testID="coming-up-see-all" />
      </View>
      <View style={styles.list}>
        {next.map((item) => {
          const { day, month } = dayBlock(item.nextPayment);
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
              approx={approxText(item, list.lbpPerUsd)}
              tileInk={categoryInk(item.categoryId === null ? null : (categoryNames?.get(item.categoryId) ?? 'Subscriptions'))}
              logo={item.merchant}
              hint="Opens the subscription"
              onPress={() => onOpen(item.id)}
              testID={`coming-up-${item.id}`}
            />
          );
        })}
      </View>
    </View>
  );
}

function Invite({ onAdd }: { onAdd: () => void }) {
  return (
    <View testID="coming-up-invite">
      <View style={styles.head}>
        <AppText cap color="ink" accessibilityRole="header">
          Coming up
        </AppText>
      </View>
      <View style={styles.list}>
        <View style={styles.invite}>
          <AppText size={14} color="inkMuted">
            Pay for something every month?
          </AppText>
          <TextLink label="Add a subscription" onPress={onAdd} testID="coming-up-add" />
        </View>
        <DashedLine color="dashedBg" />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 14, marginHorizontal: 20, marginBottom: 2, minHeight: 36 },
  list: { marginHorizontal: 20, borderTopWidth: 1, borderTopColor: colors.ink },
  invite: { paddingVertical: 12, gap: 4 },
});
