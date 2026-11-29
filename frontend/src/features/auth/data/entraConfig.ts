/**
 * Our Microsoft Entra External ID tenant, read from frontend/.env (see .env.example). These identifiers are not
 * secrets (a mobile app is a public client and holds none, and they are built into it), but the repository is
 * public, so they are not written here.
 */
export type EntraConfig = {
  clientId: string;
  /** What the tokens are asked for. offline_access gives the refresh token. */
  scope: string;
  /** Where the native authentication API lives: https://<name>.ciamlogin.com/<name>.onmicrosoft.com */
  baseUrl: string;
  /**
   * The API name of the gender question, extension_<b2c-extensions-app id without hyphens>_<name>. Only creating an
   * account needs it, so signing in works without it. Entra ignores a name it does not know, so a wrong one only
   * shows after the emailed code, as attributes_required.
   */
  genderAttribute: string | null;
  /** The browser flow's addresses, for Google sign-in only. */
  browser: { authorizationEndpoint: string; tokenEndpoint: string };
};

export type EntraSettings = {
  /** https://<tenant name>.ciamlogin.com/<tenant id>/v2.0 */
  authority: string | undefined;
  appClientId: string | undefined;
  apiClientId: string | undefined;
  genderAttribute: string | undefined;
};

/** Null when a setting is missing or unusable: signing in then fails, not the app's start. */
export function entraConfigFrom({ authority, appClientId, apiClientId, genderAttribute }: EntraSettings): EntraConfig | null {
  const tenant = /^https:\/\/([^./]+)\.ciamlogin\.com(\/|$)/.exec(authority ?? '')?.[1];
  if (!authority || !tenant || !appClientId || !apiClientId) return null;
  const oauth = `${authority.replace(/\/(v2\.0\/?)?$/, '')}/oauth2/v2.0`;
  return {
    clientId: appClientId,
    scope: `openid profile offline_access api://${apiClientId}/access_as_user`,
    baseUrl: `https://${tenant}.ciamlogin.com/${tenant}.onmicrosoft.com`,
    genderAttribute: attributeName(genderAttribute),
    browser: { authorizationEndpoint: `${oauth}/authorize`, tokenEndpoint: `${oauth}/token` },
  };
}

/** The ID is copied from the portal with its hyphens, which Entra's attribute names leave out. */
function attributeName(raw: string | undefined): string | null {
  const name = raw?.trim().replace(/^["']|["']$/g, '');
  if (!name) return null;
  const parts = /^extension_([0-9a-fA-F-]{32,36})_(.+)$/.exec(name);
  return parts ? `extension_${parts[1]!.replace(/-/g, '').toLowerCase()}_${parts[2]}` : name;
}

// Read with dot notation so Expo inlines them.
export const entraConfig = entraConfigFrom({
  authority: process.env.EXPO_PUBLIC_ENTRA_AUTHORITY,
  appClientId: process.env.EXPO_PUBLIC_ENTRA_APP_CLIENT_ID,
  apiClientId: process.env.EXPO_PUBLIC_ENTRA_API_CLIENT_ID,
  genderAttribute: process.env.EXPO_PUBLIC_ENTRA_GENDER_ATTRIBUTE,
});

/**
 * DEVELOPMENT ONLY, Google sign-in on Android in Expo Go: Chrome does not follow Microsoft's redirect to exp://, so
 * it goes to this page and the person taps "Return to Fatourati" (deploy/auth-return/index.html, which lists the
 * only addresses it returns to). Delete with the move to a development build (docs/auth-migration-notes.md).
 */
export const ANDROID_DEV_RETURN_PAGE = process.env.EXPO_PUBLIC_ENTRA_DEV_RETURN_PAGE || null;
