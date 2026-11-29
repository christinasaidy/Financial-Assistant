/** What the app knows about an account. Plain types: no React, no Expo, no HTTP. */

export const genders = ['female', 'male', 'prefer_not_to_say'] as const;

/** "Prefer not to say" is a real answer, not a missing one (D041). */
export type Gender = (typeof genders)[number];

/** The profile is what sign-up gave Microsoft Entra (D056); anything an account lacks is null. */
export type User = {
  id: number;
  email: string | null;
  firstName: string | null;
  surname: string | null;
  gender: Gender | null;
  /** Deleting the account also deletes the Microsoft sign-in (the backend is set up to), so Settings can say so (D060). */
  deletesSignIn?: boolean;
};

/** What the identity provider hands out. The access token is opaque to the app: never decoded. */
export type Tokens = {
  accessToken: string;
  /** Gets a new access token without signing in again. Null if none was given. */
  refreshToken: string | null;
  expiresInSeconds: number;
};

/** A signed-in session: the tokens, when the access token stops working, and whose they are. */
export type Session = {
  accessToken: string;
  refreshToken: string | null;
  /** Milliseconds since 1970 (Date.now()). */
  expiresAt: number;
  user: User;
};

export type SignUpDetails = {
  email: string;
  password: string;
  firstName: string;
  surname: string;
  gender: Gender;
};

/** A sign-up or a password reset waiting for the code that was emailed. */
export type PendingCode = {
  /** Microsoft's handle for it; opaque, and replaced when a new code is sent. */
  continuationToken: string;
  email: string;
  /** How many characters the code has. */
  codeLength: number;
};

/** A password reset whose code was right: a new password can be set, for a few minutes. */
export type VerifiedReset = {
  continuationToken: string;
  email: string;
};

export function isGender(value: unknown): value is Gender {
  return typeof value === 'string' && (genders as readonly string[]).includes(value);
}
