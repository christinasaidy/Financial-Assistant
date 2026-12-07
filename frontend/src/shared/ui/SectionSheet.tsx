import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText } from './AppText';
import { PaperSheet } from './paper';

type Props = {
  title: string;
  /** Beside the title on the right: "See all", "How?" or a cap like "BY 30 NOV". */
  right?: ReactNode;
  children?: ReactNode;
  /** The first section under the invoice sits 16 px under it, the others 14 px under the one before. */
  first?: boolean;
  testID?: string;
};

/**
 * A section of Home on its own sheet (D088, design canvas Z1 and C2): the invoice's paper and shadow, square, no
 * torn edge, 14 px from the screen's sides; the title (Geist 600 18) with a link or cap on the right, 10 px above the
 * content.
 */
export function SectionSheet({ title, right, children, first = false, testID }: Props) {
  return (
    <PaperSheet tear={null} style={styles.sheet} outerStyle={first ? styles.first : styles.next} testID={testID}>
      <View style={styles.head}>
        <AppText weight={600} size={18} tracking={-0.01} accessibilityRole="header">
          {title}
        </AppText>
        {right}
      </View>
      {children}
    </PaperSheet>
  );
}

const styles = StyleSheet.create({
  first: { marginHorizontal: 14, marginTop: 16 },
  next: { marginHorizontal: 14, marginTop: 14 },
  sheet: { paddingTop: 14, paddingHorizontal: 16, paddingBottom: 16 },
  head: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-end', marginBottom: 10, minHeight: 24 },
});
