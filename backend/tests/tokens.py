"""Test-only stand-in for Microsoft Entra: signs RS256 tokens with a local key and gives the real verifier that
key's public JWKS. Nothing here is used by the app."""

import json
import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infrastructure.security.entra_token_verifier import EntraTokenVerifier, SigningKeys

TENANT_ID = "11111111-1111-1111-1111-111111111111"
API_CLIENT_ID = "22222222-2222-2222-2222-222222222222"
APP_CLIENT_ID = "33333333-3333-3333-3333-333333333333"  # the mobile app: the caller, and the audience of ID tokens
AUTHORITY = f"https://test.ciamlogin.com/{TENANT_ID}/v2.0"
ISSUER = f"https://{TENANT_ID}.ciamlogin.com/{TENANT_ID}/v2.0"
KID = "test-key"


def new_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


KEY = new_key()


def public_jwk(key: rsa.RSAPrivateKey = KEY, kid: str = KID) -> dict:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    return jwk | {"kid": kid, "use": "sig"}


class LocalJwks(SigningKeys):
    """The real key client and cache, with the download replaced by a local key set."""

    def __init__(self, *keys: dict) -> None:
        super().__init__("https://test.invalid/keys")
        self.keys = list(keys) or [public_jwk()]
        self.fetches = 0
        self.error: Exception | None = None

    def download(self):
        self.fetches += 1
        if self.error:
            raise self.error
        data = {"keys": self.keys}
        self.jwk_set_cache.put(data)
        self._last_successful_fetch = time.monotonic()  # as the real download does, for the cooldown
        return data


def verifier(jwks: jwt.PyJWKClient | None = None) -> EntraTokenVerifier:
    return EntraTokenVerifier(TENANT_ID, API_CLIENT_ID, APP_CLIENT_ID, AUTHORITY, jwks or LocalJwks())


def claims(oid: str | None = None, **changes) -> dict:
    """The claims of an access token for our API. A change of None removes that claim."""
    now = int(time.time())
    result = {
        "iss": ISSUER,
        "aud": API_CLIENT_ID,
        "azp": APP_CLIENT_ID,
        "tid": TENANT_ID,
        "oid": oid or str(uuid.uuid4()),
        "scp": "access_as_user",
        "iat": now,
        "nbf": now,
        "exp": now + 3600,
        "email": "sam@test.local",
        "given_name": "Sam",
        "family_name": "Haddad",
        "gender": "male",
    } | changes
    return {name: value for name, value in result.items() if value is not None}


def token(oid: str | None = None, *, key: rsa.RSAPrivateKey = KEY, kid: str = KID, **changes) -> str:
    return jwt.encode(claims(oid, **changes), key, algorithm="RS256", headers={"kid": kid})
