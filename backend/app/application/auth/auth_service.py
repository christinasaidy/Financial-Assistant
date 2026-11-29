import logging

from app.application.auth.dtos import UserResponse
from app.application.auth.interfaces import TokenVerifier, UserRepository, VerifiedIdentity
from app.application.receipts.interfaces import FileStorage
from app.domain.users.errors import InvalidToken
from app.domain.users.user import User, UserProfile, profile_from_claims

logger = logging.getLogger(__name__)


class AuthService:
    """Who is calling, and their account. Signing up, signing in and passwords belong to the identity provider."""

    def __init__(self, users: UserRepository, tokens: TokenVerifier, files: FileStorage) -> None:
        self._users = users
        self._tokens = tokens
        self._files = files  # the receipt images, so a deleted account leaves none behind

    def authenticate(self, token: str) -> int:
        """The user id a bearer token belongs to. Raises InvalidToken if it cannot be trusted."""
        return self.provision(self._tokens.verify(token))

    def provision(self, identity: VerifiedIdentity) -> int:
        """The user id of a trusted identity: created on its first request, its profile kept up to date after.
        Also used by the research scripts for their throwaway users."""
        profile = profile_from_claims(identity.email, identity.given_name, identity.family_name, identity.gender)
        user = self._users.find_by_oid(identity.oid)
        if user is None:
            self._refuse_if_deleted_since(identity)
            return self._users.add(identity.oid, profile).id
        stored = UserProfile(user.email, user.first_name, user.surname, user.gender)
        # A claim the token does not carry never erases what is stored.
        updated = UserProfile(
            profile.email or stored.email,
            profile.first_name or stored.first_name,
            profile.surname or stored.surname,
            profile.gender or stored.gender,
        )
        if updated != stored:
            self._users.update_profile(user.id, updated)
        return user.id

    def _refuse_if_deleted_since(self, identity: VerifiedIdentity) -> None:
        """A token issued before its account was deleted must not create the account again: it is the deleted
        session, still valid for up to about an hour. A token issued later comes from signing in again, and starts a
        new, empty account (the person's Entra account is not deleted yet). A token without its issue time counts as
        old.

        Deleting the Entra account as well (planned) ends the person's other sessions (docs/auth-migration-notes.md)."""
        deleted_at = self._users.deleted_at(identity.oid)
        if deleted_at is None:
            return
        if identity.issued_at is None or identity.issued_at <= deleted_at:
            logger.warning("Refused a token issued before its account was deleted")
            raise InvalidToken("Token was issued before its account was deleted")

    def delete_account(self, user_id: int) -> None:
        """Delete the account, everything it owns and its receipt files: DELETE /auth/me (Settings in the app), and
        the research evaluation for its throwaway user. Tokens issued before now are refused from then on. The person's
        Entra account is not deleted: until it is, signing in again starts a new, empty account here.

        Rows first, files second, as for a single receipt: a failed delete never loses an image, and a file that
        cannot be removed now is logged and left for the orphan clean-up (no receipt points at it any more)."""
        if not self._users.delete(user_id):
            raise InvalidToken("Account no longer exists")
        for stored in self._files.list_files(user_id):
            try:
                self._files.delete(stored.path)
            except Exception:
                logger.exception("Could not remove %s of a deleted account; it is left for the orphan clean-up",
                                 stored.path)  # fmt: skip

    def get_current_user(self, user_id: int) -> UserResponse:
        user = self._users.get_by_id(user_id)
        if user is None:
            # A valid token for an account that no longer exists.
            raise InvalidToken("Account no longer exists")
        return _response(user)


def _response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id, email=user.email, first_name=user.first_name, surname=user.surname, gender=user.gender
    )
