import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { shortMonthName } from '@/shared/format/dates';
import { colors, touchTarget } from '@/shared/theme';
import { AppText, LineIcon, TextLink } from '@/shared/ui';

import type { MemoriesService } from '../application/memoriesService';
import type { Memory } from '../domain';
import { memoriesServiceOf } from './useMemoriesService';

type Props = {
  /** Defaults to the app's MemoriesService from the container; tests pass one built on a fake. */
  service?: MemoriesService;
};

type State = { status: 'loading' } | { status: 'failed'; message: string } | { status: 'ready'; memories: Memory[] };

/** "From a chat · 5 Dec" or "You told it · 1 Dec" (D082). */
export function memorySource(memory: Memory): string {
  const date = new Date(memory.savedAt);
  return `${memory.origin === 'noticed' ? 'From a chat' : 'You told it'} · ${date.getDate()} ${shortMonthName(date)}`;
}

const FAILED = "Can't reach Fatourati. Check your connection and try again.";

/**
 * The Memories page (D082), opened from Settings and from a Noted line under an answer: every memory, newest first, with
 * where it came from and when, × to forget one at once, and Forget everything, which asks first. Full screen on the
 * clean paper, like the Category page.
 */
export function MemoriesScreen({ service }: Props) {
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const [state, setState] = useState<State>({ status: 'loading' });
  const [problem, setProblem] = useState<string | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const load = useCallback(async () => {
    try {
      const memories = await memoriesServiceOf(service).list();
      if (mounted.current) setState({ status: 'ready', memories });
    } catch {
      if (mounted.current) setState({ status: 'failed', message: FAILED });
    }
  }, [service]);

  useFocusEffect(
    useCallback(() => {
      void load();
    }, [load]),
  );

  function retry() {
    setState({ status: 'loading' });
    void load();
  }

  function fail() {
    setProblem(FAILED);
    AccessibilityInfo.announceForAccessibility(FAILED);
  }

  async function forget(memory: Memory) {
    setProblem(null);
    try {
      await memoriesServiceOf(service).forget(memory.id);
      setState((now) => (now.status === 'ready' ? { status: 'ready', memories: now.memories.filter((m) => m.id !== memory.id) } : now));
    } catch {
      fail();
    }
  }

  function confirmForgetAll(count: number) {
    Alert.alert(
      'Forget everything?',
      `The assistant forgets all ${count} memories: the ones you asked for and the ones it noticed. This can't be undone.`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Forget',
          style: 'destructive',
          onPress: async () => {
            setProblem(null);
            try {
              await memoriesServiceOf(service).forgetAll();
              setState({ status: 'ready', memories: [] });
            } catch {
              fail();
            }
          },
        },
      ],
    );
  }

  return (
    <View style={styles.screen}>
      <ScrollView contentContainerStyle={[styles.page, { paddingTop: 12 + insets.top, paddingBottom: 26 + insets.bottom }]} testID="memories-page">
        <View style={styles.top}>
          <Pressable accessibilityRole="button" accessibilityLabel="Back" onPress={() => router.back()} style={styles.back} testID="memories-back">
            <LineIcon name="back" />
          </Pressable>
          <AppText cap color="cobalt">
            Memories
          </AppText>
        </View>
        <AppText weight={600} size={25} tracking={-0.02} accessibilityRole="header" style={styles.heading}>
          What the assistant remembers
        </AppText>
        <AppText size={14} color="inkMuted" style={styles.intro}>
          It reads these before every answer. Arabizi Beta never sees them.
        </AppText>

        {state.status === 'loading' ? <ActivityIndicator color={colors.inkMuted} style={styles.loading} testID="memories-loading" /> : null}
        {state.status === 'failed' ? (
          <View style={styles.failed}>
            <AppText size={14} color="redText" accessibilityLiveRegion="polite">
              {state.message}
            </AppText>
            <TextLink label="Try again" onPress={retry} />
          </View>
        ) : null}
        {state.status === 'ready' && state.memories.length === 0 ? (
          <View style={styles.empty}>
            <AppText size={15} color="noteText" style={styles.emptyText} testID="memories-empty">
              Nothing yet. When you mention something about yourself in a chat, like your age or that you’re saving for a car, it’s noted here.
            </AppText>
          </View>
        ) : null}
        {state.status === 'ready' && state.memories.length > 0 ? (
          <>
            <View style={styles.list}>
              {state.memories.map((memory) => (
                <View key={memory.id} style={styles.row} testID={`memory-${memory.id}`}>
                  <View style={styles.words} accessible>
                    <AppText size={16}>{memory.text}</AppText>
                    <AppText size={12.5} color="inkMuted" style={styles.source}>
                      {memorySource(memory)}
                    </AppText>
                  </View>
                  <Pressable
                    accessibilityRole="button"
                    accessibilityLabel={`Forget ${memory.text}`}
                    onPress={() => void forget(memory)}
                    style={({ pressed }) => [styles.forget, pressed ? styles.pressed : null]}
                    testID={`memory-forget-${memory.id}`}
                  >
                    <LineIcon name="close" size={16} color="inkMuted" />
                  </Pressable>
                </View>
              ))}
            </View>
            {problem ? (
              <AppText size={14} color="redText" style={styles.problem} accessibilityLiveRegion="polite">
                {problem}
              </AppText>
            ) : null}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Forget everything"
              onPress={() => confirmForgetAll(state.memories.length)}
              style={({ pressed }) => [styles.forgetAll, pressed ? styles.dim : null]}
              testID="memories-forget-all"
            >
              <AppText size={15} weight={500} color="redText">
                Forget everything
              </AppText>
            </Pressable>
          </>
        ) : null}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.paperClean },
  page: { paddingHorizontal: 22 },
  top: { flexDirection: 'row', alignItems: 'center', gap: 4, marginLeft: -14 },
  back: { width: touchTarget, height: touchTarget, alignItems: 'center', justifyContent: 'center' },
  heading: { marginTop: 8, lineHeight: 27.5 },
  intro: { marginTop: 6, lineHeight: 19.6 },
  loading: { marginTop: 28 },
  failed: { marginTop: 18, gap: 8 },
  empty: { marginTop: 18, paddingTop: 18, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.ruleSoft },
  emptyText: { lineHeight: 21.75 },
  list: { marginTop: 18, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.ruleSoft },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 54, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.ruleSoft },
  words: { flex: 1, paddingVertical: 8 },
  source: { marginTop: 3 },
  forget: { width: touchTarget, height: touchTarget, alignItems: 'center', justifyContent: 'center', marginRight: -12 },
  pressed: { backgroundColor: colors.segmentTrack },
  problem: { marginTop: 10 },
  forgetAll: { minHeight: 52, justifyContent: 'center', alignSelf: 'flex-start' },
  dim: { opacity: 0.7 },
});
