"""Her rule of 2026-12-13 (contained_items.py): asking for an item includes every listed item containing its name."""

import re

from research.dataset import contained_items as ci
from research.dataset.contained_items import contained, reason, widen

ITEMS = ["water", "sparkling water", "tea", "iced tea", "jeans", "bell jeans", "rice", "rice cakes", "t-shirt", "shirt",
         "chicken shawarma", "chicken", "whole chicken", "teapot"]


def test_contained_takes_whole_words_only():
    assert contained("tea", ITEMS) == ["iced tea"]  # not "teapot"
    assert contained("shirt", ITEMS) == ["t-shirt"]  # she ticked shirt + t-shirt: a hyphen breaks words
    assert contained("chicken", ITEMS) == ["chicken shawarma", "whole chicken"]


def test_an_equals_filter_becomes_in_with_the_contained_items():
    sql = "SELECT COUNT(*) FROM purchases WHERE item_name = 'water' AND receipt_date >= '2026-01-01'"
    assert widen(sql, ITEMS) == ("SELECT COUNT(*) FROM purchases WHERE item_name IN ('water', 'sparkling water') "
                                 "AND receipt_date >= '2026-01-01'")


def test_an_in_filter_gains_only_what_is_missing():
    sql = "SELECT * FROM purchases WHERE item_name IN ('jeans', 'tea')"
    assert widen(sql, ITEMS) == "SELECT * FROM purchases WHERE item_name IN ('jeans', 'tea', 'bell jeans', 'iced tea')"


def test_nothing_changes_when_nothing_is_contained():
    sql = "SELECT * FROM purchases WHERE item_name = 'bell jeans'"
    assert widen(sql, ITEMS) == sql


def test_a_comparison_keeps_its_items_apart():
    sql = ("SELECT SUM(CASE WHEN item_name = 'water' THEN line_total END), SUM(CASE WHEN item_name = 'sparkling water' "
           "THEN line_total END) FROM purchases")
    assert reason(sql, ITEMS) is None  # both named: nothing missing
    one_side = "SELECT SUM(CASE WHEN item_name = 'water' THEN line_total END) FROM purchases"
    assert reason(one_side, ITEMS) == "the item is used inside CASE"
    assert widen(one_side, ITEMS) == one_side


def test_an_exclusion_is_not_widened():
    sql = "SELECT * FROM purchases WHERE item_name NOT IN ('water')"
    assert widen(sql, ITEMS) == sql


def test_a_vendor_or_brand_named_like_an_item_is_not_touched():
    sql = "SELECT * FROM purchases WHERE vendor = 'tea' AND brand = 'water'"
    assert widen(sql, ITEMS) == sql


def test_a_longer_item_the_user_named_apart_is_not_added():
    sql = "SELECT SUM(line_total) FROM purchases WHERE item_name = 'biscuits'"
    items = ["biscuits", "digestive biscuits", "water", "sparkling water"]
    assert ci.said_apart(sql, items, "La la 2asde biscuit 3adi mish digestive") == {"digestive biscuits"}
    assert ci.said_apart(sql, items, "adesh sarafet 3al biscuits") == set()  # the asked word alone sets nothing apart


def test_a_different_thing_that_contains_the_name_is_never_added():
    items = ["water", "sparkling water", "water bill", "oil", "olive oil", "engine oil"]
    assert contained("water", items) == ["sparkling water"]  # her tick stays, the bill is another thing
    assert ci.widen("SELECT 1 FROM purchases WHERE item_name = 'oil'", items) == \
        "SELECT 1 FROM purchases WHERE item_name IN ('oil', 'olive oil')"
    for short, longer in ci.DIFFERENT.items():
        assert all(re.search(rf"(?<!\w){re.escape(short)}(?!\w)", b) for b in longer)  # each really contains it
