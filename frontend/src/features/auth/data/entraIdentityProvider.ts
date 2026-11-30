import type { IdentityProvider } from '../application/interfaces';
import { AuthError, type AuthErrorCode } from '../domain/errors';
import type { PendingCode, SignUpDetails, Tokens, VerifiedReset } from '../domain/types';
import type { EntraConfig } from './entraConfig';
import { GoogleSignIn } from './googleSignIn';

/** fetch does not give up by itself on a network that stalls. */
export const REQUEST_TIMEOUT_MS = 15_000;

/** How often to ask whether a new password has been saved before giving up. */
export const RESET_POLLS = 10;

/** Microsoft's answer to a request it refused. Only its codes and attribute names are kept, never what was sent. */
class Refusal extends Error {
  readonly error: string;
  readonly suberror: string;
  readonly codes: readonly number[];

  constructor(error: string, suberror: string, codes: readonly number[], attributes: string) {
    super(['Microsoft refused:', error, suberror, codes.join(','), attributes].filter(Boolean).join(' '));
    this.error = error;
    this.suberror = suberror;
    this.codes = codes;
  }
}

type Answer = Record<string, unknown>;

/**
 * Sign-up, sign-in and password reset with Microsoft Entra External ID from the app's own screens, through its Native
 * Authentication API V1:
 * https://learn.microsoft.com/en-us/entra/identity-platform/reference-native-authentication-api
 *
 * Each step answers with a continuation token for the next. `redirect` is in every challenge_type, as Microsoft
 * requires; if Microsoft answers with it (it wants its own web page), that is an error here, because the app opens
 * no web page. Passwords, codes and tokens are sent and never logged.
 *
 * Google is the exception: it needs a browser (googleSignIn.ts). Its tokens are refreshed here like any other.
 */
export class EntraIdentityProvider implements IdentityProvider {
  private readonly config: EntraConfig | null;
  private readonly fetchFn: typeof fetch | undefined;
  private readonly wait: (ms: number) => Promise<unknown>;
  private readonly google: Pick<GoogleSignIn, 'signIn'>;

  constructor(
    config: EntraConfig | null,
    fetchFn?: typeof fetch,
    wait: (ms: number) => Promise<unknown> = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
    google: Pick<GoogleSignIn, 'signIn'> = new GoogleSignIn(config),
  ) {
    this.config = config;
    this.fetchFn = fetchFn;
    this.wait = wait;
    this.google = google;
  }

  signInWithGoogle(): Promise<Tokens> {
    return this.google.signIn();
  }

  signIn(email: string, password: string): Promise<Tokens> {
    return this.explained(async () => {
      const { scope } = this.configured();
      const challenge_type = 'password redirect';
      const started = await this.post('/oauth2/v2.0/initiate', { username: email, challenge_type });
      const challenge = await this.post('/oauth2/v2.0/challenge', { continuation_token: token(started), challenge_type });
      expectChallenge(challenge, 'password');
      return toTokens(
        await this.post('/oauth2/v2.0/token', {
          grant_type: 'password',
          continuation_token: token(challenge),
          password,
          scope,
        }),
      );
    });
  }

  startSignUp({ email, password, firstName, surname, gender }: SignUpDetails): Promise<PendingCode> {
    return this.explained(async () => {
      const { genderAttribute } = this.configured();
      if (!genderAttribute) {
        throw new AuthError('unexpected', 'Fill in EXPO_PUBLIC_ENTRA_GENDER_ATTRIBUTE in frontend/.env');
      }
      const started = await this.post('/signup/v1.0/start', {
        username: email,
        password,
        attributes: JSON.stringify({ givenName: firstName, surname, [genderAttribute]: gender }),
        challenge_type: 'oob password redirect',
      });
      return this.sendCode(token(started), email);
    });
  }

  resendCode(pending: PendingCode): Promise<PendingCode> {
    return this.explained(() => this.sendCode(pending.continuationToken, pending.email));
  }

  finishSignUp(pending: PendingCode, code: string): Promise<Tokens> {
    return this.explained(async () => {
      const { scope } = this.configured();
      const verified = await this.post('/signup/v1.0/continue', {
        grant_type: 'oob',
        continuation_token: pending.continuationToken,
        oob: code,
      });
      // From here the account exists.
      try {
        return toTokens(
          await this.post('/oauth2/v2.0/token', {
            grant_type: 'continuation_token',
            continuation_token: token(verified),
            username: pending.email,
            scope,
          }),
        );
      } catch (error) {
        report(error);
        throw new AuthError('account-created', 'The account was created, but signing in failed');
      }
    });
  }

