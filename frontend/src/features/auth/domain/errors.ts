/** Why signing in or using the session failed, in terms the app can act on. */
export type AuthErrorCode =
  /** The person closed the sign-in page. Nothing to say. */
  | 'cancelled'
  /** The tokens are no longer accepted: only signing in again helps. */
  | 'session-expired'
  /** The phone could not reach Microsoft or the backend. */
  | 'network'
  /** Anything else (a server error). */
  | 'unexpected';

export class AuthError extends Error {
  readonly code: AuthErrorCode;

  constructor(code: AuthErrorCode, message: string) {
    super(message);
    this.name = 'AuthError';
    this.code = code;
  }
}
