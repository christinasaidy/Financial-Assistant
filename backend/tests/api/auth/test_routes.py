import time
import uuid
from unittest.mock import Mock

import jwt
import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.api.auth.schemas import UserOut
from app.api.container import Container
from app.application.auth.auth_service import AuthService
from app.application.auth.dtos import UserResponse
from tests import tokens
from app.domain.users.user import UserProfile
from tests.fakes import FakeSignInAccounts, InMemoryFileStorage, InMemoryUserRepository


@pytest.fixture
def jwks():
    return tokens.LocalJwks()


@pytest.fixture
def client(jwks):
    auth = AuthService(InMemoryUserRepository(), tokens.verifier(jwks), InMemoryFileStorage())
    # Only the auth routes are exercised here, so the other services are stand-ins.
    others = {name: Mock() for name in ("receipts", "categories", "spending", "budgets", "notifications", "assistant")}
    return TestClient(create_app(Container(auth=auth, **others)))


def me(client, token):
    return client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})


def test_me_returns_the_profile_from_the_token(client):
    response = me(client, tokens.token(gender="female"))
    assert response.status_code == 200
    assert response.json() == {
        "id": 1, "email": "sam@test.local", "first_name": "Sam", "surname": "Haddad", "gender": "female",
        "deletes_sign_in": False,
    }  # fmt: skip


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login"])
def test_the_password_endpoints_are_gone(client, path):
    assert client.post(path, json={"email": "a@b.com", "password": "correct-horse"}).status_code == 404


def test_me_requires_a_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401
    rejected = me(client, "garbage")
    assert rejected.status_code == 401
    assert rejected.headers["WWW-Authenticate"] == "Bearer"


def test_unreachable_signing_keys_answer_503_not_401(client, jwks):
    jwks.error = jwt.PyJWKClientConnectionError("no network")
    assert me(client, tokens.token()).status_code == 503


def delete_me(client, token):
    return client.delete("/auth/me", headers={"Authorization": f"Bearer {token}"})


def test_delete_me_deletes_only_the_account_of_the_token(client):
    oid = str(uuid.uuid4())
    mine, other = tokens.token(oid), tokens.token()
    mine_id, other_id = me(client, mine).json()["id"], me(client, other).json()["id"]

    response = delete_me(client, mine)
    assert response.status_code == 204 and response.content == b""

    assert me(client, other).json()["id"] == other_id
    # The token from before the deletion cannot bring the account back...
    assert me(client, mine).status_code == 401
    # ...but Microsoft still knows the person, so signing in again later starts a new account.
    again = me(client, tokens.token(oid, iat=int(time.time()) + 2))
    assert again.status_code == 200
    assert again.json()["id"] not in (mine_id, other_id)


def test_delete_me_requires_a_valid_token(client):
    assert client.delete("/auth/me").status_code == 401
    assert delete_me(client, "garbage").status_code == 401


def test_an_account_without_a_profile_shows_none():
    out = UserOut.from_user(UserResponse(id=7, email=None, first_name=None, surname=None, gender=None))
    assert out.model_dump() == {
        "id": 7, "email": None, "first_name": None, "surname": None, "gender": None, "deletes_sign_in": False,
    }  # fmt: skip


def app_deleting_sign_ins(jwks, users=None, sign_ins=None):
    auth = AuthService(users or InMemoryUserRepository(), tokens.verifier(jwks), InMemoryFileStorage(),
                       sign_ins or FakeSignInAccounts())  # fmt: skip
    others = {name: Mock() for name in ("receipts", "categories", "spending", "budgets", "notifications", "assistant")}
    return create_app(Container(auth=auth, **others))


def test_delete_me_deletes_the_microsoft_sign_in_after_answering(jwks):
    sign_ins = FakeSignInAccounts()
    client = TestClient(app_deleting_sign_ins(jwks, sign_ins=sign_ins))
    oid = str(uuid.uuid4())
    token = tokens.token(oid)
    assert me(client, token).json()["deletes_sign_in"] is True  # Settings warns that it goes too (D063)
    assert delete_me(client, token).status_code == 204
    assert sign_ins.deleted == [oid]


def test_sign_ins_left_waiting_are_deleted_when_the_backend_starts(jwks):
    """Microsoft was unreachable at the deletion, or the backend stopped before it ran: not left for the next
    person who deletes their account."""
    users, sign_ins = InMemoryUserRepository(), FakeSignInAccounts()
    oid = str(uuid.uuid4())
    users.delete(users.add(oid, UserProfile(None, None, None, None)).id, delete_sign_in=True)
    with TestClient(app_deleting_sign_ins(jwks, users, sign_ins)):
        for _ in range(100):  # in a thread, so starting never waits for Microsoft
            if sign_ins.deleted:
                break
            time.sleep(0.02)
    assert sign_ins.deleted == [oid]
