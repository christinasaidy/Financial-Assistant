import { useRouter } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, View } from 'react-native';

import { shortMonthName } from '@/shared/format/dates';
import { colors, radius } from '@/shared/theme';
import { AppText, Chip, DashedLine, DoubleRule, LineIcon, PaperSheet } from '@/shared/ui';

import { answerPieces, relativeDay, type AssistantMode, type Message, type Rating, type Awaiting } from '../domain';
import { resultTable } from './resultTable';

/** The answer cards' shadow (design/reference/07: .card). */
const CARD_SHADOW = {
  shadowColor: 'rgb(40,35,25)',
  shadowOpacity: 0.12,
  shadowRadius: 12,
  shadowOffset: { width: 0, height: 8 },
} as const;

/** "Today · 26 Nov", centred between days. */
export function DaySeparator({ createdAt, today }: { createdAt: string; today: Date }) {
  const date = new Date(createdAt);
  const day = `${date.getDate()} ${shortMonthName(date)}`;
  const relative = relativeDay(createdAt, today);
  return (
    <AppText cap style={styles.day}>
      {relative ? `${relative} · ${day}` : day}
    </AppText>
  );
}

/** The user's question: an ink bubble on the right, radius 14 14 4 14; Arabizi questions in Geist Mono. */
export function UserBubble({ message, mode }: { message: Message; mode: AssistantMode }) {
  return (
    <View style={styles.me} testID={`message-${message.id}`}>
      <AppText font={mode === 'beta' ? 'mono' : 'sans'} size={mode === 'beta' ? 14.5 : 15} color="userBubbleText" style={styles.meText}>
        {message.content}
      </AppText>
    </View>
  );
}

/** The answer's text, amounts in bold Geist Mono (design/reference/07). */
function AnswerText({ content }: { content: string }) {
  return (
    <AppText size={15} style={styles.answer}>
      {answerPieces(content).map((piece, index) =>
        piece.style === 'plain' ? (
          piece.text
        ) : (
          <AppText key={index} font={piece.style === 'amount' ? 'mono' : 'sans'} weight={600} size={15}>
            {piece.text}
          </AppText>
        ),
      )}
    </AppText>
  );
}

/**
 * An answer shown as a table (the backend's fallback when no sentence passed its number check), drawn as the ruled
 * table of Home and Budgets (DESIGN.md §4, her choice "merge money" of 2026-12-14): 1px ink rule on top, cap labels,
 * ruleSoft dividers, numbers in mono on the right, LBP over "≈ $x.xx", and a TOTAL row under a double rule when the
 * rows add up.
 */
function AnswerTable({ table }: { table: NonNullable<Message['table']> }) {
  const { headers, numeric, rows, total } = resultTable(table);
  const cellStyle = (index: number) => [styles.cell, numeric[index] ? styles.numberCell : styles.textCell];
  return (
    <View style={styles.table} testID="answer-table">
      <View style={[styles.tableRow, styles.headRow]}>
        {headers.map((header, index) => (
          <View key={index} style={cellStyle(index)}>
            <AppText cap>{header}</AppText>
          </View>
        ))}
      </View>
      {rows.map((row, rowIndex) => (
        <View key={rowIndex} style={[styles.tableRow, styles.bodyRow]}>
          {row.map((cell, index) => (
            <View key={index} style={cellStyle(index)}>
              <AppText font={numeric[index] ? 'mono' : 'sans'} size={numeric[index] ? 14 : 14.5} style={numeric[index] ? styles.numberText : null}>
                {cell.text}
              </AppText>
              {cell.sub ? (
                <AppText font="mono" size={11} color="inkSoft">
                  {cell.sub}
                </AppText>
              ) : null}
            </View>
          ))}
        </View>
      ))}
      {total ? (
        <>
          <DoubleRule style={styles.double} />
          <View style={styles.totalRow} testID="answer-table-total">
            <AppText cap color="ink">
              Total
            </AppText>
            <AppText font="mono" weight={600} size={17}>
              {total}
            </AppText>
          </View>
        </>
      ) : null}
    </View>
  );
}

type AnswerProps = {
  message: Message;
  mode: AssistantMode;
  /** Beta's latest answer asks "Was this right?" (DESIGN.md §6: stored as training data). */
  ratable: boolean;
  onRate: (message: Message, rating: Rating) => void;
};

