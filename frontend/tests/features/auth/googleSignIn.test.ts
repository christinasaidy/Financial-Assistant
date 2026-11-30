import * as AuthSession from 'expo-auth-session';
import * as WebBrowser from 'expo-web-browser';

import { entraConfigFrom } from '@/features/auth/data/entraConfig';
import { GoogleSignIn, TOKEN_TIMEOUT_MS, type RedirectSetup } from '@/features/auth/data/googleSignIn';

jest.mock('expo-crypto', () => {
  // A mock factory cannot use imports.
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { createHash, randomBytes, randomUUID } = require('node:crypto');
  return {
    randomUUID: () => randomUUID(),
    getRandomValues: (array: Uint8Array) => {
      array.set(randomBytes(array.length));
      return array;
    },
    digestStringAsync: async (_algorithm: string, text: string) => createHash('sha256').update(text).digest('base64'),
    CryptoDigestAlgorithm: { SHA256: 'SHA-256' },
    CryptoEncoding: { BASE64: 'base64', HEX: 'hex' },
  };
});
jest.mock('expo-web-browser', () => ({ openAuthSessionAsync: jest.fn() }));
jest.mock('expo-auth-session', () => ({
  ...jest.requireActual('expo-auth-session'),
  exchangeCodeAsync: jest.fn(),
}));

const open = WebBrowser.openAuthSessionAsync as jest.Mock;
const exchange = AuthSession.exchangeCodeAsync as jest.Mock;
const APP = 'exp://192.0.2.3:8081/--/auth';
const config = entraConfigFrom({
  authority: 'https://test.ciamlogin.com/test-tenant/v2.0',
  appClientId: 'test-app',
  apiClientId: 'test-api',
  genderAttribute: undefined,
});
const direct: RedirectSetup = { appReturnUrl: APP, returnPage: null };
const throughPage: RedirectSetup = { appReturnUrl: APP, returnPage: 'https://example.test/return/' };

/** The browser comes back to the app with these parameters, and the request's own state unless one is given. */
function browserReturns(params: Record<string, string>) {
  open.mockImplementation(async (url: string) => {
    const state = new URL(url).searchParams.get('state') as string;
    return { type: 'success', url: `${APP}?${new URLSearchParams({ state, ...params })}` };
  });
}

const asked = (call = 0) => new URL(open.mock.calls[call][0] as string).searchParams;
const google = (setup: RedirectSetup = direct) => new GoogleSignIn(config, () => setup);

beforeEach(() => {
  open.mockReset();
  exchange.mockReset().mockResolvedValue({ accessToken: 'access', refreshToken: 'refresh', expiresIn: 3600 });
});
afterEach(() => {
  jest.useRealTimers();
});

describe('GoogleSignIn', () => {
  it('asks Entra for Google, with PKCE S256 and our API scope, then exchanges the code with the verifier', async () => {
    browserReturns({ code: 'the-code' });
    await expect(google().signIn()).resolves.toEqual({ accessToken: 'access', refreshToken: 'refresh', expiresInSeconds: 3600 });
    expect(asked().get('domain_hint')).toBe('Google'); // the case matters to Entra
    expect(asked().get('response_type')).toBe('code');
    expect(asked().get('code_challenge_method')).toBe('S256');
    expect(asked().get('redirect_uri')).toBe(APP);
    expect(asked().get('scope')).toBe('openid profile offline_access api://test-api/access_as_user');
    const [request] = exchange.mock.calls[0];
    expect(request).toMatchObject({ code: 'the-code', redirectUri: APP });
    expect(request.extraParams.code_verifier.length).toBeGreaterThanOrEqual(43);
  });

  it('uses a new state and verifier every time', async () => {
    browserReturns({ code: 'c' });
    const flow = google();
    await flow.signIn();
    await flow.signIn();
    expect(asked(0).get('state')).not.toBe(asked(1).get('state'));
    expect(asked(0).get('code_challenge')).not.toBe(asked(1).get('code_challenge'));
  });

  it('sends Microsoft to the return page, which learns where to go from state', async () => {
    browserReturns({ code: 'c' });
    await google(throughPage).signIn();
    expect(asked().get('redirect_uri')).toBe('https://example.test/return/');
    const target = (asked().get('state') as string).split('.')[1] as string;
    expect(Buffer.from(target, 'base64url').toString()).toBe(APP);
    expect(exchange.mock.calls[0][0].redirectUri).toBe('https://example.test/return/');
  });

  it.each([
    ['a state that is not ours', { code: 'c', state: 'someone-else' }],
    ['no code', {}],
    ['an error from Microsoft', { error: 'server_error' }],
  ])('refuses %s', async (_name, params) => {
    browserReturns(params as Record<string, string>);
    await expect(google().signIn()).rejects.toMatchObject({ code: 'unexpected' });
    expect(exchange).not.toHaveBeenCalled();
  });

  it('leaves no browser session behind on iPhone', async () => {
    browserReturns({ code: 'c' });
    await google().signIn();
    expect(open.mock.calls[0][2]).toEqual({ createTask: false, preferEphemeralSession: true });
  });

  it('calls a closed page and a refusal by the person cancelled', async () => {
    open.mockResolvedValue({ type: 'cancel' });
    await expect(google().signIn()).rejects.toMatchObject({ code: 'cancelled' });
    browserReturns({ error: 'access_denied' });
    await expect(google().signIn()).rejects.toMatchObject({ code: 'cancelled' });
  });

  it.each([
    [new TypeError('Network request failed'), 'network'],
    [new Error('server said no'), 'unexpected'],
  ])('turns a failed exchange (%p) into %s', async (failure, code) => {
    browserReturns({ code: 'c' });
    exchange.mockRejectedValue(failure);
    await expect(google().signIn()).rejects.toMatchObject({ code });
  });

  it('refuses an answer without an access token', async () => {
    browserReturns({ code: 'c' });
    exchange.mockResolvedValue({ accessToken: undefined });
    await expect(google().signIn()).rejects.toMatchObject({ code: 'unexpected' });
  });

  it('gives up on a Microsoft that never answers', async () => {
    jest.useFakeTimers();
    browserReturns({ code: 'c' });
    exchange.mockReturnValue(new Promise(() => undefined));
    const pending = expect(google().signIn()).rejects.toMatchObject({ code: 'network' });
    await jest.advanceTimersByTimeAsync(TOKEN_TIMEOUT_MS);
    await pending;
  });

  it('opens nothing when sign-in is not set up', async () => {
    await expect(new GoogleSignIn(null).signIn()).rejects.toMatchObject({ code: 'unexpected' });
    expect(open).not.toHaveBeenCalled();
  });
});
