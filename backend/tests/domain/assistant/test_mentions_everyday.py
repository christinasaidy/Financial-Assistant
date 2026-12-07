"""Everyday words never name an item, shop or category loosely (2026-11-30: the sentences the matcher got wrong in the
fine-tune 6 gap-word run). Uses the packaged word table and everyday-word asset."""

import json
from pathlib import Path

import pytest

from app.domain.assistant import mentions
from app.domain.assistant.mentions import Mentions, Typed, WordTable

ASSETS = Path(mentions.__file__).resolve().parents[2] / "assistant_assets" / "names"
TABLE = WordTable.from_dict(json.loads((ASSETS / "word_table.json").read_text(encoding="utf-8")))
MENTIONS = Mentions(TABLE)
CATEGORIES = sorted({*TABLE.categories, "Groceries", "Shopping", "Dining", "Health", "Transport"})


def named(question: str) -> dict[str, list[str]]:
    typed = Typed.of([question])
    return {"items": [i for i in TABLE.items if MENTIONS.item(i, typed)],
            "categories": [c for c in CATEGORIES if MENTIONS.category(c, typed)],
            "shops": [s for s in TABLE.shops if MENTIONS.vendor(s, typed)]}  # fmt: skip


def test_shouf_reads_zucchini_only():
    found = named("Shouf shu li dafa3to 3l kusa")
    assert found["items"] == ["zucchini"]
    assert MENTIONS.typed_loose_words(Typed.of(["Shouf shu li dafa3to 3l kusa"])) == []


def test_lay_the_question_word_is_not_lays():
    assert named("lay badi aref") == {"items": [], "categories": [], "shops": []}
    assert named("aday sarafet 3al lays")["items"] == ["chips"]  # the brand is still found


@pytest.mark.parametrize("question", ["adde sarafet el osbou3 el madi", "el sene el madiye"])
def test_last_week_and_last_year_name_no_category(question):
    assert named(question)["categories"] == []


def test_the_groceries_word_with_its_hamza_is_still_groceries():
    assert named("ma2adi")["categories"] == ["Groceries"]


def test_fatra_names_no_category_and_no_pastry():
    typed = Typed.of(["men fatra"])
    assert named("men fatra") == {"items": [], "categories": [], "shops": []}
    assert MENTIONS.typed_loose_words(typed) == []


def test_saturday_names_no_category():
    assert named("el sabet li ata2")["categories"] == []


def test_wafer_masare_is_not_nuts():
    # "masare" (money) names nothing. "wafer" (save) reads as the snack wafers since batch 5 joined the table
    # (2026-12-02): the same word as the English snack, and it only lets a query on wafers pass, it never sends one back.
    assert named("masare")["items"] == []
    assert named("wafer masare")["items"] == ["wafers"]
    assert MENTIONS.typed_kinds(Typed.of(["wafer masare"])) == []


def test_more_than_that_is_no_shop():
    assert named("more than that") == {"items": [], "categories": [], "shops": []}


def test_halewe_is_sweets_and_not_milk():
    assert named("7alewe")["items"] == ["sweets"]


def test_mahalet_is_not_hookah_tobacco():
    assert "ma3assal" not in named("mahalet el tyeb")["items"]


def test_an_item_word_that_is_in_the_table_still_matches_exactly():
    assert "milk" in named("aday sarafet 3al 7aleeb")["items"]


def test_the_asset_is_made_of_plain_words_and_never_holds_a_table_spelling():
    data = json.loads((ASSETS / "everyday_words.json").read_text(encoding="utf-8"))
    assert data["words"] == sorted(data["words"])
    table_words = {mentions.words_of(s)[0] for s in TABLE.item_words() if len(mentions.words_of(s)) == 1}
    assert not table_words & set(data["words"])
    assert "madi" in data["hamza_only"] and "madi" not in data["words"]


@pytest.mark.parametrize("word", ["khasem", "khasm", "5asem", "takhfid", "daribe"])
def test_discount_and_tax_words_name_the_tax_category(word):
    found = named(f"aday {word} hal shaher")
    assert found["categories"] == ["Tax, discounts & rounding"] and found["items"] == []


def test_a_table_spelling_is_never_read_as_a_neighbour():
    assert named("khasem")["items"] == [] and MENTIONS.typed_loose_words(Typed.of(["khasem"])) == []


def test_while_is_no_whole_chicken():
    assert named("while i was out")["items"] == []
