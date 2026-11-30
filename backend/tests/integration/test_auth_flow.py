"""Auth against the real database: the SQL repository and the full API wiring from app.main."""

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
import jwt
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api.app import create_app
from app.domain.receipts.extraction import ExtractedLine, ExtractedReceipt
from app.domain.users.errors import InvalidToken
from app.domain.users.user import Gender, UserProfile
from app.infrastructure.config import Settings
from app.infrastructure.database.connection import user_scoped_connection
from app.infrastructure.database.user_repository import SqlUserRepository
from app.infrastructure.storage.local_file_storage import LocalFileStorage
from app.main import build_app, build_container
from tests import tokens
from tests.fakes import FakeReceiptExtractor
from tests.integration.accounts import sign_up
from tests.integration.test_isolation import sqlstate

CHECK_VIOLATION = "23514"


@pytest.fixture
def email(engine):
    address = f"{uuid.uuid4()}@test.local"
    yield address
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM users WHERE lower(email) = lower(:e)"), {"e": address})


def test_repository_round_trip_by_oid(engine, email):
    repo = SqlUserRepository(engine)
    oid = str(uuid.uuid4())
    user = repo.add(oid, UserProfile(email, "Christina", "Haddad", Gender.FEMALE))
    assert (user.email, user.first_name, user.surname, user.gender) == (email, "Christina", "Haddad", Gender.FEMALE)
    assert repo.find_by_oid(oid) == repo.get_by_id(user.id) == user
    assert repo.find_by_oid(str(uuid.uuid4())) is None
    assert repo.get_by_id(-1) is None


def test_adding_the_same_oid_again_returns_the_first_account(engine, email):
    """Two first requests can race; the second must not fail or make a second account."""
    repo = SqlUserRepository(engine)
    oid = str(uuid.uuid4())
    first = repo.add(oid, UserProfile(email, "Rami", None, None))
    assert repo.add(oid, UserProfile(email, "Other", None, None)) == first


def test_two_people_may_share_an_email(engine, email):
    repo = SqlUserRepository(engine)
    profile = UserProfile(email, "Rami", None, None)
    assert repo.add(str(uuid.uuid4()), profile).id != repo.add(str(uuid.uuid4()), profile).id


def test_an_account_may_have_an_empty_profile_and_be_filled_later(engine, email):
    repo = SqlUserRepository(engine)
    user = repo.add(str(uuid.uuid4()), UserProfile(None, None, None, None))
    try:
        assert (user.email, user.first_name, user.surname, user.gender) == (None, None, None, None)
        repo.update_profile(user.id, UserProfile(email, "Rami", "Khoury", Gender.PREFER_NOT_TO_SAY))
        filled = repo.get_by_id(user.id)
        assert (filled.email, filled.first_name, filled.surname) == (email, "Rami", "Khoury")
        assert filled.gender is Gender.PREFER_NOT_TO_SAY
    finally:
        repo.delete(user.id)


def test_deleting_records_when_the_oid_was_deleted(engine, email):
    repo = SqlUserRepository(engine)
    oid = str(uuid.uuid4())
    assert repo.deleted_at(oid) is None
    first = repo.add(oid, UserProfile(email, "Rami", None, None))
    assert repo.delete(first.id)
    once = repo.deleted_at(oid)
    assert once is not None
    second = repo.add(oid, UserProfile(email, "Rami", None, None))  # signed in again later
    assert repo.delete(second.id)
    assert repo.deleted_at(oid) > once
    assert not repo.delete(second.id)  # already gone: nothing new is recorded


def test_sign_ins_still_to_delete(engine, email):
    """Only deletions that asked for it, newest first, never one whose person has an account again."""
    repo = SqlUserRepository(engine)
    kept, older, newer, back = (str(uuid.uuid4()) for _ in range(4))
    repo.delete(repo.add(kept, UserProfile(email, None, None, None)).id)  # Graph not configured
    repo.delete(repo.add(older, UserProfile(email, None, None, None)).id, delete_sign_in=True)
    repo.delete(repo.add(newer, UserProfile(email, None, None, None)).id, delete_sign_in=True)
    repo.delete(repo.add(back, UserProfile(email, None, None, None)).id, delete_sign_in=True)
    returned = repo.add(back, UserProfile(email, None, None, None))  # signed in again: the sign-in is theirs
    try:
        found = [each for each in repo.sign_ins_to_delete(1000) if each.oid in (kept, older, newer, back)]
        assert [each.oid for each in found] == [newer, older]
        assert found[0].deleted_at >= found[1].deleted_at  # when each was deleted, to give up on a gone one
        repo.mark_sign_in_deleted(newer)
        assert newer not in [each.oid for each in repo.sign_ins_to_delete(1000)]
    finally:
        repo.delete(returned.id)
        repo.mark_sign_in_deleted(older)


def test_the_app_cannot_erase_a_deletion_record(engine):
    """Removing it would let an old token bring the account back."""
    with pytest.raises(DBAPIError) as caught, engine.begin() as conn:
        conn.execute(text("DELETE FROM deleted_accounts"))
    assert sqlstate(caught) == "42501"  # insufficient privilege


def test_an_account_made_before_entra_still_reads(engine, make_user):
    user_id = make_user()  # inserted with only an email, as empty as the rows made before 0008
    user = SqlUserRepository(engine).get_by_id(user_id)
    assert (user.first_name, user.surname, user.gender) == (None, None, None)


