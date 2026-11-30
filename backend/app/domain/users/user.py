import re
from dataclasses import dataclass
from enum import StrEnum

MAX_EMAIL_LENGTH = 254
MAX_NAME_LENGTH = 50

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Gender(StrEnum):
    FEMALE = "female"
    MALE = "male"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


@dataclass(frozen=True)
class User:
    id: int
    # The profile comes from the identity provider's token. Anything it does not give is None.
    email: str | None
    first_name: str | None
    gender: Gender | None
    surname: str | None = None


@dataclass(frozen=True)
class UserProfile:
    email: str | None
    first_name: str | None
    surname: str | None
    gender: Gender | None


def profile_from_claims(
    email: str | None, given_name: str | None, family_name: str | None, gender: str | None
) -> UserProfile:
    """The profile as it can be stored. A claim that cannot be used is left out rather than refused: the person is
    already signed in, and refusing them would lock them out with no way to fix it in the app."""
    return UserProfile(_email(email), _name(given_name), _name(family_name), _gender(gender))


def _email(raw: str | None) -> str | None:
    email = (raw or "").strip().lower()
    return email if len(email) <= MAX_EMAIL_LENGTH and _EMAIL_PATTERN.match(email) else None


def _name(raw: str | None) -> str | None:
    # PostgreSQL text cannot hold NUL. The case is kept as typed.
    name = (raw or "").replace("\x00", "").strip()[:MAX_NAME_LENGTH].strip()
    return name or None


def _gender(raw: str | None) -> Gender | None:
    # Accepts the value or the label of the sign-up choice: "Prefer not to say" and "prefer_not_to_say".
    value = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    return Gender(value) if value in Gender else None
