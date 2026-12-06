import { StyleSheet, View } from 'react-native';

import { colors } from '@/shared/theme';
import { AppText, ReceiptRow, SectionSheet, TextLink } from '@/shared/ui';

import { comingUp, isDueSoon, type SubscriptionList } from '../domain';
import { amountText, approxText, dayBlock, subline } from './subscriptionsText';

type Props = {
  list: SubscriptionList;
  today: Date;
  onSeeAll: () => void;
  onOpen: (id: number) => void;
  /** Opens the form for a new subscription, from the invite shown while there are none (D066). */
  onAdd: () => void;
};

/**
 * Home's Coming up (D065), between the forecast and the recent receipts, on its own sheet (D088, design canvas C2):
 * the title with "See all", then the next two payments as rows like the recent receipts, the subline in cobalt when
 * one is due within its reminder. While there are none, a quiet invite to add the first one (D066): without it the
 * Subscriptions page could not be reached.
 */
export function ComingUp({ list, today, onSeeAll, onOpen, onAdd }: Props) {
  const next = comingUp(list.subscriptions);
  if (list.subscriptions.length === 0) return <Invite onAdd={onAdd} />;
  if (next.length === 0) return null;
  return (
    <SectionSheet title="Coming up" right={<TextLink label="See all" onPress={onSeeAll} align="center" testID="coming-up-see-all" />} testID="coming-up">
      <View style={styles.list}>
        {next.map((item, index) => {
          const { day, month } = dayBlock(item.nextPayment);
          return (
            <ReceiptRow
              key={item.id}
              on="paper"
              ruleAbove={index > 0}
              day={day}
              month={month}
              name={item.name}
              sub={subline(item, today)}
              subStrong={isDueSoon(item, today)}
              amount={amountText(item)}
              approx={approxText(item, list.lbpPerUsd)}
              tile
              logo={item.merchant}
              hint="Opens the subscription"
              onPress={() => onOpen(item.id)}
              testID={`coming-up-${item.id}`}
            />
          );
        })}
      </View>
    </SectionSheet>
  );
}

function Invite({ onAdd }: { onAdd: () => void }) {
  return (
    <SectionSheet title="Coming up" testID="coming-up-invite">
      <View style={[styles.list, styles.invite]}>
        <AppText size={14} color="inkSoft">
          Pay for something every month?
        </AppText>
        <TextLink label="Add a subscription" onPress={onAdd} testID="coming-up-add" />
      </View>
    </SectionSheet>
  );
}

const styles = StyleSheet.create({
  list: { borderTopWidth: 1, borderTopColor: colors.ruleSoft },
  invite: { paddingTop: 12, gap: 4 },
});
