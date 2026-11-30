/**
 * Why signing in, creating an account or using the session failed, in terms the screens can act on. The data layer
 * turns Microsoft's and the backend's answers into these.
 */
export type AuthErrorCode =
  /** The person closed Google's sign-in page. Nothing to say. */
  | 'cancelled'
  /** Wrong email or password (sign in). Also an email with no account: the two are not told apart. */
  | 'invalid-credentials'
  /** The email already has an account (create account). */
  | 'email-taken'
  /** Microsoft refused the new password: not strong enough, too common, or not usable. */
  | 'password-weak'
  | 'password-banned'
  | 'password-refused'
  | 'password-reused'
  /** The emailed code is wrong, or the sign-up took too long and has to start again. */
  | 'wrong-code'
  | 'code-expired'
  /** Microsoft is refusing more tries for now. */
  | 'too-many-attempts'
  /** The account was created, but signing in right after failed. */
  | 'account-created'
  /** Password reset: changed but not signed in; not changed; or Microsoft never said which. */
  | 'password-changed'
  | 'reset-failed'
  | 'reset-unconfirmed'
  /** The tokens are no longer accepted: only signing in again helps. */
  | 'session-expired'
  /** The phone could not reach Microsoft or the backend. */
  | 'network'
  /** Anything else (a server error, a setting missing). */
  | 'unexpected';

export class AuthError extends Error {
  readonly code: AuthErrorCode;

  constructor(code: AuthErrorCode, message: string) {
    super(message);
    this.name = 'AuthError';
    this.code = code;
  }
}
