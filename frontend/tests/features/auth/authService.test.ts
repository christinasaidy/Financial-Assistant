import { AuthService, REFRESH_EARLY_MS } from '@/features/auth/application/authService';
import type { Session } from '@/features/auth/domain/types';

import { christina, FakeAuthRepository, FakeIdentityProvider, FakeTokenStore, session } from './fakes';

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

describe('signing in and out', () => {
  it('signs in with the provider, asks the backend who that is, and saves the session', async () => {
    const { service, store, repository, users } = setup();
    await expect(service.signIn()).resolves.toEqual(christina);
    expect(repository.calls).toEqual(['me access-1']);
    expect(store.saved).toEqual({ accessToken: 'access-1', refreshToken: 'refresh-1', expiresAt: NOW + 3_600_000, user: christina });
    await expect(service.accessToken()).resolves.toBe('access-1');
    expect(users).toEqual(['Christina']);
  });

  it.each(['cancelled', 'network'] as const)('saves nothing when sign-in fails (%s)', async (code) => {
    const { service, provider, store } = setup();
    provider.signInFails = code;
    await expect(service.signIn()).rejects.toMatchObject({ code });
    expect(store.saved).toBeNull();
    await expect(service.accessToken()).resolves.toBeNull();
  });

  it('saves nothing when the backend cannot be reached after signing in', async () => {
    const { service, repository, store } = setup();
    repository.offline = true;
    await expect(service.signIn()).rejects.toMatchObject({ code: 'network' });
    expect(store.saved).toBeNull();
  });

  it('forgets the tokens and opens the sign-out page', async () => {
    const { service, provider, store, users } = setup();
    await service.signIn();
    await service.signOut();
    expect(store.saved).toBeNull();
    expect(provider.calls).toEqual(['signIn', 'signOut']);
    expect(users).toEqual(['Christina', null]);
  });

  it('is signed out even if the sign-out page fails', async () => {
    const { service, provider, store } = setup();
    await service.signIn();
    provider.signOutFails = true;
    await expect(service.signOut()).resolves.toBeUndefined();
    expect(store.saved).toBeNull();
  });
});

describe('keeping the access token fresh', () => {
  it('refreshes a token that is about to expire, and keeps the new refresh token', async () => {
    const { service, provider, store, pass } = setup();
    await service.signIn();
    pass(3_600_000 - REFRESH_EARLY_MS);
    await expect(service.accessToken()).resolves.toBe('access-2');
    expect(provider.calls).toEqual(['signIn', 'refresh refresh-1']);
    expect(store.saved).toMatchObject({ accessToken: 'access-2', refreshToken: 'refresh-2' });
  });

  it('refreshes once when several requests ask at the same time', async () => {
    const { service, provider, pass } = setup();
    await service.signIn();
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
    await service.signIn();
    pass(3_600_000);
    provider.refreshFails = 'session-expired';
    await expect(service.accessToken()).resolves.toBeNull();
    expect(store.saved).toBeNull();
    expect(users).toEqual(['Christina', null]);
  });

  it.each(['network', 'unexpected'] as const)('stays signed in when the refresh fails for another reason (%s)', async (code) => {
    const { service, provider, store, pass } = setup();
    await service.signIn();
    pass(3_600_000);
    provider.refreshFails = code;
    await expect(service.accessToken()).resolves.toBe('access-1');
    expect(store.saved).not.toBeNull();
  });

  it('does not bring a session back if the person signs out during a refresh', async () => {
    const { service, store, pass } = setup();
    await service.signIn();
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
    await service.signIn();
    await expect(service.handleUnauthorized('access-1', false)).resolves.toBe('access-2');
  });

  it('hands back the current token if it was already refreshed', async () => {
    const { service, provider } = setup();
    await service.signIn();
    await service.handleUnauthorized('access-1', false);
    await expect(service.handleUnauthorized('access-1', false)).resolves.toBe('access-2');
    expect(provider.calls).toHaveLength(2);
  });

  it('signs out when the newer token is rejected too', async () => {
    const { service, store } = setup();
    await service.signIn();
    await expect(service.handleUnauthorized('access-1', true)).resolves.toBeNull();
    expect(store.saved).toBeNull();
  });

  it('does not sign out when it cannot refresh for lack of a connection', async () => {
    const { service, provider, store } = setup();
    await service.signIn();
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
    await service.signIn();
    await service.deleteAccount();
    expect(repository.calls).toEqual(['me access-1', 'delete']);
    expect(store.saved).toBeNull();
    expect(provider.calls).toEqual(['signIn', 'signOut']);
    expect(users).toEqual(['Christina', null]);
  });

  it.each(['network', 'unexpected'] as const)('stays signed in when it cannot be deleted (%s)', async (code) => {
    const { service, repository, provider, store, users } = setup();
    await service.signIn();
    repository.deleteFails = code;
    await expect(service.deleteAccount()).rejects.toMatchObject({ code });
    expect(store.saved).not.toBeNull();
    expect(provider.calls).toEqual(['signIn']);
    expect(users).toEqual(['Christina']);
  });
});
