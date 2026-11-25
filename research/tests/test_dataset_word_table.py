"""The word table for the app's name checks (research/dataset/word_table.py -> backend/app/assistant_assets/names/,
approved 2026-11-25): current, built from the catalogue and her word list, her four added spellings in, and the
doubtful rows marked and listed for her. Do not change an expected value to make a test pass."""

import json

import pytest

from research.dataset import word_table
from research.dataset.catalogue import CATALOGUE_FILE

needs_sources = pytest.mark.skipif(not (CATALOGUE_FILE.exists() and word_table.WORD_LIST_FILE.exists()),
                                   reason="the catalogue or her word list is not here")  # fmt: skip


@pytest.fixture(scope="module")
def table():
    if not (CATALOGUE_FILE.exists() and word_table.WORD_LIST_FILE.exists()):
        pytest.skip("the catalogue or her word list is not here")
    return word_table.build_table()


@needs_sources
def test_the_tracked_table_is_the_one_the_sources_make(table):
    tracked = json.loads(word_table.TABLE_FILE.read_text(encoding="utf-8"))
    assert tracked == json.loads(word_table._rendered(table))


def test_her_added_spellings_are_in(table):
    assert "beera" in table["items"]["beer"]["words"]
    assert "3elak" in table["items"]["chewing gum"]["words"]
    assert "cornflakes" in table["items"]["cereal"]["words"]
    assert "ijar" in table["categories"]["Rent"]


def test_a_row_of_her_list_joins_the_item_it_names(table):
    assert {"roz", "rez", "riz"} <= set(table["items"]["rice"]["words"])  # "rez / riz/ roz | Rice"
    assert "dish soap" in table["items"]["dishwashing liquid"]["words"]  # "dish soap | Dishwashing liquid"


def test_benzine_is_fuel_and_fuel_is_transport(table):
    assert "benzine" in table["items"]["fuel"]["words"] and table["items"]["fuel"]["category"] == "Transport"


def test_benzine_is_not_a_word_for_the_fuel_stations(table):  # her ruling, 2026-11-25
    assert "benzine" not in table["shop_kinds"]["fuel"]


def test_her_vegetable_and_fruit_rows_answer_to_khodra_and_fweke(table):  # her list's order: vegetables, then fruits
    assert "vegetables" in table["items"]["parsley"]["kinds"] and "khodra" in table["kinds"]["vegetables"]
    assert "fruits" in table["items"]["apples"]["kinds"] and "fweke" in table["kinds"]["fruits"]
    assert "fruits" not in table["items"]["parsley"]["kinds"]


def test_a_guessed_category_is_left_out(table):  # receipts first, no category guesses (her decision, 2026-11-25)
    assert table["words"] and not any(row.get("doubtful") for row in table["words"])
    means = {row["means"] for row in table["words"]}
    assert "Food" not in means and "Cotton" not in means and "Ground meat" in means


def test_her_fixes_of_2026_11_25_are_applied_to_her_rows():
    rows = {tuple(spellings): english for _, spellings, english in word_table.word_rows()}
    assert rows[("2akel", "akel", "akil")] == "Food"
    assert rows[("3asir laymoun", "3asir 7amod", "3asir hamoud")] == "Lemon juice"
    assert rows[("douleb", "dwelib")] == "Tire / tires"
    assert ("tip", "baksheesh") not in rows and ("tip",) in rows
    assert not any("Tamarind" in english for english in rows.values())


def test_the_notes_ask_her_nothing(table):
    assert "⚠" not in word_table.notes(table) and "?" not in word_table.notes(table)


@pytest.mark.parametrize("section, english, expected", [
    (9, "Gasoline", ("Transport", None)),
    (9, "House rent", ("Rent", None)),
    (9, "Cooking gas", ("Utilities", "cooking gas: Utilities or Household?")),
    (10, "Doctor", ("Health", None)),
    (6, "Food", ("Dining", "a meal or food word: Dining, or Groceries when bought at a shop?")),
    (5, "Ground meat", ("Groceries", None)),
    (3, "How much", (None, None)),
])  # fmt: skip
def test_the_category_of_a_row_that_names_no_item(section, english, expected):
    assert word_table._row_category(section, english) == expected
