import pytest

from app.domain.shared.spelling import CLOSE, MIN_FUZZY_LENGTH, fold, is_close, score

# Spellings of one word, as Lebanese users type them (or one-letter typos).
SAME_WORD = [
    ("argeele", "argile"),
    ("argeele", "argileh"),
    ("arghile", "argileh"),
    ("arguileh", "argileh"),
    ("nargile", "argileh"),
    ("terrea", "terea"),
    ("spinnys", "spinneys"),
    ("shawarma", "chawarma"),
    ("2ahwe", "qahwe"),
    ("labne", "labneh"),
    ("halloumi", "haloumi"),
    ("perrier", "perier"),
    ("manakish", "mana2ish"),
    ("kaizer", "kaiser"),
    ("marko2", "markouk"),
    ("zaatar", "za3tar"),
    ("chicken", "chiken"),
    ("sandwich", "sandwhich"),
    ("tabbouleh", "tabouli"),
    ("nescafe", "Nescafé"),
]

# Different words that look alike.
DIFFERENT_WORDS = [
    ("water", "terea"),
    ("water", "wafer"),
    ("argeele", "apple"),
    ("apples", "argileh"),
    ("shisha", "argileh"),  # the same thing, but not a spelling of it: by spelling it is never found
    ("perrier", "pepsi"),
    ("badoit", "perrier"),
    ("chicken", "kitchen"),
    ("salad", "salt"),
    ("tobacco", "tabbouleh"),
    ("spinneys", "spaghetti"),
    ("sugar", "super"),
    ("lemon", "melon"),
    ("house", "mouse"),
    ("coffee", "toffee"),
    ("pasta", "pastry"),
    ("bottle", "battle"),
    ("lettuce", "letters"),
]


@pytest.mark.parametrize(("typed", "written"), SAME_WORD)
def test_spellings_of_one_word_are_close(typed, written):
    assert score(typed, [written]) >= CLOSE


@pytest.mark.parametrize(("typed", "written"), DIFFERENT_WORDS)
def test_different_words_are_not_close(typed, written):
    assert score(typed, [written]) < CLOSE


def test_a_word_is_found_inside_a_longer_spelling():
    # Her argileh line: printed in Arabic, saved in Latin letters as well.
    assert is_close("argeele", ["argileh two apples", "tfe7tein argile"])
    assert score("argeele", ["tfe7tein argile"]) > score("argeele", ["argileh two apples"]) - 0.1


def test_words_in_another_order_are_the_same():
    assert score("pepsi diet", ["diet pepsi"]) == 1.0
    assert is_close("pepsi dite", ["diet pepsi"])


def test_a_short_word_is_only_found_as_typed():
    assert MIN_FUZZY_LENGTH == 5
    assert score("rice", ["price"]) == 0.0
    assert score("tea", ["iced tea"]) == 1.0  # as typed, a whole word of the name
    assert score("tee", ["iced tea"]) == 0.0
    assert score("rim", ["rim sparkling"]) == 1.0


def test_part_of_a_word_is_not_the_word():
    assert score("water", ["water heater"]) == 1.0
    assert score("wat", ["water"]) == 0.0


def test_nothing_to_compare():
    assert score("", ["argileh"]) == 0.0
    assert score("argeele", []) == 0.0
    assert score("argeele", ["", "تفاحتين"]) == 0.0  # Arabic letters are not compared by spelling
    assert fold("  Diet-PEPSI  ") == "diet pepsi"
