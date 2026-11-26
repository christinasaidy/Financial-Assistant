"""The refusal's pointer to the right screen (her call, 2026-11-26): adding or scanning a receipt -> the Scan screen,
changing or deleting one -> the Receipts screen, a budget -> the Budgets screen. Her examples first."""

import pytest
from app.domain.assistant import app_messages
from app.domain.assistant.app_messages import ARABIZI, ENGLISH


@pytest.mark.parametrize("asked", [
    "kif fie zid fwetir", "zedle eendak hal fatoura", "7otele hay el fatoura", "badi 7ot fatoura", "badi zid fatoura",
    "badi fawit fatoura", "Kif ba3mel scan la fatoura?", "fini 7ot hal fatoura?", "sajelle 400$ ajar el beit la hal shaher",
])  # fmt: skip
def test_adding_a_receipt_in_arabizi_points_to_scan(asked):
    assert app_messages.unsupported(asked) == f"{ARABIZI.unsupported} {ARABIZI.scan}"


@pytest.mark.parametrize("asked", ["i wanna scan a receipt", "How do I add a receipt?", "can you upload this receipt",
                                   "How do I scan a receipt?", "add my receipt please"])  # fmt: skip
def test_adding_a_receipt_in_english_points_to_scan(asked):
    assert app_messages.unsupported(asked) == f"{ENGLISH.unsupported} {ENGLISH.scan}"


@pytest.mark.parametrize("asked", ["How do I delete a receipt?", "Can I edit a receipt I added by mistake?",
                                   "how do I delete fatoura?", "shil hal fatoura", "ma7e hal fatoura",
                                   "badi ghayyer hal fatoura"])  # fmt: skip
def test_changing_or_deleting_a_receipt_points_to_receipts(asked):
    messages = app_messages.for_question(asked)
    assert app_messages.unsupported(asked) == f"{messages.unsupported} {messages.receipts}"


@pytest.mark.parametrize("asked", [
    "aday 3am yosrof khaye 3al akel?",  # nothing to point to
    "tab zid kanoun el awal kamen",  # "add December to the answer": no receipt named
    "kif tghayar se3r el burger",  # a price change, not a receipt
    "shil el Netflix mn el total",  # leave Netflix out of the total
    "kam fatoura 3ende hal shaher?",  # a receipt named, but nothing added or changed
    "How can I save more on these receipts?",  # saving money (training refusals)
    "What should i buy to save money on this receipt?",
])  # fmt: skip
def test_other_refusals_point_nowhere(asked):
    assert app_messages.unsupported(asked) == app_messages.for_question(asked).unsupported


def test_a_budget_still_points_to_budgets_and_not_to_scan():
    assert app_messages.unsupported("fini zid el budget taba3 el ajar?") == f"{ARABIZI.unsupported} {ARABIZI.budgets}"


def test_the_lines_are_hers():
    assert ARABIZI.scan == "Lal fwatir el jdide, fi safhet el Scan."  # approved 2026-11-26
    assert ENGLISH.scan == "To add a receipt, see the Scan screen."
    assert ENGLISH.receipts == "To change or delete a receipt, see the Receipts screen."
