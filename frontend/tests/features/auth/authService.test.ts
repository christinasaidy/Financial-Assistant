import { AuthService, REFRESH_EARLY_MS } from '@/features/auth/application/authService';
import type { Session } from '@/features/auth/domain/types';

import { christina, CODE, FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, session } from './fakes';

const NOW = 1_000_000_000;

function setup(saved: Session | null = null) {
  const provider = new FakeIdentityProvider();
  const repository = new FakeAuthRepository();
  const store = new FakeTokenStore();
  store.saved = saved;
  let now = NOW;
  const service = new AuthService(provider, repository, store, () => now);
  const users: (string | null)[] = [];
  service.subscribe((user) => users.push(user?.firstName ?? null));
  return { provider, repository, store, service, users, pass: (ms: number) => (now += ms) };
}

const expired = () => session({ expiresAt: NOW - 1 });
const fresh = () => session({ expiresAt: NOW + 3_600_000 });

const details = {
  email: ' Rania@Example.com ',
  password: ' Manoushe-2026 ',
  firstName: ' Rania ',
  surname: ' Haddad ',
  gender: 'female',
} as const;

describe('signing in and out', () => {
  it('signs in with Microsoft, asks the backend who that is, and saves the session', async () => {
    const { service, provider, store, repository, users } = setup();
    await expect(service.signIn(' Christina@Example.com ', 'secret')).resolves.toEqual(christina);
    expect(provider.calls).toEqual(['signIn christina@example.com']);
    expect(repository.calls).toEqual(['me access-1']);
    expect(store.saved).toEqual({ accessToken: 'access-1', refreshToken: 'refresh-1', expiresAt: NOW + 3_600_000, user: christina });
    await expect(service.accessToken()).resolves.toBe('access-1');
    expect(users).toEqual(['Christina']);
  });

  it.each(['invalid-credentials', 'network'] as const)('saves nothing when sign-in fails (%s)', async (code) => {
    const { service, provider, store } = setup();
    provider.signInFails = code;
    await expect(service.signIn('christina@example.com', 'secret')).rejects.toMatchObject({ code });
    expect(store.saved).toBeNull();
    await expect(service.accessToken()).resolves.toBeNull();
  });

  it('saves nothing when the backend cannot be reached after signing in', async () => {
    const { service, repository, store } = setup();
    repository.offline = true;
    await expect(service.signIn('christina@example.com', 'secret')).rejects.toMatchObject({ code: 'network' });
    expect(store.saved).toBeNull();
  });

  it('signs in with Google the same way', async () => {
    const { service, provider, store } = setup();
    await expect(service.signInWithGoogle()).resolves.toEqual(christina);
    expect(provider.calls).toEqual(['google']);
    expect(store.saved).toMatchObject({ accessToken: 'access-1' });
  });

  it('forgets the tokens', async () => {
    const { service, store, users } = setup();
    await service.signIn('christina@example.com', 'secret');
    await service.signOut();
    expect(store.saved).toBeNull();
    expect(users).toEqual(['Christina', null]);
  });
});

describe('creating an account', () => {
  it('tidies the details but never the password, and saves nothing before the code', async () => {
    const { service, provider, store } = setup();
    const start = jest.spyOn(provider, 'startSignUp');
    await service.startSignUp(details);
    expect(start).toHaveBeenCalledWith({
      email: 'rania@example.com',
      password: ' Manoushe-2026 ',
      firstName: 'Rania',
      surname: 'Haddad',
      gender: 'female',
    });
    expect(store.saved).toBeNull();
  });

  it('signs in once the code is given', async () => {
    const { service, store, users } = setup();
    const pending = await service.startSignUp(details);
    await expect(service.completeSignUp(pending, ` ${CODE} `)).resolves.toEqual(christina);
    expect(store.saved).toMatchObject({ accessToken: 'access-1' });
    expect(users).toEqual(['Christina']);
  });

  it('says the account exists when the backend cannot be reached after it was made', async () => {
    const { service, repository, store } = setup();
    const pending = await service.startSignUp(details);
    repository.offline = true;
    await expect(service.completeSignUp(pending, CODE)).rejects.toMatchObject({ code: 'account-created' });
    expect(store.saved).toBeNull();
  });

  it('passes on a wrong code', async () => {
    const { service } = setup();
    const pending = await service.startSignUp(details);
    await expect(service.completeSignUp(pending, '00000000')).rejects.toMatchObject({ code: 'wrong-code' });
  });
});

