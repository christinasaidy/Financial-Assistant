# Sign-in migration notes (Microsoft Entra External ID)

As of 2026-11-29. Full plan with reasons and sources: [auth-migration-plan.md](auth-migration-plan.md).

**Where we are:** the app now has its **own sign-in and sign-up screens**, with Entra behind them (2026-11-29). Tests
pass, but it has **not been tried on a phone**. Before it can work: switch native authentication on (section 2).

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

**Redirect URIs** (used by Google sign-in only): Authentication > **Redirect URI configuration** tab, platform
**Mobile and desktop applications**. No wildcards.

| Redirect URI | Used by |
|---|---|
| `fatourati://auth` | dev builds and the released app (the only permanent one) |
| `https://<github-user>.github.io/Financial-Assistant/` (`EXPO_PUBLIC_ENTRA_DEV_RETURN_PAGE`) | Android in Expo Go, dev only |
| `exp://<laptop IP>:8081/--/auth` | iPhone in Expo Go, dev only |

### User flow `signupsignin`

Find it at: Entra ID > External Identities > User flows > `signupsignin` (check)

- Sign-in method: email + password, with password reset in the app.
- Google is configured in the flow; the app's "Continue with Google" button uses it.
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

The app's own screens send the email and password to Entra's Native Authentication API: no browser, no redirect
(`frontend/src/features/auth/data/entraIdentityProvider.ts`).

**Google** is different (`googleSignIn.ts`): it opens the browser, goes to Google and comes back by redirect. In Expo
Go that needs:

- **Android:** `EXPO_PUBLIC_ENTRA_DEV_RETURN_PAGE` in `frontend/.env`. Tap **Return to Fatourati** on that page.
- **Return page:** source `deploy/auth-return/index.html`, served from the `gh-pages` branch. It must only open your
  own exact `exp://` addresses, listed in the file.
- **Laptop IP changed?** iPhone: add `exp://<new IP>:8081/--/auth` in the portal. Android: add the same address to
  `ALLOWED` in the published copy of the return page and push only `gh-pages`.

### Switch it on (once, in the portal)

1. App registrations > `fatourati` > Authentication > Settings (or Advanced settings) (check):
   **Allow public client flows** = Yes and **Enable native authentication** = Yes, then Save.
2. `fatourati` > API permissions: `openid`, `offline_access` and `access_as_user` all show admin consent granted.
3. User flow `signupsignin` > Applications: `fatourati` is listed.
4. In `frontend/.env`, set `EXPO_PUBLIC_ENTRA_GENDER_ATTRIBUTE=extension_<id>_<name>`: `<id>` is the Application
   (client) ID of `b2c-extensions-app` without hyphens (the app also removes them), `<name>` the gender attribute's
   name as listed under Custom user attributes. A wrong name is ignored by Entra at first and only fails after the
   emailed code (`attributes_required`).

