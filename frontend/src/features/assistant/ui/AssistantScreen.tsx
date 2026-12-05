import { useCallback, useContext, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, TextInput, View, type LayoutChangeEvent } from 'react-native';
import { KeyboardChatScrollView, KeyboardStickyView, type KeyboardChatScrollViewRef } from 'react-native-keyboard-controller';
import { useSharedValue, withTiming } from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { BottomTabBarHeightContext } from 'expo-router/js-tabs';

import { monthName } from '@/shared/format/dates';
import { colors, fonts, radius, touchTarget } from '@/shared/theme';
import { AppText, Chip, LineIcon, TextLink } from '@/shared/ui';

import type { AssistantService } from '../application/assistantService';
import { byDay, ratableAnswerId, unavailableSentence, type AssistantMode } from '../domain';
import { AnswerCard, ConfirmButtons, DaySeparator, NotedLines, PendingCard, UserBubble } from './MessageViews';
import { useAssistant, useAssistantService } from './useAssistant';

type Props = {
  /** Defaults to the app's AssistantService from the container; tests pass one built on a fake. */
  service?: AssistantService;
  /** Today, for the day separators and the suggestions; tests fix it. */
  today?: () => Date;
};

const placeholders: Record<AssistantMode, string> = {
  standard: 'Ask about your spending…',
  beta: 'S2al bel arabizi… e.g. adey dafa3et?',
};

/**
 * The Assistant (design/screens/07-assistant-sonnet.png and 08-assistant-arabizi-beta.png): the title with +
 * (new conversation), the switch between Assistant (Claude Sonnet) and Arabizi Beta (fine-tuned Qwen), the
 * conversation, suggestions in Standard, and the message field. Answers are text cards for now (D047).
 */
