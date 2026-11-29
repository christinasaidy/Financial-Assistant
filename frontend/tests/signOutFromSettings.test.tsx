/**
 * Sign out from settings and sign in again, through the real app/ routes and container (Keychain mocked in
 * jest.setup.ts, fetch and Microsoft mocked here). Its own file, because the container is built once per
 * file and keeps the session of earlier tests.
 */
import { join } from 'node:path';

import { fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';

const mockProvider = {
  signIn: jest.fn(async () => ({ accessToken: 'jwt', refreshToken: 'r', expiresInSeconds: 3600 })),
  refresh: jest.fn(),
};
jest.mock('@/features/auth/data/entraIdentityProvider', () => ({ EntraIdentityProvider: jest.fn(() => mockProvider) }));

const APP_DIR = join(__dirname, '../app');
jest.setTimeout(60_000);

beforeEach(() => {
  process.env.EXPO_PUBLIC_API_URL = 'http://192.0.2.23:8000';
});

afterEach(() => {
  jest.restoreAllMocks();
});

const christinaFromApi = { id: 7, email: 'christina@example.com', first_name: 'Christina', surname: 'Saidy', gender: 'female' };

function replyWith(body: unknown) {
  return { ok: true, status: 200, text: async () => JSON.stringify(body) } as Response;
}

it('opens settings from the account button, signs out there, and signs in again', async () => {
  jest.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = String(input);
    if (url.includes('/auth/me')) return replyWith(christinaFromApi);
    if (url.includes('/spending/summary')) return replyWith({ month: '2026-11', currency: 'USD', total: '0', by_currency: [], rate: null });
    return replyWith([]);
  });

  const router = await renderRouter(APP_DIR, { initialUrl: '/' });
  await waitFor(() => expect(router.getPathname()).toBe('/sign-in'), { timeout: 5_000 });

  const signInOnce = async () => {
    await fireEvent.changeText(screen.getByLabelText('Email'), 'christina@example.com');
    await fireEvent.changeText(screen.getByLabelText('Password'), 'Zaatar-w-Zeit-1');
    await fireEvent.press(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(screen.getByTestId('home-settings')).toBeTruthy(), { timeout: 5_000 });
  };
  await signInOnce();

  await fireEvent.press(screen.getByTestId('home-settings'));
  await waitFor(() => expect(router.getPathname()).toBe('/settings'));
  await fireEvent.press(screen.getByRole('button', { name: 'Sign out' }));
  await waitFor(() => expect(router.getPathname()).toBe('/sign-in'), { timeout: 5_000 });

  await signInOnce();
  expect(mockProvider.signIn).toHaveBeenCalledTimes(2);
});
