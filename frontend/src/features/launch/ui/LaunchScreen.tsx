import { StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors } from '@/shared/theme';
import { AppText, Logo } from '@/shared/ui';

/**
 * The launch screen (D089, design canvas L2): on Home's grey, the logo (D070) at 88 px in the middle, "Fatourati"
 * (Geist 600 28) and the tagline under it, and the invoice number as a quiet cap line at the bottom. The native
 * splash (app.json) is the same grey with the same tile in the same place, so a build shows one screen from tap to
 * ready (Expo Go shows its own loader first).
 * Static: no animation (DESIGN.md §1). It stays as long as the saved session takes to check.
 */
export function LaunchScreen() {
  const insets = useSafeAreaInsets();
  return (
    <View style={styles.screen} testID="launch-screen">
      <Logo size={LOGO} />
      <View style={styles.under}>
        <AppText weight={600} size={28} tracking={-0.02} accessibilityRole="header">
          Fatourati
        </AppText>
        <AppText font="mono" size={13} color="fieldLabel" style={styles.tagline}>
          Every crumpled receipt, flattened out and accounted for.
        </AppText>
      </View>
      <AppText cap style={[styles.foot, { bottom: insets.bottom + 10 }]}>
        Invoice Nº 0001 · USD · LBP
      </AppText>
    </View>
  );
}

/** The logo's size, here and in the native splash (app.json, imageWidth). */
const LOGO = 88;

const styles = StyleSheet.create({
  // The logo sits exactly in the middle, where the native splash draws it, so nothing moves when this screen takes
  // over; the name and tagline hang 18 px under it.
  screen: { flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center' },
  under: { position: 'absolute', top: '50%', left: 40, right: 40, marginTop: LOGO / 2 + 18, alignItems: 'center' },
  tagline: { marginTop: 18, maxWidth: 260, textAlign: 'center', lineHeight: 19.5 },
  foot: { position: 'absolute', left: 0, right: 0, textAlign: 'center' },
});
