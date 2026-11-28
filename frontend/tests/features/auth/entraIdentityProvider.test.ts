import * as AuthSession from 'expo-auth-session';
import * as WebBrowser from 'expo-web-browser';
import { Platform } from 'react-native';

import { entraConfigFrom } from '@/features/auth/data/entraConfig';
import { EntraIdentityProvider, TOKEN_TIMEOUT_MS, type RedirectSetup } from '@/features/auth/data/entraIdentityProvider';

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
jest.mock('expo-web-browser', () => ({ openAuthSessionAsync: jest.fn(), openBrowserAsync: jest.fn() }));
jest.mock('expo-auth-session', () => ({
  ...jest.requireActual('expo-auth-session'),
  exchangeCodeAsync: jest.fn(),
  refreshAsync: jest.fn(),
}));

const open = WebBrowser.openAuthSessionAsync as jest.Mock;
const APP = 'exp://192.0.2.3:8081/--/auth';
const config = entraConfigFrom({
  authority: 'https://test.ciamlogin.com/test-tenant/v2.0',
  appClientId: 'test-app',
  apiClientId: 'test-api',
})!;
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

const exchange = AuthSession.exchangeCodeAsync as jest.Mock;
const refresh = AuthSession.refreshAsync as jest.Mock;

beforeEach(() => {
  open.mockReset();
  exchange.mockReset().mockResolvedValue({ accessToken: 'access', refreshToken: 'refresh', expiresIn: 3600 });
  refresh.mockReset();
});

const provider = (setup: RedirectSetup = direct) => new EntraIdentityProvider(config, () => setup);

describe('entraConfigFrom', () => {
  it("builds Microsoft's addresses from the authority, and our scope from the API's id", () => {
    expect(config.endpoints.authorizationEndpoint).toBe('https://test.ciamlogin.com/test-tenant/oauth2/v2.0/authorize');
    expect(config.scopes).toContain('api://test-api/access_as_user');
  });

  it('leaves sign-in unavailable when a setting is missing', async () => {
    const missing = entraConfigFrom({ authority: undefined, appClientId: 'test-app', apiClientId: 'test-api' });
    expect(missing).toBeNull();
    await expect(new EntraIdentityProvider(missing, () => direct).signIn()).rejects.toMatchObject({ code: 'unexpected' });
    expect(open).not.toHaveBeenCalled();
  });
});

describe('EntraIdentityProvider.signIn', () => {
  it('asks for a code with PKCE S256 and our API scope, then exchanges it with the verifier', async () => {
    browserReturns({ code: 'the-code' });
    await expect(provider().signIn()).resolves.toEqual({ accessToken: 'access', refreshToken: 'refresh', expiresInSeconds: 3600 });
    expect(asked().get('response_type')).toBe('code');
    expect(asked().get('code_challenge_method')).toBe('S256');
    expect(asked().get('redirect_uri')).toBe(APP);
    expect(asked().get('scope')).toContain('/access_as_user');
    expect(asked().get('scope')).toContain('offline_access');
    const [request] = exchange.mock.calls[0];
    expect(request).toMatchObject({ code: 'the-code', redirectUri: APP });
    expect(request.extraParams.code_verifier.length).toBeGreaterThanOrEqual(43);
  });

  it('uses a new state and verifier every time', async () => {
    browserReturns({ code: 'c' });
    const entra = provider();
    await entra.signIn();
    await entra.signIn();
    expect(asked(0).get('state')).not.toBe(asked(1).get('state'));
    expect(asked(0).get('code_challenge')).not.toBe(asked(1).get('code_challenge'));
  });

  it('sends Microsoft to the return page, which learns where to go from state', async () => {
    browserReturns({ code: 'c' });
    await provider(throughPage).signIn();
    expect(asked().get('redirect_uri')).toBe('https://example.test/return/');
    const target = (asked().get('state') as string).split('.')[1] as string;
    expect(Buffer.from(target, 'base64url').toString()).toBe(APP);
    expect(open.mock.calls[0][1]).toBe(APP);
    expect(exchange.mock.calls[0][0].redirectUri).toBe('https://example.test/return/');
  });

  it.each([
    ['a state that is not ours', { code: 'c', state: 'someone-else' }],
    ['no code', {}],
    ['an error from Microsoft', { error: 'server_error' }],
  ])('refuses %s', async (_name, params) => {
    browserReturns(params as Record<string, string>);
    await expect(provider().signIn()).rejects.toMatchObject({ code: 'unexpected' });
    expect(exchange).not.toHaveBeenCalled();
  });

  it('leaves no browser session behind on iPhone', async () => {
    browserReturns({ code: 'c' });
    await provider().signIn();
    expect(open.mock.calls[0][2]).toEqual({ createTask: false, preferEphemeralSession: true });
  });

  it('calls a closed page and a refusal by the person cancelled', async () => {
    open.mockResolvedValue({ type: 'cancel' });
    await expect(provider().signIn()).rejects.toMatchObject({ code: 'cancelled' });
    browserReturns({ error: 'access_denied' });
    await expect(provider().signIn()).rejects.toMatchObject({ code: 'cancelled' });
  });
});

describe('EntraIdentityProvider.refresh', () => {
  it('refuses an answer without an access token', async () => {
    refresh.mockResolvedValue({ accessToken: undefined });
    await expect(provider().refresh('r')).rejects.toMatchObject({ code: 'unexpected' });
  });

  it('gives up on a Microsoft that never answers', async () => {
    jest.useFakeTimers();
    refresh.mockReturnValue(new Promise(() => undefined));
    const pending = expect(provider().refresh('r')).rejects.toMatchObject({ code: 'network' });
    await jest.advanceTimersByTimeAsync(TOKEN_TIMEOUT_MS);
    await pending;
    jest.useRealTimers();
  });

  it.each([
    [Object.assign(new Error('expired'), { code: 'invalid_grant' }), 'session-expired'],
    [new TypeError('Network request failed'), 'network'],
    [new Error('server said no'), 'unexpected'],
  ])('turns %p into %s', async (failure, code) => {
    refresh.mockRejectedValue(failure);
    await expect(provider().refresh('r')).rejects.toMatchObject({ code });
  });
});

describe('EntraIdentityProvider.signOut', () => {
  const browser = WebBrowser.openBrowserAsync as jest.Mock;

  beforeEach(() => browser.mockReset());
  afterEach(() => jest.restoreAllMocks());

  it("opens Microsoft's sign-out page on Android", async () => {
    jest.replaceProperty(Platform, 'OS', 'android');
    await provider().signOut();
    expect(browser).toHaveBeenCalledWith(config.endpoints.endSessionEndpoint);
  });

  it('opens nothing on iPhone, where sign-in left no browser session to end', async () => {
    jest.replaceProperty(Platform, 'OS', 'ios');
    await provider().signOut();
    expect(browser).not.toHaveBeenCalled();
  });
});
