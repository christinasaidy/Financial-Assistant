# Sign-in migration notes (Microsoft Entra External ID)

As of 2026-11-29. Full plan with reasons and sources: [auth-migration-plan.md](auth-migration-plan.md).

**Where we are:** Phases 0 to 3 are written (2026-11-28): portal, backend and the app's sign-in. Phase 4 (cleanup) was done on
2026-11-29. Tests pass, but the new app sign-in has **not been tried on a phone yet**.

- Work is on git branch `feature/entra-auth`.
- The repository is **public**, so real values (tenant, client IDs, network addresses) are not written here. They
  go in `backend/.env` and `frontend/.env`, which git ignores. `<...>` marks a placeholder.
- `(check)` means the menu path or location is from general knowledge, not confirmed by us. Fix it here if it differs.

## 1. What we have in Entra

**Getting in:** go to [entra.microsoft.com](https://entra.microsoft.com), then gear icon > **Directories**, and switch
to the project's tenant. All portal changes are done by hand.

### External tenant

Cost is $0 (free up to 50,000 monthly active users, no paid add-ons such as SMS).

Find it at: Entra ID > Overview (check)

| Item | Value |
|---|---|
| Domain | `<tenant name>.onmicrosoft.com` |
| Tenant ID | `<tenant id>` |
| Authority (the app signs in here) | `https://<tenant name>.ciamlogin.com/<tenant id>/v2.0` |
| Discovery | the authority + `/.well-known/openid-configuration` |
| Token issuer (`iss`) | `https://<tenant id>.ciamlogin.com/<tenant id>/v2.0` |

The issuer host is the tenant ID, not the tenant name. Compare it with a real token when building Phase 2.

### The two app registrations

Find them at: Entra ID > App registrations > All applications (check). New ones are made with **New registration**
(check).

| Name | What it is | Client ID |
|---|---|---|
| `fatourati` | the mobile app | `<app client id>` |
| `fatourati-api` | our backend API | `<api client id>` |

Scope the app asks for: `api://<api client id>/access_as_user`

### `fatourati-api`: how it was set up

| What | Where | Value |
|---|---|---|
| Application ID URI | Expose an API | `api://<api client id>` |
| Scope | Expose an API > Add a scope | `access_as_user`, admins and users can consent, enabled |
| Token version | Manifest (inside the `api` block (check)) | `requestedAccessTokenVersion: 2` |
| Allow mapped claims | Manifest (same place (check)) | `acceptMappedClaims: true` |
| Mapped claims | Entra ID > Enterprise apps (check) > `fatourati-api` > Single sign-on > Attributes & Claims | table below |
| Secrets / certificates | Certificates & secrets | none |

| Claim in the token | Comes from |
|---|---|
| `given_name` | `user.givenname` |
| `family_name` | `user.surname` |
| `email` | `user.mail` |
| `gender` | Directory schema extension, from `b2c-extensions-app` |

The phone test confirmed these four arrive in the access token, along with `iss`, `aud`, `tid`, `oid` and `scp`.

### `fatourati`: how it was set up

**Permission and admin consent:** API permissions > Add a permission > My APIs > `fatourati-api` > `access_as_user`,
then **Grant admin consent**.

**Redirect URIs:** Authentication > **Redirect URI configuration** tab, platform **Mobile and desktop applications**.
No wildcards.

| Redirect URI | Used by |
|---|---|
| `fatourati://auth` | dev builds and the released app (the only permanent one) |
| `https://<github-user>.github.io/Financial-Assistant/` (`EXPO_PUBLIC_ENTRA_DEV_RETURN_PAGE`) | Android in Expo Go, dev only |
| `exp://<laptop IP>:8081/--/auth` | iPhone in Expo Go, dev only |

### User flow `signupsignin`

Find it at: Entra ID > External Identities > User flows > `signupsignin` (check)

- Sign-in method: email + password. Password reset is part of Microsoft's hosted pages.
- Google is already configured in the flow, but the app has no Google button yet. Providers are under External
  Identities > All identity providers (check).
- The apps that use the flow are listed under the flow's **Applications** (check).
- Sign-up collects **given name, surname, gender**.

**Page layouts** (inside the flow, possibly under Customize (check)): `Age` and `Display Name` are hidden by unticking
**Required** and **Collect from user**. `Age` cannot be removed from an existing flow, only hidden.

### Custom attributes

Find them at: Entra ID > External Identities > Custom user attributes (check). They are added to a user flow from the
flow's **User attributes** (check).

- Entra stores them on an app it manages, `b2c-extensions-app`, as
  `extension_<extensions app id>_<Name>`. Do not delete that app.
- Ours: gender (collected) and `Age` (hidden, unused).

## 2. How sign-in works on phones

The app's **Continue** button opens Microsoft's page in the system browser (authorization code + PKCE). The code is
`frontend/src/features/auth/data/entraIdentityProvider.ts`.

**To run it:** in `backend/`, `alembic upgrade head` once, then `uvicorn app.main:app --host 0.0.0.0 --port 8000`;
in `frontend/`, `npm run phone`.

- **iPhone:** works directly, with the `exp://<laptop IP>:8081/--/auth` redirect.
- **Android:** needed workarounds, **for Expo Go only**:
  1. Expo Go reports the wrong environment, so the app builds the `exp://` address itself from `hostUri`.
  2. Chrome will not follow Microsoft's redirect to `exp://`. Microsoft redirects to our HTTPS return page instead, and
     the user taps **Return to Fatourati**.
  3. The app's `exp://` address travels to that page inside `state`, as `<random>.<base64url(address)>`.
  4. The app opens the browser with `WebBrowser.openAuthSessionAsync` (not `promptAsync`) and also listens for the
     link, because the browser can report `dismiss` first.

**Return page**

| | Needs the return page? |
|---|---|
| Android, development (Expo Go) | **Yes** |
| iPhone, development (Expo Go) | No: Microsoft redirects straight to the app |
| Production, Android and iPhone | **No** for both: the released app uses `fatourati://auth` |

- Source: `deploy/auth-return/index.html`. Served by GitHub Pages from the `gh-pages` branch.
- **To update it:** edit the source, copy the file to the `gh-pages` branch, fill in `ALLOWED` there, and push
  **only that branch**.
- It must only open your own exact `exp://` addresses (listed in the file). PKCE does **not** protect a code sent to an
  address taken from the request, because an attacker can start their own sign-in. Never sees tokens, only the code.

**Laptop IP changed?** Run `ipconfig`. iPhone: add `exp://<new IP>:8081/--/auth` in the portal. Android: add the same address to `ALLOWED` in the published copy of the return page.

## 3. To do later and before publishing

### Next phases

- [x] Phase 2, backend (2026-11-28).
- [x] Phase 3, app (2026-11-28, decision D054). The Android workarounds are in `entraIdentityProvider.ts`, active
      only in development (`__DEV__`).
- [ ] Try Phase 3 on both phones: create an account, sign in, close and reopen the app, wait over an hour (refresh),
      sign out, then delete a test account from Settings. Check `gender` and `surname` are saved.
- [x] Phase 4, cleanup (2026-11-29): migration `0014` drops `password_hash`. Run `alembic upgrade head`.
      A database that still has accounts from before Entra (they cannot sign in) can remove them, with all their
      data, by running `DELETE FROM users WHERE entra_oid IS NULL;`.

`frontend/app/auth.tsx` is part of the real app now (where the sign-in link lands). **Keep it.**

### Must fix before production: deleting an account

**Not being fixed now (decided 2026-11-29).** Delete account in Settings removes the Fatourati data only. The person's
account in our Entra tenant (email, password, name) stays, and signing in again starts a new, empty account. Fine for
development with test accounts, **not for production**: Apple and Google Play require the account itself to be deleted.

- [ ] The backend deletes the Entra user through Microsoft Graph. This needs an application permission with admin
      consent and a certificate or client secret, best on an app registration used only for this.
- [ ] Decide: delete permanently at once, or keep Microsoft's 30-day hold. Test whether the same email can sign up
      again in each case (not confirmed by Microsoft's documentation as far as we found).
- [ ] Refuse a deleted person's still-valid token, so it cannot recreate an empty account.
- [ ] Google Play also needs a web link where people can request deletion.
- [ ] Change the confirmation text in Settings, which says the Microsoft sign-in is not deleted.

Sources: [Apple](https://developer.apple.com/support/offering-account-deletion-in-your-app/),
[Google Play](https://support.google.com/googleplay/android-developer/answer/13327111),
[Microsoft Graph: delete a user](https://learn.microsoft.com/en-us/graph/api/user-delete?view=graph-rest-1.0).

### Later features

- [ ] Google: add a "Continue with Google" button that passes `domain_hint=google`.
- [ ] Test what happens when one person signs up with email and later with Google. Expect two accounts (no automatic
      linking); accepted for now.
- [ ] Apple sign-in: needs the Apple Developer Program ($99/year). An iPhone dev build needs it too.
- [x] Delete account in Settings (`DELETE /auth/me`): removes the Fatourati data only (D055).
- [ ] Age is not collected for now. If it returns, store a year of birth (`BirthYear`), not an age.

### If something breaks

| Problem | What to do |
|---|---|
| Sign-in redirect fails in Expo Go | Check the IP first. Fallback: a free Android dev build. |
| Profile claims missing from the access token | Check the mapped claims and manifest. Fallback: the backend reads the profile from Microsoft Graph (needs a client secret on `fatourati-api` and `User.Read.All` with admin consent). |
| Too many requests | Trial tenants allow 20 requests per second per IP. Fine for development and demos. |

## Settings

App (`frontend/.env`): see `frontend/.env.example`.

Backend (`backend/.env`): `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID` (fatourati-api), `ENTRA_APP_CLIENT_ID` (fatourati), `ENTRA_AUTHORITY`.
Run `alembic upgrade head` (migrations 0013 and 0014) before starting the backend.

## Decision (2026-11-28): stay on Expo Go for now, EAS build later

For development only, with test accounts.
