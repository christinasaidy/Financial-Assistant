import { StyleSheet, View } from 'react-native';

import { categoryInk, colors } from '@/shared/theme';
import { AppText, Icon, ReceiptRow, SectionSheet, TextLink } from '@/shared/ui';

import { itemCountWords } from '../domain/rules';
import type { RecentReceipt } from '../domain/types';
import { receiptAmount, receiptApproxUsd, receiptDay } from './homeText';

type Props = {
  receipts: RecentReceipt[];
  onSeeAll: () => void;
  /** Opens a receipt's page. */
  onOpen: (id: number) => void;
};

/**
 * Recent receipts on its own sheet (D088, as Coming up on the design canvas's C2): the title with "See all", a rule,
 * and rows with the date block, the shop's letter tile and the shop over "Groceries · 9 items" in the category's ink
 * (D070), and the amount (≈ dollars under pounds), dashed rules between them. With no receipts: the dashed box of screen 04.
 */
export function RecentReceipts({ receipts, onSeeAll, onOpen }: Props) {
  if (receipts.length === 0) {
    return (
      <View style={styles.emptyPlace}>
        <AppText cap color="ink" accessibilityRole="header">
          Recent receipts
        </AppText>
        <View style={styles.emptyBox} testID="recent-empty">
          <Icon name="receipts" size={30} color="inkMuted" />
          <View style={styles.emptyText}>
            <AppText weight={500} size={15}>
              No receipts yet
            </AppText>
            <AppText size={13} color="inkMuted">
              Tap Scan below to add your first one.
            </AppText>
          </View>
        </View>
      </View>
    );
  }
  return (
    <SectionSheet title="Recent receipts" right={<TextLink label="See all" onPress={onSeeAll} align="center" testID="recent-see-all" />} testID="recent">
      <View style={styles.list}>
        {receipts.map((receipt, index) => (
          <Row key={receipt.id} receipt={receipt} first={index === 0} onOpen={onOpen} />
        ))}
      </View>
    </SectionSheet>
  );
}

function Row({ receipt, first, onOpen }: { receipt: RecentReceipt; first: boolean; onOpen: (id: number) => void }) {
  const { day, month } = receiptDay(receipt);
  return (
    <ReceiptRow
      on="paper"
      ruleAbove={!first}
      day={day}
      month={month}
      name={receipt.shopName ?? 'Receipt'}
      subLead={receipt.category}
      subInk={categoryInk(receipt.category)}
      sub={itemCountWords(receipt.itemCount)}
      tile
      logo={receipt.merchant}
      amount={receiptAmount(receipt)}
      approx={receiptApproxUsd(receipt)}
      onPress={() => onOpen(receipt.id)}
      testID={`recent-${receipt.id}`}
    />
  );
}

const styles = StyleSheet.create({
  list: { borderTopWidth: 1, borderTopColor: colors.ruleSoft },
  emptyPlace: { marginTop: 18, marginHorizontal: 20 },
  emptyBox: {
    marginTop: 10,
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: colors.dashedBg,
    borderRadius: 6,
    paddingVertical: 20,
    paddingHorizontal: 18,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
  },
  emptyText: { flex: 1, gap: 3 },
});
