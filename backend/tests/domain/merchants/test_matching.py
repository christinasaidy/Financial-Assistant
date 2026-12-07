"""Which catalogue merchant a shop is, for its logo (D078)."""

import pytest

from app.domain.merchants.catalog import MERCHANTS
from app.domain.merchants.matching import EVERYDAY_WORDS, merchant_for


def test_the_catalogue_has_each_merchant_once():
    assert len(MERCHANTS) == len(set(MERCHANTS)) == 248


@pytest.mark.parametrize(
    ("shop", "merchant"),
    [
        ("SPINNEYS ACHRAFIEH", "Spinneys Lebanon"),  # "Lebanon" dropped, then the first word
        ("Zaatar W Zeit - Hamra", "Zaatar w Zeit"),
        ("McDonalds Dbayeh", "McDonald's"),  # the apostrophe does not matter
        ("Em Sherif Cafe", "Em Sherif Café"),  # accents do not matter, and the longest name wins
        ("Em Sherif", "Em Sherif"),
        ("Pull and Bear", "Pull&Bear"),  # & is "and"
        ("H&M ABC Verdun", "H&M"),
        ("Disney Plus", "Disney+"),  # + is "plus"
        ("Uber Eats", "Uber Eats"),
        ("UBER", "Uber"),
        ("Sandwich W Noss Achrafieh", "Sandwich W Noss"),
        ("ALFA", "Alfa Lebanon"),
        ("Happy", "Happy"),  # an everyday word, but the whole name
        ("Subway Hamra", "Subway"),
        ("Claude Max", "Claude"),  # her case: a plan after the name
        ("Jnah - Dunkin", "Dunkin'"),  # her case: the place first
        ("Hamra | Zara", "Zara"),
        ("Dunkin Donuts", "Dunkin'"),
        ("Atyab Farooj Achrafieh", "Atyab Farooj"),
        ("Carrefour City Center", "Carrefour"),
        ("Mango ABC", "Mango"),
        ("Zoom Pro", "Zoom"),
    ],
)
def test_a_shop_finds_its_merchant(shop, merchant):
    assert merchant_for(shop) == merchant


@pytest.mark.parametrize(
    "shop",
    ["Happy Burger", "Mounir Grill House", "Barbar Hamra", "Hamra - Happy Burger", "Coca-Cola Zero", "Cafe Babel Tower", "Abou Rami", "Generator (ishtirak)", "Charcutier Aoun", "", None],
)
def test_a_shop_not_in_the_catalogue_keeps_its_initials(shop):
    assert merchant_for(shop) is None


def test_everyday_words_are_one_word_catalogue_names():
    names = {name.lower() for name in MERCHANTS}
    assert EVERYDAY_WORDS <= names