/**
 * An answer: a small creased card with a torn edge, at most 88% wide (92% in Beta), with ASSISTANT or
 * ARABIZI · BETA in cobalt at the top. Beta answers can show the query that ran, and the latest one asks
 * "Was this right?".
 */
export function AnswerCard({ message, mode, ratable, onRate }: AnswerProps) {
  const [queryShown, setQueryShown] = useState(false);
  const [changing, setChanging] = useState(false);
  const beta = mode === 'beta';
  // After a tap the row becomes a one-line note; a tap on the note brings the buttons back (D091).
  const rate = (rating: Rating) => {
    setChanging(false);
    onRate(message, rating);
  };
  return (
    <PaperSheet on="bg" shadow={CARD_SHADOW} outerStyle={[styles.card, { maxWidth: beta ? '92%' : '88%' }, message.table ? { width: beta ? '92%' : '88%' } : null]} style={styles.paper} testID={`message-${message.id}`}>
      <AppText cap color="cobalt" style={styles.label}>
        {beta ? 'Arabizi · Beta' : 'Assistant'}
      </AppText>
      {message.content ? <AnswerText content={message.content} /> : null}
      {message.table ? <AnswerTable table={message.table} /> : null}

      {beta && message.sql ? (
        <View style={styles.section}>
          <DashedLine />
          <Pressable
            accessibilityRole="button"
            accessibilityState={{ expanded: queryShown }}
            onPress={() => setQueryShown((shown) => !shown)}
            style={styles.queryToggle}
            testID={`query-toggle-${message.id}`}
          >
            <AppText weight={500} size={13} color="cobalt">
              {queryShown ? 'Hide query' : 'Show query'}
            </AppText>
            <View style={queryShown ? styles.turned : null}>
              <LineIcon name="chevronDown" size={14} color="cobalt" />
            </View>
          </Pressable>
          {queryShown ? (
            <View style={styles.code}>
              <AppText font="mono" size={11.5} color="codeText" style={styles.codeText} selectable>
                {message.sql}
              </AppText>
            </View>
          ) : null}
        </View>
      ) : null}

      {ratable ? (
        <View style={styles.section}>
          <DashedLine />
          {message.rating && !changing ? (
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`${message.rating === 'up' ? 'Marked as right' : 'Marked as wrong'}. Change your rating`}
              onPress={() => setChanging(true)}
              hitSlop={{ top: 6, bottom: 6 }}
              style={styles.rateRow}
              testID="rate-note"
            >
              <AppText size={13} color="noteText">
                {message.rating === 'up' ? 'Marked as right' : 'Marked as wrong'}
              </AppText>
            </Pressable>
          ) : (
            <View style={styles.rateRow}>
              <AppText size={13} color="noteText" style={styles.rateQuestion}>
                Was this right?
              </AppText>
              <RateButton label="Yes, correct" icon="check" chosen={message.rating === 'up'} onPress={() => rate('up')} />
              <RateButton label="No, wrong" icon="cross" chosen={message.rating === 'down'} onPress={() => rate('down')} />
            </View>
          )}
        </View>
      ) : null}
    </PaperSheet>
  );
}

/** ✓ or ✗: 40 × 36, outlined; once chosen, ink with a white mark (D047). */
function RateButton({ label, icon, chosen, onPress }: { label: string; icon: 'check' | 'cross'; chosen: boolean; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ selected: chosen }}
      onPress={onPress}
      style={[styles.rate, chosen ? styles.rateChosen : null]}
      testID={`rate-${icon}`}
    >
      <LineIcon name={icon} size={16} color={chosen ? 'white' : 'ink'} />
    </Pressable>
  );
}

/**
 * Under an answer, what was noted about the user from the question (D082, look N2): small and grey at the card's left
 * edge, a cobalt ✓ and "Noted: Saving for a car", one line each. A tap opens the Memories page, where it can be
 * forgotten.
 */
export function NotedLines({ noted }: { noted: string[] }) {
  const router = useRouter();
  return (
    <View style={styles.noted} testID="noted-lines">
      {noted.map((text) => (
        <Pressable
          key={text}
          accessibilityRole="link"
          accessibilityLabel={`Noted: ${text}`}
          accessibilityHint="Opens Memories"
          onPress={() => router.push('/memories')}
          hitSlop={{ top: 6, bottom: 6 }}
          style={({ pressed }) => [styles.notedLine, pressed ? styles.notedPressed : null]}
        >
          <LineIcon name="check" size={14} color="cobalt" />
          <AppText size={12.5} color="inkMuted" style={styles.notedText}>
            Noted: {text}
          </AppText>
        </Pressable>
      ))}
    </View>
  );
}

