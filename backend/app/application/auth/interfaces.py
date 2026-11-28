"""Interfaces the application layer needs. Infrastructure implements them."""

from dataclasses import dataclass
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

    def delete(self, user_id: int) -> bool:
        """Delete the user and every row they own (the database cascades it). False if there is no such user."""