describe('resetting a password', () => {
  it('tidies the email and code, saves nothing until the new password, then signs in', async () => {
    const { service, provider, store, users } = setup();
    const pending = await service.startPasswordReset(' Christina@Example.com ');
    const reset = await service.verifyResetCode(pending, ` ${CODE} `);
    expect(store.saved).toBeNull();
    await expect(service.completePasswordReset(reset, ' New-Passw0rd ')).resolves.toEqual(christina);
    expect(provider.calls).toEqual(['reset christina@example.com', `verify sign-up-1 ${CODE}`, 'save verified']);
    expect(store.saved).toMatchObject({ accessToken: 'access-1' });
    expect(users).toEqual(['Christina']);
  });

  it('says the password changed when the backend cannot be reached after it', async () => {
    const { service, repository, store } = setup();
    const reset = await service.verifyResetCode(await service.startPasswordReset('christina@example.com'), CODE);
    repository.offline = true;
    await expect(service.completePasswordReset(reset, 'New-Passw0rd')).rejects.toMatchObject({ code: 'password-changed' });
    expect(store.saved).toBeNull();
  });
});

describe('keeping the access token fresh', () => {
  it('refreshes a token that is about to expire, and keeps the new refresh token', async () => {
    const { service, provider, store, pass } = setup();
    await service.signIn('christina@example.com', 'secret');
    pass(3_600_000 - REFRESH_EARLY_MS);
    await expect(service.accessToken()).resolves.toBe('access-2');
    expect(provider.calls).toEqual(['signIn christina@example.com', 'refresh refresh-1']);
    expect(store.saved).toMatchObject({ accessToken: 'access-2', refreshToken: 'refresh-2' });
  });

  it('refreshes once when several requests ask at the same time', async () => {
    const { service, provider, pass } = setup();
    await service.signIn('christina@example.com', 'secret');
    pass(3_600_000);
    await expect(Promise.all([service.accessToken(), service.accessToken(), service.accessToken()])).resolves.toEqual([
      'access-2',
      'access-2',
      'access-2',
    ]);
    expect(provider.calls).toHaveLength(2);
  });

  it('signs out when the refresh token no longer works', async () => {
    const { service, provider, store, users, pass } = setup();
    await service.signIn('christina@example.com', 'secret');
    pass(3_600_000);
    provider.refreshFails = 'session-expired';
    await expect(service.accessToken()).resolves.toBeNull();
    expect(store.saved).toBeNull();
    expect(users).toEqual(['Christina', null]);
  });

  it.each(['network', 'unexpected'] as const)('stays signed in when the refresh fails for another reason (%s)', async (code) => {
    const { service, provider, store, pass } = setup();
    await service.signIn('christina@example.com', 'secret');
    pass(3_600_000);
    provider.refreshFails = code;
    await expect(service.accessToken()).resolves.toBe('access-1');
    expect(store.saved).not.toBeNull();
  });

  it('does not bring a session back if the person signs out during a refresh', async () => {
    const { service, store, pass } = setup();
    await service.signIn('christina@example.com', 'secret');
    pass(3_600_000);
    const pending = service.accessToken();
    await service.signOut();
    await expect(pending).resolves.toBeNull();
    expect(store.saved).toBeNull();
  });
});

