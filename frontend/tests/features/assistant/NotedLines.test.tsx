/**
 * The Noted lines under a Standard answer (D082, look N2), inside expo-router's test router: what was noted from the
 * question, one line each, and a tap opens the Memories page.
 */
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { Text } from 'react-native';

import { toMessage } from '@/features/assistant/data/apiAssistantRepository';
import { AssistantService } from '@/features/assistant/application/assistantService';
import { AssistantScreen } from '@/features/assistant/ui/AssistantScreen';

import { FakeAssistantRepository } from './fakes';

jest.setTimeout(30_000);

const today = () => new Date(2026, 10, 26, 15, 0);

async function openAssistant(repository = new FakeAssistantRepository()) {
  const service = new AssistantService(repository, () => 'key');
  const router = await renderRouter(
    { index: () => <AssistantScreen service={service} today={today} />, memories: () => <Text>Memories page</Text> },
    { initialUrl: '/' },
  );
  await waitFor(() => expect(screen.queryByLabelText('Loading')).toBeNull());
  return { router, repository };
}

async function ask(question: string) {
  await fireEvent.changeText(screen.getByLabelText('Message'), question);
  await fireEvent.press(screen.getByRole('button', { name: 'Send' }));
}

describe('Noted lines under an answer', () => {
  it('say what was noted, one line each, under the answer card', async () => {
    const { repository } = await openAssistant();
    repository.notedNext = ['Saving for a car', 'Is 25 and a university student'];
    await ask('I’m 25, at uni and saving for a car');
    const lines = within(await screen.findByTestId('noted-lines'));
    expect(lines.getAllByRole('link').map((line) => line.props.accessibilityLabel)).toEqual([
      'Noted: Saving for a car',
      'Noted: Is 25 and a university student',
    ]);
  });

  it('open the Memories page', async () => {
    const { router, repository } = await openAssistant();
    repository.notedNext = ['Saving for a car'];
    await ask('saving for a car');
    await fireEvent.press(await screen.findByRole('link', { name: 'Noted: Saving for a car' }));
    await waitFor(() => expect(router.getPathname()).toBe('/memories'));
  });

  it('are not there when nothing was noted', async () => {
    await openAssistant();
    await ask('how much on pepsi?');
    await waitFor(() => expect(screen.getByText(/Answer to: how much on pepsi\?/)).toBeTruthy());
    expect(screen.queryByTestId('noted-lines')).toBeNull();
  });

  it('come from the backend’s answer, and none when it sends none', () => {
    const base = { id: 1, role: 'assistant', content: 'Hi', created_at: '2026-12-05T10:00:00Z', kind: 'answer', sql: null, rating: null };
    expect(toMessage({ ...base, noted: ['Saving for a car'] }).noted).toEqual(['Saving for a car']);
    expect(toMessage(base).noted).toEqual([]);
  });
});
