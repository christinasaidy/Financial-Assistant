import type { PendingCode, Session, SignUpDetails, Tokens, User, VerifiedReset } from '../domain/types';

/**
 * The ports of the auth feature: what AuthService needs from the outside world, written from its point of
 * view. The data layer implements them; tests use fakes. Implementations throw AuthError.
 */

/** Microsoft Entra External ID: it keeps the accounts and passwords; the app's own screens collect them (D056), except Google's (D058). */
export interface IdentityProvider {
  /** Throws AuthError('invalid-credentials') for a wrong password or an unknown email. */
  signIn(email: string, password: string): Promise<Tokens>;
  /**
   * Google's own page in the browser, which also creates the account the first time. Throws AuthError('cancelled')
   * if the person closes it.
   */
  signInWithGoogle(): Promise<Tokens>;
  /** Asks for the account and emails a code to verify the address. Nothing is created until the code is given. */
  startSignUp(details: SignUpDetails): Promise<PendingCode>;
  /** Emails a new sign-up code. Use the returned one from then on. */
  resendCode(pending: PendingCode): Promise<PendingCode>;
  /** Creates the account and signs in. Throws AuthError('wrong-code') if the code is not the one sent. */
  finishSignUp(pending: PendingCode, code: string): Promise<Tokens>;
  /**
   * Emails a code to reset the password. An email with no account gets a PendingCode too, with nothing sent, so
   * the screens cannot tell which emails have one; no code matches it ('wrong-code').
   */
  startPasswordReset(email: string): Promise<PendingCode>;
  /** Emails a new reset code. Use the returned one from then on. */
  resendResetCode(pending: PendingCode): Promise<PendingCode>;
  /** Throws AuthError('wrong-code') if the code is not the one sent. The password does not change yet. */
  verifyResetCode(pending: PendingCode, code: string): Promise<VerifiedReset>;
  /** Sets the new password and signs in. A refused password leaves `reset` usable for another try. */
  finishPasswordReset(reset: VerifiedReset, newPassword: string): Promise<Tokens>;
  /** Throws AuthError('session-expired') when the refresh token no longer works. */
  refresh(refreshToken: string): Promise<Tokens>;
}

/** The account on the backend. */
export interface AuthRepository {
  /** The account the token belongs to. Throws AuthError('session-expired') if the token is rejected. */
  currentUser(accessToken: string): Promise<User>;
  /** Deletes the signed-in account and everything it owns. The backend also deletes the Microsoft sign-in (D060). */
  deleteAccount(): Promise<void>;
}

/** Keeps the session across app launches, somewhere safe (the Keychain). */
export interface TokenStore {
  load(): Promise<Session | null>;
  save(session: Session): Promise<void>;
  clear(): Promise<void>;
}
