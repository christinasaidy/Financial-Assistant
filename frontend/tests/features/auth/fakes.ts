import type { AuthRepository, IdentityProvider, TokenStore } from '@/features/auth/application/interfaces';
import { AuthError, type AuthErrorCode } from '@/features/auth/domain/errors';
import type { PendingCode, Session, SignUpDetails, Tokens, User, VerifiedReset } from '@/features/auth/domain/types';

export const christina: User = {
  id: 7,
  email: 'christina@example.com',
  firstName: 'Christina',
  surname: 'Saidy',
  gender: 'female',
};

/** The code the fake Microsoft "emails". */
export const CODE = '12345678';

export const maya = {
  email: 'maya@example.com',
  password: 'Zaatar-w-Zeit-1',
  firstName: 'Maya',
  surname: 'Khoury',
  gender: 'female',
} as const;

/**
 * Microsoft: hands out numbered tokens and remembers what was asked. It accepts any password until accounts are
 * added; then only theirs.
 */
export class FakeIdentityProvider implements IdentityProvider {
  calls: string[] = [];
  readonly accounts = new Map<string, SignUpDetails>();
  /** Set to make the next calls of that kind fail. */
  signInFails: AuthErrorCode | null = null;
  signUpFails: AuthErrorCode | null = null;
  googleFails: AuthErrorCode | null = null;
  resendFails: AuthErrorCode | null = null;
  finishFails: AuthErrorCode | null = null;
  resetFails: AuthErrorCode | null = null;
  verifyFails: AuthErrorCode | null = null;
  saveFails: AuthErrorCode | null = null;
  refreshFails: AuthErrorCode | null = null;
  expiresInSeconds = 3600;
  private issued = 0;
  private waiting: SignUpDetails | null = null;
  private sent = 0;

  async signIn(email: string, password: string): Promise<Tokens> {
    this.calls.push(`signIn ${email}`);
    if (this.signInFails) throw new AuthError(this.signInFails, 'sign-in failed');
    if (this.accounts.size > 0 && this.accounts.get(email)?.password !== password) {
      throw new AuthError('invalid-credentials', 'wrong');
    }
    return this.issue();
  }

  async signInWithGoogle(): Promise<Tokens> {
    this.calls.push('google');
    if (this.googleFails) throw new AuthError(this.googleFails, 'google failed');
    return this.issue();
  }

  async startSignUp(details: SignUpDetails): Promise<PendingCode> {
    this.calls.push(`signUp ${details.email}`);
    if (this.signUpFails) throw new AuthError(this.signUpFails, 'sign-up failed');
    if (this.accounts.has(details.email)) throw new AuthError('email-taken', 'taken');
    this.waiting = details;
    return this.send(details.email);
  }

  async resendCode(pending: PendingCode): Promise<PendingCode> {
    this.calls.push('resend');
    if (this.resendFails) throw new AuthError(this.resendFails, 'resend failed');
    return this.send(pending.email);
  }

  async finishSignUp(pending: PendingCode, code: string): Promise<Tokens> {
    this.calls.push(`finish ${pending.continuationToken} ${code}`);
    if (this.finishFails) throw new AuthError(this.finishFails, 'finish failed');
    if (code !== CODE || !this.waiting) throw new AuthError('wrong-code', 'wrong code');
    this.accounts.set(pending.email, this.waiting);
    return this.issue();
  }

  async startPasswordReset(email: string): Promise<PendingCode> {
    this.calls.push(`reset ${email}`);
    if (this.resetFails) throw new AuthError(this.resetFails, 'reset failed');
    // As Entra's provider: an unknown email gets a pending code too, with nothing sent, that no code matches.
    if (this.accounts.size > 0 && !this.accounts.has(email)) return { continuationToken: '', email, codeLength: CODE.length };
    return this.send(email);
  }

  async resendResetCode(pending: PendingCode): Promise<PendingCode> {
    this.calls.push('resend reset');
    if (!pending.continuationToken) return pending;
    return this.send(pending.email);
  }

  async verifyResetCode(pending: PendingCode, code: string): Promise<VerifiedReset> {
    this.calls.push(`verify ${pending.continuationToken} ${code}`);
    if (this.verifyFails) throw new AuthError(this.verifyFails, 'verify failed');
    if (code !== CODE || !pending.continuationToken) throw new AuthError('wrong-code', 'wrong code');
    return { continuationToken: 'verified', email: pending.email };
  }

  async finishPasswordReset(reset: VerifiedReset, newPassword: string): Promise<Tokens> {
    this.calls.push(`save ${reset.continuationToken}`);
    if (this.saveFails) throw new AuthError(this.saveFails, 'save failed');
    const account = this.accounts.get(reset.email);
    if (account) this.accounts.set(reset.email, { ...account, password: newPassword });
    return this.issue();
  }

  async refresh(refreshToken: string): Promise<Tokens> {
    this.calls.push(`refresh ${refreshToken}`);
    if (this.refreshFails) throw new AuthError(this.refreshFails, 'refresh failed');
    return this.issue();
  }

  private send(email: string): PendingCode {
    this.sent += 1;
    return { continuationToken: `sign-up-${this.sent}`, email, codeLength: CODE.length };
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
