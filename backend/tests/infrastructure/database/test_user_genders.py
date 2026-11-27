"""The gender sign-up asks, as the assistant's prompt states it (2026-11-27)."""

import pytest

from app.domain.assistant.prompt import Gender as PromptGender
from app.domain.users.user import Gender, User
from app.infrastructure.database.user_genders import AccountGenders, prompt_gender


@pytest.mark.parametrize("given, said", [
    (Gender.FEMALE, PromptGender.WOMAN), (Gender.MALE, PromptGender.MAN),
    (Gender.PREFER_NOT_TO_SAY, PromptGender.NOT_GIVEN), (None, PromptGender.NOT_GIVEN),
])  # fmt: skip
def test_each_sign_up_answer_has_its_prompt_gender(given, said):
    assert prompt_gender(given) is said


class Users:
    def __init__(self, users: dict[int, User]) -> None:
        self._users = users

    def get_by_id(self, user_id: int) -> User | None:
        return self._users.get(user_id)


def test_the_gender_is_read_from_the_account_and_a_missing_one_is_not_given():
    users = Users({7: User(id=7, email="a@b.c", first_name="Rima", gender=Gender.FEMALE)})
    genders = AccountGenders(users)
    assert genders.gender_of(7) is PromptGender.WOMAN
    assert genders.gender_of(8) is PromptGender.NOT_GIVEN