@pytest.mark.parametrize(
    "first_name, surname, gender",
    [("", None, None), ("x" * 51, None, None), (None, "   ", None), (None, "x" * 51, None), (None, None, "other")],
)
def test_the_database_refuses_a_blank_or_long_name_and_an_unknown_gender(engine, email, first_name, surname, gender):
    insert = text("INSERT INTO users (email, first_name, surname, gender) VALUES (:e, :first, :surname, :gender)")
    with pytest.raises(DBAPIError) as err, engine.begin() as conn:
        conn.execute(insert, {"e": email, "first": first_name, "surname": surname, "gender": gender})
    assert sqlstate(err) == CHECK_VIOLATION


def test_the_database_holds_no_password(engine):
    with engine.connect() as conn:
        columns = conn.execute(text(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name = 'users'"
        )).scalars().all()  # fmt: skip
    assert "password_hash" not in columns and "entra_oid" in columns


def test_full_flow_through_the_real_app(engine, email):
    client = TestClient(build_app(Settings()))
    oid = str(uuid.uuid4())

    def me(**claims):
        token = tokens.token(oid, email=email, **claims)
        response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200, response.text
        return response.json()

    created = me(given_name=" Christina ", gender="female")
    assert created == {
        "id": created["id"], "email": email, "first_name": "Christina", "surname": "Haddad", "gender": "female",
        "deletes_sign_in": False,  # the tests never configure Graph (tests/conftest.py)
    }  # fmt: skip
    assert me(given_name="Christina", gender="female") == created
    assert me(given_name="Chris", gender="female") == created | {"first_name": "Chris"}
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT id FROM users WHERE entra_oid = :o"), {"o": oid}).all()
    assert rows == [(created["id"],)]


def test_user_scope_sets_the_rls_user_and_does_not_leak(engine, make_user):
    user_id = make_user()
    with user_scoped_connection(engine, user_id) as conn:
        assert conn.execute(text("SELECT app_user_id()")).scalar_one() == user_id
    # A later transaction on the (pooled) connection must start with no user.
    with engine.connect() as conn:
        assert conn.execute(text("SELECT app_user_id()")).scalar_one() is None


# --- Deleting an account (approved by the user on 2026-11-05; DELETE /auth/me) ---


def test_deleting_an_account_removes_its_rows_and_files_and_nothing_of_others(engine, tmp_path):
    settings = Settings()
    read = ExtractedReceipt(vendor_name="Spinneys", receipt_date=date(2026, 11, 1), currency="USD",
                            total=Decimal("2.00"), lines=[ExtractedLine("LABAN", Decimal("2.00"))])  # fmt: skip
    container = build_container(settings, extractor=FakeReceiptExtractor(read), storage=LocalFileStorage(tmp_path))
    client = TestClient(create_app(container))
    emails = [f"{uuid.uuid4()}@test.local" for _ in range(2)]
    try:
        people = []
        for address in emails:
            login = sign_up(client, address)
            headers = {"Authorization": f"Bearer {login['access_token']}"}
            upload = client.post("/receipts", files={"file": ("r", uuid.uuid4().bytes, "image/jpeg")}, headers=headers)
            assert upload.status_code in (201, 202), upload.text
            manual = {"receipt_date": "2026-11-01", "currency": "USD", "total": "5.00"}
            assert client.post("/receipts/manual", json=manual, headers=headers).status_code == 201
            container.assistant.save_question(login["user"]["id"], None, "How much did I spend?")
            people.append((login["user"]["id"], headers))
        (alice, alice_headers), (bob, bob_headers) = people
        assert list((tmp_path / str(alice)).iterdir()) and list((tmp_path / str(bob)).iterdir())

        deleted = client.delete("/auth/me", headers=alice_headers)
        assert deleted.status_code == 204, deleted.text

        assert list((tmp_path / str(alice)).iterdir()) == []
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM users WHERE id = :id"), {"id": alice}).scalar() == 0
        with user_scoped_connection(engine, alice) as conn:
            for table in ("receipts", "receipt_items", "conversations", "notifications"):
                assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table
        with user_scoped_connection(engine, bob) as conn:  # Bob keeps everything
            assert conn.execute(text("SELECT count(*) FROM receipts")).scalar() == 2
            assert conn.execute(text("SELECT count(*) FROM conversations")).scalar() == 1
        assert len(list((tmp_path / str(bob)).iterdir())) == 1
        assert client.get("/auth/me", headers=bob_headers).status_code == 200
        with pytest.raises(InvalidToken):
            container.auth.delete_account(alice)

        # Alice's token is still valid for an hour, but it cannot bring her account back.
        assert client.get("/auth/me", headers=alice_headers).status_code == 401
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM users WHERE email = :e"), {"e": emails[0]}).scalar() == 0
        # Signing in again later (Entra still has her) starts a new, empty account.
        oid = jwt.decode(alice_headers["Authorization"].removeprefix("Bearer "), options={"verify_signature": False})["oid"]
        later = tokens.token(oid, email=emails[0], iat=int(time.time()) + 2)
        again = client.get("/auth/me", headers={"Authorization": f"Bearer {later}"})
        assert again.status_code == 200, again.text
        assert again.json()["id"] != alice
    finally:
        with engine.begin() as conn:
            for address in emails:
                conn.execute(text("DELETE FROM users WHERE email = :e"), {"e": address})
