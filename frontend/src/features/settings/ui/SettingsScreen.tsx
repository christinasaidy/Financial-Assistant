import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { AccessibilityInfo, Alert, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import type { Gender } from '@/features/auth/domain/types';
import { messageForDeleteError } from '@/features/auth/ui/authMessages';
import { useSession } from '@/features/auth/ui/SessionProvider';
import type { MemoriesService } from '@/features/memories/application/memoriesService';
import { memoriesServiceOf } from '@/features/memories/ui/useMemoriesService';
import { colors, radius, touchTarget } from '@/shared/theme';
import { AppText, Button, LineIcon, PaperSheet } from '@/shared/ui';

const genderLabels: Record<Gender, string> = {
  female: 'Female',
  male: 'Male',
  prefer_not_to_say: 'Prefer not to say',
};

/**
 * What deleting says it deletes (D063). The backend tells whether it deletes the Microsoft sign-in too: when it is
 * not set up to, signing in again works, and starts a new, empty account.
 */
const DELETE_WARNING = {
  withSignIn:
    'This permanently deletes your account and all your data, including receipts, budgets and chats. ' +
    "You'll be signed out and won't be able to sign in with this account again.\n\n" +
    "This can't be undone.",
  withoutSignIn:
    'This permanently deletes your Fatourati data, including receipts, budgets and chats, and signs you out. ' +
    'Your Microsoft sign-in is kept: signing in with it again starts a new, empty account.\n\n' +
    "This can't be undone.",
};

/**
 * Settings (D044, D045), opened from the account button on Home. Not in the design, so it is built from its parts: the
 * receipt screen's top bar (Back, a cap title), a creased sheet with ACCOUNT and a cap label over each of first name,
 * family name, gender and email (what the account lacks is left out), then outlined Sign out and Delete account
 * buttons. Deleting asks first, as removing a budget does. Since D082 a second sheet, ASSISTANT, has one row: Memories,
 * how many, ›, which opens the Memories page.
 */
export function SettingsScreen({ memoriesService }: { memoriesService?: MemoriesService } = {}) {
  const { user, signOut, deleteAccount } = useSession();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [memoryCount, setMemoryCount] = useState<number | null>(null);

  // Counted again each time Settings shows, so it is right after forgetting some on the Memories page.
  useFocusEffect(
    useCallback(() => {
      let current = true;
      memoriesServiceOf(memoriesService)
        .list()
        .then((memories) => current && setMemoryCount(memories.length))
        .catch(() => current && setMemoryCount(null));
      return () => {
        current = false;
      };
    }, [memoriesService]),
  );

  const details = [
    { label: 'First name', value: user?.firstName },
    { label: 'Family name', value: user?.surname },
    { label: 'Gender', value: user?.gender ? genderLabels[user.gender] : null },
    { label: 'Email', value: user?.email, testID: 'settings-email' },
  ];

  function confirmDelete() {
    const warning = user?.deletesSignIn ? DELETE_WARNING.withSignIn : DELETE_WARNING.withoutSignIn;
    Alert.alert('Delete your account?', warning, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: async () => {
          setDeleting(true);
          setError(null);
          try {
            await deleteAccount();
            // Signed out: this screen goes away with the session.
          } catch (failure) {
            const message = messageForDeleteError(failure);
            setError(message);
            AccessibilityInfo.announceForAccessibility(message);
            setDeleting(false);
          }
        },
      },
    ]);
  }

  return (
    <View style={styles.screen}>
      <ScrollView contentContainerStyle={{ paddingTop: insets.top, paddingBottom: insets.bottom + 24 }} testID="settings-scroll">
        <View style={styles.bar}>
          <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.iconButton} testID="settings-back">
            <LineIcon name="back" />
          </Pressable>
          <AppText cap color="ink" accessibilityRole="header">
            Settings
          </AppText>
          <View style={styles.iconButton} />
        </View>

        <PaperSheet on="bg" outerStyle={styles.sheetPlace} style={styles.sheet}>
          <AppText cap color="cobalt">
            Account
          </AppText>
          {details.map(({ label, value, testID }) =>
            value ? (
              <View key={label} style={styles.detail} accessible>
                <AppText cap>{label}</AppText>
                <AppText size={16} style={styles.value} testID={testID}>
                  {value}
                </AppText>
              </View>
            ) : null,
          )}
        </PaperSheet>

        <PaperSheet on="bg" outerStyle={styles.secondSheet} style={styles.assistantSheet}>
          <AppText cap color="cobalt">
            Assistant
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={memoryCount === null ? 'Memories' : `Memories, ${memoryCount}`}
            onPress={() => router.push('/memories')}
            style={({ pressed }) => [styles.row, pressed ? styles.pressed : null]}
            testID="settings-memories"
          >
            <AppText size={16}>Memories</AppText>
            <View style={styles.rowEnd}>
              {memoryCount !== null ? (
                <AppText font="mono" size={15} color="inkMuted" testID="settings-memory-count">
                  {memoryCount}
                </AppText>
              ) : null}
              <LineIcon name="chevronRight" size={16} color="inkMuted" />
            </View>
          </Pressable>
          <AppText size={13} color="inkMuted" style={styles.rowNote}>
            What the assistant remembers about you, and what it noticed in your chats.
          </AppText>
        </PaperSheet>

        <View style={styles.actions}>
          {error ? (
            <AppText size={14} color="redText" accessibilityLiveRegion="polite">
              {error}
            </AppText>
          ) : null}
          <Button kind="secondary" label="Sign out" onPress={() => void signOut()} disabled={deleting} testID="settings-sign-out" />
          <Button kind="secondary" label="Delete account" onPress={confirmDelete} busy={deleting} testID="settings-delete-account" />
        </View>
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  bar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingTop: 12, paddingHorizontal: 8, paddingBottom: 4 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  sheetPlace: { marginTop: 6, marginHorizontal: 14 },
  sheet: { paddingTop: 18, paddingHorizontal: 18, paddingBottom: 24 },
  detail: { marginTop: 16 },
  value: { marginTop: 3 },
  secondSheet: { marginTop: 16, marginHorizontal: 14 },
  assistantSheet: { paddingTop: 18, paddingHorizontal: 18, paddingBottom: 18 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: touchTarget + 2, marginTop: 8 },
  pressed: { opacity: 0.7 },
  rowEnd: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  rowNote: { lineHeight: 18.2 },
  actions: { marginTop: 20, marginHorizontal: 14, gap: 10 },
});
