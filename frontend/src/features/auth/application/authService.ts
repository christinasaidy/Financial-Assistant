import { AuthError } from '../domain/errors';
import type { Session, Tokens, User } from '../domain/types';
import type { AuthRepository, IdentityProvider, TokenStore } from './interfaces';

export type SessionListener = (user: User | null) => void;

/** A token this close to expiring is refreshed before it is used. */
export const REFRESH_EARLY_MS = 60_000;

/**
 * The auth use cases: sign in, sign out, delete the account, keep the access token fresh, and pick the session up
 * again when the app starts. It depends only on the interfaces it is given, so it runs the same against Microsoft,
 * the backend and the Keychain, or against fakes in a test.
 *
 * It holds the current session in memory, so the HTTP client can ask for the token on every request
 * (accessToken()) and screens can follow sign-in and sign-out (subscribe()).
 *
 * A session only ends when the person signs out or deletes the account, or the tokens are refused. No connection, or a backend
 * that cannot answer, never signs anyone out.
 */
export class AuthService {
  private session: Session | null = null;
  private refreshing: Promise<string | null> | null = null;
  private readonly listeners = new Set<SessionListener>();
  private readonly provider: IdentityProvider;
  private readonly repository: AuthRepository;
  private readonly tokenStore: TokenStore;
  private readonly now: () => number;

  constructor(provider: IdentityProvider, repository: AuthRepository, tokenStore: TokenStore, now: () => number = Date.now) {
    this.provider = provider;
    this.repository = repository;
    this.tokenStore = tokenStore;
    this.now = now;
  }

  /** Microsoft's page (sign in or create an account), then the account from the backend. */
  async signIn(): Promise<User> {
    const tokens = await this.provider.signIn();
    const user = await this.repository.currentUser(tokens.accessToken);
    await this.start({ ...this.fromTokens(tokens), user });
    return user;
  }

  /** Forgets the tokens first, so the app is signed out even if the browser step fails or is closed. */
  async signOut(): Promise<void> {
    try {
      await this.end();
    } finally {
      await this.provider.signOut().catch(() => undefined);
    }
  }

  /**
   * Deletes the account on the backend, then signs out. Throws AuthError if it could not be deleted, and the
   * person stays signed in.
   */
  async deleteAccount(): Promise<void> {
    await this.repository.deleteAccount();
    await this.signOut();
  }

  /** Called once at launch. Returns the signed-in user, or null if there is no usable session. */
  async restoreSession(): Promise<User | null> {
    const saved = await this.tokenStore.load();
    if (!saved) return null;
    this.session = saved;
    let token = await this.accessToken();
    for (let attempt = 0; token; attempt += 1) {
      try {
        const user = await this.repository.currentUser(token);
        if (!this.session) return null;
        await this.start({ ...this.session, user });
        return user;
      } catch (error) {
        if (!(error instanceof AuthError && error.code === 'session-expired')) break;
        const newer = await this.handleUnauthorized(token, attempt > 0);
        if (!newer) break;
        token = newer;
      }
    }
    // Still holding a session means it could not be checked (offline): keep it.
    const kept = this.currentSession();
    if (kept) this.setSession(kept);
    return kept?.user ?? null;
  }

  currentUser(): User | null {
    return this.session?.user ?? null;
  }

  /**
   * The token to send now. Answers at once when the one held is still good; a promise only when it is about
   * to expire and has to be refreshed first. Null when signed out.
   */
  tokenForRequest(): string | null | Promise<string | null> {
    if (!this.session) return null;
    if (this.session.expiresAt - REFRESH_EARLY_MS > this.now()) return this.session.accessToken;
    return this.refresh();
  }

  /** tokenForRequest(), always as a promise. */
  async accessToken(): Promise<string | null> {
    return this.tokenForRequest();
  }

  /**
   * The backend rejected `token` (HTTP 401). Returns a newer token worth one more try, or null.
   * `retried`: the newer token was rejected too, so the session is over.
   */
  async handleUnauthorized(token: string, retried: boolean): Promise<string | null> {
    if (!this.session) return null;
    if (retried) {
      await this.end();
      return null;
    }
    if (this.session.accessToken !== token) return this.session.accessToken; // already refreshed meanwhile
    const newer = await this.refresh();
    return newer !== token ? newer : null;
  }

  /** Follow sign-in and sign-out. Returns the function that stops listening. */
  subscribe(listener: SessionListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  /** One refresh at a time: refresh tokens are replaced on use. */
  private refresh(): Promise<string | null> {
    this.refreshing ??= this.doRefresh().finally(() => {
      this.refreshing = null;
    });
    return this.refreshing;
  }

  private async doRefresh(): Promise<string | null> {
    const session = this.session;
    if (!session) return null;
    if (!session.refreshToken) {
      await this.end();
      return null;
    }
    let tokens: Tokens;
    try {
      tokens = await this.provider.refresh(session.refreshToken);
    } catch (error) {
      if (error instanceof AuthError && error.code === 'session-expired') {
        if (this.session === session) await this.end();
        return null;
      }
      return session.accessToken; // could not reach Microsoft: keep what we have
    }
    if (this.session !== session) return this.currentSession()?.accessToken ?? null; // signed out meanwhile
    const next = { ...this.fromTokens(tokens), refreshToken: tokens.refreshToken ?? session.refreshToken, user: session.user };
    this.session = next;
    await this.tokenStore.save(next);
    return next.accessToken;
  }

  private currentSession(): Session | null {
    return this.session;
  }

  private fromTokens(tokens: Tokens): Omit<Session, 'user'> {
    return {
      accessToken: tokens.accessToken,
      refreshToken: tokens.refreshToken,
      expiresAt: this.now() + tokens.expiresInSeconds * 1000,
    };
  }

  private async start(session: Session): Promise<void> {
    await this.tokenStore.save(session);
    this.setSession(session);
  }

  private async end(): Promise<void> {
    this.setSession(null);
    await this.tokenStore.clear();
  }

  private setSession(session: Session | null): void {
    this.session = session;
    const user = session?.user ?? null;
    this.listeners.forEach((listener) => listener(user));
  }
}
