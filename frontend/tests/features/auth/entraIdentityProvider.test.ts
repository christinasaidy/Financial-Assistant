import { entraConfigFrom } from '@/features/auth/data/entraConfig';
import { EntraIdentityProvider, REQUEST_TIMEOUT_MS, RESET_POLLS } from '@/features/auth/data/entraIdentityProvider';

const settings = {
  authority: 'https://contoso.ciamlogin.com/tenant-id/v2.0',
  appClientId: 'app-id',
  apiClientId: 'api-id',
  genderAttribute: 'extension_abc_gender',
};
const config = entraConfigFrom(settings);
const SCOPE = 'openid profile offline_access api://api-id/access_as_user';
const BASE = 'https://contoso.ciamlogin.com/contoso.onmicrosoft.com';

type Reply = { status?: number; body: unknown };

/** Microsoft: gives the replies in order and remembers what it was sent. */
function microsoft(...replies: Reply[]) {
  const sent: { path: string; params: Record<string, string> }[] = [];
  const fetchFn = jest.fn(async (url: string, init: RequestInit) => {
    const params = Object.fromEntries(
      String(init.body)
        .split('&')
        .map((pair) => pair.split('=').map(decodeURIComponent)),
    ) as Record<string, string>;
    sent.push({ path: url.replace(BASE, ''), params });
    const reply = replies.shift();
    if (!reply) throw new Error('no more replies');
    const status = reply.status ?? 200;
    return { ok: status < 300, status, text: async () => JSON.stringify(reply.body) } as Response;
  });
  const wait = jest.fn(async (_ms: number) => undefined);
  return { sent, fetchFn, wait, provider: new EntraIdentityProvider(config, fetchFn as unknown as typeof fetch, wait) };
}

const step = (n: number, more: Record<string, unknown> = {}): Reply => ({ body: { continuation_token: `ct-${n}`, ...more } });
const tokens: Reply = { body: { access_token: 'access', refresh_token: 'refresh', expires_in: 3599 } };
const refusal = (error: string, more: Record<string, unknown> = {}): Reply => ({ status: 400, body: { error, ...more } });
const pending = { continuationToken: 'ct-2', email: 'maya@example.com', codeLength: 8 };
const details = {
  email: 'maya@example.com',
  password: 'Zaatar & Zeit=1+',
  firstName: 'Maya',
  surname: 'Khoury',
  gender: 'female',
} as const;

beforeEach(() => {
  jest.spyOn(console, 'warn').mockImplementation(() => undefined);
});
afterEach(() => {
  jest.restoreAllMocks();
  jest.useRealTimers();
});

describe('the settings', () => {
  it("builds the native authentication address from the authority's tenant name", () => {
    expect(config).toEqual({
      clientId: 'app-id',
      scope: SCOPE,
      baseUrl: BASE,
      genderAttribute: 'extension_abc_gender',
      browser: {
        authorizationEndpoint: 'https://contoso.ciamlogin.com/tenant-id/oauth2/v2.0/authorize',
        tokenEndpoint: 'https://contoso.ciamlogin.com/tenant-id/oauth2/v2.0/token',
      },
    });
  });

  it('takes the extensions app id as the portal shows it, with hyphens', () => {
    const copied = 'extension_1A2B3C4D-1111-2222-3333-444455556666_Gender';
    expect(entraConfigFrom({ ...settings, genderAttribute: ` ${copied} ` })?.genderAttribute).toBe(
      'extension_1a2b3c4d111122223333444455556666_Gender',
    );
    expect(entraConfigFrom({ ...settings, genderAttribute: '"extension_abc_gender"' })?.genderAttribute).toBe(
      'extension_abc_gender',
    );
  });

  it.each([
    { authority: undefined },
    { authority: 'https://login.example.com/x' },
    { appClientId: undefined },
    { apiClientId: undefined },
  ])('is null when unusable (%p)', (change) => {
    expect(entraConfigFrom({ ...settings, ...change })).toBeNull();
  });

  it('says so instead of calling anything when not set up', async () => {
    const fetchFn = jest.fn();
    const provider = new EntraIdentityProvider(null, fetchFn);
    await expect(provider.signIn('a@b.co', 'x')).rejects.toMatchObject({ code: 'unexpected' });
    expect(fetchFn).not.toHaveBeenCalled();
  });
});

