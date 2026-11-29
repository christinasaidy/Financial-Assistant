"""Checks access tokens issued by Microsoft Entra External ID for this API.

The checks follow Microsoft's guidance for protected web APIs:
https://learn.microsoft.com/en-us/entra/identity-platform/claims-validation
"""

import logging
import time
import uuid
from datetime import UTC, datetime

import jwt

from app.application.auth.interfaces import VerifiedIdentity
from app.domain.users.errors import IdentityProviderUnavailable, InvalidToken

ALGORITHM = "RS256"
SCOPE = "access_as_user"
LEEWAY_SECONDS = 60  # allowed clock difference
KEYS_LIFESPAN_SECONDS = 24 * 60 * 60  # Microsoft: check for new signing keys about every 24 hours
RETRY_AFTER_SECONDS = 30  # after a failed download, so an outage does not make every request wait for a timeout

logger = logging.getLogger(__name__)


class SigningKeys(jwt.PyJWKClient):
    """PyJWT's key client, keeping the last good keys when a download fails, as Microsoft's key rollover guidance
    asks: https://learn.microsoft.com/en-us/entra/identity-platform/signing-key-rollover"""

    def __init__(self, url: str) -> None:
        super().__init__(url, lifespan=KEYS_LIFESPAN_SECONDS, timeout=10)
        self._last_good: dict | None = None
        self._failed_at: float | None = None

    @property
    def stale(self) -> bool:
        """The last download failed, so Microsoft may have keys we do not."""
        return self._failed_at is not None

    def get_jwk_set(self, refresh: bool = False) -> jwt.PyJWKSet:
        jwk_set = super().get_jwk_set(refresh)
        if self.stale:
            # PyJWT has just cached the old keys as if they were new, for another day. Forget that, so the next
            # request comes back to fetch_data, which downloads again once RETRY_AFTER_SECONDS have passed.
            self.jwk_set_cache.put(None)
        return jwk_set

    def download(self) -> dict:
        return super().fetch_data()

    def fetch_data(self) -> dict:
        failure: Exception | None = None
        if self._failed_at is None or time.monotonic() - self._failed_at >= RETRY_AFTER_SECONDS:
            try:
                data = self.download()
                jwt.PyJWKSet.from_dict(data)  # an empty or unusable set is a failed download, not a new set
                self._last_good, self._failed_at = data, None
                return data
            except (jwt.PyJWTError, ValueError, OSError) as exc:
                failure, self._failed_at = exc, time.monotonic()
                logger.warning("Could not download Entra's signing keys: %s", exc)
        if self._last_good is None:
            raise jwt.PyJWKClientConnectionError("The signing keys are not available") from failure
        return self._last_good


class EntraTokenVerifier:
    def __init__(
        self,
        tenant_id: str,
        api_client_id: str,
        app_client_id: str,
        authority: str,
        jwks: SigningKeys | None = None,
    ) -> None:
        if not (tenant_id and api_client_id and app_client_id and authority):
            raise ValueError("The Entra tenant id, API client id, app client id and authority are all required")
        if not authority.startswith("https://"):
            raise ValueError("The Entra authority must be an https address")  # the keys come from it
        self._tenant_id = tenant_id
        self._app_client_id = app_client_id  # the only app allowed to call this API
        self._audience = api_client_id
        # The issuer's host is the tenant id, not the tenant's name as in the authority.
        self._issuer = f"https://{tenant_id}.ciamlogin.com/{tenant_id}/v2.0"
        # `appid` is needed because the API maps extra claims into its tokens. PyJWT downloads the keys again for an
        # unknown key id (a rotation), at most once every 30 seconds.
        base = authority.rstrip("/").removesuffix("/v2.0")
        self.jwks = jwks or SigningKeys(f"{base}/discovery/v2.0/keys?appid={api_client_id}")

    def verify(self, token: str) -> VerifiedIdentity:
        try:
            return self._verify(token)
        except InvalidToken as exc:
            # The reason only, never the token or its claims. %r because part of it can come from the caller.
            logger.warning("Rejected a token: %r", str(exc.__cause__ or exc))
            raise

    def _verify(self, token: str) -> VerifiedIdentity:
        try:
            key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key,
                algorithms=[ALGORITHM],  # never trust the algorithm named in the token
                audience=self._audience,
                issuer=self._issuer,
                leeway=LEEWAY_SECONDS,
                options={"require": ["exp", "nbf", "iss", "aud"]},
            )
        except jwt.PyJWKClientConnectionError as exc:
            raise IdentityProviderUnavailable from exc
        except jwt.PyJWKClientError as exc:
            # No key for this token. If the keys could not be downloaded, that is not the token's fault.
            if self.jwks.stale:
                raise IdentityProviderUnavailable from exc
            raise InvalidToken from exc
        except jwt.PyJWTError as exc:
            raise InvalidToken from exc

        scopes = claims.get("scp")
        oid = claims.get("oid")
        if claims.get("tid") != self._tenant_id:
            raise InvalidToken("Token is from another tenant")
        # An ID token, or an app-only token, has no `scp`.
        if not isinstance(scopes, str) or SCOPE not in scopes.split():
            raise InvalidToken("Token does not allow access to this API")
        if claims.get("azp") != self._app_client_id:
            raise InvalidToken("Token was issued to another application")
        if not _is_uuid(oid):
            raise InvalidToken("Token has no usable object id")

        def text(name: str) -> str | None:
            value = claims.get(name)
            return value if isinstance(value, str) else None

        issued = claims.get("iat")
        return VerifiedIdentity(
            oid=oid,
            tid=self._tenant_id,
            email=text("email"),
            given_name=text("given_name"),
            family_name=text("family_name"),
            gender=text("gender"),
            issued_at=datetime.fromtimestamp(issued, UTC) if isinstance(issued, int | float) else None,
        )


def _is_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True
