import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.application.auth.auth_service import UNKNOWN_SIGN_IN_COUNTS_AS_GONE_AFTER, AuthService
from app.application.auth.interfaces import SignInsUnavailable, VerifiedIdentity
from app.domain.users.errors import InvalidToken
from app.domain.users.user import Gender
from tests.fakes import FakeSignInAccounts, FakeTokenVerifier, InMemoryFileStorage, InMemoryUserRepository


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
    """Without deleting the Microsoft sign-in (not configured), Entra still knows the person, so a new sign-in
    works."""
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


# --- Deleting the Microsoft sign-in too (2026-11-29) ---


@pytest.fixture
def sign_ins():
    return FakeSignInAccounts()


@pytest.fixture
def auth_deleting_sign_ins(users, verifier, files, sign_ins):
    return AuthService(users, verifier, files, sign_ins)


def waiting(users):
    return [each.oid for each in users.sign_ins_to_delete(10)]


def test_deleting_an_account_deletes_its_microsoft_sign_in(auth_deleting_sign_ins, sign_ins, users):
    auth = auth_deleting_sign_ins
    alice = auth.provision(identity("oid-alice"))
    auth.provision(identity("oid-bob"))
    auth.delete_account(alice)
    assert sign_ins.deleted == []  # after the response, not during it
    auth.delete_waiting_sign_ins()
    assert sign_ins.deleted == ["oid-alice"]
    assert waiting(users) == []


def test_without_sign_in_deletion_nothing_is_marked_to_delete(auth, users):
    """The research scripts and an app without the Graph settings keep the sign-in, and never queue it."""
    auth.delete_account(auth.provision(identity("oid-1")))
    auth.delete_waiting_sign_ins()
    assert waiting(users) == []


def test_the_account_says_whether_deleting_it_deletes_the_microsoft_sign_in(auth, auth_deleting_sign_ins):
    """So Settings can warn with the right text (D060)."""
    assert auth.get_current_user(auth.provision(identity())).deletes_sign_in is False
    assert auth_deleting_sign_ins.get_current_user(auth_deleting_sign_ins.provision(identity())).deletes_sign_in


def test_microsoft_unavailable_still_deletes_the_account_and_is_retried(auth_deleting_sign_ins, sign_ins, users,
                                                                        caplog):  # fmt: skip
    auth = auth_deleting_sign_ins
    sign_ins.fail = SignInsUnavailable("Microsoft is down")
    alice = auth.provision(identity("oid-alice"))
    auth.delete_account(alice)
    auth.delete_waiting_sign_ins()  # does not raise

    assert users.get_by_id(alice) is None
    assert waiting(users) == ["oid-alice"]
    assert "tried again with the next deletion" in caplog.text

    sign_ins.fail = None
    auth.delete_account(auth.provision(identity("oid-bob")))
    auth.delete_waiting_sign_ins()
    assert sorted(sign_ins.deleted) == ["oid-alice", "oid-bob"]
    assert waiting(users) == []


def test_microsoft_unavailable_stops_the_round(auth_deleting_sign_ins, sign_ins, users):
    """None of them could be deleted: one request never waits for every queued sign-in."""
    auth = auth_deleting_sign_ins
    sign_ins.fail = SignInsUnavailable("down")
    for oid in ("oid-1", "oid-2", "oid-3"):
        auth.delete_account(auth.provision(identity(oid)))
    auth.delete_waiting_sign_ins()
    assert len(sign_ins.asked) == 1  # the newest; the others are not tried
    assert len(waiting(users)) == 3


def test_a_sign_in_graph_will_not_delete_does_not_block_the_others(auth_deleting_sign_ins, sign_ins, users, caplog):
    """A refusal for one user only (an admin, say) stays waiting, and the older ones behind it are still deleted."""
    auth = auth_deleting_sign_ins
    sign_ins.fail = SignInsUnavailable("down")
    for oid in ("oid-old", "oid-refused"):
        auth.delete_account(auth.provision(identity(oid)))
        auth.delete_waiting_sign_ins()
    sign_ins.fail = None
    sign_ins.failing.add("oid-refused")
    auth.delete_account(auth.provision(identity("oid-new")))
    now = datetime.now(UTC)  # newest first, whatever the clock's resolution
    for minutes, oid in enumerate(("oid-new", "oid-refused", "oid-old")):
        users.deleted[oid] = now - timedelta(minutes=minutes)
    auth.delete_waiting_sign_ins()

    assert sign_ins.asked[-3:] == ["oid-new", "oid-refused", "oid-old"]
    assert sign_ins.deleted == ["oid-new", "oid-old"]
    assert waiting(users) == ["oid-refused"]
    assert "Could not delete a Microsoft sign-in" in caplog.text


def test_a_person_who_signed_in_again_keeps_their_sign_in(auth_deleting_sign_ins, sign_ins, users, verifier):
    """A failed deletion left the sign-in, and the person came back with it: it is theirs again, not deleted."""
    auth = auth_deleting_sign_ins
    sign_ins.fail = SignInsUnavailable("down")
    auth.delete_account(auth.provision(identity("oid-alice")))
    auth.delete_waiting_sign_ins()
    verifier.tokens["again"] = identity("oid-alice", issued_at=datetime.now(UTC) + timedelta(seconds=1))
    auth.authenticate("again")

    sign_ins.fail = None
    auth.delete_account(auth.provision(identity("oid-bob")))
    auth.delete_waiting_sign_ins()
    assert sign_ins.deleted == ["oid-bob"]


def test_a_sign_in_microsoft_does_not_know_yet_stays_waiting_without_stopping_the_others(auth_deleting_sign_ins,
                                                                                       sign_ins, users):  # fmt: skip
    """Seen 2026-11-29: a sign-up a second old was not found. It is not counted as deleted."""
    auth = auth_deleting_sign_ins
    auth.delete_account(auth.provision(identity("oid-old")))
    sign_ins.fail = SignInsUnavailable("down")
    auth.delete_waiting_sign_ins()  # oid-old waits
    sign_ins.fail = None
    sign_ins.unknown.add("oid-new")
    auth.delete_account(auth.provision(identity("oid-new")))
    auth.delete_waiting_sign_ins()
    assert sign_ins.deleted == ["oid-old"]
    assert waiting(users) == ["oid-new"]


def test_a_sign_in_microsoft_still_does_not_know_long_after_is_counted_as_gone(auth_deleting_sign_ins, sign_ins,
                                                                             users, caplog):  # fmt: skip
    """Removed some other way (for good, or past Microsoft's 30 days): it must not wait, and be retried, forever."""
    auth = auth_deleting_sign_ins
    sign_ins.unknown.add("oid-gone")
    auth.delete_account(auth.provision(identity("oid-gone")))
    users.deleted["oid-gone"] = datetime.now(UTC) - UNKNOWN_SIGN_IN_COUNTS_AS_GONE_AFTER - timedelta(minutes=1)
    auth.delete_waiting_sign_ins()
    assert waiting(users) == []
    assert "counted as deleted" in caplog.text