describe('signing in', () => {
  it('goes through initiate, challenge and token, always allowing redirect', async () => {
    const { provider, sent } = microsoft(step(1), step(2, { challenge_type: 'password' }), tokens);
    await expect(provider.signIn('maya@example.com', details.password)).resolves.toEqual({
      accessToken: 'access',
      refreshToken: 'refresh',
      expiresInSeconds: 3599,
    });
    expect(sent).toEqual([
      {
        path: '/oauth2/v2.0/initiate',
        params: { client_id: 'app-id', username: 'maya@example.com', challenge_type: 'password redirect' },
      },
      {
        path: '/oauth2/v2.0/challenge',
        params: { client_id: 'app-id', continuation_token: 'ct-1', challenge_type: 'password redirect' },
      },
      {
        path: '/oauth2/v2.0/token',
        params: {
          client_id: 'app-id',
          grant_type: 'password',
          continuation_token: 'ct-2',
          password: details.password,
          scope: SCOPE,
        },
      },
    ]);
  });

  it.each([
    [refusal('user_not_found'), 'invalid-credentials'],
    [refusal('invalid_grant', { error_codes: [50126] }), 'invalid-credentials'],
    [refusal('invalid_grant', { error_codes: [50053] }), 'too-many-attempts'],
    [refusal('invalid_client', { suberror: 'nativeauthapi_disabled' }), 'unexpected'],
    [{ body: { challenge_type: 'redirect' } }, 'unexpected'],
    [{ status: 500, body: 'oops' }, 'unexpected'],
  ])('turns %p into %s', async (reply, code) => {
    const { provider } = microsoft(reply);
    await expect(provider.signIn('maya@example.com', 'x')).rejects.toMatchObject({ code });
  });

  it('is a network error when Microsoft cannot be reached, or does not answer', async () => {
    const offline = new EntraIdentityProvider(config, jest.fn(async () => Promise.reject(new TypeError('offline'))));
    await expect(offline.signIn('a@b.co', 'x')).rejects.toMatchObject({ code: 'network' });

    jest.useFakeTimers();
    const silent = jest.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => init.signal?.addEventListener('abort', () => reject(new Error('aborted')))),
    );
    const waiting = new EntraIdentityProvider(config, silent as unknown as typeof fetch).signIn('a@b.co', 'x');
    const rejected = expect(waiting).rejects.toMatchObject({ code: 'network' });
    await jest.advanceTimersByTimeAsync(REQUEST_TIMEOUT_MS);
    await rejected;
  });

  it('never logs the password', async () => {
    const { provider } = microsoft(refusal('invalid_request', { error_description: 'something about x' }));
    await expect(provider.signIn('maya@example.com', details.password)).rejects.toThrow();
    expect(JSON.stringify(jest.mocked(console.warn).mock.calls)).not.toContain('Zaatar');
  });
});

