import type { AuthRepository, IdentityProvider, TokenStore } from '@/features/auth/application/interfaces';
import { AuthError, type AuthErrorCode } from '@/features/auth/domain/errors';
import type { Session, Tokens, User } from '@/features/auth/domain/types';

export const christina: User = {
  id: 7,
  email: 'christina@example.com',
  firstName: 'Christina',
  surname: 'Saidy',
  gender: 'female',
};

/** Microsoft: hands out numbered tokens and remembers what was asked. */
export class FakeIdentityProvider implements IdentityProvider {
  calls: string[] = [];
  /** Set to make the next calls of that kind fail. */
  signInFails: AuthErrorCode | null = null;
  refreshFails: AuthErrorCode | null = null;
  signOutFails = false;
  expiresInSeconds = 3600;
  private issued = 0;

  async signIn(): Promise<Tokens> {
    this.calls.push('signIn');
    if (this.signInFails) throw new AuthError(this.signInFails, 'sign-in failed');
    return this.issue();
  }

  async refresh(refreshToken: string): Promise<Tokens> {
    this.calls.push(`refresh ${refreshToken}`);
    if (this.refreshFails) throw new AuthError(this.refreshFails, 'refresh failed');
    return this.issue();
  }

  async signOut(): Promise<void> {
    this.calls.push('signOut');
    if (this.signOutFails) throw new Error('browser closed');
  }

  private issue(): Tokens {
    this.issued += 1;
    return { accessToken: `access-${this.issued}`, refreshToken: `refresh-${this.issued}`, expiresInSeconds: this.expiresInSeconds };
  }
}

/** The backend: accepts every token except the ones in `rejected`. */
export class FakeAuthRepository implements AuthRepository {
  calls: string[] = [];
  user: User = christina;
  readonly rejected = new Set<string>();
  /** Set to make every call fail as if the phone were offline. */
  offline = false;
  /** Set to make deleting the account fail. */
  deleteFails: AuthErrorCode | null = null;

  async currentUser(accessToken: string): Promise<User> {
    this.calls.push(`me ${accessToken}`);
    if (this.offline) throw new AuthError('network', 'Could not reach the server');
    if (this.rejected.has(accessToken)) throw new AuthError('session-expired', 'Invalid token');
    return this.user;
  }

  async deleteAccount(): Promise<void> {
    this.calls.push('delete');
    if (this.deleteFails) throw new AuthError(this.deleteFails, 'delete failed');
  }
}

export class FakeTokenStore implements TokenStore {
  saved: Session | null = null;

  async load(): Promise<Session | null> {
    return this.saved;
  }

  async save(session: Session): Promise<void> {
    this.saved = session;
  }

  async clear(): Promise<void> {
    this.saved = null;
  }
}

export function session(changes: Partial<Session> = {}): Session {
  return { accessToken: 'jwt', refreshToken: 'refresh-0', expiresAt: Date.now() + 3_600_000, user: christina, ...changes };
}
