import * as AuthSession from 'expo-auth-session';
import Constants from 'expo-constants';
import * as Crypto from 'expo-crypto';
import * as WebBrowser from 'expo-web-browser';
import { Linking, Platform } from 'react-native';

import type { IdentityProvider } from '../application/interfaces';
import { AuthError } from '../domain/errors';
import type { Tokens } from '../domain/types';
import { ANDROID_DEV_RETURN_PAGE, type EntraConfig } from './entraConfig';

export type RedirectSetup = {
  /** The link that reopens this app. */
  appReturnUrl: string;
  /** A web page Microsoft redirects to instead, which links back to the app. Development only. */
  returnPage: string | null;
};

export function redirectSetup(): RedirectSetup {
  const hostUri = Constants.expoConfig?.hostUri;
  // Expo Go on Android (SDK 58) says it is a "bare" app, so makeRedirectUri would give fatourati://,
  // which Expo Go does not open: build its exp:// address from the dev server's.
  if (__DEV__ && Platform.OS === 'android' && hostUri) {
    return { appReturnUrl: `exp://${hostUri}/--/auth`, returnPage: ANDROID_DEV_RETURN_PAGE };
  }
  return { appReturnUrl: AuthSession.makeRedirectUri({ scheme: 'fatourati', path: 'auth' }), returnPage: null };
}

/** Neither expo-auth-session nor fetch gives up by itself on a network that stalls. */
export const TOKEN_TIMEOUT_MS = 15_000;

/** How long to wait for the app link after the browser says it was closed: they can arrive in either order. */
const LINK_GRACE_MS = 1_500;

/**
 * Sign-in with Microsoft Entra External ID: authorization code flow with PKCE in the system browser
 * (RFC 8252). A new verifier and state every time. Codes and tokens are never logged.
 */
export class EntraIdentityProvider implements IdentityProvider {
  private readonly config: EntraConfig | null;
  private readonly setup: () => RedirectSetup;

  constructor(config: EntraConfig | null, setup: () => RedirectSetup = redirectSetup) {
    this.config = config;
    this.setup = setup;
  }

  async signIn(): Promise<Tokens> {
    const { clientId, scopes, endpoints } = this.configured();
    const { appReturnUrl, returnPage } = this.setup();
    const redirectUri = returnPage ?? appReturnUrl;
    const random = Crypto.randomUUID().replace(/-/g, '');
    const request = new AuthSession.AuthRequest({
      clientId,
      scopes,
      redirectUri,
      usePKCE: true,
      codeChallengeMethod: AuthSession.CodeChallengeMethod.S256,
      // The return page reads where to go from the end of state.
      state: returnPage ? `${random}.${base64Url(appReturnUrl)}` : random,
      prompt: AuthSession.Prompt.Login,
    });
    const answer = await this.openAndWait(await request.makeAuthUrlAsync(endpoints), appReturnUrl);

    // parseReturnUrl refuses a state that is not this request's.
    const result = request.parseReturnUrl(answer);
    const params = result.type === 'success' || result.type === 'error' ? result.params : {};
    if (result.type !== 'success' || !params.code) {
      if (params.error === 'access_denied') throw new AuthError('cancelled', 'Sign-in was cancelled');
      throw new AuthError('unexpected', 'Sign-in did not return a code');
    }
    try {
      return toTokens(
        await withTimeout(
          AuthSession.exchangeCodeAsync(
            { clientId, code: params.code, redirectUri, extraParams: { code_verifier: request.codeVerifier ?? '' } },
            endpoints,
          ),
        ),
      );
    } catch (error) {
      throw toAuthError(error);
    }
  }

  async refresh(refreshToken: string): Promise<Tokens> {
    const { clientId, scopes, endpoints } = this.configured();
    try {
      return toTokens(await withTimeout(AuthSession.refreshAsync({ clientId, refreshToken, scopes }, endpoints)));
    } catch (error) {
      throw toAuthError(error);
    }
  }

  async signOut(): Promise<void> {
    // iPhone signs in in a private browser session (preferEphemeralSession), so there is none to end.
    if (Platform.OS === 'ios' || !this.config) return;
    await WebBrowser.openBrowserAsync(this.config.endpoints.endSessionEndpoint);
  }

  private configured(): EntraConfig {
    if (this.config) return this.config;
    throw new AuthError('unexpected', 'Sign-in is not set up: fill in the EXPO_PUBLIC_ENTRA_ values in frontend/.env');
  }

  private async openAndWait(url: string, appReturnUrl: string): Promise<string> {
    const ours = (link: string) => link === appReturnUrl || link.startsWith(`${appReturnUrl}?`);
    let caught: string | null = null;
    const subscription = Linking.addEventListener('url', ({ url: link }) => {
      if (ours(link)) caught = link;
    });
    try {
      // createTask: false keeps Android's browser tab in Expo Go's task, so the link can return to it.
      // preferEphemeralSession: on iPhone no Microsoft session is left in Safari, which the sign-out page
      // (a different cookie store there) could not end.
      const browser = await WebBrowser.openAuthSessionAsync(url, appReturnUrl, {
        createTask: false,
        preferEphemeralSession: true,
      });
      if (browser.type === 'success' && ours(browser.url)) return browser.url;
      for (let waited = 0; !caught && waited < LINK_GRACE_MS; waited += 100) {
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      if (caught) return caught;
      throw new AuthError('cancelled', 'Sign-in was cancelled');
    } finally {
      subscription.remove();
    }
  }
}

async function withTimeout<T>(work: Promise<T>): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const late = new Promise<never>((_resolve, reject) => {
    timer = setTimeout(() => reject(new AuthError('network', 'Microsoft did not answer')), TOKEN_TIMEOUT_MS);
  });
  try {
    return await Promise.race([work, late]);
  } finally {
    clearTimeout(timer);
  }
}

function base64Url(text: string): string {
  return btoa(text).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function toTokens(response: { accessToken?: string; refreshToken?: string; expiresIn?: number }): Tokens {
  // expo-auth-session does not check the HTTP status: an error body without `error` looks like success.
  if (!response.accessToken) throw new AuthError('unexpected', 'Microsoft sent no access token');
  return {
    accessToken: response.accessToken,
    refreshToken: response.refreshToken ?? null,
    expiresInSeconds: response.expiresIn ?? 3600,
  };
}

function toAuthError(error: unknown): AuthError {
  if (error instanceof AuthError) return error;
  const code = (error as { code?: unknown } | null)?.code;
  if (code === 'invalid_grant' || code === 'interaction_required') {
    return new AuthError('session-expired', 'Microsoft asks for a new sign-in');
  }
  const message = error instanceof Error ? error.message : String(error);
  if (error instanceof TypeError || /network|fetch|connect/i.test(message)) return new AuthError('network', message);
  return new AuthError('unexpected', message);
}