5. For password reset: Entra ID > Authentication methods > Policies > **Email OTP**: turn it on under Enable and
   target, include **All users**, Save
   ([Microsoft](https://learn.microsoft.com/en-us/entra/external-id/customers/how-to-enable-password-reset-customers)).

### Run it

In `backend/`, `alembic upgrade head` once, then `uvicorn app.main:app --host 0.0.0.0 --port 8000`; in `frontend/`,
`npm install`, then `npm run phone -- --clear` (the `.env` changed).

### When it fails

In development, the Expo terminal prints `Microsoft refused: ...` with Microsoft's error code.

| It says | Meaning |
|---|---|
| `nativeauthapi_disabled` | Step 1 is not done (or not saved yet) |
| `attributes_required` with names | The sign-up flow requires an attribute the app did not send: check the gender attribute's name, or make the named attribute optional |
| `attribute_validation_failed` | Entra refused a value. For gender the app sends `female`, `male` or `prefer_not_to_say`: compare with the choices' values in the user flow |
| `asks for its web page instead` | Entra wants something these screens cannot do, such as multifactor authentication: check that it is off for this app |

## 3. To do later and before publishing

### Next phases

- [x] Phase 2, backend (2026-11-28).
- [x] Phase 3, app (2026-11-28, decision D054). The Android workarounds are in `entraIdentityProvider.ts`, active
      only in development (`__DEV__`).
- [ ] Try it on both phones: create an account (with the emailed code), sign out, sign in, try a wrong password,
      reset the password with "Forgot?", close and reopen the app, wait over an hour (refresh), then delete a test account from Settings. Check Settings
      shows the first name, family name, gender and email.
- [x] Phase 4, cleanup (2026-11-29): migration `0014` drops `password_hash`. Run `alembic upgrade head`.
      A database that still has accounts from before Entra (they cannot sign in) can remove them, with all their
      data, by running `DELETE FROM users WHERE entra_oid IS NULL;`.

### Deleting an account

**Done 2026-11-29 (on the user's request, while the cost is still being checked).** Delete account in Settings removes
the Fatourati data, then deletes the person's account in our Entra tenant (email, password, name) through Microsoft
Graph, when `ENTRA_DELETION_CLIENT_ID` and `ENTRA_DELETION_CLIENT_SECRET` are set in `backend/.env`. With either empty,
only the Fatourati data goes and the backend logs a warning at start. Apple and Google Play require the account itself
to be deleted.

- [x] The backend deletes the Entra user through Microsoft Graph (migration `0016`; below).
- [ ] **Check the cost** in Azure Cost Management a day after the first deletions (it updates after about a day).
      If the M2M add-on is billed, empty the two settings to switch it off.
- [x] Keep Microsoft's 30-day hold (no permanent deletion, no `User.DeleteRestore.All`).
      Tested 2026-11-29: with the user deleted in the admin center (in Deleted users, not removed permanently), the
      same email could sign up again in the app straight away. The 30-day hold does not block re-registering. A new
      sign-up is a new Entra user with a new `oid`, so it gets a new, empty Fatourati account. Restoring the old
      user from Deleted users after that would likely clash with the new one's email.
- [x] Refuse a deleted person's still-valid token, so it cannot recreate an empty account (2026-11-29, migration
      `0015`; below).

#### Deleting the Entra account through Microsoft Graph

**Cost: not confirmed free.** The backend signs in as itself, without a user (the "client credentials" flow).
Microsoft says that in External ID this needs the **M2M Premium add-on**, charged per transaction
([pricing](https://learn.microsoft.com/en-us/entra/external-id/external-identities-pricing)). As of 2026-11-29 we could
not confirm whether that applies to Microsoft Graph calls or only to our own APIs, nor its price. The test below
showed Microsoft does not block it; whether it bills it is checked in Cost Management.

**What it does:** `DELETE https://graph.microsoft.com/v1.0/users/{oid}` (answers 204; a 404 means it is already gone).
The user then sits in Entra's deleted items for 30 days. Removing them at once is a second call,
`DELETE https://graph.microsoft.com/v1.0/directory/deletedItems/{oid}`, which cannot be undone (not used).

**Setup** (in the Entra admin center, in our external tenant):

1. **App registration** `fatourati-account-deletion`: Entra ID > App registrations > New registration, single tenant,
   no redirect URI. Note its Application (client) ID.
2. **Permission:** API permissions > Add a permission > Microsoft Graph > **Application permissions** >
   `User.ReadWrite.All`. Remove `User.Read.All` if it is still there from the test (ReadWrite includes it).
3. **Admin consent:** on the same page, **Grant admin consent**. Every permission must show "Granted".
4. **A client secret:** Certificates & secrets. Copy its value at once (it is shown only once) and note when it
   expires: deletions start failing (and queue up) after that, until a new secret is set.
5. **Backend settings:** `ENTRA_DELETION_CLIENT_ID` and `ENTRA_DELETION_CLIENT_SECRET` in `backend/.env` only, never
   in the app or in git. Restart the backend.

Token test (2026-11-29, with `User.Read.All` and a client secret): **both** `login.microsoftonline.com` and
`ciamlogin.com` issued a token without any add-on being switched on, and `GET /users` worked. The backend uses
`login.microsoftonline.com`.

**In the code:**

- `backend/app/infrastructure/security/graph_sign_in_accounts.py` gets the token (kept until it nearly expires) and
  sends the delete. Only Microsoft's error code is logged, never the response body.
- `DELETE /auth/me` deletes the Fatourati data and records the deletion with `sign_in_pending = true` (migration
  `0016`) in one transaction, and answers. **After** answering (a FastAPI background task) it calls Graph and clears
  the flag. If Graph fails, the flag stays. Waiting sign-ins are retried, up to 5, newest first, with the next account
  deletion by anyone **and when the backend starts** (in a thread, so starting never waits).
- Which failures stop a round: Microsoft unreachable, throttling (429), its own errors (5xx), or our token refused
  (401, or no token: an expired secret) stop it, as no other deletion would work either. Any other answer (a 403 for
  one user, say) leaves that sign-in waiting and goes on to the next, so one bad entry never blocks the ones behind it.
- A 404 from Graph counts as deleted only if the user is in deleted items. Otherwise it asks again after 2, 5 and 8
  seconds, then leaves it waiting. Seen 2026-11-29: a user created a second before was not found by Graph yet. An
  answer other than 200 or 404 from deleted items is a failure, never "not there".
- Still unknown to Graph **an hour** after the account was deleted here: counted as deleted (and logged). It was
  removed some other way (permanently, or past the 30 days), and would otherwise wait and be retried forever.
- Tests never call Microsoft: `tests/conftest.py` empties `ENTRA_DELETION_CLIENT_SECRET` for every test.
- A waiting sign-in whose person has signed in again (an account with that `oid` exists) is skipped: it is theirs
  again. Rows from before `0016`, and the research scripts' throwaway users, are never queued.
- `GET /auth/me` says `deletes_sign_in`: whether this backend deletes the Microsoft sign-in. Settings' confirmation
  text follows it (D060), so switching the feature off (emptying a setting) keeps the text true without an app
  update.
- Run `alembic upgrade head` (migration `0016`).

#### Refusing a deleted person's token (done 2026-11-29)

A token with no Fatourati user is taken as a first visit and gets a new account. Without a record, the token of a
person who just deleted their account (valid for up to about an hour) would bring back an empty one.

- Migration `0015`: table `deleted_accounts` with only the Entra `oid` and when it was deleted. No name or email.
  The app may add and update rows but not delete them.
- `DELETE /auth/me` records the `oid` in the same transaction that deletes the data.
- `AuthService.provision` refuses (401) a token for that `oid` **issued before the deletion** (its `iat`).
- A token issued **after** it, from signing in again, starts a new, empty account. That can only happen while the
  Entra account still exists (Graph not configured, or its deletion waiting for a retry); refusing every token
  would then lock the person out for good.
- Deleting the Entra account as well (above) stops new sign-ins. Tokens already issued stay valid until they
  expire (up to about an hour), but are refused here because they predate the deletion.
- Run `alembic upgrade head` (migration `0015`).
- [ ] Google Play also needs a web link where people can request deletion.

Sources: [Apple](https://developer.apple.com/support/offering-account-deletion-in-your-app/),
[Google Play](https://support.google.com/googleplay/android-developer/answer/13327111),
[Microsoft Graph: delete a user](https://learn.microsoft.com/en-us/graph/api/user-delete?view=graph-rest-1.0).

### Later features

- [ ] Try "Continue with Google" on both phones, and with an email that also has a password account.
- [ ] Apple sign-in: needs the Apple Developer Program ($99/year). An iPhone dev build needs it too.
- [x] Delete account in Settings (`DELETE /auth/me`): removes the Fatourati data only (D055).
- [ ] Age is not collected for now. If it returns, store a year of birth (`BirthYear`), not an age.

### If something breaks

| Problem | What to do |
|---|---|
| Sign-in or sign-up fails | See section 2, "When it fails". |
| Profile claims missing from the access token | Check the mapped claims and manifest. Fallback: the backend reads the profile from Microsoft Graph (needs a client secret on `fatourati-api` and `User.Read.All` with admin consent). |
| Too many requests | Trial tenants allow 20 requests per second per IP. Fine for development and demos. |

## Settings

App (`frontend/.env`): see `frontend/.env.example`.

Backend (`backend/.env`): `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID` (fatourati-api), `ENTRA_APP_CLIENT_ID` (fatourati), `ENTRA_AUTHORITY`.
Run `alembic upgrade head` (migrations 0013 to 0015) before starting the backend.

## Decision (2026-11-28): stay on Expo Go for now, EAS build later

For development only, with test accounts.
