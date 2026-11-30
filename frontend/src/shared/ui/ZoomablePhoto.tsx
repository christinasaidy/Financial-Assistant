import { useState } from 'react';
import { ActivityIndicator, Image, Platform, Pressable, ScrollView, StyleSheet, View, type LayoutChangeEvent, type ViewStyle } from 'react-native';

import { colors, touchTarget } from '../theme';
import { AppText } from './AppText';

/** An address the phone loads the photo from, with the headers to send (the session's token). */
export type PhotoAddress = { uri: string; headers: Record<string, string> };

type Props = {
  source: PhotoAddress;
  /** What VoiceOver says for the photo: "Photo of the Spinneys receipt". */
  label: string;
  style?: ViewStyle;
  testID?: string;
};

/** Pinching zooms up to this many times the fitted size. */
const MAX_ZOOM = 4;

/**
 * A receipt's photo on the camera's dark frame (D064), fitted whole and pinch to zoom. Zooming uses the iOS scroll
 * view's own zoom; on Android the photo is shown fitted. While it loads a spinner shows; if it cannot load, a
 * sentence and Try again.
 */
export function ZoomablePhoto({ source, label, style, testID }: Props) {
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [state, setState] = useState<'loading' | 'loaded' | 'failed'>('loading');
  const [attempt, setAttempt] = useState(0);

  const measure = (event: LayoutChangeEvent) => {
    const { width, height } = event.nativeEvent.layout;
    setSize((current) => (current && current.width === width && current.height === height ? current : { width, height }));
  };

  return (
    <View style={[styles.frame, style]} onLayout={measure} testID={testID}>
      {size ? (
        <ScrollView
          style={StyleSheet.absoluteFill}
          contentContainerStyle={{ width: size.width, height: size.height }}
          maximumZoomScale={MAX_ZOOM}
          minimumZoomScale={1}
          bouncesZoom
          centerContent
          showsHorizontalScrollIndicator={false}
          showsVerticalScrollIndicator={false}
        >
          <Image
            key={attempt}
            source={{ uri: source.uri, headers: source.headers }}
            accessibilityLabel={label}
            accessibilityRole="image"
            resizeMode="contain"
            onLoad={() => setState('loaded')}
            onError={() => setState('failed')}
            style={{ width: size.width, height: size.height }}
            testID={testID ? `${testID}-image` : undefined}
          />
        </ScrollView>
      ) : null}
      {state === 'loading' ? <ActivityIndicator style={styles.center} color={colors.cameraHint} accessibilityLabel="Loading the photo" /> : null}
      {state === 'failed' ? (
        <View style={styles.center}>
          <AppText size={14} color="cameraHint" style={styles.sentence}>
            The photo could not be loaded.
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Try again"
            onPress={() => {
              setState('loading');
              setAttempt((value) => value + 1);
            }}
            style={styles.retry}
            testID={testID ? `${testID}-retry` : undefined}
          >
            <AppText weight={500} size={14} color="cameraInk">
              Try again
            </AppText>
          </Pressable>
        </View>
      ) : null}
    </View>
  );
}

/** "Pinch to zoom" only where pinching works. */
export const canPinchToZoom = Platform.OS === 'ios';

const styles = StyleSheet.create({
  frame: { backgroundColor: colors.cameraFrame, overflow: 'hidden' },
  center: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 24 },
  sentence: { textAlign: 'center' },
  retry: { minHeight: touchTarget, justifyContent: 'center', paddingHorizontal: 12 },
});