/** While the answer is coming: the card with a small spinner (D047). */
const YES_LABELS: Record<Awaiting, string> = { receipt: 'Yes, add it', budget: 'Yes, set it', category: 'Yes, create it', several: 'Yes' };

/**
 * Under the last answer while it waits for a yes (D077, look A1): two chips the size of the suggestions, Yes filled
 * ink like the user's own bubble, then No. A tap sends "Yes" or "No" as the next question, so the assistant still
 * does the confirming.
 */
export function ConfirmButtons({ awaiting, onAnswer }: { awaiting: Awaiting; onAnswer: (answer: 'Yes' | 'No') => void }) {
  return (
    <View style={styles.confirm} testID="confirm-buttons">
      <Chip role="button" selected label={YES_LABELS[awaiting]} onPress={() => onAnswer('Yes')} testID="confirm-yes" />
      <Chip role="button" label="No" onPress={() => onAnswer('No')} testID="confirm-no" />
    </View>
  );
}

export function PendingCard({ mode }: { mode: AssistantMode }) {
  return (
    <PaperSheet on="bg" shadow={CARD_SHADOW} outerStyle={[styles.card, styles.pending]} style={styles.paper} testID="answer-pending">
      <AppText cap color="cobalt" style={styles.label}>
        {mode === 'beta' ? 'Arabizi · Beta' : 'Assistant'}
      </AppText>
      <View style={styles.thinking}>
        <ActivityIndicator size="small" color={colors.inkMuted} />
        <AppText size={14} color="noteText">
          {mode === 'beta' ? 'Reading your receipts…' : 'Thinking…'}
        </AppText>
      </View>
    </PaperSheet>
  );
}

const styles = StyleSheet.create({
  confirm: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  day: { alignSelf: 'center' },
  me: {
    alignSelf: 'flex-end',
    maxWidth: '78%',
    backgroundColor: colors.ink,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderTopLeftRadius: 14,
    borderTopRightRadius: 14,
    borderBottomRightRadius: 4,
    borderBottomLeftRadius: 14,
  },
  meText: { lineHeight: 21 },
  card: { alignSelf: 'flex-start' },
  pending: { minWidth: '60%' },
  paper: { paddingTop: 12, paddingHorizontal: 14, paddingBottom: 18 },
  label: { marginBottom: 8 },
  answer: { lineHeight: 21.75 },
  // The ruled table of Home's invoice (DESIGN.md §4); a table answer takes the card's full width.
  table: { marginTop: 8, borderTopWidth: 1, borderTopColor: colors.ink },
  tableRow: { flexDirection: 'row', gap: 10 },
  headRow: { minHeight: 28 },
  bodyRow: { minHeight: 46, paddingVertical: 6, borderTopWidth: 1, borderTopColor: colors.ruleSoft },
  cell: { minWidth: 0, justifyContent: 'center' },
  textCell: { flex: 1.3 },
  numberCell: { flex: 1, alignItems: 'flex-end' },
  numberText: { textAlign: 'right' },
  double: { marginTop: 2 },
  totalRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingTop: 9 },
  section: { marginTop: 10 },
  queryToggle: { minHeight: 36, paddingTop: 8, flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  turned: { transform: [{ rotate: '180deg' }] },
  code: { marginTop: 6, paddingVertical: 10, paddingHorizontal: 12, backgroundColor: colors.ink, borderRadius: 6 },
  codeText: { lineHeight: 17.8 },
  rateRow: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingTop: 8 },
  rateQuestion: { flex: 1 },
  rate: {
    width: 40,
    height: 36,
    borderWidth: 1,
    borderColor: colors.betaLine,
    borderRadius: radius.button - 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rateChosen: { backgroundColor: colors.ink, borderColor: colors.ink },
  thinking: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  noted: { marginTop: -8 },
  notedLine: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 32, paddingLeft: 4, alignSelf: 'flex-start' },
  notedPressed: { opacity: 0.7 },
  notedText: { flexShrink: 1 },
});
