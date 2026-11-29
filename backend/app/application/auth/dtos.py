"""Plain response objects that cross the application boundary."""

from dataclasses import dataclass

from app.domain.users.user import Gender


@dataclass(frozen=True)
class UserResponse:
    id: int
    email: str | None
    first_name: str | None
    surname: str | None
    gender: Gender | None
    # Deleting the account also deletes the person's Microsoft sign-in (the backend is configured to), so the app
    # can say which happens (D060).
    deletes_sign_in: bool = False
