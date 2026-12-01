"""Finding a name in what the user typed (check 1, approved 2026-11-25). The examples are the ones she approved for
the checks (Phase A) and her rulings of 2026-11-25; do not change an expected value to make a test pass."""

import pytest

from app.domain.assistant.mentions import Mentions, Typed, WordTable, same_word, words_of

TABLE = WordTable.from_dict({
    "items": {
        "rice": {"category": "Groceries", "words": ["roz", "rez", "rezz", "riz", "dolly"]},
        "bread": {"category": "Groceries", "words": ["khobez", "khebez"]},
        "lemons": {"category": "Groceries", "words": ["7amod", "laymoun"], "kinds": ["fruits"]},
        "parsley": {"category": "Groceries", "words": ["ba2dounes", "ba2dounis"], "kinds": ["vegetables"]},
        "chewing gum": {"category": "Groceries", "words": ["3elke", "3ilke"]},
        "bleach": {"category": "Household", "kind": "cleaning", "words": ["javel", "clorox"]},
        "dishwashing liquid": {"category": "Household", "kind": "cleaning", "words": ["sabon jale", "dish soap"]},
        "fuel": {"category": "Transport", "words": ["benzine", "benzin"]},
        "tawouk": {"category": "Dining", "words": ["tawouk", "taouk"]},
        "taxi ride": {"category": "Transport", "words": []},
        "generator subscription": {"category": "Utilities", "words": ["moteur", "el moteur"],
                                   "sold_only_at": ["Ishtirak el Hay"]},
        "yogurt": {"category": "Groceries", "words": ["laban", "almarai"]},
    },
    "categories": {"Dining": ["akel barra", "mata3em"], "Rent": ["ajar", "ijar"]},
    "kinds": {"cleaning": ["tandif", "mawed tandif", "cleaning"], "fruits": ["fweke"], "vegetables": ["khodra"]},
    "words": [{"words": ["mazout"], "means": "Diesel", "category": "Transport"},
              {"words": ["akel"], "means": "Food", "category": "Dining", "doubtful": "food: Dining or Groceries?"}],
    "shops": {"Total": {"kind": "fuel", "category": "Transport", "words": []},
              "Malak el Tawouk": {"kind": "fast_food", "category": "Dining", "words": ["malak"]}},
    "shop_kinds": {"fuel": ["station"], "pharmacy": ["saydaliye", "saydaliyet", "pharmacies"]},
})  # fmt: skip
MENTIONS = Mentions(TABLE)


def typed(*texts: str) -> Typed:
    return Typed.of(texts)


@pytest.mark.parametrize("text, plain", [
    ("Aday sarafet 3al ROZZ?", ("aday", "sarafet", "al", "roz")),  # 3 -> a, doubled letters once
    ("ba2dounes", ("badounes",)),
    ("Café 7amod", ("cafe", "hamod")),
    ("2 kilo", ("2", "kilo")),  # a number stays a number
])  # fmt: skip
def test_words_are_compared_plainly(text, plain):
    assert words_of(text) == plain


@pytest.mark.parametrize("word, spelling", [
    ("lroz", "roz"), ("elroz", "roz"), ("bel7amod", "7amod"), ("eggs", "egg"), ("tomatoes", "tomato"),
    ("la7meh", "la7me"), ("3elak", "3elke"), ("zeitoun", "zaytoun"),
])  # fmt: skip
def test_spelling_variants_match(word, spelling):
    assert same_word(words_of(word)[0], words_of(spelling)[0])


@pytest.mark.parametrize("word, spelling", [
    ("shaher", "sha7en"),  # the month is never a loose match ("sha7en" is a charger)
    ("bara", "bira"),  # two consonants alone are not enough in a short word
    ("marra", "almarai"),  # only the user's words lose a glued "al"
    ("sho", "shoes"),
])  # fmt: skip
def test_different_words_do_not_match(word, spelling):
    assert not same_word(words_of(word)[0], words_of(spelling)[0])


@pytest.mark.parametrize("item, question", [
    ("rice", "aday sarafet 3al roz hal shaher?"),
    ("rice", "how much did I spend on rice?"),
    ("chewing gum", "kel hal 3elak li bechteriya"),  # her spelling (2026-11-25), vowels vary
    ("bleach", "adde kallefetne el Clorox"),  # brand -> item
])  # fmt: skip
def test_an_item_the_user_wrote_is_found(item, question):
    assert MENTIONS.item(item, typed(question)) == "name"


