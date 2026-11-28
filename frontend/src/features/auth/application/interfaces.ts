import type { Session, Tokens, User } from '../domain/types';

/**
 * The ports of the auth feature: what AuthService needs from the outside world, written from its point of
 * view. The data layer implements them; tests use fakes. Implementations throw AuthError.
 */

/** Microsoft Entra External ID: sign-up, sign-in and passwords happen on its pages, not in the app. */
export interface IdentityProvider {
  /** Opens the sign-in page. Throws AuthError('cancelled') if the person closes it. */
  signIn(): Promise<Tokens>;
  /** Throws AuthError('session-expired') when the refresh token no longer works. */
  refresh(refreshToken: string): Promise<Tokens>;
  /** Ends any session left in the browser (Microsoft's sign-out page). iPhone leaves none, so does nothing. */
  signOut(): Promise<void>;
}

/** The account on the backend. */
export interface AuthRepository {
  /** The account the token belongs to. Throws AuthError('session-expired') if the token is rejected. */
  currentUser(accessToken: string): Promise<User>;
  /** Deletes the signed-in account and everything it owns. The Microsoft sign-in stays. */
  deleteAccount(): Promise<void>;
}

/** Keeps the session across app launches, somewhere safe (the Keychain). */
export interface TokenStore {
  load(): Promise<Session | null>;
  save(session: Session): Promise<void>;
  clear(): Promise<void>;
}
