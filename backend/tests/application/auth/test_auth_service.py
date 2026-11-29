import uuid
from datetime import UTC, datetime, timedelta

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


def identity(oid=None, email="sam@b.com", given_name="Sam", family_name="Haddad", gender="male", issued_at=None):
    issued_at = issued_at or datetime.now(UTC) - timedelta(minutes=5)
    return VerifiedIdentity(oid or str(uuid.uuid4()), "tenant", email, given_name, family_name, gender, issued_at)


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


def test_a_token_from_before_the_deletion_cannot_bring_the_account_back(auth, verifier, users):
    """It is still valid for up to an hour, and would otherwise start an empty account."""
    verifier.tokens["t"] = identity("oid-1")
    auth.delete_account(auth.authenticate("t"))
    writes = users.writes
    with pytest.raises(InvalidToken, match="before its account was deleted"):
        auth.authenticate("t")
    assert users.writes == writes and users.find_by_oid("oid-1") is None


def test_signing_in_again_after_the_deletion_starts_a_new_empty_account(auth, verifier):
    """Entra still knows the person (deleting them there too waits for production), so a new sign-in works."""
    verifier.tokens["old"] = identity("oid-1")
    first = auth.authenticate("old")
    auth.delete_account(first)
    verifier.tokens["new"] = identity("oid-1", issued_at=datetime.now(UTC) + timedelta(seconds=1))
    assert auth.authenticate("new") != first


def test_a_token_without_its_issue_time_counts_as_old_only_for_a_deleted_account(auth, verifier):
    verifier.tokens["deleted"] = identity("oid-1")
    auth.delete_account(auth.authenticate("deleted"))
    verifier.tokens["no time"] = VerifiedIdentity("oid-1", "tenant", None, None, None, None)
    with pytest.raises(InvalidToken):
        auth.authenticate("no time")
    verifier.tokens["never deleted"] = VerifiedIdentity("oid-2", "tenant", None, None, None, None)
    assert auth.authenticate("never deleted")


def test_an_existing_account_is_not_checked_against_deletions(auth, verifier, users):
    """Only creating an account looks at them; an account that exists is the one the token belongs to."""
    verifier.tokens["t"] = identity("oid-1")
    user_id = auth.authenticate("t")
    users.deleted["oid-1"] = datetime.now(UTC)  # an older account of the same person, deleted
    assert auth.authenticate("t") == user_id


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
