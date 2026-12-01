import { Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { colors } from '../theme';
import { AppText } from './AppText';

export type Showing = 'details' | 'photo';

const CHOICES = [
  { value: 'details', label: 'Details' },
  { value: 'photo', label: 'Photo' },
] as const;

/**
 * Details / Photo above a receipt (D064, D075), drawn like the USD / LBP switch: Review and a receipt's page show
 * the receipt's values or the photo it was read from in the same place.
 */
export function DetailsPhotoSwitch({ value, onChange, style }: { value: Showing; onChange: (value: Showing) => void; style?: StyleProp<ViewStyle> }) {
  return (
    <View accessibilityRole="tablist" accessibilityLabel="What to show" style={[styles.track, style]}>
      {CHOICES.map((choice) => {
        const chosen = choice.value === value;
        return (
          <Pressable
            key={choice.value}
            accessibilityRole="tab"
            accessibilityLabel={choice.label}
            accessibilityState={{ selected: chosen }}
            onPress={() => onChange(choice.value)}
            style={[styles.segment, chosen ? styles.chosen : null]}
            testID={`showing-${choice.value}`}
          >
            <AppText weight={chosen ? 600 : 500} size={13} color={chosen ? 'ink' : 'inkSoft'}>
              {choice.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  track: { flexDirection: 'row', padding: 2, borderRadius: 9, backgroundColor: colors.smallTrack },
  segment: { flex: 1, minHeight: 34, borderRadius: 7, alignItems: 'center', justifyContent: 'center' },
  chosen: {
    backgroundColor: colors.paperClean,
    shadowColor: '#000000',
    shadowOpacity: 0.15,
    shadowRadius: 2,
    shadowOffset: { width: 0, height: 1 },
  },
});
