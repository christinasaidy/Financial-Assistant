/**
 * The Memories page (D082) with a fake backend, inside expo-router's test router: newest first with where each came
 * from, × forgets one at once, Forget everything asks first, the empty state, and a failed load.
 */
import { router as appRouter } from 'expo-router';
import { act, fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';
import { Alert, Text } from 'react-native';

import { MemoriesService } from '@/features/memories/application/memoriesService';
import { toMemory } from '@/features/memories/data/apiMemoriesRepository';
import { MemoriesScreen, memorySource } from '@/features/memories/ui/MemoriesScreen';

import { FakeMemoriesRepository } from './fakes';

jest.setTimeout(30_000);

afterEach(() => {
  jest.restoreAllMocks();
});

async function openPage(repository = new FakeMemoriesRepository()) {
  const service = new MemoriesService(repository);
  const router = await renderRouter({ index: () => <Text>Settings</Text>, memories: () => <MemoriesScreen service={service} /> }, { initialUrl: '/' });
  await act(() => appRouter.push('/memories'));
  await waitFor(() => expect(screen.queryByTestId('memories-loading')).toBeNull());
  return { router, repository };
}

const texts = () => screen.getAllByTestId(/^memory-\d+$/).map((row) => within(row).getAllByText(/./)[0]?.props.children);

type AlertButton = { text: string; style?: string; onPress?: () => Promise<void> };

describe('the Memories page', () => {
  it('lists every memory newest first, each with where it came from and when', async () => {
    await openPage();
    expect(screen.getByRole('header', { name: 'What the assistant remembers' })).toBeTruthy();
    expect(screen.getByText('It reads these before every answer. Arabizi Beta never sees them.')).toBeTruthy();
    expect(texts()).toEqual([
      'Saving for a car',
      'Wants to eat out less',
      'Is 25 and works at a bank',
      'Prefers amounts in LBP',
      '"zwz" means the shop "Zaatar w Zeit"',
      'Keep answers short',
    ]);
    expect(within(screen.getByTestId('memory-6')).getByText('From a chat · 5 Dec')).toBeTruthy();
    expect(within(screen.getByTestId('memory-2')).getByText('You told it · 1 Dec')).toBeTruthy();
  });

  it('forgets one at once with ×, without asking', async () => {
    const alert = jest.spyOn(Alert, 'alert');
    const { repository } = await openPage();
    await fireEvent.press(screen.getByRole('button', { name: 'Forget Saving for a car' }));
    await waitFor(() => expect(screen.queryByText('Saving for a car')).toBeNull());
    expect(repository.calls).toContain('forget 6');
    expect(alert).not.toHaveBeenCalled();
    expect(texts()).toHaveLength(5);
  });

  it('asks before forgetting everything, and Cancel keeps them', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    const { repository } = await openPage();
    await fireEvent.press(screen.getByRole('button', { name: 'Forget everything' }));
    const [title, message, buttons] = alert.mock.calls[0] as unknown as [string, string, AlertButton[]];
    expect(title).toBe('Forget everything?');
    expect(message).toBe("The assistant forgets all 6 memories: the ones you asked for and the ones it noticed. This can't be undone.");
    expect(buttons.map((button) => [button.text, button.style])).toEqual([['Cancel', 'cancel'], ['Forget', 'destructive']]);
    expect(repository.calls).not.toContain('forget all');
    await act(async () => buttons[1]?.onPress?.());
    expect(repository.calls).toContain('forget all');
    expect(screen.getByTestId('memories-empty')).toBeTruthy();
  });

  it('says what will appear when there is nothing yet', async () => {
    await openPage(new FakeMemoriesRepository([]));
    expect(screen.getByText('Nothing yet. When you mention something about yourself in a chat, like your age or that you’re saving for a car, it’s noted here.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Forget everything' })).toBeNull();
  });

  it('says when it cannot reach Fatourati, and loads on Try again', async () => {
    const repository = new FakeMemoriesRepository();
    repository.offline = true;
    await openPage(repository);
    expect(screen.getByText("Can't reach Fatourati. Check your connection and try again.")).toBeTruthy();
    repository.offline = false;
    await fireEvent.press(screen.getByRole('link', { name: 'Try again' }));
    await waitFor(() => expect(screen.getByText('Saving for a car')).toBeTruthy());
  });

  it('goes back', async () => {
    const { router } = await openPage();
    await fireEvent.press(screen.getByTestId('memories-back'));
    await waitFor(() => expect(router.getPathname()).toBe('/'));
  });
});

describe('a memory from the backend', () => {
  it('keeps its origin and the time it was saved or corrected', () => {
    const memory = toMemory({ id: 3, text: 'Is 26', origin: 'noticed', updated_at: '2026-12-05T10:00:00Z' });
    expect(memory).toEqual({ id: 3, text: 'Is 26', origin: 'noticed', savedAt: '2026-12-05T10:00:00Z' });
    expect(toMemory({ id: 4, text: 'Keep answers short', updated_at: '2026-11-28T10:00:00Z' }).origin).toBe('asked');
    expect(memorySource(memory)).toBe('From a chat · 5 Dec');
  });
});