export function AssistantScreen({ service, today = () => new Date() }: Props) {
  const assistant = useAssistant(useAssistantService(service));
  const insets = useSafeAreaInsets();
  const [draft, setDraft] = useState('');
  const conversation = useRef<KeyboardChatScrollViewRef>(null);
  // The keyboard rises from the bottom of the screen, over the tab bar: the conversation and the field move up by the
  // part of it above the tab bar (0 outside the tabs, as in tests).
  const tabBarHeight = useContext(BottomTabBarHeightContext) ?? 0;
  // How much taller the field (and a notice above it) is than one line: the conversation makes room for it.
  const extraContentPadding = useSharedValue(0);
  const onDockLayout = useCallback(
    (event: LayoutChangeEvent) => {
      extraContentPadding.set(withTiming(Math.max(event.nativeEvent.layout.height - DOCK_HEIGHT, 0), { duration: 250 }));
    },
    [extraContentPadding],
  );
  const toLatest = useCallback(() => conversation.current?.scrollToEnd({ animated: true }), []);
  const { mode, state } = assistant;
  const now = today();
  const blocked = unavailableSentence(assistant.modeStatus);
  const lastMonth = monthName(new Date(now.getFullYear(), now.getMonth() - 1, 1));
  const ratable = ratableAnswerId(state.messages, mode);
  const canSend = draft.trim().length > 0 && !state.pending && !blocked && state.status === 'ready';
  // The last answer waits for a yes (D077): its buttons show while nothing else is being asked.
  const last = state.messages[state.messages.length - 1];
  const awaiting = last && last.role === 'assistant' && !state.pending && !blocked && state.status === 'ready' ? (last.awaiting ?? null) : null;

  const send = async (question: string) => {
    setDraft('');
    const failed = await assistant.ask(question);
    if (failed !== null) setDraft(failed);
  };

  return (
    <View style={styles.screen}>
      <View style={[styles.header, { paddingTop: insets.top + 14 }]}>
        <AppText weight={600} size={20} tracking={-0.01} accessibilityRole="header">
          Assistant
        </AppText>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="New conversation"
          onPress={assistant.newConversation}
          style={styles.iconButton}
          testID="new-conversation"
        >
          <LineIcon name="newConversation" />
        </Pressable>
      </View>

      <ModeSwitch mode={mode} onChange={assistant.setMode} />

      <View style={styles.fill}>
        {/*
          The conversation and the field move with the keyboard, frame by frame (react-native-keyboard-controller's chat
          components): the latest messages always stay right above the field, and dragging the conversation down
          pulls the keyboard away (D085). The field floats over the conversation's end, which leaves room for it.
        */}
        <KeyboardChatScrollView
          ref={conversation}
          style={styles.fill}
          contentContainerStyle={[styles.messages, mode === 'beta' ? styles.betaMessages : null]}
          offset={tabBarHeight}
          extraContentPadding={extraContentPadding}
          automaticallyAdjustContentInsets={false}
          contentInsetAdjustmentBehavior="never"
          onContentSizeChange={toLatest}
          keyboardDismissMode="interactive"
          keyboardShouldPersistTaps="handled"
          testID="conversation"
        >
          {mode === 'beta' ? <BetaNote /> : null}
          {state.status === 'loading' ? <ActivityIndicator color={colors.inkMuted} accessibilityLabel="Loading" /> : null}
          {state.status === 'failed' ? (
            <View style={styles.problem}>
              <AppText size={14} color="inkMuted">
                {state.error}
              </AppText>
              <TextLink label="Try again" onPress={assistant.retry} />
            </View>
          ) : null}
          {byDay(state.messages).map((group) => (
            <View key={group.day} style={[styles.group, mode === 'beta' ? styles.betaGroup : null]}>
              <DaySeparator createdAt={group.first} today={now} />
              {group.messages.map((message) =>
                message.role === 'user' ? (
                  <UserBubble key={message.id} message={message} mode={mode} />
                ) : (
                  [
                    <AnswerCard key={message.id} message={message} mode={mode} ratable={message.id === ratable} onRate={(item, rating) => void assistant.rate(item, rating)} />,
                    message.noted?.length ? <NotedLines key={`noted-${message.id}`} noted={message.noted} /> : null,
                  ]
                ),
              )}
            </View>
          ))}
          {awaiting ? <ConfirmButtons awaiting={awaiting} onAnswer={(answer) => void send(answer)} /> : null}
          {state.pending ? <PendingCard mode={mode} /> : null}
          {mode === 'standard' && state.status === 'ready' && !state.pending && !blocked && !awaiting ? (
            <View style={styles.suggestions}>
              {['Where can I cut back?', `Compare to ${lastMonth}`].map((suggestion) => (
                <Chip key={suggestion} role="button" label={suggestion} onPress={() => void send(suggestion)} />
              ))}
            </View>
          ) : null}
        </KeyboardChatScrollView>

        <KeyboardStickyView offset={{ opened: tabBarHeight }} style={styles.dock}>
          <View onLayout={onDockLayout} style={styles.dockContent}>
            {blocked || (state.status === 'ready' && state.error) ? (
              <AppText size={13} color={blocked ? 'inkMuted' : 'redText'} style={styles.notice} accessibilityLiveRegion="polite" testID="assistant-notice">
                {blocked ?? state.error}
              </AppText>
            ) : null}

            <View style={styles.composer}>
              <TextInput
                value={draft}
                onChangeText={setDraft}
                placeholder={placeholders[mode]}
                placeholderTextColor={colors.placeholder}
                selectionColor={colors.cobalt}
                accessibilityLabel="Message"
                // A long question wraps and the field grows upward, up to five lines, then scrolls inside itself. The
                // return key still sends.
                multiline
                scrollEnabled
                returnKeyType="send"
                submitBehavior="blurAndSubmit"
                onSubmitEditing={() => canSend && void send(draft)}
                autoCapitalize={mode === 'beta' ? 'none' : 'sentences'}
                autoCorrect={mode !== 'beta'}
                style={styles.input}
              />
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Send"
                accessibilityState={{ disabled: !canSend }}
                disabled={!canSend}
                onPress={() => void send(draft)}
                style={({ pressed }) => [styles.send, { backgroundColor: pressed ? colors.cobaltPressed : colors.cobalt, opacity: canSend ? 1 : 0.5 }]}
                testID="send"
              >
                <LineIcon name="send" size={18} color="white" />
              </Pressable>
            </View>
          </View>
        </KeyboardStickyView>
      </View>
    </View>
  );
}

