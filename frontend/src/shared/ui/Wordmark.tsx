import { StyleSheet, View } from 'react-native';

import { AppText } from './AppText';
import { Logo } from './Logo';

/**
 * The wordmark (D070, D089): the logo, the ف tile at 30 px, with "Fatourati" in Geist 600 18 beside it, 10 px apart.
 * Home's header and the sign-in screens draw this same one. VoiceOver reads it as "Fatourati".
 */
export function Wordmark({ testID = 'wordmark' }: { testID?: string }) {
  return (
    <View style={styles.row} accessible accessibilityLabel="Fatourati" accessibilityRole="header" testID={testID}>
      <Logo size={30} />
      <AppText weight={600} size={18} tracking={-0.01}>
        Fatourati
      </AppText>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
});