  startPasswordReset(email: string): Promise<PendingCode> {
    return this.explained(async () => {
      let started: Answer;
      try {
        started = await this.post('/resetpassword/v1.0/start', { username: email, challenge_type: 'oob redirect' });
      } catch (error) {
        // The screen must not tell which emails have an account: an unknown one goes on to the code step like any
        // other, and no code matches it.
        if (error instanceof Refusal && error.error === 'user_not_found') return noAccount(email);
        throw error;
      }
      return this.sendResetCode(token(started), email);
    });
  }

  resendResetCode(pending: PendingCode): Promise<PendingCode> {
    if (!pending.continuationToken) return Promise.resolve(pending);
    return this.explained(() => this.sendResetCode(pending.continuationToken, pending.email));
  }

  verifyResetCode(pending: PendingCode, code: string): Promise<VerifiedReset> {
    if (!pending.continuationToken) return Promise.reject(new AuthError('wrong-code', 'No code was sent'));
    return this.explained(async () => {
      const verified = await this.post('/resetpassword/v1.0/continue', {
        grant_type: 'oob',
        continuation_token: pending.continuationToken,
        oob: code,
      });
      return { continuationToken: token(verified), email: pending.email };
    });
  }

  finishPasswordReset(reset: VerifiedReset, newPassword: string): Promise<Tokens> {
    return this.explained(async () => {
      const { scope } = this.configured();
      const submitted = await this.post('/resetpassword/v1.0/submit', {
        continuation_token: reset.continuationToken,
        new_password: newPassword,
      });
      const saved = await this.waitUntilSaved(submitted);
      // From here the password is the new one.
      try {
        return toTokens(
          await this.post('/oauth2/v2.0/token', { grant_type: 'continuation_token', continuation_token: saved, scope }),
        );
      } catch (error) {
        report(error);
        throw new AuthError('password-changed', 'The password was changed, but signing in failed');
      }
    });
  }

  /**
   * Microsoft saves a new password in the background: ask until it says it is done. Returns the continuation token
   * that signs in. If it cannot be asked, the password may or may not have changed, and the error says so.
   */
  private async waitUntilSaved(submitted: Answer): Promise<string> {
    const seconds = Number(submitted.poll_interval) || 2;
    let continuationToken = token(submitted);
    for (let attempt = 0; attempt < RESET_POLLS; attempt += 1) {
      await this.wait(seconds * 1000);
      let answer: Answer;
      try {
        answer = await this.post('/resetpassword/v1.0/poll_completion', { continuation_token: continuationToken });
      } catch (error) {
        report(error);
        break;
      }
      if (answer.status === 'succeeded') return token(answer);
      if (answer.status === 'failed') throw new AuthError('reset-failed', 'Microsoft did not save the new password');
      if (typeof answer.continuation_token === 'string') continuationToken = answer.continuation_token;
    }
    throw new AuthError('reset-unconfirmed', 'Microsoft did not confirm the new password');
  }

  private async sendResetCode(continuationToken: string, email: string): Promise<PendingCode> {
    return this.emailCode('/resetpassword/v1.0/challenge', 'oob redirect', continuationToken, email);
  }

  async refresh(refreshToken: string): Promise<Tokens> {
    try {
      const { scope } = this.configured();
      return toTokens(
        await this.post('/oauth2/v2.0/token', { grant_type: 'refresh_token', refresh_token: refreshToken, scope }),
      );
    } catch (error) {
      if (error instanceof Refusal && (error.error === 'invalid_grant' || error.error === 'interaction_required')) {
        throw new AuthError('session-expired', 'Microsoft asks for a new sign-in');
      }
      if (error instanceof AuthError) throw error;
      report(error);
      throw new AuthError('unexpected', 'Microsoft could not refresh the session');
    }
  }

  private sendCode(continuationToken: string, email: string): Promise<PendingCode> {
    return this.emailCode('/signup/v1.0/challenge', 'oob password redirect', continuationToken, email);
  }

  private async emailCode(
    path: string,
    challenge_type: string,
    continuationToken: string,
    email: string,
  ): Promise<PendingCode> {
    const challenge = await this.post(path, { continuation_token: continuationToken, challenge_type });
    expectChallenge(challenge, 'oob');
    const length = challenge.code_length;
    return { continuationToken: token(challenge), email, codeLength: typeof length === 'number' ? length : 8 };
  }

