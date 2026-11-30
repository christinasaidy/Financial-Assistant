import pytest

from app.domain.users.user import Gender, UserProfile, profile_from_claims


def profile(email=None, given_name=None, family_name=None, gender=None) -> UserProfile:
    return profile_from_claims(email, given_name, family_name, gender)


def test_claims_are_tidied():
    assert profile("  Sam@Example.COM ", "  Sam ", " El Haddad ", "male") == UserProfile(
        "sam@example.com", "Sam", "El Haddad", Gender.MALE
    )


def test_missing_claims_stay_empty():
    assert profile() == UserProfile(None, None, None, None)


@pytest.mark.parametrize("bad", ["", "no-at-sign", "a b@c.com", "a@" + "b" * 260 + ".com"])
def test_an_unusable_email_is_left_out(bad):
    assert profile(email=bad).email is None


@pytest.mark.parametrize("bad", ["", "   ", "\x00"])
def test_a_blank_name_is_left_out(bad):
    assert profile(given_name=bad).first_name is None
    assert profile(family_name=bad).surname is None


def test_a_name_is_cut_to_what_the_database_holds():
    assert profile(given_name="x" * 80).first_name == "x" * 50
    assert profile(family_name="x" * 49 + " y").surname == "x" * 49
    assert profile(given_name="Chris\x00tina").first_name == "Christina"


@pytest.mark.parametrize(
    "claim, expected",
    [
        ("female", Gender.FEMALE),
        ("Male", Gender.MALE),
        (" FEMALE ", Gender.FEMALE),
        ("prefer_not_to_say", Gender.PREFER_NOT_TO_SAY),
        ("Prefer not to say", Gender.PREFER_NOT_TO_SAY),
        ("prefer-not-to-say", Gender.PREFER_NOT_TO_SAY),
        ("other", None),
        ("", None),
    ],
)
def test_the_gender_claim(claim, expected):
    assert profile(gender=claim).gender is expected
