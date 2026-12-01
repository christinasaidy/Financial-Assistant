import { StyleSheet, View } from 'react-native';

import { colors } from '@/shared/theme';
import { AppText, ReceiptRow, TextLink } from '@/shared/ui';

import { comingUp, isDueSoon, type SubscriptionList } from '../domain';
import { amountText, approxText, dayBlock, subline } from './subscriptionsText';

type Props = {
  list: SubscriptionList;
  today: Date;
  onSeeAll: () => void;
  onOpen: (id: number) => void;
};

/**
 * Home's COMING UP (D065), between the invoice and the recent receipts: the next two payments as rows like the
 * recent receipts, the subline in cobalt when one is due within its reminder. Nothing when there are none.
 */
export function ComingUp({ list, today, onSeeAll, onOpen }: Props) {
  const next = comingUp(list.subscriptions);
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
              hint="Opens your subscriptions"
              onPress={() => onOpen(item.id)}
              testID={`coming-up-${item.id}`}
            />
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 14, marginHorizontal: 20, marginBottom: 2, minHeight: 36 },
  list: { marginHorizontal: 20, borderTopWidth: 1, borderTopColor: colors.ink },
});