  private configured(): EntraConfig {
    if (this.config) return this.config;
    throw new AuthError('unexpected', 'Sign-in is not set up: fill in the EXPO_PUBLIC_ENTRA_ values in frontend/.env');
  }

  /** Runs a sign-in or sign-up step, turning Microsoft's refusals into the app's errors. */
  private async explained<T>(steps: () => Promise<T>): Promise<T> {
    try {
      return await steps();
    } catch (error) {
      const known = error instanceof AuthError ? error : null;
      const code = known?.code ?? (error instanceof Refusal ? codeFor(error) : 'unexpected');
      if (code === 'unexpected') report(error);
      throw known ?? new AuthError(code, error instanceof Error ? error.message : String(error));
    }
  }

  private async post(path: string, params: Record<string, string>): Promise<Answer> {
    const { baseUrl, clientId } = this.configured();
    const body = Object.entries({ client_id: clientId, ...params })
      .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
      .join('&');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    let ok: boolean;
    let text: string;
    try {
      const response = await (this.fetchFn ?? fetch)(`${baseUrl}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
        body,
        signal: controller.signal,
      });
      ok = response.ok;
      text = await response.text();
    } catch {
      throw new AuthError('network', 'Could not reach Microsoft');
    } finally {
      clearTimeout(timer);
    }

    const answer = parse(text);
    if (typeof answer?.error === 'string') {
      throw new Refusal(
        answer.error,
        typeof answer.suberror === 'string' ? answer.suberror : '',
        Array.isArray(answer.error_codes) ? answer.error_codes.filter((code) => typeof code === 'number') : [],
        attributeNames(answer.required_attributes ?? answer.invalid_attributes),
      );
    }
    if (!ok || !answer) throw new AuthError('unexpected', 'Microsoft sent an answer the app cannot read');
    if (answer.challenge_type === 'redirect') {
      throw new AuthError('unexpected', `Microsoft asks for its web page instead (${path})`);
    }
    return answer;
  }
}

const passwordCodes: Record<string, AuthErrorCode> = {
  password_too_weak: 'password-weak',
  password_too_short: 'password-weak',
  password_too_long: 'password-refused',
  password_is_invalid: 'password-refused',
  password_banned: 'password-banned',
  password_recently_used: 'password-reused',
};

function codeFor({ error, suberror, codes }: Refusal): AuthErrorCode {
  const password = passwordCodes[suberror];
  if (password) return password;
  if (suberror === 'invalid_oob_value') return 'wrong-code';
  if (error === 'user_already_exists') return 'email-taken';
  if (codes.includes(50053)) return 'too-many-attempts'; // the account is locked for a while
  if (error === 'user_not_found' || codes.includes(50126)) return 'invalid-credentials';
  if (error === 'expired_token') return 'code-expired';
  return 'unexpected';
}

/** In development only: why Microsoft refused, to find what is wrong in the tenant's setup. No secrets in it. */
function report(error: unknown): void {
  if (__DEV__) console.warn(error instanceof Error ? error.message : String(error));
}

function parse(text: string): Answer | null {
  try {
    const value: unknown = JSON.parse(text);
    return value && typeof value === 'object' ? (value as Answer) : null;
  } catch {
    return null;
  }
}

/** The names of the sign-up attributes Microsoft says are missing or wrong. */
function attributeNames(list: unknown): string {
  if (!Array.isArray(list)) return '';
  return list.map((item) => (item && typeof item === 'object' ? String((item as Answer).name) : '')).join(',');
}

/** A password reset for an email with no account: nothing was sent, and the empty token matches no code. */
function noAccount(email: string): PendingCode {
  return { continuationToken: '', email, codeLength: 8 };
}

function token(answer: Answer): string {
  if (typeof answer.continuation_token === 'string') return answer.continuation_token;
  throw new AuthError('unexpected', 'Microsoft sent no continuation token');
}

function expectChallenge(answer: Answer, type: 'password' | 'oob'): void {
  if (answer.challenge_type !== type) throw new AuthError('unexpected', `Microsoft did not ask for ${type}`);
}

function toTokens(answer: Answer): Tokens {
  if (typeof answer.access_token !== 'string') throw new AuthError('unexpected', 'Microsoft sent no access token');
  return {
    accessToken: answer.access_token,
    refreshToken: typeof answer.refresh_token === 'string' ? answer.refresh_token : null,
    expiresInSeconds: Number(answer.expires_in) || 3600,
  };
}