describe('creating an account', () => {
  it('sends the profile with the password, then asks for a code by email', async () => {
    const { provider, sent } = microsoft(step(1), step(2, { challenge_type: 'oob', code_length: 8 }));
    await expect(provider.startSignUp(details)).resolves.toEqual(pending);
    expect(sent[0]?.path).toBe('/signup/v1.0/start');
    expect(sent[0]?.params).toMatchObject({
      username: 'maya@example.com',
      password: details.password,
      challenge_type: 'oob password redirect',
    });
    expect(JSON.parse(sent[0]?.params.attributes ?? '')).toEqual({
      givenName: 'Maya',
      surname: 'Khoury',
      extension_abc_gender: 'female',
    });
    expect(sent[1]?.path).toBe('/signup/v1.0/challenge');
  });

  it('needs the name of the gender attribute', async () => {
    const fetchFn = jest.fn();
    const provider = new EntraIdentityProvider(entraConfigFrom({ ...settings, genderAttribute: '' }), fetchFn);
    await expect(provider.startSignUp(details)).rejects.toMatchObject({ code: 'unexpected' });
    expect(fetchFn).not.toHaveBeenCalled();
  });

  it.each([
    [refusal('user_already_exists'), 'email-taken'],
    [refusal('invalid_grant', { suberror: 'password_too_weak' }), 'password-weak'],
    [refusal('invalid_grant', { suberror: 'password_banned' }), 'password-banned'],
    [refusal('invalid_grant', { suberror: 'password_is_invalid' }), 'password-refused'],
  ])('turns %p into %s', async (reply, code) => {
    const { provider } = microsoft(reply);
    await expect(provider.startSignUp(details)).rejects.toMatchObject({ code });
  });

  it('names the attributes Microsoft is missing, for whoever sets up the tenant', async () => {
    const { provider } = microsoft(refusal('attributes_required', { required_attributes: [{ name: 'displayName' }] }));
    await expect(provider.startSignUp(details)).rejects.toThrow('displayName');
  });

  it('sends a new code with the latest continuation token', async () => {
    const { provider, sent } = microsoft(step(3, { challenge_type: 'oob', code_length: 8 }));
    await expect(provider.resendCode(pending)).resolves.toEqual({ ...pending, continuationToken: 'ct-3' });
    expect(sent[0]?.params.continuation_token).toBe('ct-2');
  });

  it('creates the account with the code, then gets tokens', async () => {
    const { provider, sent } = microsoft(step(3), tokens);
    await expect(provider.finishSignUp(pending, '12345678')).resolves.toMatchObject({ accessToken: 'access' });
    expect(sent.map((request) => request.path)).toEqual(['/signup/v1.0/continue', '/oauth2/v2.0/token']);
    expect(sent[0]?.params).toMatchObject({ grant_type: 'oob', oob: '12345678', continuation_token: 'ct-2' });
    expect(sent[1]?.params).toMatchObject({
      grant_type: 'continuation_token',
      continuation_token: 'ct-3',
      username: 'maya@example.com',
      scope: SCOPE,
    });
  });

  it.each([
    [refusal('invalid_grant', { suberror: 'invalid_oob_value' }), 'wrong-code'],
    [refusal('expired_token'), 'code-expired'],
  ])('turns %p into %s', async (reply, code) => {
    const { provider } = microsoft(reply);
    await expect(provider.finishSignUp(pending, '0')).rejects.toMatchObject({ code });
  });

  it('says the account exists when only signing in afterwards fails', async () => {
    const { provider } = microsoft(step(3), refusal('invalid_grant'));
    await expect(provider.finishSignUp(pending, '12345678')).rejects.toMatchObject({ code: 'account-created' });
  });
});

