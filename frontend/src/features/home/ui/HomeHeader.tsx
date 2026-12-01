import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, LineIcon, Logo, type LineIconName } from '@/shared/ui';

/**
 * Home's header (DESIGN.md §4): the logo, the ف tile, with "Fatourati" beside it (D070), and on the right the account button, which opens settings
 * (D045), then the bell, which opens the Notifications page (D065), each a 44 px button with a 20 px line icon.
 */
export function HomeHeader({ unread = 0 }: { unread?: number }) {
  const router = useRouter();
  return (
    <View style={styles.header}>
      <View style={styles.brand} accessible accessibilityLabel="Fatourati" accessibilityRole="header" testID="home-brand">
        <Logo size={30} />
        <AppText weight={600} size={18} tracking={-0.01}>
          Fatourati
        </AppText>
      </View>
      <View style={styles.actions}>
        <IconButton icon="account" label="Account and settings" onPress={() => router.navigate('/settings')} testID="home-settings" />
        {/* The bell opens the Notifications page; a cobalt dot while something is unread (D065). */}
        <IconButton
          icon="bell"
          label={unread > 0 ? `Notifications, ${unread} new` : 'Notifications'}
          onPress={() => router.navigate('/notifications')}
          dot={unread > 0}
          testID="home-notifications"
        />
      </View>
    </View>
  );
}

function IconButton({ icon, label, onPress, dot = false, testID }: { icon: LineIconName; label: string; onPress?: () => void; dot?: boolean; testID: string }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      onPress={onPress}
      style={({ pressed }) => [styles.button, { opacity: pressed ? 0.6 : 1 }]}
      testID={testID}
    >
      <LineIcon name={icon} />
      {dot ? <View style={styles.dot} testID={`${testID}-dot`} /> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingTop: 12,
    paddingRight: 12,
    paddingBottom: 4,
    paddingLeft: 20,
  },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  actions: { flexDirection: 'row' },
  button: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  dot: { position: 'absolute', top: 11, right: 12, width: 7, height: 7, borderRadius: 4, backgroundColor: colors.cobalt },
});
