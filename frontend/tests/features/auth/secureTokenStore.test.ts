import { SecureTokenStore } from '@/features/auth/data/secureTokenStore';
import type { SecureValue } from '@/shared/storage/tokenStore';

import { christina, session } from './fakes';

function memory(initial: string | null = null) {
  let stored = initial;
  const value: SecureValue = {
    read: async () => stored,
    write: async (next) => {
      stored = next;
    },
    remove: async () => {
      stored = null;
    },
  };
  return { value, stored: () => stored };
}

function store(initial: { session?: string; accessToken?: string } = {}) {
  const values = { session: memory(initial.session), accessToken: memory(initial.accessToken), refreshToken: memory() };
  const tokens = new SecureTokenStore({
    session: values.session.value,
    accessToken: values.accessToken.value,
    refreshToken: values.refreshToken.value,
  });
  return { tokens, values };
}

describe('SecureTokenStore', () => {
  it('saves each token as its own value and reads the session back', async () => {
    const { tokens, values } = store();
    // With every user field set, so each one is checked to come back (deletesSignIn: D063).
    const saved = session({ accessToken: 'the-access', refreshToken: 'the-refresh', user: { ...christina, deletesSignIn: true } });
    await tokens.save(saved);
    expect(values.accessToken.stored()).toBe('the-access');
    expect(values.refreshToken.stored()).toBe('the-refresh');
    expect(values.session.stored()).not.toMatch(/the-access|the-refresh/);
    await expect(tokens.load()).resolves.toEqual(saved);
  });

  it('removes an old refresh token when there is none now', async () => {
    const { tokens, values } = store();
    await tokens.save(session());
    await tokens.save(session({ refreshToken: null }));
    expect(values.refreshToken.stored()).toBeNull();
  });

  it('leaves nothing behind when cleared while a save is still writing', async () => {
    const { tokens, values } = store();
    await Promise.all([tokens.save(session()), tokens.clear()]);
    expect([values.session.stored(), values.accessToken.stored(), values.refreshToken.stored()]).toEqual([null, null, null]);
  });

  it('clears all of it', async () => {
    const { tokens, values } = store();
    await tokens.save(session());
    await tokens.clear();
    expect([values.session.stored(), values.accessToken.stored(), values.refreshToken.stored()]).toEqual([null, null, null]);
  });

  it.each([
    ['nothing', {}],
    ['half a value', { session: '{', accessToken: 'a' }],
    ['the old password session', { session: JSON.stringify({ accessToken: 'jwt', expiresAt: 1, user: { id: 1 } }) }],
    ['no user', { session: JSON.stringify({ expiresAt: 1 }), accessToken: 'a' }],
  ])('counts %s as no session', async (_name, initial) => {
    await expect(store(initial).tokens.load()).resolves.toBeNull();
  });
});
