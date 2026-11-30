"""Specific names, kinds and search words on scanned lines (2026-11-30, Christina's decision): an argileh keeps its
own name and is found from "argeele", while "tobacco" groups it with a Terea pack. Fixtures from her two receipts:
New Foodies (TEREA Oasis) and Atyab Farooj (printed in Arabic, 29 Nov 2026)."""

from decimal import Decimal

from app.domain.receipts.extraction import ExtractedLine, ExtractedReceipt, to_draft_lines
from app.domain.receipts.normalization import normalize_kind, normalize_search_words
from app.infrastructure.extraction.parsing import parse_extraction

ARGILEH = "\u062a\u0641\u0627\u062d\u062a\u064a\u0646 \u0627\u0631\u063a\u064a\u0644\u0629"  # as printed
PERRIER = "\u0628\u064a\u0631\u064a\u064a\u0647"


def test_search_words_keep_latin_letters_and_arabizi_digits_only():
    words = normalize_search_words(["Argileh", " argeele ", "argileh", ARGILEH, "7ashishe", "", "  ", "shisha!"])
    assert words == ("argileh", "argeele", "7ashishe")  # repeats, Arabic letters, blanks and symbols dropped
    assert normalize_search_words(None) == ()
    assert len(normalize_search_words([f"word{i}" for i in range(20)])) == 10
    assert normalize_search_words(["x" * 41]) == ()


def test_a_kind_is_tidied_like_a_name():
    assert normalize_kind("  Sparkling  Water ") == "sparkling water"
    assert normalize_kind("Soda 330ml") == "soda"
    assert normalize_kind(" ") is None


def test_the_reader_answers_with_name_kind_and_search_words():
    answer = {"is_receipt": True, "lines": [
        {"description": ARGILEH, "name": "argileh two apples", "kind": "tobacco",
         "search_words": ["argileh", "argile", "argeele", "hookah", "shisha"], "line_total": 900000},
        {"description": "TEREA Oasis", "normalized_name": "terea", "brand": "terea", "line_total": 3.02},
    ]}  # fmt: skip
    argileh, terea = parse_extraction(answer).lines
    assert (argileh.normalized_name, argileh.kind) == ("argileh two apples", "tobacco")
    assert argileh.search_words == ("argileh", "argile", "argeele", "hookah", "shisha")
    assert (terea.normalized_name, terea.kind, terea.search_words) == ("terea", None, ())  # an older answer still reads


def test_draft_lines_keep_the_kind_and_search_words():
    extracted = ExtractedReceipt(lines=(
        ExtractedLine(ARGILEH, Decimal(900000), normalized_name="argileh two apples", kind="Tobacco",
                      search_words=("Argileh", "argeele")),
        ExtractedLine(PERRIER, Decimal(270000), normalized_name="perrier", kind="sparkling water", brand="perrier"),
    ))  # fmt: skip
    argileh, perrier = to_draft_lines(extracted, category_history={}, category_ids_by_name={})
    assert (argileh.normalized_name, argileh.kind, argileh.search_words) == ("argileh two apples", "tobacco", ("argileh", "argeele"))
    assert (perrier.normalized_name, perrier.kind, perrier.brand) == ("perrier", "sparkling water", "perrier")


def test_category_memory_falls_back_to_the_kind():
    # The user filed diet pepsi under Dining (2); a 7up she never bought before is a soda too.
    extracted = ExtractedReceipt(lines=(
        ExtractedLine("\u0633\u0641\u0646 \u0627\u0628 \u062f\u0627\u064a\u062a", Decimal(113000), normalized_name="diet 7up", kind="soda"),
        ExtractedLine("UNKNOWN", Decimal(1), normalized_name="mystery", kind="thing", category="Groceries"),
    ))  # fmt: skip
    seven_up, mystery = to_draft_lines(extracted, category_history={"soda": [2]}, category_ids_by_name={"groceries": 1})
    assert seven_up.category_id == 2  # from the kind
    assert mystery.category_id == 1  # no history at all: the reader's own suggestion
    by_name = to_draft_lines(extracted, category_history={"7up diet": [5], "soda": [2]}, category_ids_by_name={})
    assert by_name[0].category_id == 5  # the name's own history wins over the kind's
