"""The short-history users of the pre-flight sets 14 / 15 (users.SHORT_USERS, 2026-11-24): ids 60-67 outside every
range, 1-3 weeks of receipts (5-30 items, 1-10 shops), 61 with no receipts, 65 with receipts that print no items,
3 women / 3 men / 2 not given, 60-65 train and 66-67 validation, and "today" dates no other user has (a Saturday, a
Sunday, a Monday, the 1st, the 2nd, a month's last day, early January, late February; never a test user's date).
Do not change an expected value to make a test pass."""

from collections import Counter
from datetime import date, timedelta

from app.domain.assistant.prompt import Gender

from research.dataset import users as u
from research.dataset.batch4 import load_batch4_catalogue
from research.dataset.words import users as all_users

CATALOGUE = load_batch4_catalogue()
SHORT = {n: u.make_short_user(CATALOGUE, n) for n in u.SHORT_USERS}
TEST_DATES = {date(2026, 11, 26), date(2027, 1, 16), date(2027, 3, 10)}


def test_ids_genders_and_splits():
    assert set(SHORT) == set(range(60, 68))
    taken = {n for numbers in u.GENDER_USERS.values() for n in numbers} | set(u.TEST_USERS)
    assert not set(SHORT) & taken
    assert Counter(u.gender_of(n) for n in SHORT) == {Gender.WOMAN: 3, Gender.MAN: 3, Gender.NOT_GIVEN: 2}
    assert {n for n, v in u.SHORT_USERS.items() if v[0] == "validation"} == {66, 67}
    assert {n: u.gender_of(n) for n in range(1, 52) if n in u.GENDERS} == {n: g for n, g in u._genders().items()}  # unchanged


def test_one_to_three_weeks_and_short_lists():
    for n, user in SHORT.items():
        assert user.today == u.SHORT_USERS[n][2]
        if n in u.NO_RECEIPTS:
            assert user.receipts == () and user.items == () and user.shops == ()
            continue
        days = {r.day for r in user.receipts}
        assert days and user.today - timedelta(days=20) <= min(days) and max(days) <= user.today
        assert 1 <= len(user.shops) <= 10
        if n in u.NO_ITEMS:
            assert all(r.lines == () for r in user.receipts) and user.items == ()
        else:
            assert 5 <= len(user.items) <= 30
            assert set(user.items) == {line.item for r in user.receipts for line in r.lines}


def test_every_today_is_new_and_covers_her_list():
    taken = {d.today for _, _, d in all_users()}
    todays = [user.today for user in SHORT.values()]
    assert len(set(todays)) == len(todays) and not set(todays) & (taken | TEST_DATES)
    assert {d.strftime("%a") for d in todays} >= {"Sat", "Sun", "Mon"}
    assert {1, 2} <= {d.day for d in todays}
    assert any((d + timedelta(days=1)).day == 1 for d in todays)  # a month's last day
    assert any(d.month == 1 and d.day <= 10 for d in todays) and any(d.month == 2 and d.day >= 20 for d in todays)
    assert "Wed" not in {d.strftime("%a") for d in todays}  # training is already skewed to Wednesday
