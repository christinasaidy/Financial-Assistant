"""The users with budgets of their own (users.BUDGET_USERS, 2026-12-11): copies of earlier users' receipts whose budgets
differ, so the prompt's budgets line is not the same for every user."""

import pytest

from research.dataset import budgets_subs, ft6_words
from research.dataset.users import BUDGET_USERS, gender_of

FIVE = {"Groceries", "Dining", "Shopping", "Transport", "Household"}


@pytest.mark.parametrize("number", [3, 29, 44])  # batches 1-2 (train and validation) and batch 4
def test_an_earlier_user_keeps_a_budget_on_each_of_the_five(number):
    budgets, _ = budgets_subs.plan(ft6_words.user_data(number).user)
    assert {b.category for b in budgets} == FIVE
    assert budgets_subs.budget_categories(number) == budgets_subs.BUDGET_CATEGORIES


@pytest.mark.parametrize(("number", "copied", "categories"), [
    (70, 3, set()), (71, 8, {"Groceries"}), (73, 14, {"Health", "Shopping"}), (79, 29, {"Groceries", "Health"})])
def test_a_copy_has_the_copied_users_receipts_and_only_its_own_budgets(number, copied, categories):
    copy, original = ft6_words.user_data(number).user, ft6_words.user_data(copied).user
    assert copy.number == number
    assert copy.receipts == original.receipts and copy.today == original.today
    assert gender_of(number) == gender_of(copied)
    budgets, _ = budgets_subs.plan(copy)
    assert {b.category for b in budgets} == categories
    assert all(b.month <= copy.today for b in budgets)  # so this month has each of them


def test_the_copies_keep_the_copied_users_split():
    for number, (copied, _) in BUDGET_USERS.items():
        assert (number in ft6_words.VALIDATION) == (copied in ft6_words.VALIDATION), number


def test_some_copies_have_no_budget_and_some_have_one_outside_the_five():
    sets = [set(categories) for _, categories in BUDGET_USERS.values()]
    assert any(not s for s in sets)
    assert any(s - FIVE for s in sets)
    assert any(s and s < FIVE for s in sets)
