"""The ft12 gap batch: a brand named alone is filtered on the brand only (her ruling of 2026-11-29), in every price
builder; the expected SQL is the 25 fixed training lines' own (audit_sql_fixes A24), written out by hand. She
reviewed the batch on 2026-12-10 (both review files).

ft10_chats rebinds functions of ft6_chats when it is imported, so the batch is imported inside conftest's ft6_restored
(see test_ft11_rules)."""

import importlib

import pytest

from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w

@pytest.fixture(scope="module")
def g(ft6_restored):
    yield importlib.import_module("research.dataset.ft12_gaps")


def _final(g, ident):
    chat = next(chat for chat in g.read_drafts() if chat.id == ident)
    return c.build_gold(chat.final, chat.user)


P = "COALESCE(unit_price, line_total / quantity)"


def test_a_brand_alone_compares_two_shops_per_item_and_size(g):
    # g-b62, user 26: Nivea is a moisturizer and a shower gel (her decision of 2026-12-10: each item apart, no ask-back)
    assert _final(g, "g-b62") == (  # and in dollars, so the lira and the dollar shop compare (her decision, 12-10)
        "SELECT vendor, item_name, size_amount, size_unit, COUNT(*) AS purchase_count, ROUND(AVG(line_total_usd / "
        "quantity), 2) AS average_price_usd FROM purchases WHERE brand = 'nivea' AND vendor IN ('Bou Khalil', "
        "'Spinneys') GROUP BY vendor, item_name, size_amount, size_unit ORDER BY item_name, average_price_usd, vendor")
    # the item said too keeps both filters and its own measure, as before
    rules = importlib.import_module("research.dataset.ft11_rules")
    assert "item_name = 'chocolate'" in rules.b_twoshops("chocolate@milka>Happy,Rizk Market", "", "", w.user_data(16))


def test_a_brand_alone_price_history_and_last_price_show_the_item(g):
    assert _final(g, "g-b64") == (  # Dolly, user 25: rice and tuna
        f"SELECT receipt_date, vendor, item_name, currency, {P} AS price, size_amount, size_unit FROM purchases WHERE "
        "brand = 'dolly' AND currency = (SELECT currency FROM purchases WHERE brand = 'dolly' ORDER BY receipt_date "
        "DESC, receipt_id DESC LIMIT 1) ORDER BY receipt_date")
    assert _final(g, "g-b67") == (  # President, user 27: cheese and feta
        f"SELECT receipt_date, vendor, item_name, currency, {P} AS price, size_amount, size_unit FROM purchases WHERE "
        "brand = 'president' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def test_an_item_said_with_its_brand_keeps_both_filters_in_any_builder(g):
    # "shefle se3r pasta barilla" (her g-b58 edit of 2026-12-10): the latest price, of that item of that brand
    assert w.b_latest("pasta@barilla", "", "", w.user_data(19)) == (
        "SELECT receipt_date, vendor, currency, COALESCE(unit_price, line_total / quantity) AS price, size_amount, "
        "size_unit FROM purchases WHERE item_name = 'pasta' AND brand = 'barilla' "
        "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    with pytest.raises(w.DraftError, match="never bought rice of the brand barilla"):
        w._item_filter("rice@barilla", w.user_data(19))


def test_a_brand_the_user_never_bought_is_refused_and_one_of_two_sizes_is_priced_per_item(g):
    with pytest.raises(w.DraftError, match="no item of the brand"):
        w._item_filter("#ajax", w.user_data(41))
    assert w._unit("#candia", w.user_data(2)) is None  # Candia: labneh (g) and milk (ml), each priced apart
    with pytest.raises(w.DraftError, match="more than one size unit"):  # two items named: still one unit or refused
        w._unit("labneh,milk", w.user_data(2))


def test_the_biggest_receipt_with_a_category_in_it(g):
    # the period filters the receipts, the subquery only the category: with the period inside the subquery the app's
    # statement timeout cancelled the query every time (g-r01, 2026-12-10)
    assert g.b_biggestcat("Groceries", w.PERIODS["tm"], "", w.user_data(4)) == (
        "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE " + w.PERIODS["tm"] + " AND "
        "receipt_id IN (SELECT receipt_id FROM category_spending WHERE category = 'Groceries') "
        "ORDER BY total_usd DESC LIMIT 1")


def test_the_reviewed_list_holds_every_chat_she_reviewed(g, tmp_path, monkeypatch):
    chats = g.read_drafts()
    assert len(chats) == 473  # her two review files (433), and 40 two-item brands
    # changed requirement: she reviewed the 40 two-item brands too (ft12_brand_items_review_v2.md, 2026-12-10)
    assert g.write_reviewed(chats, tmp_path / "reviewed.json") == 473
    monkeypatch.setattr(g, "UNREVIEWED", ("g-b308",))
    assert g.write_reviewed(chats, tmp_path / "reviewed.json") == 472  # a chat still waiting stays out
    monkeypatch.setattr(g, "REVIEWED_BY_HER", False)
    with pytest.raises(c.DraftError, match="waits for her review"):
        g.write_reviewed(chats, tmp_path / "reviewed.json")


def test_the_answer_items_are_brand_alone_price_questions_split_by_how_many_items_the_brand_covers(g):
    answers = importlib.import_module("research.dataset.ft12_answers")
    chats = {chat.id: chat for chat in g.read_drafts()}
    assert len(answers.ITEMS) == len(set(answers.ITEMS)) == 76
    for ident in answers.ITEMS:
        chat = chats[ident]
        kind, arg = chat.final.gold.split(";")[:2]
        assert kind in ("twoshops", "everyshop", "shopdiff", "history", "latest", "yearprice") and arg.startswith("#")
        sql = c.build_gold(chat.final, chat.user)
        assert "item_name" in sql and "item_name =" not in sql, ident  # each item shown apart, none filtered
        brand = arg[1:].split(">")[0]
        count = len(w._brand_items(brand, w.user_data(chat.user)))
        assert (count > 1) == (ident in answers.TWO_ITEMS), (ident, brand, count)  # TWO_ITEMS: two or more
