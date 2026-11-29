from datetime import datetime

from sqlalchemy import Engine, text

from app.application.auth.interfaces import WaitingSignIn
from app.domain.users.user import Gender, User, UserProfile

_COLUMNS = "id, email, first_name, surname, gender"


class SqlUserRepository:
    """Reads and writes `users`. That table has no row-level security (a request must find its account before the
    user id is known), so every query here is scoped by hand."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def find_by_oid(self, oid: str) -> User | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                text(f"SELECT {_COLUMNS} FROM users WHERE entra_oid = :oid"), {"oid": oid}
            ).one_or_none()
        return _to_user(row) if row else None

    def add(self, oid: str, profile: UserProfile) -> User:
        with self._engine.begin() as conn:
            row = conn.execute(
                text(
                    "INSERT INTO users (entra_oid, email, first_name, surname, gender)"
                    " VALUES (:oid, :email, :first_name, :surname, :gender)"
                    f" ON CONFLICT (entra_oid) DO NOTHING RETURNING {_COLUMNS}"
                ),
                {"oid": oid, **_values(profile)},
            ).one_or_none()
        # No row: another request for the same person created it first.
        return _to_user(row) if row else self.find_by_oid(oid)

    def update_profile(self, user_id: int, profile: UserProfile) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE users SET email = :email, first_name = :first_name, surname = :surname,"
                    " gender = :gender WHERE id = :id"
                ),
                {"id": user_id, **_values(profile)},
            )

    def get_by_id(self, user_id: int) -> User | None:
        with self._engine.connect() as conn:
            row = conn.execute(text(f"SELECT {_COLUMNS} FROM users WHERE id = :id"), {"id": user_id}).one_or_none()
        return _to_user(row) if row else None

    def deleted_at(self, oid: str) -> datetime | None:
        with self._engine.connect() as conn:
            return conn.execute(
                text("SELECT deleted_at FROM deleted_accounts WHERE entra_oid = :oid"), {"oid": oid}
            ).scalar_one_or_none()

    def delete(self, user_id: int, delete_sign_in: bool = False) -> bool:
        with self._engine.begin() as conn:
            # Recorded first, in the same transaction: a deletion is never left unrecorded. Accounts from before Entra
            # have no oid, and nothing to record.
            conn.execute(
                text(
                    "INSERT INTO deleted_accounts (entra_oid, sign_in_pending)"
                    " SELECT entra_oid, :pending FROM users WHERE id = :id AND entra_oid IS NOT NULL"
                    " ON CONFLICT (entra_oid) DO UPDATE"
                    " SET deleted_at = now(), sign_in_pending = EXCLUDED.sign_in_pending"
                ),
                {"id": user_id, "pending": delete_sign_in},
            )
            deleted = conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id}).rowcount
        return deleted == 1

    def sign_ins_to_delete(self, limit: int) -> list[WaitingSignIn]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT d.entra_oid, d.deleted_at FROM deleted_accounts d"
                    " WHERE d.sign_in_pending"
                    # Signed in again since (an earlier deletion failed): that person uses the sign-in now.
                    " AND NOT EXISTS (SELECT 1 FROM users u WHERE u.entra_oid = d.entra_oid)"
                    " ORDER BY d.deleted_at DESC LIMIT :limit"
                ),
                {"limit": limit},
            )
            return [WaitingSignIn(str(oid), deleted_at) for oid, deleted_at in rows]

    def mark_sign_in_deleted(self, oid: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text("UPDATE deleted_accounts SET sign_in_pending = false WHERE entra_oid = :oid"), {"oid": oid}
            )


def _values(profile: UserProfile) -> dict[str, str | None]:
    return {
        "email": profile.email,
        "first_name": profile.first_name,
        "surname": profile.surname,
        "gender": profile.gender.value if profile.gender else None,
    }


def _to_user(row) -> User:
    return User(
        id=row.id,
        email=row.email,
        first_name=row.first_name,
        gender=Gender(row.gender) if row.gender else None,
        surname=row.surname,
    )
