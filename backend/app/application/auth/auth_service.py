import logging
from datetime import UTC, datetime, timedelta

from app.application.auth.dtos import UserResponse
from app.application.auth.interfaces import (
    SignInAccounts,
    SignInsUnavailable,
    TokenVerifier,
    UserRepository,
    VerifiedIdentity,
)
from app.application.receipts.interfaces import FileArchive, FileStorage
from app.domain.users.errors import InvalidToken
from app.domain.users.user import User, UserProfile, profile_from_claims

logger = logging.getLogger(__name__)

# Microsoft sign-ins deleted per account deletion: the caller's, then earlier ones that failed, so a long outage
# never makes one request wait for many.
SIGN_IN_DELETIONS_PER_REQUEST = 5
# A sign-in Microsoft still does not know this long after its account was deleted here is gone some other way
# (removed permanently, or past the 30 days in deleted users): counted as deleted, or it would wait forever. A new
# user is visible to Graph within seconds.
UNKNOWN_SIGN_IN_COUNTS_AS_GONE_AFTER = timedelta(hours=1)


class AuthService:
    """Who is calling, and their account. Signing up, signing in and passwords belong to the identity provider."""

    def __init__(
        self,
        users: UserRepository,
        tokens: TokenVerifier,
        files: FileStorage,
        sign_ins: SignInAccounts | None = None,
        archive: FileArchive | None = None,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._files = files  # the receipt images, so a deleted account leaves none behind
        self._archive = archive  # their cloud copies (D083), removed with them
        # Deletes the person's Microsoft sign-in with their account. None (not configured, the research scripts)
        # deletes only the Fatourati account.
        self._sign_ins = sign_ins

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
        new, empty account: that can only happen while the Microsoft sign-in still exists (not configured to be
        deleted, or its deletion still to be retried). A token without its issue time counts as old."""
        deleted_at = self._users.deleted_at(identity.oid)
        if deleted_at is None:
            return
        if identity.issued_at is None or identity.issued_at <= deleted_at:
            logger.warning("Refused a token issued before its account was deleted")
            raise InvalidToken("Token was issued before its account was deleted")

    def delete_account(self, user_id: int) -> None:
        """Delete the account, everything it owns and its receipt files: DELETE /auth/me (Settings in the app), and
        the research evaluation for its throwaway user. Tokens issued before now are refused from then on.

        Rows first, files second, as for a single receipt: a failed delete never loses an image, and a file that
        cannot be removed now is logged and left for the orphan clean-up (no receipt points at it any more).

        When sign-in deletion is configured, the oid is also marked as having a Microsoft sign-in still to delete:
        `delete_waiting_sign_ins` does that, after the response (docs/auth-migration-notes.md)."""
        if not self._users.delete(user_id, delete_sign_in=self._sign_ins is not None):
            raise InvalidToken("Account no longer exists")
        stores: list[FileStorage | FileArchive] = [self._files, *([self._archive] if self._archive else [])]
        for store in stores:  # the laptop's copies and the cloud ones (D083)
            for stored in store.list_files(user_id):
                try:
                    store.delete(stored.path)
                except Exception:
                    logger.exception("Could not remove %s of a deleted account; it is left for the orphan clean-up",
                                     stored.path)  # fmt: skip

    def delete_waiting_sign_ins(self) -> None:
        """Delete the Microsoft sign-ins of deleted accounts: the newest first, so the caller's own. Run after
        DELETE /auth/me has answered (it may wait for Microsoft), and when the backend starts. One that fails stays
        waiting for the next round and the others are still tried; Microsoft unavailable ends the round, as none of
        them could be deleted."""
        if self._sign_ins is None:
            return
        for waiting in self._users.sign_ins_to_delete(SIGN_IN_DELETIONS_PER_REQUEST):
            try:
                deleted = self._sign_ins.delete(waiting.oid)
            except SignInsUnavailable:
                logger.exception("Microsoft cannot delete sign-ins right now; they are tried again with the next "
                                 "deletion")  # fmt: skip
                return
            except Exception:
                logger.exception("Could not delete a Microsoft sign-in; it is tried again with the next deletion")
                continue
            if deleted:
                self._users.mark_sign_in_deleted(waiting.oid)
            elif datetime.now(UTC) - waiting.deleted_at > UNKNOWN_SIGN_IN_COUNTS_AS_GONE_AFTER:
                logger.warning("Microsoft has no such sign-in, neither active nor in deleted users, long after its "
                               "account was deleted: it is gone, and counted as deleted")  # fmt: skip
                self._users.mark_sign_in_deleted(waiting.oid)
            else:
                logger.warning("Microsoft does not know a sign-in to delete yet; it is tried again with the next "
                               "deletion")  # fmt: skip

    def get_current_user(self, user_id: int) -> UserResponse:
        user = self._users.get_by_id(user_id)
        if user is None:
            # A valid token for an account that no longer exists.
            raise InvalidToken("Account no longer exists")
        return _response(user, deletes_sign_in=self._sign_ins is not None)


def _response(user: User, deletes_sign_in: bool) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        surname=user.surname,
        gender=user.gender,
        deletes_sign_in=deletes_sign_in,
    )