/** The segmented switch (design/reference/07): two lines per segment, the mode's name over its model. */
function ModeSwitch({ mode, onChange }: { mode: AssistantMode; onChange: (mode: AssistantMode) => void }) {
  const segments: { value: AssistantMode; name: string; model: string }[] = [
    { value: 'standard', name: 'Assistant', model: 'Claude Sonnet' },
    { value: 'beta', name: 'Arabizi', model: 'Fine-tuned Qwen' },
  ];
  return (
    <View accessibilityRole="tablist" style={styles.switch}>
      {segments.map((segment) => {
        const chosen = segment.value === mode;
        return (
          <Pressable
            key={segment.value}
            accessibilityRole="tab"
            accessibilityLabel={segment.value === 'beta' ? `${segment.name} Beta, ${segment.model}` : `${segment.name}, ${segment.model}`}
            accessibilityState={{ selected: chosen }}
            onPress={() => onChange(segment.value)}
            style={[styles.segment, chosen ? styles.segmentChosen : null]}
            testID={`mode-${segment.value}`}
          >
            <View style={styles.segmentName}>
              <AppText weight={chosen ? 600 : 500} size={14} color={chosen ? 'ink' : 'fieldLabel'}>
                {segment.name}
              </AppText>
              {segment.value === 'beta' ? (
                <View style={styles.badge}>
                  <AppText cap size={9} color="cobalt">
                    Beta
                  </AppText>
                </View>
              ) : null}
            </View>
            <AppText font="mono" size={10.5} color="inkMuted">
              {segment.model}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

/** The dashed BETA note at the top of the Arabizi conversation (design/reference/08). */
function BetaNote() {
  return (
    <View style={styles.note}>
      <AppText cap color="cobalt" style={styles.noteCap}>
        Beta
      </AppText>
      <AppText size={13} color="noteText" style={styles.noteText}>
        Ask in Lebanese Arabizi. Answers come straight from your receipts.
      </AppText>
    </View>
  );
}

/** The field's dock with one line: the field (44) in the composer's padding (4 + 4) and border (1 + 1), its margin (10). */
const DOCK_HEIGHT = 44 + 8 + 2 + 10;

/** The message field grows with the question up to five lines (D084). */
const INPUT_LINE_HEIGHT = 22;
const INPUT_MAX_LINES = 5;
const INPUT_PADDING = (44 - INPUT_LINE_HEIGHT) / 2;

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  fill: { flex: 1 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingRight: 16, paddingLeft: 20 },
  iconButton: { width: touchTarget, height: touchTarget, borderRadius: radius.button, alignItems: 'center', justifyContent: 'center' },
  switch: { marginTop: 8, marginHorizontal: 16, flexDirection: 'row', padding: 3, borderRadius: radius.button, backgroundColor: colors.segmentTrack },
  segment: { flex: 1, minHeight: 44, borderRadius: 9, alignItems: 'center', justifyContent: 'center', paddingVertical: 4 },
  segmentChosen: {
    backgroundColor: colors.paperClean,
    shadowColor: '#000000',
    shadowOpacity: 0.12,
    shadowRadius: 2,
    shadowOffset: { width: 0, height: 1 },
  },
  segmentName: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  badge: { borderWidth: 1, borderColor: colors.cobalt, borderRadius: 4, paddingVertical: 2, paddingHorizontal: 4 },
  messages: { paddingTop: 18, paddingHorizontal: 16, paddingBottom: 12 + DOCK_HEIGHT, gap: 14, flexGrow: 1 },
  dock: { position: 'absolute', left: 0, right: 0, bottom: 0 },
  dockContent: { backgroundColor: colors.bg },
  betaMessages: { paddingTop: 10, gap: 10 },
  group: { gap: 14 },
  betaGroup: { gap: 10 },
  problem: { gap: 8 },
  suggestions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  note: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: colors.betaLine,
    borderRadius: 8,
  },
  noteCap: { marginTop: 2 },
  noteText: { flex: 1, lineHeight: 18.2 },
  notice: { marginHorizontal: 16, marginBottom: 8 },
  composer: {
    marginHorizontal: 12,
    marginBottom: 10,
    flexDirection: 'row',
    alignItems: 'flex-end',
    gap: 8,
    backgroundColor: colors.paperClean,
    borderWidth: 1,
    borderColor: colors.inputBorder,
    borderRadius: radius.input,
    paddingVertical: 4,
    paddingRight: 4,
    paddingLeft: 14,
  },
  // One line sits centred in 44 px like before; the send button stays at the bottom as the field grows.
  input: {
    flex: 1,
    minHeight: 44,
    maxHeight: INPUT_LINE_HEIGHT * INPUT_MAX_LINES + INPUT_PADDING * 2,
    fontFamily: fonts.sans.regular,
    fontSize: 16,
    lineHeight: INPUT_LINE_HEIGHT,
    color: colors.ink,
    paddingTop: INPUT_PADDING,
    paddingBottom: INPUT_PADDING,
    textAlignVertical: 'top',
  },
  send: { width: 44, height: 44, borderRadius: 11, alignItems: 'center', justifyContent: 'center' },
});
