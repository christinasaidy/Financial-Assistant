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
