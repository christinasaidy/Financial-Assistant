/**
 * Our Microsoft Entra External ID tenant, read from frontend/.env (see .env.example). These identifiers are not
 * secrets (a mobile app is a public client and holds none, and they are built into it), but the repository is
 * public, so they are not written here.
 */
export type EntraConfig = {
  clientId: string;
  scopes: string[];
  endpoints: { authorizationEndpoint: string; tokenEndpoint: string; endSessionEndpoint: string };
};

export type EntraSettings = {
  /** https://<tenant name>.ciamlogin.com/<tenant id>/v2.0 */
  authority: string | undefined;
  appClientId: string | undefined;
  apiClientId: string | undefined;
};

/** Null when a setting is missing: signing in then fails, not the app's start. */
export function entraConfigFrom({ authority, appClientId, apiClientId }: EntraSettings): EntraConfig | null {
  if (!authority || !appClientId || !apiClientId) return null;
  const base = `${authority.replace(/\/(v2\.0\/?)?$/, '')}/oauth2/v2.0`;
  return {
    clientId: appClientId,
    scopes: ['openid', 'profile', 'offline_access', `api://${apiClientId}/access_as_user`],
    endpoints: {
      authorizationEndpoint: `${base}/authorize`,
      tokenEndpoint: `${base}/token`,
      endSessionEndpoint: `${base}/logout`,
    },
  };
}

// Read with dot notation so Expo inlines them.
export const entraConfig = entraConfigFrom({
  authority: process.env.EXPO_PUBLIC_ENTRA_AUTHORITY,
  appClientId: process.env.EXPO_PUBLIC_ENTRA_APP_CLIENT_ID,
  apiClientId: process.env.EXPO_PUBLIC_ENTRA_API_CLIENT_ID,
});

/**
 * DEVELOPMENT ONLY, Android in Expo Go: Chrome does not follow Microsoft's redirect to exp://, so it goes to
 * this page and the person taps "Return to Fatourati" (deploy/auth-return/index.html, which lists the only
 * addresses it returns to). Delete with the move to a development build (docs/auth-migration-notes.md).
 */
export const ANDROID_DEV_RETURN_PAGE = process.env.EXPO_PUBLIC_ENTRA_DEV_RETURN_PAGE || null;
