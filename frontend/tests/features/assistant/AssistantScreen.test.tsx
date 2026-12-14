/**
 * The Assistant screen with a fake backend, against design/screens/07 and 08. Today is 26 November 2026.
 */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react-native';
import { StyleSheet } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { AssistantService } from '@/features/assistant/application/assistantService';
import { AssistantScreen } from '@/features/assistant/ui/AssistantScreen';
import { colors } from '@/shared/theme';

import { FakeAssistantRepository } from './fakes';

const today = () => new Date(2026, 10, 26, 15, 0);
const metrics = { frame: { x: 0, y: 0, width: 390, height: 844 }, insets: { top: 59, bottom: 34, left: 0, right: 0 } };

async function renderAssistant(repository = new FakeAssistantRepository()) {
  await render(
    <SafeAreaProvider initialMetrics={metrics}>
      <AssistantScreen service={new AssistantService(repository, () => 'key')} today={today} />
    </SafeAreaProvider>,
  );
  await waitFor(() => expect(screen.queryByLabelText('Loading')).toBeNull());
  return repository;
}

async function type(text: string) {
  await fireEvent.changeText(screen.getByLabelText('Message'), text);
}

describe('Assistant with Claude Sonnet (screen 07)', () => {
  it('opens the latest Standard conversation: the day, the question bubble and the answer card', async () => {
    await renderAssistant();
    expect(screen.getByRole('tab', { name: 'Assistant, Claude Sonnet' }).props.accessibilityState).toMatchObject({ selected: true });
    expect(screen.getByText('Today · 26 Nov')).toBeTruthy();
    expect(screen.getByText('How much did I spend on eating out this month?')).toBeTruthy();
    const card = within(screen.getByTestId('message-2'));
    expect(card.getByText('Assistant')).toBeTruthy();
    // The amount is its own bold piece; the Markdown stars are gone.
    expect(card.getByText('$71.50')).toBeTruthy();
    expect(card.queryByText(/\*\*/)).toBeNull();
    expect(screen.getByPlaceholderText('Ask about your spending…')).toBeTruthy();
  });

  it('lets a long question wrap: the field grows upward to five lines, then scrolls, and return still sends (D084)', async () => {
    await renderAssistant();
    const field = screen.getByLabelText('Message');
    expect(field.props.multiline).toBe(true);
    expect(field.props.returnKeyType).toBe('send');
    const style = StyleSheet.flatten(field.props.style);
    expect(style).toMatchObject({ minHeight: 44, lineHeight: 22, maxHeight: 5 * 22 + 22 });
  });

  it('lets the keyboard be dragged away with the conversation (D085)', async () => {
    await renderAssistant();
    expect(screen.getByTestId('conversation').props.keyboardDismissMode).toBe('interactive');
  });

  it('suggests questions, including last month', async () => {
    await renderAssistant();
    expect(screen.getByRole('button', { name: 'Where can I cut back?' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Compare to October' })).toBeTruthy();
  });

  it('asks: the question shows at once, a thinking card waits, then the answer comes', async () => {
    const repository = new FakeAssistantRepository();
    let release: () => void = () => undefined;
    repository.hold = new Promise((resolve) => (release = resolve));
    await renderAssistant(repository);

    await type('And transport?');
    await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
    expect(screen.getByText('And transport?')).toBeTruthy();
    expect(screen.getByTestId('answer-pending')).toBeTruthy();
    expect(screen.getByLabelText('Message').props.value).toBe('');
    expect(screen.queryByRole('button', { name: 'Where can I cut back?' })).toBeNull();

    await act(async () => release());
    await waitFor(() => expect(screen.getByText(/Answer to: And transport\? \(\$12\.00\)/)).toBeTruthy());
    expect(screen.queryByTestId('answer-pending')).toBeNull();
    expect(repository.calls).toContain('ask 7 standard And transport?');
  });

  it('asks a suggestion with one tap', async () => {
    const repository = await renderAssistant();
    await fireEvent.press(screen.getByRole('button', { name: 'Where can I cut back?' }));
    await waitFor(() => expect(repository.calls).toContain('ask 7 standard Where can I cut back?'));
  });

  it('gives the question back and says why when the backend refuses', async () => {
    const repository = new FakeAssistantRepository();
    repository.refuseWith = "You have reached today's limit of Standard questions; try again tomorrow";
    await renderAssistant(repository);
    await type('And transport?');
    await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
    await waitFor(() => expect(screen.getByTestId('assistant-notice').props.children).toBe(repository.refuseWith));
    expect(screen.getByLabelText('Message').props.value).toBe('And transport?');
    expect(screen.queryByText('And transport?', { exact: true })).toBeNull();
  });

  it('starts a new conversation with +: empty, and the first question creates it', async () => {
    const repository = await renderAssistant();
    await fireEvent.press(screen.getByRole('button', { name: 'New conversation' }));
    expect(screen.queryByText('How much did I spend on eating out this month?')).toBeNull();
    await type('Hi');
    await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
    await waitFor(() => expect(repository.calls).toContain('ask new standard Hi'));
  });

  it('cannot send an empty question, nor while a mode cannot answer', async () => {
    const repository = new FakeAssistantRepository();
    repository.modeList = [
      { mode: 'standard', available: false, reason: 'daily_limit' },
      { mode: 'beta', available: true, reason: null },
    ];
    await renderAssistant(repository);
    await waitFor(() => expect(screen.getByTestId('assistant-notice')).toBeTruthy());
    await type('And transport?');
    expect(screen.getByRole('button', { name: 'Send' }).props.accessibilityState).toMatchObject({ disabled: true });
  });
});

describe('Arabizi Beta with the fine-tuned Qwen (screen 08)', () => {
  async function openBeta(repository = new FakeAssistantRepository()) {
    await renderAssistant(repository);
    await fireEvent.press(screen.getByRole('tab', { name: 'Arabizi Beta, Fine-tuned Qwen' }));
    await waitFor(() => expect(screen.getByText('adey sarafet 3al akel hal shaher?')).toBeTruthy());
    return repository;
  }

  it('shows the BETA note, Arabizi in mono, the Arabizi placeholder and no suggestions', async () => {
    await openBeta();
    expect(screen.getByText('Ask in Lebanese Arabizi. Answers come straight from your receipts.')).toBeTruthy();
    expect(screen.getByText('Arabizi · Beta')).toBeTruthy();
    expect(screen.getByPlaceholderText('S2al bel arabizi… e.g. adey dafa3et?')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Where can I cut back?' })).toBeNull();
  });

  it('shows and hides the query that ran', async () => {
    await openBeta();
    expect(screen.queryByText(/SELECT SUM/)).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Show query' }));
    expect(screen.getByText(/SELECT SUM\(amount_usd\)/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Hide query' }));
    expect(screen.queryByText(/SELECT SUM/)).toBeNull();
  });

  it('asks "Was this right?" on the latest answer and stores the rating', async () => {
    const repository = await openBeta();
    expect(screen.getByText('Was this right?')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Yes, correct' }));
    await waitFor(() => expect(screen.getByText('Marked as right')).toBeTruthy());
    expect(repository.calls).toContain('rate 4 up');
  });

  it('replaces the row with one grey line after a tap, and a tap on the line brings the buttons back (D091)', async () => {
    const repository = await openBeta();
    await fireEvent.press(screen.getByRole('button', { name: 'Yes, correct' }));
    await waitFor(() => expect(screen.getByText('Marked as right')).toBeTruthy());
    expect(screen.queryByText('Was this right?')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Yes, correct' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'No, wrong' })).toBeNull();

    await fireEvent.press(screen.getByRole('button', { name: 'Marked as right. Change your rating' }));
    expect(screen.getByText('Was this right?')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Yes, correct' }).props.accessibilityState).toMatchObject({ selected: true });

    await fireEvent.press(screen.getByRole('button', { name: 'No, wrong' }));
    await waitFor(() => expect(screen.getByText('Marked as wrong')).toBeTruthy());
    expect(screen.queryByText('Marked as right')).toBeNull();
    expect(repository.calls).toContain('rate 4 down');
  });

  it('tapping the chosen button again removes the rating and keeps the buttons', async () => {
    await openBeta();
    await fireEvent.press(screen.getByRole('button', { name: 'No, wrong' }));
    await waitFor(() => expect(screen.getByText('Marked as wrong')).toBeTruthy());
    await fireEvent.press(screen.getByRole('button', { name: 'Marked as wrong. Change your rating' }));
    await fireEvent.press(screen.getByRole('button', { name: 'No, wrong' }));
    await waitFor(() => expect(screen.queryByText('Marked as wrong')).toBeNull());
    expect(screen.getByText('Was this right?')).toBeTruthy();
  });

  it('keeps each mode’s conversation when switching back', async () => {
    await openBeta();
    await fireEvent.press(screen.getByRole('tab', { name: 'Assistant, Claude Sonnet' }));
    expect(screen.getByText('How much did I spend on eating out this month?')).toBeTruthy();
  });

  it('asks Beta questions in the Beta conversation', async () => {
    const repository = await openBeta();
    await type('w el transport?');
    await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
    await waitFor(() => expect(repository.calls).toContain('ask 8 beta w el transport?'));
  });
});

describe('Assistant offline', () => {
  it('says it cannot reach Fatourati, and opens on Try again', async () => {
    const repository = new FakeAssistantRepository();
    repository.offline = true;
    await renderAssistant(repository);
    expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy();
    repository.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByText('How much did I spend on eating out this month?')).toBeTruthy());
  });
});

describe('Yes / No under an answer that waits for a yes (D077)', () => {
  it('shows them under the answer, sends Yes as the next question, and hides them once it is answered', async () => {
    const repository = await renderAssistant();
    repository.awaitingNext = 'receipt';
    await type('I took a Bolt yesterday for 300,000 LBP');
    await fireEvent.press(screen.getByTestId('send'));
    await waitFor(() => expect(screen.getByTestId('confirm-buttons')).toBeTruthy());
    expect(screen.getByRole('button', { name: 'Yes, add it' })).toBeTruthy();
    // A1: chips the size of the suggestions, Yes filled ink, No outlined.
    const fill = (testID: string) => (StyleSheet.flatten(screen.getByTestId(testID).props.style) as { backgroundColor?: string }).backgroundColor;
    expect(fill('confirm-yes')).toBe(colors.ink);
    expect(fill('confirm-no')).not.toBe(colors.ink);
    expect(screen.queryByRole('button', { name: 'Where can I cut back?' })).toBeNull(); // no suggestions meanwhile

    await fireEvent.press(screen.getByTestId('confirm-yes'));
    await waitFor(() => expect(repository.calls).toContain('ask 7 standard Yes'));
    await waitFor(() => expect(screen.queryByTestId('confirm-buttons')).toBeNull());
  });

  it('sends No', async () => {
    const repository = await renderAssistant();
    repository.awaitingNext = 'category';
    await type('make a category called Pets');
    await fireEvent.press(screen.getByTestId('send'));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Yes, create it' })).toBeTruthy());
    await fireEvent.press(screen.getByTestId('confirm-no'));
    await waitFor(() => expect(repository.calls).toContain('ask 7 standard No'));
  });

  it('come back on a reopened conversation whose last answer still waits', async () => {
    const repository = new FakeAssistantRepository();
    const talk = repository.conversationsById.get(7);
    const last = talk?.messages[talk.messages.length - 1];
    if (last) last.awaiting = 'budget';
    await renderAssistant(repository);
    await waitFor(() => expect(screen.getByRole('button', { name: 'Yes, set it' })).toBeTruthy());
  });

  it('are not there when the answer asked nothing', async () => {
    await renderAssistant();
    expect(screen.queryByTestId('confirm-buttons')).toBeNull();
  });
});
