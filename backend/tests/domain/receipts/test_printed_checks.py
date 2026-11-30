"""What the reader says about a line is kept only when the receipt supports it (2026-11-30), from the reader's test on
Christina's Atyab Farooj receipt: it gave the Perrier the brand "badoit" (a different water), named the kaizer line
in 4 words, and wrote no "argeele" for the argileh. Each line now also keeps its Arabic print in Latin letters."""

from decimal import Decimal

from app.domain.receipts.extraction import ExtractedLine, ExtractedReceipt, to_draft_lines
from app.domain.receipts.normalization import normalize_printed_latin, shorten_name
from app.infrastructure.extraction.parsing import parse_extraction

ARGILEH = "تفاحتين ارغيلة"
PERRIER = "بيرييه"
KAIZER = "3 كايزر دجاج + 10 مرقوق دجاج"


def draft(*lines: ExtractedLine):
    return to_draft_lines(ExtractedReceipt(lines=lines), category_history={}, category_ids_by_name={})


def test_a_brand_that_is_not_printed_is_dropped():
    (perrier,) = draft(ExtractedLine(PERRIER, Decimal(270000), normalized_name="perrier", brand="badoit",
                                     search_words=("perrier", "badoit", "sparkling water", "mayy"),
                                     printed_latin="perrier"))  # fmt: skip
    assert perrier.brand is None
    assert perrier.search_words == ("perrier",)  # badoit and mayy are not printed; "sparkling water" is the kind's


def test_a_brand_printed_in_latin_letters_or_in_arabic_is_kept():
    terea, almarai, misspelt = draft(
        ExtractedLine("TEREA Oasis", Decimal("3.02"), normalized_name="terea oasis", brand="terea"),
        ExtractedLine("لبن المراعي", Decimal(2), normalized_name="laban",
                      brand="almarai", printed_latin="laban almara3i"),
        ExtractedLine("SPINEYS WATER 1.5L", Decimal(1), normalized_name="water", brand="spinneys"),
    )  # fmt: skip
    assert (terea.brand, almarai.brand, misspelt.brand) == ("terea", "almarai", "spinneys")


def test_search_words_are_spellings_of_what_is_printed_or_of_the_name():
    (argileh,) = draft(ExtractedLine(ARGILEH, Decimal(900000), normalized_name="argileh two apples", kind="tobacco",
                                     search_words=("argileh", "shisha", "nargileh", "two apples", "argeele"),
                                     printed_latin="tfe7tein argile"))  # fmt: skip
    assert argileh.search_words == ("argileh", "nargileh", "two apples", "argeele")  # shisha is not printed
    assert argileh.printed_latin == "tfe7tein argile"


def test_a_name_of_more_than_three_words_is_shortened():
    (kaizer,) = draft(ExtractedLine(KAIZER, Decimal(1), normalized_name="chicken kaizer and markouk"))
    assert kaizer.normalized_name == "chicken kaizer markouk"
    assert shorten_name("grilled half chicken with garlic") == "grilled half chicken"
    assert shorten_name("diet pepsi") == "diet pepsi"
    assert shorten_name(None) is None


def test_the_latin_form_is_kept_only_for_arabic_print():
    assert normalize_printed_latin("  Tfe7tein ARGILE! ", ARGILEH) == "tfe7tein argile"
    assert normalize_printed_latin("terea oasis", "TEREA Oasis") is None  # Latin print is its own Latin form
    assert normalize_printed_latin("ارغيلة", ARGILEH) is None  # no Latin letters
    assert normalize_printed_latin(None, ARGILEH) is None
    assert len(normalize_printed_latin("a" * 300, ARGILEH)) == 200


def test_the_reader_answers_with_the_latin_form():
    answer = {"is_receipt": True, "lines": [
        {"description": ARGILEH, "printed_latin": "tfe7tein argile", "name": "argileh two apples",
         "line_total": 900000},
    ]}  # fmt: skip
    (line,) = parse_extraction(answer).lines
    assert line.printed_latin == "tfe7tein argile"
