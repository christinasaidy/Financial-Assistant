"""The gender the user gave at sign-up, as the assistant's prompt states it (2026-11-27).

Sign-up asks female, male or prefer not to say; the assistant then writes the woman's or the man's forms, or no
gendered "you" at all. An account with no answer (made before sign-up asked) counts as not given.
"""

from app.application.auth.interfaces import UserRepository
from app.domain.assistant.prompt import Gender as PromptGender
from app.domain.users.user import Gender

_FOR_PROMPT = {Gender.FEMALE: PromptGender.WOMAN, Gender.MALE: PromptGender.MAN}


def prompt_gender(gender: Gender | None) -> PromptGender:
    return _FOR_PROMPT.get(gender, PromptGender.NOT_GIVEN) if gender is not None else PromptGender.NOT_GIVEN


class AccountGenders:
    """Reads each user's gender from their account."""

    def __init__(self, users: UserRepository) -> None:
        self._users = users

    def gender_of(self, user_id: int) -> PromptGender:
        user = self._users.get_by_id(user_id)
        return prompt_gender(user.gender if user is not None else None)
