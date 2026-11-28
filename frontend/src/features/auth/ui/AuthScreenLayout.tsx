import { ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors } from '@/shared/theme';
import { AppText, Button, PaperSheet, Wordmark } from '@/shared/ui';

import { ReceiptSlips } from './ReceiptSlips';

type Props = {
  /** The cobalt cap label at the top of the form sheet ("Sign in"). */
  eyebrow: string;
  /** The heading ("Let’s flatten these out."). */
  heading: string;
  /** The sentence under the heading. */
  sentence: string;
  /** Why signing in failed (no connection); shown above the button. */
  formError: string | null;
  submitLabel: string;
  onSubmit: () => void;
  busy: boolean;
};

/**
 * The reference places the wordmark 22 px from the top of a screen drawn without a status bar; here it sits
 * 8 px under the safe area, and the slips move down with it.
 */
const TOP_SHIFT = 8 - 22;
/** Where the form sheet starts in the reference (the slips run on under it to 330 px). */
const FORM_TOP = 282;

/**
 * The sign-in frame (design/screens/02-sign-in.png): on the grey background, the wordmark and four crumpled
 * receipt slips; below, the clean form sheet (`paperClean`, almost no crease, straight top edge, a shadow
 * above it) with the cobalt cap label, the heading, one sentence and the cobalt button (D054). Everything
 * scrolls, so large text sizes never cut anything off.
 */
export function AuthScreenLayout({ eyebrow, heading, sentence, formError, submitLabel, onSubmit, busy }: Props) {
  const insets = useSafeAreaInsets();
  const shift = insets.top + TOP_SHIFT;
  return (
    <View style={styles.screen}>
        <ScrollView style={styles.fill} contentContainerStyle={styles.content}>
          <View style={{ height: FORM_TOP + shift }}>
            <View style={[styles.wordmark, { top: 22 + shift }]}>
              <Wordmark />
            </View>
            <ReceiptSlips top={shift} />
          </View>

          <PaperSheet
            color="paperClean"
            crease={0.15}
            creaseTileWidth={520}
            tear={null}
            shadow={styles.formShadow}
            outerStyle={styles.formPlace}
            style={[styles.form, { paddingBottom: 22 + insets.bottom }]}
          >
            <View style={styles.between}>
              <AppText cap color="cobalt">
                {eyebrow}
              </AppText>
              <AppText cap color="capOnForm" accessibilityElementsHidden importantForAccessibility="no">
                Nº ————
              </AppText>
            </View>
            <AppText weight={600} size={25} tracking={-0.02} accessibilityRole="header" style={styles.heading}>
              {heading}
            </AppText>
            <AppText size={15} color="formSoft" style={styles.sentence}>
              {sentence}
            </AppText>

            {formError ? (
              <AppText size={14} color="redText" accessibilityLiveRegion="polite" style={styles.formError}>
                {formError}
              </AppText>
            ) : null}

            <View style={styles.button}>
              <Button label={submitLabel} onPress={onSubmit} busy={busy} />
            </View>
          </PaperSheet>
        </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  content: { flexGrow: 1 },
  wordmark: { position: 'absolute', left: 20, zIndex: 3 },
  formPlace: { flexGrow: 1, zIndex: 2 },
  formShadow: {
    shadowColor: 'rgb(30,30,35)',
    shadowOpacity: 0.16,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: -8 },
  },
  form: { flexGrow: 1, paddingTop: 30, paddingHorizontal: 22 },
  between: { flexDirection: 'row', justifyContent: 'space-between' },
  heading: { marginTop: 14, marginBottom: 4, lineHeight: 27.5 },
  sentence: { lineHeight: 21, marginBottom: 14 },
  formError: { marginTop: 16, lineHeight: 19 },
  button: { marginTop: 20 },
});