describe('a 401 from the backend', () => {
  it('refreshes once and hands back the new token', async () => {
    const { service } = setup();
    await service.signIn('christina@example.com', 'secret');
    await expect(service.handleUnauthorized('access-1', false)).resolves.toBe('access-2');
  });

  it('hands back the current token if it was already refreshed', async () => {
    const { service, provider } = setup();
    await service.signIn('christina@example.com', 'secret');
    await service.handleUnauthorized('access-1', false);
    await expect(service.handleUnauthorized('access-1', false)).resolves.toBe('access-2');
    expect(provider.calls).toHaveLength(2);
  });

  it('signs out when the newer token is rejected too', async () => {
    const { service, store } = setup();
    await service.signIn('christina@example.com', 'secret');
    await expect(service.handleUnauthorized('access-1', true)).resolves.toBeNull();
    expect(store.saved).toBeNull();
  });

  it('does not sign out when it cannot refresh for lack of a connection', async () => {
    const { service, provider, store } = setup();
    await service.signIn('christina@example.com', 'secret');
    provider.refreshFails = 'network';
    await expect(service.handleUnauthorized('access-1', false)).resolves.toBeNull();
    expect(store.saved).not.toBeNull();
  });
});

describe('restoring the session at launch', () => {
  it('is signed out with nothing saved', async () => {
    const { service, repository } = setup();
    await expect(service.restoreSession()).resolves.toBeNull();
    expect(repository.calls).toEqual([]);
  });

  it('checks a saved token with the backend', async () => {
    const { service, repository } = setup(fresh());
    await expect(service.restoreSession()).resolves.toEqual(christina);
    expect(repository.calls).toEqual(['me jwt']);
  });

  it('refreshes an expired token first', async () => {
    const { service, repository } = setup(expired());
    await expect(service.restoreSession()).resolves.toEqual(christina);
    expect(repository.calls).toEqual(['me access-1']);
  });

  it('is signed out when an expired session can no longer be refreshed', async () => {
    const { service, provider, store } = setup(expired());
    provider.refreshFails = 'session-expired';
    await expect(service.restoreSession()).resolves.toBeNull();
    expect(store.saved).toBeNull();
  });

  it.each([fresh, expired])('keeps the saved session when offline (%p)', async (saved) => {
    const { service, provider, repository, store, users } = setup(saved());
    provider.refreshFails = 'network';
    repository.offline = true;
    await expect(service.restoreSession()).resolves.toEqual(christina);
    expect(store.saved).not.toBeNull();
    expect(users).toEqual(['Christina']);
  });

  it('refreshes when the backend rejects the saved token', async () => {
    const { service, repository } = setup(fresh());
    repository.rejected.add('jwt');
    await expect(service.restoreSession()).resolves.toEqual(christina);
    expect(repository.calls).toEqual(['me jwt', 'me access-1']);
  });

  it('is signed out when the refreshed token is rejected too', async () => {
    const { service, repository, store } = setup(fresh());
    repository.rejected.add('jwt').add('access-1');
    await expect(service.restoreSession()).resolves.toBeNull();
    expect(store.saved).toBeNull();
  });
});

describe('deleting the account', () => {
  it('deletes it on the backend, then signs out as usual', async () => {
    const { service, repository, provider, store, users } = setup();
    await service.signIn('christina@example.com', 'secret');
    await service.deleteAccount();
    expect(repository.calls).toEqual(['me access-1', 'delete']);
    expect(store.saved).toBeNull();
    expect(provider.calls).toEqual(['signIn christina@example.com']);
    expect(users).toEqual(['Christina', null]);
  });

  it.each(['network', 'unexpected'] as const)('stays signed in when it cannot be deleted (%s)', async (code) => {
    const { service, repository, provider, store, users } = setup();
    await service.signIn('christina@example.com', 'secret');
    repository.deleteFails = code;
    await expect(service.deleteAccount()).rejects.toMatchObject({ code });
    expect(store.saved).not.toBeNull();
    expect(provider.calls).toEqual(['signIn christina@example.com']);
    expect(users).toEqual(['Christina']);
  });
});
