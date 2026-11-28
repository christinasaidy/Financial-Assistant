import uuid

import pytest

from app.application.auth.auth_service import AuthService
from app.application.auth.interfaces import VerifiedIdentity
from app.domain.users.errors import InvalidToken
from app.domain.users.user import Gender
from tests.fakes import FakeTokenVerifier, InMemoryFileStorage, InMemoryUserRepository


@pytest.fixture
def users():
    return InMemoryUserRepository()


@pytest.fixture
def files():
    return InMemoryFileStorage()


@pytest.fixture
def verifier():
    return FakeTokenVerifier()


@pytest.fixture
def auth(users, verifier, files):
    return AuthService(users, verifier, files)


def identity(oid=None, email="sam@b.com", given_name="Sam", family_name="Haddad", gender="male"):
    return VerifiedIdentity(oid or str(uuid.uuid4()), "tenant", email, given_name, family_name, gender)


def profile_of(auth, user_id):
    user = auth.get_current_user(user_id)
    return user.email, user.first_name, user.surname, user.gender


def test_the_first_request_creates_the_user_from_the_token(auth, verifier):
    verifier.tokens["t"] = identity()
    assert profile_of(auth, auth.authenticate("t")) == ("sam@b.com", "Sam", "Haddad", Gender.MALE)


def test_the_same_oid_is_the_same_user(auth, verifier, users):
    verifier.tokens["t"] = identity("oid-1")
    assert auth.authenticate("t") == auth.authenticate("t")
    assert users.writes == 1  # an unchanged profile is not written again


def test_users_are_told_apart_by_oid_never_by_email(auth, verifier):
    verifier.tokens["a"] = identity("oid-1", email="same@b.com")
    verifier.tokens["b"] = identity("oid-2", email="same@b.com")
    assert auth.authenticate("a") != auth.authenticate("b")


def test_a_changed_claim_updates_the_profile(auth, verifier):
    verifier.tokens["old"] = identity("oid-1")
    user_id = auth.authenticate("old")
    verifier.tokens["new"] = identity("oid-1", email="new@b.com", family_name="Khoury", gender="female")
    assert auth.authenticate("new") == user_id
    assert profile_of(auth, user_id) == ("new@b.com", "Sam", "Khoury", Gender.FEMALE)


def test_a_claim_that_is_missing_keeps_what_was_stored(auth, verifier):
    verifier.tokens["full"] = identity("oid-1")
    user_id = auth.authenticate("full")
    verifier.tokens["bare"] = identity("oid-1", None, None, None, None)
    auth.authenticate("bare")
    assert profile_of(auth, user_id) == ("sam@b.com", "Sam", "Haddad", Gender.MALE)


def test_a_token_the_verifier_rejects_creates_nothing(auth, users):
    with pytest.raises(InvalidToken):
        auth.authenticate("garbage")
    assert users.writes == 0


def test_current_user_lookup_of_an_account_that_is_gone(auth, users):
    user_id = auth.provision(identity())
    users.delete(user_id)
    with pytest.raises(InvalidToken):
        auth.get_current_user(user_id)


def test_a_token_that_outlives_its_deleted_account_starts_an_empty_new_one(auth, verifier):
    """Entra still knows the person. Deleting them there too is a later task."""
    verifier.tokens["t"] = identity()
    first = auth.authenticate("t")
    auth.delete_account(first)
    assert auth.authenticate("t") != first


# --- Deleting an account (approved by the user on 2026-11-05) ---


def test_deleting_an_account_removes_the_user_and_only_their_files(auth, users, files):
    alice = auth.provision(identity(email="alice@b.com"))
    bob = auth.provision(identity(email="bob@b.com"))
    files.save(alice, b"img", ".jpg")
    files.save(alice, b"img", ".pdf")
    files.save(bob, b"img", ".jpg")

    auth.delete_account(alice)

    assert users.get_by_id(alice) is None
    assert files.files[alice] == [] and len(files.files[bob]) == 1
    with pytest.raises(InvalidToken):
        auth.get_current_user(alice)


def test_deleting_an_account_that_is_gone_is_refused_and_touches_no_file(auth, files):
    files.save(12345, b"img", ".jpg")  # rows are deleted first: if that fails, no file may be lost
    with pytest.raises(InvalidToken, match="no longer exists"):
        auth.delete_account(12345)
    assert len(files.files[12345]) == 1


def test_a_file_that_cannot_be_removed_is_left_for_the_clean_up(auth, users, files, caplog):
    alice = auth.provision(identity())
    stuck = files.save(alice, b"img", ".jpg")
    files.save(alice, b"img", ".pdf")
    files.cannot_delete.add(stuck)

    auth.delete_account(alice)

    assert users.get_by_id(alice) is None  # the account is deleted anyway
    assert files.files[alice] == [stuck]
    assert "left for the orphan clean-up" in caplog.text