describe('resetting a password', () => {
  const reset = { continuationToken: 'ct-3', email: 'maya@example.com' };
  const submitted = step(4, { poll_interval: 2 });
  const status = (value: string, n = 5) => step(n, { status: value });

  it('emails a code', async () => {
    const { provider, sent } = microsoft(step(1), step(2, { challenge_type: 'oob', code_length: 8 }));
    await expect(provider.startPasswordReset('maya@example.com')).resolves.toEqual(pending);
    expect(sent.map((request) => request.path)).toEqual(['/resetpassword/v1.0/start', '/resetpassword/v1.0/challenge']);
    expect(sent[0]?.params).toEqual({ client_id: 'app-id', username: 'maya@example.com', challenge_type: 'oob redirect' });
  });

  it('does not tell that an email has no account: no code matches it, and nothing more is sent', async () => {
    const { provider, sent } = microsoft(refusal('user_not_found'));
    const unknown = await provider.startPasswordReset('a@b.co');
    expect(unknown).toEqual({ continuationToken: '', email: 'a@b.co', codeLength: 8 });
    await expect(provider.resendResetCode(unknown)).resolves.toEqual(unknown);
    await expect(provider.verifyResetCode(unknown, '12345678')).rejects.toMatchObject({ code: 'wrong-code' });
    expect(sent.map((request) => request.path)).toEqual(['/resetpassword/v1.0/start']);
  });

  it('sends a new code', async () => {
    const { provider, sent } = microsoft(step(3, { challenge_type: 'oob', code_length: 8 }));
    await expect(provider.resendResetCode(pending)).resolves.toMatchObject({ continuationToken: 'ct-3' });
    expect(sent[0]?.path).toBe('/resetpassword/v1.0/challenge');
  });

  it('checks the code', async () => {
    const { provider, sent } = microsoft(step(3, { expires_in: 600 }));
    await expect(provider.verifyResetCode(pending, '12345678')).resolves.toEqual(reset);
    expect(sent[0]?.path).toBe('/resetpassword/v1.0/continue');
    expect(sent[0]?.params).toMatchObject({ grant_type: 'oob', oob: '12345678', continuation_token: 'ct-2' });
  });

  it('submits the password, waits until it is saved, then signs in', async () => {
    const { provider, sent, wait } = microsoft(submitted, status('in_progress'), status('succeeded', 6), tokens);
    await expect(provider.finishPasswordReset(reset, 'New-Passw0rd')).resolves.toMatchObject({ accessToken: 'access' });
    expect(sent.map((request) => request.path)).toEqual([
      '/resetpassword/v1.0/submit',
      '/resetpassword/v1.0/poll_completion',
      '/resetpassword/v1.0/poll_completion',
      '/oauth2/v2.0/token',
    ]);
    expect(sent[0]?.params).toMatchObject({ new_password: 'New-Passw0rd', continuation_token: 'ct-3' });
    expect(sent[2]?.params.continuation_token).toBe('ct-5');
    expect(sent[3]?.params).toEqual({
      client_id: 'app-id',
      grant_type: 'continuation_token',
      continuation_token: 'ct-6',
      scope: SCOPE,
    });
    expect(wait).toHaveBeenCalledWith(2000);
  });

  it.each([
    ['password_too_weak', 'password-weak'],
    ['password_recently_used', 'password-reused'],
  ])('turns a refused password (%s) into %s', async (suberror, code) => {
    const { provider } = microsoft(refusal('invalid_grant', { suberror }));
    await expect(provider.finishPasswordReset(reset, 'x')).rejects.toMatchObject({ code });
  });

  it('says when Microsoft did not save it', async () => {
    const { provider } = microsoft(submitted, status('failed'));
    await expect(provider.finishPasswordReset(reset, 'x')).rejects.toMatchObject({ code: 'reset-failed' });
  });

  it('does not claim either way when it cannot find out', async () => {
    const offline = microsoft(submitted); // the next call fails
    await expect(offline.provider.finishPasswordReset(reset, 'x')).rejects.toMatchObject({ code: 'reset-unconfirmed' });

    const slow = microsoft(submitted, ...Array.from({ length: RESET_POLLS }, () => status('in_progress')));
    await expect(slow.provider.finishPasswordReset(reset, 'x')).rejects.toMatchObject({ code: 'reset-unconfirmed' });
    expect(slow.wait).toHaveBeenCalledTimes(RESET_POLLS);
  });

  it('says the password changed when only signing in afterwards fails', async () => {
    const { provider } = microsoft(submitted, status('succeeded'), refusal('invalid_grant'));
    await expect(provider.finishPasswordReset(reset, 'x')).rejects.toMatchObject({ code: 'password-changed' });
  });
});

describe('refreshing', () => {
  it('trades the refresh token for new tokens', async () => {
    const { provider, sent } = microsoft(tokens);
    await expect(provider.refresh('old')).resolves.toMatchObject({ accessToken: 'access', refreshToken: 'refresh' });
    expect(sent[0]?.params).toEqual({ client_id: 'app-id', grant_type: 'refresh_token', refresh_token: 'old', scope: SCOPE });
  });

  it.each([
    [refusal('invalid_grant'), 'session-expired'],
    [refusal('interaction_required'), 'session-expired'],
    [refusal('temporarily_unavailable'), 'unexpected'],
    [{ body: {} }, 'unexpected'],
  ])('turns %p into %s', async (reply, code) => {
    const { provider } = microsoft(reply);
    await expect(provider.refresh('old')).rejects.toMatchObject({ code });
  });
});
