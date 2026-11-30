# Auth migration plan: custom email/password → Microsoft Entra External ID

Status: **sign-in and sign-up are in the app's own screens** (decision 2, changed 2026-11-29) and waiting for the
portal switch and a test on both phones. Phases 0 to 2 and 4 done. Last updated 2026-11-29.

## Why

Fatourati currently runs its own sign-up and sign-in: the FastAPI backend stores argon2 password hashes and issues
its own HS256 JWTs (60-minute lifetime, no refresh, no password reset). Moving to Microsoft Entra External ID gives:

- Email + password sign-up/sign-in with email verification and **password reset**.
- **Google** sign-in (through the browser), and Apple later.
- Refresh tokens: users are no longer signed out every hour.
- No passwords stored in our database.
- Cost: free up to 50,000 monthly active users (we use no paid add-ons such as SMS).

## Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | **Fresh start: existing accounts are not migrated.** | They are test/research data. Microsoft cannot import argon2 hashes; just-in-time migration would need a custom authentication extension, which is not worth it here. |
| 2 | **The app's own screens**, on Entra's [Native Authentication API V1](https://learn.microsoft.com/en-us/entra/identity-platform/reference-native-authentication-api), called directly. Changed 2026-11-29; before, Microsoft's hosted page in the system browser. | Wanted for the demo: our design, no browser and no redirect workarounds. Trade-offs: the app handles the password (RFC 8252 and Microsoft prefer the system browser), and Google still needs the browser (`domain_hint=Google`, D061). There is no Microsoft SDK for React Native, and V2 of the API is still in preview. |
| 3 | The backend API gets **its own app registration** (`fatourati-api`) with scope `access_as_user` and v2 tokens. | Microsoft's guidance for protecting web APIs in external tenants. |
| 4 | **Keep the integer `users.id`**; add `users.entra_oid`. | Every service, foreign key and row-level-security policy uses the integer id. Mapping `oid` → `id` at the edge leaves all 29 protected routes unchanged. |
| 5 | Users are identified by **`tid` + `oid`**, never by email. | Microsoft: email is mutable and not safe for authorization; `sub` differs per app. |
| 6 | **No age for now.** Sign-up collects given name, surname and gender only. | Deferred. If it comes back, use a year of birth (`BirthYear`, Int) rather than a stored age, which goes stale. The existing `Age` attribute stays in the user flow but is hidden (Page layouts → Collect from user off), because Entra does not allow removing attributes from an existing flow. |
| 7 | Develop and test in **Expo Go** on Android and iPhone. | Expo Go is free. An iPhone dev build would need the $99 Apple Developer account. Android in Expo Go needs dev-only workarounds (see Phase 0 result). |

## Tenant facts

| Item | Value |
|---|---|
| Tenant | `<tenant name>.onmicrosoft.com` |
| Tenant ID | `<tenant id>` |
| Authority (sign-in) | `https://<tenant name>.ciamlogin.com/<tenant id>/v2.0` |
| Discovery | `https://<tenant name>.ciamlogin.com/<tenant id>/v2.0/.well-known/openid-configuration` |
| Token issuer (`iss`) | `https://<tenant id>.ciamlogin.com/<tenant id>/v2.0` (host is the tenant ID, not the subdomain; confirm against a real token in Phase 0) |
| Mobile app registration `fatourati` (client ID) | `<app client id>` |
| API registration `fatourati-api` (client ID) | `<api client id>` (scope `api://<api client id>/access_as_user`) |
| Native authentication (on `fatourati`) | public client flows and native authentication enabled |
| Redirect URIs, for Google only | `fatourati://auth`; dev only: `exp://<laptop LAN IP>:8081/--/auth` (iPhone) and `https://<github-user>.github.io/Financial-Assistant/` (Android return page) |
| User flow | `signupsignin`: email + password; given name, surname, gender (Age and Display Name hidden) |
| Custom attributes | stored on `b2c-extensions-app` as `extension_<extensions app id>_<Name>` |

Real values are kept in the ignored `.env` files, not here. No client secret is used anywhere: the mobile app is a public client.

## Microsoft requirements and how we meet them

| Requirement | Source | How |
|---|---|---|
| System browser for native apps | [RFC 8252](https://datatracker.ietf.org/doc/html/rfc8252) | Met for Google (PKCE S256). **Not met for email and password, by choice** (decision 2). |
| Native authentication: `redirect` in every challenge type; continuation tokens carried between steps | [API reference](https://learn.microsoft.com/en-us/entra/identity-platform/reference-native-authentication-api) | `EntraIdentityProvider`; a `redirect` answer is reported as an error, there is no web fallback |
| Use `ciamlogin.com`, not `login.microsoftonline.com` | [Supported features](https://learn.microsoft.com/en-us/entra/external-id/customers/concept-supported-features-customers) | Authority above |
| Separate API registration, Application ID URI `api://<id>`, delegated scope, admin consent, `requestedAccessTokenVersion: 2` | [App registration security](https://learn.microsoft.com/en-us/entra/identity-platform/security-best-practices-for-app-registration), [Known issues](https://learn.microsoft.com/en-us/entra/external-id/customers/troubleshooting-known-issues) | Phase 1 |
| Never send ID tokens or Graph tokens to the API | [ID tokens](https://learn.microsoft.com/en-us/entra/identity-platform/id-tokens), [Access tokens](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens) | The app sends only the access token for `api://…/access_as_user` |
| Validate signature (JWKS by `kid`), `iss`, `aud`, `exp`/`nbf`, `tid`, `scp` | [Access tokens](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens), [Claims validation](https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation) | `EntraTokenVerifier` (Phase 2) |
| Handle signing-key rollover (check about every 24 h) | [Access tokens](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens) | PyJWT `PyJWKClient` cache, 24 h lifespan, refetch on unknown `kid` |
| With claims mapping, fetch keys with `?appid=<api client id>` | [Claims customization](https://learn.microsoft.com/en-us/entra/identity-platform/jwt-claims-customization) | Verifier config |
| Key users on `tid` + `oid` | [Claims validation](https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation) | `users.entra_oid` |
| Request `offline_access`; refresh tokens rotate and must be stored like credentials | [Refresh tokens](https://learn.microsoft.com/en-us/entra/identity-platform/refresh-tokens) | Stored in `expo-secure-store`; old one replaced on each refresh |
| Sign-out: clear local tokens | | No browser session exists, so there is none to end |
| Public client: no secrets, implicit flow off, no wildcard redirect URIs, minimal owners, app instance property lock | [App registration security](https://learn.microsoft.com/en-us/entra/identity-platform/security-best-practices-for-app-registration) | Phase 1 checklist |
| Unused redirect URIs removed | [Redirect URI rules](https://learn.microsoft.com/en-us/entra/identity-platform/reply-url) | To do in the portal |

## Phases

### Phase 0: Spike (de-risk, about 1 hour)

Throwaway code, not merged. Answers two questions before building anything:

1. Does sign-in work in **Expo Go on Android** with redirect `exp://<LAN IP>:8081/--/auth`? (Expo warns that OAuth in Expo Go can be unreliable.)
2. Does the API access token contain `iss`, `aud`, `tid`, `oid`, `scp` and the mapped claims (given name, family name, email, gender)? Microsoft documents custom attributes in ID tokens; carrying them in the API's access token must be verified.

If (2) fails, fall back to reading the profile from Microsoft Graph in the backend. That needs a client secret on the API registration and `User.Read.All` with admin consent.

**Result (2026-11-28): passed on iPhone and Android.**

- (2) Yes: the API access token carries `iss`, `aud`, `tid`, `oid`, `scp`, given name, family name, email and `gender`. Refresh tokens work. No Graph fallback needed.
- (1) iPhone works with the direct `exp://` redirect. Android needed two dev-only workarounds:
  - Expo Go on Android (SDK 58) reports `executionEnvironment: "bare"` with an empty `linkingUri`, so `makeRedirectUri` returns `fatourati://auth`, which Expo Go does not open. The spike builds `exp://${Constants.expoConfig.hostUri}/--/auth` itself on Android.
  - Chrome does not follow Entra's scripted redirect to `exp://`. Android redirects to an HTTPS "return" page instead (`deploy/auth-return/index.html`, hosted from the `gh-pages` branch at `https://<github-user>.github.io/Financial-Assistant/`, registered under Mobile and desktop). The user taps "Return to Fatourati", which opens an Android `intent://` link to Expo Go. The app's `exp://` URL travels in `state` as `<random>.<base64url(url)>`.
- Production does not use either workaround: a dev or release build uses `fatourati://auth`.
- The laptop's LAN IP changes; re-register the iPhone `exp://` URI when it does.

### Notes to keep

- **The Android workarounds are for Expo Go development only.** A dev or release build uses `fatourati://auth` on both platforms and needs neither.
- **Phase 3 must carry the Android workarounds** into `EntraIdentityProvider` while we develop in Expo Go: on Android, use the HTTPS return page as the redirect URI, build the app URL from `hostUri`, put it in `state`, and open the browser with `WebBrowser.openAuthSessionAsync` (not `promptAsync`), also listening for the `exp://` link because the browser can report `dismiss` first. Done: `frontend/src/features/auth/data/entraIdentityProvider.ts`.
- **When the LAN IP changes,** add the new `exp://<IP>:8081/--/auth` for the iPhone in the portal. Android is not affected (Entra only sends it to the return page).
- The spike (`spike-auth.tsx`) was deleted in Phase 3; `frontend/app/auth.tsx` is now part of the real app.
- **Nothing from Phase 0 is committed to `main`.** Only `deploy/auth-return/index.html` is published, on the `gh-pages` branch. Changes to that page go there by copying the file and pushing that branch only.
- **The return page source** is `deploy/auth-return/index.html`; it must only open the developer's exact `exp://` addresses. An attacker can start their own sign-in, so PKCE does **not** protect a code sent to an address taken from the request.

### Phase 1: Portal setup

Done by hand in the Entra admin center.

Done (2026-11-28).

1. User flow: hide `Age` and `Display Name` (Page layouts → untick Required and Collect from user).
2. Create app registration `fatourati-api`:
   - Expose an API → Application ID URI `api://<api client id>` → scope `access_as_user` (admins and users, enabled).
   - Manifest: `requestedAccessTokenVersion: 2`, `acceptMappedClaims: true`.
   - Enterprise application → Single sign-on → Attributes & Claims: add `given_name` (user.givenname), `family_name` (user.surname), `email` (user.mail) and `gender` (Directory schema extension from `b2c-extensions-app`).
3. On `fatourati`: API permissions → My APIs → `fatourati-api` → `access_as_user` → **Grant admin consent**.

### Phase 2: Backend (test-first)

- **Migration `0015`**: add `users.entra_oid uuid UNIQUE` and `users.surname text`; make `email` and `password_hash` nullable; drop the unique `lower(email)` index (an email account and a Google account may share an address).
- **Application layer** (standard library only, per `tests/test_architecture.py`):
  - Port `TokenVerifier.verify(token) -> VerifiedIdentity(oid, tid, email, given_name, family_name, gender)`.
  - `AuthService.authenticate(token) -> int`: verify, find the user by `oid` or create them on first visit, update the profile when the claims changed, return the integer id.
- **Infrastructure**: `EntraTokenVerifier` using PyJWT + `PyJWKClient`; checks RS256 signature, `iss`, `aud` = API client id, `exp`/`nbf` with 60 s leeway, `tid`, and `access_as_user` in `scp`.
- **API**: remove `POST /auth/register` and `POST /auth/login`; keep `GET /auth/me` (now also returns surname).
- **Config**: replace `JWT_SECRET`/`JWT_EXPIRE_MINUTES` with `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`, `ENTRA_APP_CLIENT_ID`, `ENTRA_AUTHORITY`.
- **Assistant**: keeps reading gender from `users` (no change).
- **Also checked** (review, 2026-11-28): `azp` = the mobile app; keys are kept if a later download fails, and the download is tried again 30 s later. A key that cannot be looked up during such a failure answers 503, not 401. The backend log says why a token was rejected, never the token.
- **Done (2026-11-28).** The password code (`JwtTokenService`, `Argon2PasswordHasher`, email/password validation) was removed here rather than in Phase 4; the `password_hash` column was dropped in Phase 4.
- **Tests**: integration tests and research seed scripts that call `/auth/register` switch to a test-only token signer: tests sign RS256 tokens with a local key and the verifier is given that key's JWKS. New negative tests: wrong `aud`, wrong `iss`, wrong `tid`, missing `scp`, ID token instead of access token, expired token, unknown `kid`, `alg=none`, HS256 confusion.

### Phase 3: Frontend

**Replaced on 2026-11-29 by the app's own screens (decision 2, D059).** `EntraIdentityProvider` now calls the Native
Authentication API: initiate → challenge → token to sign in; start → challenge (emails a code) → continue → token to
sign up; `resetpassword/v1.0` start → challenge → continue → submit → poll_completion → token to reset a password;
the refresh token grant to refresh. The list below and the Phase 0 notes on redirects are history.

- Add `expo-auth-session`, `expo-web-browser`, `expo-crypto` (all supported in Expo Go, so D004 still holds).
- `application/` (no packages allowed): port `IdentityProvider { signIn(); refresh(refreshToken); signOut() }`; `AuthService` gains silent refresh before expiry.
- `data/`: `EntraIdentityProvider` with PKCE S256, scopes `openid profile offline_access api://<api id>/access_as_user`.
- `SecureTokenStore`: session now holds access token, refresh token, expiry and the user. The ID token is not kept: nothing uses it.
- `httpClient`: on a 401, refresh once and retry; sign out if the refresh fails.
- Screens: sign-in becomes a "Continue" button that opens the hosted page (sign-up and password reset happen there). The custom sign-up screen and `GenderChoice` are removed. Settings sign-out deletes the local tokens **and**, on Android, opens the logout endpoint, which the person closes (D058) (no `post_logout_redirect_uri`). iPhone signs in in a private browser session, so it has no session to end and opens nothing.
- Safety requirements (review, 2026-11-28): new PKCE verifier and `state` per attempt; reject a mismatched `state`, an `error` or an empty code; send only the access token and never decode it (profile from `/auth/me`); one refresh at a time, replace the old refresh token; on 401 refresh once, but do not sign out on a network error or 503; keep tokens as separate SecureStore values (size limit); never log codes or tokens.
- Prefer an Android development build (`fatourati://auth`) over carrying the Expo Go workarounds; if they are kept, gate them on `__DEV__`.
- New decision record in `frontend/docs/design/DECISIONS.md` superseding the relevant parts of D040, D041 and D044.

### Phase 4: Cleanup

**Done (2026-11-29).** Migration `0016` drops the column. The developer's database held no pre-Entra rows.

- Drop the `password_hash` column. (The password code itself was removed in Phase 2.)
- Remove pre-Entra user rows (`entra_oid IS NULL`) from the dev database (fresh start, decision 1).
- Update README and `.env.example` files.

### Later

- Apple: needs the Apple Developer Program ($99/year).
- Account deletion: the app deletes the Fatourati data (`DELETE /auth/me`, D058). **Must fix before production:** the
  Entra account must be deleted too (checklist in [auth-migration-notes.md](auth-migration-notes.md)).

## Risks

| Risk | Mitigation |
|---|---|
| Native authentication behaves differently from its documentation | Tests use a fake Microsoft; only the phone test proves it. Fallback: the hosted page, in git history (commit `e7305a5`). |
| Mapped claims missing from the access token | Phase 0 checks it. Fallback: backend reads the profile from Microsoft Graph. |
| Same person signs up with email and later with Google → two accounts | Microsoft documents no automatic linking. Accept for now and test it when Google is added. |
| Rate limits (20 requests/s per IP on trial tenants) | Fine for development and demos. |