@pytest.mark.parametrize("item, question", [
    ("bread", "wayn a3red el roz, Spinneys aw Carrefour?"),
    ("dishwashing liquid", "adde sraft 3al benzine men awal September?"),
    ("yogurt", "kam marra shtarayt pasta?"),  # "almarai" is not "marra"
])  # fmt: skip
def test_an_item_the_user_never_wrote_is_not_found(item, question):
    assert MENTIONS.item(item, typed(question)) is None


def test_one_word_of_a_several_word_name_finds_it():  # "taxi" for "taxi ride"
    assert MENTIONS.item("taxi ride", typed("aday dafa3et 3al taxi?")) == "word:taxi"


def test_a_kind_word_finds_every_item_of_the_kind_by_its_kind():
    assert MENTIONS.item("dishwashing liquid", typed("shu tole3 majmou3 mawed el tandif ekher shaher")) == "cleaning"
    assert MENTIONS.item("lemons", typed("aday dafa3et 3al fweke?")) == "fruits"  # her fruit rows (2026-11-25)
    assert MENTIONS.item("parsley", typed("aday dafa3et 3al fweke?")) is None  # a vegetable is not a fruit


def test_a_bought_item_takes_its_category_from_the_receipts():  # receipts first (her decision, 2026-11-25)
    bought = {"bread": "Dining", "nido": "Groceries"}
    assert MENTIONS.category("Dining", typed("aday dafa3et 3al khobez?"), bought)
    assert not MENTIONS.category("Groceries", typed("aday dafa3et 3al khobez?"), bought)
    assert MENTIONS.category("Groceries", typed("aday dafa3et 3al nido?"), bought)  # an item the table never knew
    assert MENTIONS.category("Groceries", typed("aday dafa3et 3al khobez?"))  # never bought: the table's category


def test_earlier_questions_count_as_typed():
    assert MENTIONS.item("parsley", typed("w kam mara?", "aday jebet ba2dounes?")) == "name"


@pytest.mark.parametrize("category, question, found", [
    ("Dining", "adde sraft 3al akel bara bel shaher el ablo?", True),  # her category words, doubled letter
    ("Transport", "adde sraft 3al benzine men awal September?", True),  # benzine -> fuel -> Transport
    ("Transport", "aday dafa3et 3al mazout?", True),  # a row of her list that names no item
    ("Rent", "aday dafa3et ijar ekher shaher?", True),  # her spelling (2026-11-25)
    ("Dining", "aday dafa3et 3al akel?", False),  # a doubtful row is not used
    ("Transport", "aday dafa3et 3al roz?", False),
])  # fmt: skip
def test_a_category_is_found_by_its_words_and_its_items(category, question, found):
    assert MENTIONS.category(category, typed(question)) is found


@pytest.mark.parametrize("vendor, question, found", [
    ("Total", "kam mara rehet 3a Total?", True),
    ("Malak el Tawouk", "aday sarafet 3and Malak el Tawouk?", True),
    ("Malak el Tawouk", "aday sarafet aand Tawouk?", True),  # 3and / aand + name is the shop
    ("Malak el Tawouk", "aday sarafet 3al tawouk?", False),  # 3al + item is the item (her ruling, 2026-11-25)
    ("Total", "adde sraft 3al benzine?", False),  # benzine is the item, not the station (her ruling, 2026-11-25)
    ("Total", "aday dafa3et bel station?", True),  # a word for its kind
    ("Ishtirak el Hay", "w adde def3a 3al moteur?", True),  # an item only that shop sells
    ("Pharmacie Mazloum", "aday sarafet bel saydaliye?", True),  # every Pharmacie answers to "saydaliye"
])  # fmt: skip
def test_a_shop_is_found_by_its_name_kind_or_only_item(vendor, question, found):
    assert MENTIONS.vendor(vendor, typed(question)) is found


def test_the_users_words_for_items_are_named_for_hints():
    assert ("roz", "rice") in MENTIONS.typed_items(typed("wayn a3red el roz?"))


def test_doubtful_rows_are_left_out_of_the_table():
    assert [row.means for row in TABLE.words] == ["Diesel"]
