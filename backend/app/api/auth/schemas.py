from pydantic import BaseModel

from app.application.auth.dtos import UserResponse


class UserOut(BaseModel):
    id: int
    email: str | None
    first_name: str | None
    surname: str | None
    gender: str | None

    @classmethod
    def from_user(cls, user: UserResponse) -> "UserOut":
        return cls(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            surname=user.surname,
            gender=user.gender.value if user.gender else None,
        )
