import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime

import jwt
import pytest
from cryptography.hazmat.primitives import serialization

from app.application.auth.interfaces import VerifiedIdentity
from app.domain.users.errors import IdentityProviderUnavailable, InvalidToken
from app.infrastructure.security.entra_token_verifier import EntraTokenVerifier
from tests import tokens

OID = str(uuid.uuid4())


def rejects(token: str) -> None:
    with pytest.raises(InvalidToken):
        tokens.verifier().verify(token)


def encoded(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def test_a_good_access_token_gives_the_identity():
    issued = int(time.time()) - 30
    assert tokens.verifier().verify(tokens.token(OID, iat=issued)) == VerifiedIdentity(
        oid=OID, tid=tokens.TENANT_ID, email="sam@test.local", given_name="Sam", family_name="Haddad",
        gender="male", issued_at=datetime.fromtimestamp(issued, UTC),
    )  # fmt: skip


def test_the_profile_claims_are_optional():
    identity = tokens.verifier().verify(tokens.token(OID, email=None, given_name=None, family_name=None, gender=None))
    assert (identity.email, identity.given_name, identity.family_name, identity.gender) == (None,) * 4


def test_a_profile_claim_that_is_not_text_is_ignored():
    identity = tokens.verifier().verify(tokens.token(OID, gender=["male"], given_name=7))
    assert (identity.gender, identity.given_name) == (None, None)


def test_the_scope_may_be_one_of_several():
    tokens.verifier().verify(tokens.token(scp="other access_as_user"))


@pytest.mark.parametrize(
    "changes",
    [
        {"aud": tokens.APP_CLIENT_ID},
        {"aud": "https://graph.microsoft.com"},
        {"iss": "https://evil.example/v2.0"},
        {"iss": f"https://login.microsoftonline.com/{tokens.TENANT_ID}/v2.0"},
        {"tid": str(uuid.uuid4())},
        {"azp": str(uuid.uuid4())},
        {"scp": "something_else"},
        {"scp": "access_as_user_too"},
        {"scp": ["access_as_user"]},
        {"oid": "not-a-uuid"},
        {"oid": 42},
    ],
    ids=str,
)
def test_a_wrong_claim_is_rejected(changes):
    rejects(tokens.token(**{"oid": OID} | changes))


@pytest.mark.parametrize("claim", ["iss", "aud", "azp", "tid", "scp", "exp", "nbf", "oid"])
def test_a_missing_claim_is_rejected(claim):
    claims = tokens.claims()
    del claims[claim]
    rejects(jwt.encode(claims, tokens.KEY, algorithm="RS256", headers={"kid": tokens.KID}))


def test_an_id_token_is_not_accepted_as_an_access_token():
    rejects(tokens.token(OID, aud=tokens.APP_CLIENT_ID, scp=None))


def test_expiry_and_not_before_allow_only_60_seconds_of_clock_difference():
    now = int(time.time())
    tokens.verifier().verify(tokens.token(exp=now - 30))
    tokens.verifier().verify(tokens.token(nbf=now + 30))
    rejects(tokens.token(exp=now - 120))
    rejects(tokens.token(nbf=now + 120))


def test_a_signature_from_another_key_is_rejected():
    rejects(tokens.token(OID, key=tokens.new_key()))


def test_a_changed_payload_is_rejected():
    header, _, signature = tokens.token(OID).split(".")
    rejects(f"{header}.{encoded(tokens.claims())}.{signature}")


@pytest.mark.parametrize("bad", ["", "garbage", "a.b.c"])
def test_text_that_is_not_a_token_is_rejected(bad):
    rejects(bad)


def test_an_unsigned_token_is_rejected():
    rejects(jwt.encode(tokens.claims(OID), None, algorithm="none", headers={"kid": tokens.KID}))


def test_an_hs256_token_signed_with_the_public_key_is_rejected():
    """The classic confusion attack: the public key is not a secret, so it must never verify an HMAC."""
    public_pem = tokens.KEY.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    signed = f"{encoded({'alg': 'HS256', 'typ': 'JWT', 'kid': tokens.KID})}.{encoded(tokens.claims(OID))}"
    digest = hmac.new(public_pem, signed.encode(), hashlib.sha256).digest()
    rejects(f"{signed}.{base64.urlsafe_b64encode(digest).rstrip(b'=').decode()}")


def test_an_unknown_key_id_is_rejected():
    rejects(tokens.token(OID, kid="nobody"))


def test_keys_are_downloaded_once_and_then_cached():
    jwks = tokens.LocalJwks()
    verifier = tokens.verifier(jwks)
    for _ in range(3):
        verifier.verify(tokens.token())
    assert jwks.fetches == 1


def test_unknown_key_ids_cannot_force_a_download_each_time():
    jwks = tokens.LocalJwks()
    verifier = tokens.verifier(jwks)
    for _ in range(5):
        with pytest.raises(InvalidToken):
            verifier.verify(tokens.token(kid=str(uuid.uuid4())))
    assert jwks.fetches == 1


def test_a_rotated_key_is_picked_up_after_the_cooldown():
    jwks = tokens.LocalJwks()
    jwks.cooldown_duration = 0
    verifier = tokens.verifier(jwks)
    verifier.verify(tokens.token())
    new = tokens.new_key()
    jwks.keys = [tokens.public_jwk(new, "next")]
    verifier.verify(tokens.token(key=new, kid="next"))
    assert jwks.fetches == 2


def test_unreachable_keys_are_not_reported_as_a_bad_token():
    """A 401 would sign the user out; Microsoft being unreachable must not."""
    jwks = tokens.LocalJwks()
    jwks.error = jwt.PyJWKClientConnectionError("no network")
    with pytest.raises(IdentityProviderUnavailable):
        tokens.verifier(jwks).verify(tokens.token())


def test_by_default_keys_come_from_the_authority_for_this_api_and_are_kept_a_day():
    client = EntraTokenVerifier(tokens.TENANT_ID, tokens.API_CLIENT_ID, tokens.APP_CLIENT_ID, tokens.AUTHORITY).jwks
    assert client.uri == (
        f"https://test.ciamlogin.com/{tokens.TENANT_ID}/discovery/v2.0/keys?appid={tokens.API_CLIENT_ID}"
    )
    assert client.jwk_set_cache.lifespan == 86400


def test_keys_already_downloaded_keep_working_when_a_later_download_fails():
    jwks = tokens.LocalJwks()
    verifier = tokens.verifier(jwks)
    verifier.verify(tokens.token())
    jwks.jwk_set_cache.jwk_set_with_timestamp = None  # the day is over
    jwks.error = jwt.PyJWKClientConnectionError("no network")
    verifier.verify(tokens.token())


@pytest.mark.parametrize(
    "failure", [ValueError("an HTML page, not JSON"), OSError("connection reset")], ids=["not-json", "reset"]
)
def test_any_failed_download_is_unavailable_and_not_retried_at_once(failure):
    jwks = tokens.LocalJwks()
    jwks.error = failure
    verifier = tokens.verifier(jwks)
    for _ in range(3):
        with pytest.raises(IdentityProviderUnavailable):
            verifier.verify(tokens.token())
    assert jwks.fetches == 1


def test_an_empty_key_set_does_not_sign_everyone_out():
    jwks = tokens.LocalJwks()
    jwks.keys = []
    with pytest.raises(IdentityProviderUnavailable):
        tokens.verifier(jwks).verify(tokens.token())


def after_a_failed_daily_refresh():
    """Keys downloaded, then the day ends while Microsoft cannot be reached."""
    jwks = tokens.LocalJwks()
    jwks.cooldown_duration = 0
    verifier = tokens.verifier(jwks)
    verifier.verify(tokens.token())
    jwks.jwk_set_cache.put(None)  # the day is over
    jwks.error = jwt.PyJWKClientConnectionError("no network")
    verifier.verify(tokens.token())
    return jwks, verifier


def an_hour_passes(jwks):
    jwks._failed_at -= 3600


def test_a_failed_refresh_is_tried_again_soon_not_after_another_day():
    """The old keys stand in for the download; they must not count as freshly downloaded."""
    jwks, verifier = after_a_failed_daily_refresh()
    verifier.verify(tokens.token())
    assert jwks.fetches == 2  # not again at once
    an_hour_passes(jwks)
    jwks.error = None
    for _ in range(3):
        verifier.verify(tokens.token())
    assert jwks.fetches == 3  # once, then cached again


def test_a_key_withdrawn_during_an_outage_stops_working_once_microsoft_answers():
    jwks, verifier = after_a_failed_daily_refresh()
    an_hour_passes(jwks)
    jwks.error = None
    jwks.keys = [tokens.public_jwk(tokens.new_key(), "next")]
    with pytest.raises(InvalidToken):
        verifier.verify(tokens.token())


def test_a_new_key_id_while_keys_cannot_be_downloaded_is_not_a_bad_token():
    """Microsoft may have rotated its key during our outage: a 401 here would sign the user out."""
    jwks, verifier = after_a_failed_daily_refresh()
    new = tokens.new_key()
    for _ in range(2):
        with pytest.raises(IdentityProviderUnavailable):
            verifier.verify(tokens.token(key=new, kid="next"))
    an_hour_passes(jwks)
    jwks.error = None
    jwks.keys = [tokens.public_jwk(new, "next")]
    verifier.verify(tokens.token(key=new, kid="next"))


@pytest.mark.parametrize(
    "changes, reason",
    [({"iss": "https://evil.example/v2.0"}, "Invalid issuer"), ({"scp": "other"}, "does not allow access")],
)
def test_why_a_token_was_rejected_is_logged_without_the_token(caplog, changes, reason):
    token = tokens.token(OID, **changes)
    rejects(token)
    assert reason in caplog.text
    for secret in [*token.split("."), OID, "sam@test.local"]:
        assert secret not in caplog.text


def test_the_authority_must_be_https():
    with pytest.raises(ValueError):
        EntraTokenVerifier(tokens.TENANT_ID, tokens.API_CLIENT_ID, tokens.APP_CLIENT_ID, "http://test.invalid/v2.0")


@pytest.mark.parametrize("blank", [0, 1, 2, 3])
def test_every_setting_is_required(blank):
    values = [tokens.TENANT_ID, tokens.API_CLIENT_ID, tokens.APP_CLIENT_ID, tokens.AUTHORITY]
    values[blank] = ""
    with pytest.raises(ValueError):
        EntraTokenVerifier(*values)
