"""Deletes people's accounts in the Entra tenant through Microsoft Graph.

The backend signs in as its own app registration (fatourati-account-deletion), with the client credentials flow and
the `User.ReadWrite.All` application permission (docs/auth-migration-notes.md). A deleted user stays in Entra's
deleted items for 30 days; signing up again with the same email works meanwhile (tested 2026-11-29).
https://learn.microsoft.com/en-us/graph/api/user-delete?view=graph-rest-1.0
"""

import threading
import time
import uuid
from collections.abc import Callable

import httpx

from app.application.auth.interfaces import SignInsUnavailable

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "https://graph.microsoft.com/.default"
TIMEOUT_SECONDS = 10
EARLY_RENEWAL_SECONDS = 60  # a token this close to expiring is renewed first
# How long to wait before asking again for a user Graph does not know yet (about 15 s in all, after the answer).
NOT_FOUND_WAITS_SECONDS = (2, 5, 8)


class SignInDeletionFailed(Exception):
    """Graph refused to delete this one user; others may still work."""


class GraphSignInAccounts:
    def __init__(
        self,
        tenant_id: str,
        client_id: str,
        client_secret: str,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not (tenant_id and client_id and client_secret):
            raise ValueError("The tenant id, client id and client secret are all required")
        self._token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._sleep = sleep
        self._lock = threading.Lock()
        self._token: str | None = None
        self._expires_at = 0.0

    def delete(self, oid: str) -> bool:
        oid = str(uuid.UUID(oid))  # only an object id goes into the address, in its plain form
        for wait in (*NOT_FOUND_WAITS_SECONDS, None):
            response = self._send("DELETE", f"{GRAPH}/users/{oid}")
            if response.status_code == 204:
                return True
            if response.status_code != 404:
                raise _failure(response)
            # Not found: already in deleted users (done), or created seconds ago and not visible to Graph yet
            # (seen 2026-11-29: a sign-up one second old answered 404), or removed for good.
            found = self._send("GET", f"{GRAPH}/directory/deletedItems/{oid}")
            if found.status_code == 200:
                return True
            if found.status_code != 404:
                raise _failure(found)
            if wait is not None:
                self._sleep(wait)
        return False

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str) -> httpx.Response:
        token = self._access_token()
        try:
            response = self._http.request(method, url, headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as error:
            raise SignInsUnavailable(f"Microsoft Graph could not be reached ({type(error).__name__})") from error
        if response.status_code == 401:
            self._forget_token()
        return response

    def _access_token(self) -> str:
        with self._lock:
            if self._token is None or time.monotonic() >= self._expires_at:
                try:
                    response = self._http.post(
                        self._token_url,
                        data={
                            "client_id": self._client_id,
                            "client_secret": self._client_secret,
                            "scope": SCOPE,
                            "grant_type": "client_credentials",
                        },
                    )
                except httpx.HTTPError as error:
                    raise SignInsUnavailable(f"No Graph token: unreachable ({type(error).__name__})") from error
                # Refused (an expired secret, say): no deletion can work until it is fixed.
                if response.status_code != 200:
                    raise SignInsUnavailable(f"No Graph token ({response.status_code}): {_error_code(response)}")
                body = response.json()
                self._token = body["access_token"]
                self._expires_at = time.monotonic() + int(body.get("expires_in", 0)) - EARLY_RENEWAL_SECONDS
            return self._token

    def _forget_token(self) -> None:
        with self._lock:
            self._token = None


def _failure(response: httpx.Response) -> Exception:
    """Throttled, failing or refusing our token: Graph is unavailable for every user. Any other answer concerns
    this user only (one Graph will not delete, for example)."""
    message = f"Microsoft Graph answered {response.status_code}: {_error_code(response)}"
    if response.status_code in (401, 429) or response.status_code >= 500:
        return SignInsUnavailable(message)
    return SignInDeletionFailed(message)


def _error_code(response: httpx.Response, key: str = "error") -> str:
    """Microsoft's error code only: never the whole body, which may repeat request details."""
    try:
        body = response.json()
    except ValueError:
        return "no details"
    if not isinstance(body, dict):
        return "no details"
    value = body.get(key)
    if isinstance(value, dict):
        value = value.get("code")
    return str(value) if value else "no details"
