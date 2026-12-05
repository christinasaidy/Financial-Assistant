/**
 * Settings with a fake signed-in session, inside expo-router's test router, so Back can be checked as in the
 * app.
 */
import { router as appRouter } from 'expo-router';
import { act, fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';
import { Alert, Text } from 'react-native';

import { AuthService } from '@/features/auth/application/authService';
import type { Gender, User } from '@/features/auth/domain/types';
import { SessionProvider } from '@/features/auth/ui/SessionProvider';
import { MemoriesService } from '@/features/memories/application/memoriesService';
import { SettingsScreen } from '@/features/settings/ui/SettingsScreen';

import { christina, FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, session } from '../auth/fakes';
import { FakeMemoriesRepository } from '../memories/fakes';

jest.setTimeout(30_000);

afterEach(() => {
  jest.restoreAllMocks();
});

function signedIn(user: User = christina, repository = new FakeAuthRepository()) {
  repository.user = user;
  const tokens = new FakeTokenStore();
  tokens.saved = session({ user });
  return new AuthService(new FakeIdentityProvider(), repository, tokens);
}

type AlertButton = { text: string; style?: string; onPress?: () => Promise<void> };

/** Presses "Delete account" and hands back what the confirmation offers. */
async function askToDelete() {
  const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
  await fireEvent.press(screen.getByRole('button', { name: 'Delete account' }));
  const [title, message, buttons] = alert.mock.calls[0] as unknown as [string, string, AlertButton[]];
  const press = (text: string) => act(async () => buttons.find((button) => button.text === text)?.onPress?.());
  return { title, message, buttons, press };
}

async function renderSettings(auth = signedIn(), memories = new FakeMemoriesRepository()) {
  const wrap = (element: React.ReactElement) => {
    function Wrapped() {
      return <SessionProvider authService={auth}>{element}</SessionProvider>;
    }
    return Wrapped;
  };
  const memoriesService = new MemoriesService(memories);
  const router = await renderRouter(
    { index: wrap(<Text>Home</Text>), settings: wrap(<SettingsScreen memoriesService={memoriesService} />), memories: () => <Text>Memories page</Text> },
    { initialUrl: '/' },
  );
  await act(() => appRouter.push('/settings'));
  await waitFor(() => expect(screen.getByRole('header', { name: 'Settings' })).toBeTruthy());
  return { router, auth };
}

describe('Settings', () => {
  it('has an ASSISTANT sheet with Memories, how many, that opens the Memories page (D082)', async () => {
    const { router } = await renderSettings();
    expect(screen.getByText('Assistant')).toBeTruthy();
    await waitFor(() => expect(screen.getByTestId('settings-memory-count').props.children).toBe(6));
    expect(screen.getByRole('button', { name: 'Memories, 6' })).toBeTruthy();
    expect(screen.getByText('What the assistant remembers about you, and what it noticed in your chats.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('settings-memories'));
    await waitFor(() => expect(router.getPathname()).toBe('/memories'));
  });

  it('leaves the count out when the memories cannot be loaded', async () => {
    const memories = new FakeMemoriesRepository();
    memories.offline = true;
    await renderSettings(signedIn(), memories);
    await waitFor(() => expect(memories.calls).toContain('list'));
    expect(screen.queryByTestId('settings-memory-count')).toBeNull();
    expect(screen.getByRole('button', { name: 'Memories' })).toBeTruthy();
  });

  it('shows the account on a creased sheet: first name, family name, gender and email', async () => {
    await renderSettings();
    expect(screen.getByText('Account')).toBeTruthy();
    for (const text of ['First name', 'Christina', 'Family name', 'Saidy', 'Gender', 'Female', 'Email']) {
      expect(screen.getByText(text)).toBeTruthy();
    }
    expect(screen.getByTestId('settings-email').props.children).toBe(christina.email);
  });

  it.each<[Gender, string]>([
    ['male', 'Male'],
    ['prefer_not_to_say', 'Prefer not to say'],
  ])('reads the gender %s as "%s"', async (gender, label) => {
    await renderSettings(signedIn({ ...christina, gender }));
    expect(screen.getByText(label)).toBeTruthy();
  });

  it('leaves out what the account does not have', async () => {
    await renderSettings(signedIn({ id: 7, email: null, firstName: null, surname: null, gender: null }));
    for (const label of ['First name', 'Family name', 'Gender', 'Email']) expect(screen.queryByText(label)).toBeNull();
    expect(screen.queryByTestId('settings-email')).toBeNull();
  });

  it('asks before deleting the account, saying what goes and what stays', async () => {
    const repository = new FakeAuthRepository();
    const { auth } = await renderSettings(signedIn({ ...christina, deletesSignIn: true }, repository));
    const { title, message, buttons, press } = await askToDelete();

    expect(title).toBe('Delete your account?');
    expect(message).toMatch(/receipts, budgets and chats/);
    expect(message).toMatch(/permanently deletes your account/);
    expect(message).toMatch(/won't be able to sign in with this account again/);
    expect(message).toMatch(/can't be undone/);
    expect(buttons.map(({ text, style }) => [text, style])).toEqual([
      ['Cancel', 'cancel'],
      ['Delete', 'destructive'],
    ]);
    await press('Cancel');
    expect(repository.calls).not.toContain('delete');
    expect(auth.currentUser()).not.toBeNull();
  });

  it.each([
    ['the backend does not delete the Microsoft sign-in', false],
    ['it is not known whether the backend deletes it', undefined],
  ])('says the Microsoft sign-in is kept when %s', async (_, deletesSignIn) => {
    await renderSettings(signedIn({ ...christina, deletesSignIn }));
    const { message } = await askToDelete();

    expect(message).toMatch(/receipts, budgets and chats/);
    expect(message).toMatch(/Microsoft sign-in is kept/);
    expect(message).toMatch(/new, empty account/);
    expect(message).not.toMatch(/won't be able to sign in/);
    expect(message).toMatch(/can't be undone/);
  });

  it('deletes the account once confirmed, and signs out', async () => {
    const repository = new FakeAuthRepository();
    const { auth } = await renderSettings(signedIn(christina, repository));
    const { press } = await askToDelete();
    await press('Delete');
    expect(repository.calls).toContain('delete');
    expect(auth.currentUser()).toBeNull();
  });

  it.each([
    ['network', "Can't reach Fatourati, so your account may not be deleted. Check your connection and try again."],
    ['unexpected', 'Fatourati could not delete your account. Try again in a moment.'],
  ] as const)('stays signed in and says so when deleting fails (%s)', async (code, sentence) => {
    const repository = new FakeAuthRepository();
    repository.deleteFails = code;
    const { auth } = await renderSettings(signedIn(christina, repository));
    const { press } = await askToDelete();
    await press('Delete');
    expect(screen.getByText(sentence)).toBeTruthy();
    expect(auth.currentUser()).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Delete account' })).toBeEnabled();
  });

  it('has no appearance setting: the app is light only (D044)', async () => {
    await renderSettings();
    expect(screen.queryByText('Appearance')).toBeNull();
    expect(screen.queryByRole('radio')).toBeNull();
  });

  it('signs out', async () => {
    const { auth } = await renderSettings();
    await fireEvent.press(screen.getByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(auth.currentUser()).toBeNull());
  });

  it('goes back with Back', async () => {
    const { router } = await renderSettings();
    await fireEvent.press(screen.getByRole('button', { name: 'Back' }));
    await waitFor(() => expect(router.getPathname()).toBe('/'));
  });
});
