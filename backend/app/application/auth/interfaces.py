"""Interfaces the application layer needs. Infrastructure implements them."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.domain.users.user import User, UserProfile


@dataclass(frozen=True)
class VerifiedIdentity:
    """What a trusted access token says. `tid` and `oid` together identify the person; the email never does."""

    oid: str
    tid: str
    email: str | None
    given_name: str | None
    family_name: str | None
    gender: str | None
    # When Microsoft issued the token (`iat`), to refuse one from before its account was deleted.
    issued_at: datetime | None = None


class TokenVerifier(Protocol):
    def verify(self, token: str) -> VerifiedIdentity:
        """Raises InvalidToken if the token cannot be trusted, IdentityProviderUnavailable if it cannot be
        checked."""


class UserRepository(Protocol):
    def find_by_oid(self, oid: str) -> User | None: ...

    def add(self, oid: str, profile: UserProfile) -> User:
        """Create the user for this oid, or return the one that already exists (two first requests can race)."""

    def update_profile(self, user_id: int, profile: UserProfile) -> None: ...

    def get_by_id(self, user_id: int) -> User | None: ...

    def deleted_at(self, oid: str) -> datetime | None:
        """When the account of this oid was last deleted; None if it never was."""

    def delete(self, user_id: int, delete_sign_in: bool = False) -> bool:
        """Delete the user and every row they own (the database cascades it), and record when the account of their
        oid was deleted, in the same transaction. With `delete_sign_in`, the oid is also marked as having a Microsoft
        sign-in still to delete. False if there is no such user."""

    def sign_ins_to_delete(self, limit: int) -> list["WaitingSignIn"]:
        """Deleted accounts whose Microsoft sign-in is still to be deleted, the most recently deleted first. An oid
        that has an account here again is left out."""

    def mark_sign_in_deleted(self, oid: str) -> None: ...


@dataclass(frozen=True)
class WaitingSignIn:
    """A deleted account whose Microsoft sign-in is still to be deleted."""

    oid: str
    deleted_at: datetime  # when the account was deleted here


class SignInsUnavailable(Exception):
    """The identity provider cannot be reached, is overloaded, or refuses the backend itself: no other sign-in could
    be deleted right now either."""


class SignInAccounts(Protocol):
    """The people's accounts at the identity provider (their email, password and name in Entra)."""

    def delete(self, oid: str) -> bool:
        """Delete this person's account: True once it is deleted (or was already). False if the identity provider
        does not know the oid: for a few seconds after a sign-up (its directory catches up), or for good once it was
        removed some other way. Raises SignInsUnavailable when no deletion can work now, and any other exception
        when only this one failed."""
