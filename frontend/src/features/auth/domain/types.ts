/** What the app knows about an account. Plain types: no React, no Expo, no HTTP. */

export const genders = ['female', 'male', 'prefer_not_to_say'] as const;

/** "Prefer not to say" is a real answer, not a missing one (D041). */
export type Gender = (typeof genders)[number];

/** The profile comes from Microsoft's sign-up (D054); anything it did not give is null. */
export type User = {
  id: number;
  email: string | null;
  firstName: string | null;
  surname: string | null;
  gender: Gender | null;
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

export function isGender(value: unknown): value is Gender {
  return typeof value === 'string' && (genders as readonly string[]).includes(value);
}
