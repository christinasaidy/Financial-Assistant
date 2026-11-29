import type { SecureValue } from '@/shared/storage/tokenStore';

import type { TokenStore } from '../application/interfaces';
import { isGender, type Session } from '../domain/types';

export type SessionValues = { session: SecureValue; accessToken: SecureValue; refreshToken: SecureValue };

/**
 * TokenStore on the Keychain. Each token is its own secure value, because Entra's tokens are long and
 * secure storage limits the size of one value; the third holds the expiry and the user as JSON. Anything
 * unreadable (the old password session, a half-written value) counts as no session, so a bad value can
 * never lock the app.
 */
export class SecureTokenStore implements TokenStore {
  private readonly values: SessionValues;
  /** Saves and clears run one after another, so signing out during a refresh leaves nothing behind. */
  private queue: Promise<unknown> = Promise.resolve();

  constructor(values: SessionValues) {
    this.values = values;
  }

  async load(): Promise<Session | null> {
    const [text, accessToken, refreshToken] = await Promise.all([
      this.values.session.read(),
      this.values.accessToken.read(),
      this.values.refreshToken.read(),
    ]);
    if (!text || !accessToken) return null;
    try {
      return parseSession(JSON.parse(text), accessToken, refreshToken);
    } catch {
      return null;
    }
  }

  save({ accessToken, refreshToken, expiresAt, user }: Session): Promise<void> {
    return this.inTurn(async () => {
      await this.values.accessToken.write(accessToken);
      if (refreshToken) await this.values.refreshToken.write(refreshToken);
      else await this.values.refreshToken.remove();
      await this.values.session.write(JSON.stringify({ expiresAt, user }));
    });
  }

  clear(): Promise<void> {
    return this.inTurn(async () => {
      await Promise.all([this.values.session.remove(), this.values.accessToken.remove(), this.values.refreshToken.remove()]);
    });
  }

  private inTurn(work: () => Promise<void>): Promise<void> {
    const done = this.queue.then(work);
    this.queue = done.catch(() => undefined);
    return done;
  }
}

function parseSession(raw: unknown, accessToken: string, refreshToken: string | null): Session | null {
  if (!raw || typeof raw !== 'object') return null;
  const { expiresAt, user } = raw as Record<string, unknown>;
  if (typeof expiresAt !== 'number' || !user || typeof user !== 'object') return null;
  const { id, email, firstName, surname, gender, deletesSignIn } = user as Record<string, unknown>;
  if (typeof id !== 'number') return null;
  const text = (value: unknown) => (typeof value === 'string' ? value : null);
  return {
    accessToken,
    refreshToken,
    expiresAt,
    user: {
      id,
      email: text(email),
      firstName: text(firstName),
      surname: text(surname),
      gender: isGender(gender) ? gender : null,
      deletesSignIn: deletesSignIn === true,
    },
  };
}
