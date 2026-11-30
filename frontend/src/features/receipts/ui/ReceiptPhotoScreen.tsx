import { useLocalSearchParams, useRouter } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useCallback } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, LineIcon, ZoomablePhoto, canPinchToZoom } from '@/shared/ui';

import type { ReceiptsService } from '../application/receiptsService';
import { useReceiptsService } from './useReceipts';

type Props = { service?: ReceiptsService };

/**
 * A receipt's photo, full screen (D064), opened from the thumbnail on its page: dark like the camera, Close, the
 * shop over the date, the photo fitted whole, "Pinch to zoom". The page passes the shop and the date, so nothing
 * loads but the photo.
 */
export function ReceiptPhotoScreen({ service }: Props) {
  const receipts = useReceiptsService(service);
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const params = useLocalSearchParams<{ id: string; shop?: string; when?: string }>();
  const shop = params.shop || 'Receipt';
  const id = Number(params.id);
  const loadPhoto = useCallback(() => receipts.photo(id), [receipts, id]);

  return (
    <View style={[styles.screen, { paddingTop: insets.top, paddingBottom: insets.bottom }]} testID="receipt-photo">
      <StatusBar style="light" />
      <View style={styles.bar}>
        <Pressable accessibilityRole="button" accessibilityLabel="Close the photo" onPress={() => router.back()} style={styles.iconButton} testID="photo-close">
          <LineIcon name="close" color="cameraInk" />
        </Pressable>
        <View style={styles.title}>
          <AppText weight={600} size={16} color="cameraInk" numberOfLines={1} accessibilityRole="header">
            {shop}
          </AppText>
          {params.when ? (
            <AppText font="mono" size={11.5} color="cameraHint" style={styles.when}>
              {params.when}
            </AppText>
          ) : null}
        </View>
        <View style={styles.iconButton} />
      </View>

      <ZoomablePhoto load={loadPhoto} label={`Photo of the ${shop} receipt`} style={styles.photo} testID="photo-view" />

      {canPinchToZoom ? (
        <AppText font="mono" size={11.5} color="cameraHint" style={styles.hint}>
          Pinch to zoom
        </AppText>
      ) : (
        <View style={styles.hintSpace} />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.cameraBg },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  title: { flex: 1, alignItems: 'center' },
  when: { marginTop: 2 },
  photo: { flex: 1, marginTop: 12, marginHorizontal: 14 },
  hint: { textAlign: 'center', paddingTop: 14, paddingBottom: 30 },
  hintSpace: { height: 30 },
});
