"""Her own sentences as training lines (research/dataset/her_lines.py, her decision of 2026-12-05): the gold is written
the way the training lines write it."""

from types import SimpleNamespace

from app.domain.assistant.answer import ReplyForm
from research.dataset import her_lines as h
from research.evaluation.questions import Accepted


def question(ident, *accept, reply_text=None):
    return SimpleNamespace(id=ident, accept=accept, reply_text=reply_text)


def test_a_total_gets_the_usd_column_every_training_total_has():
    sql = "SELECT currency, SUM(total) AS total_spent FROM receipts WHERE vendor = 'Carrefour' GROUP BY currency"
    assert h.gold_of(question("C01.1", Accepted(sql=sql))) == (
        "SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts "
        "WHERE vendor = 'Carrefour' GROUP BY currency")
    done = "SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending"
    assert h.gold_of(question("x", Accepted(sql=done))) == done


def test_a_kind_with_one_training_form_takes_it():
    assert h.gold_of(question("B20", Accepted(sql="SELECT MAX(receipt_date) AS last_visit FROM receipts"))) == (
        "SELECT MAX(receipt_date) AS last_time FROM receipts WHERE vendor = 'Sushi Co'")


def test_a_reply_with_no_text_gets_her_approved_one_and_unsupported_stays():
    assert h.gold_of(question("S14c", Accepted(reply=ReplyForm.REPLY))) == "REPLY: Wala yhemmik! Eza fi shi tene ana hon."
    assert h.gold_of(question("B37", Accepted(reply=ReplyForm.CLARIFY))).startswith("CLARIFY: azdak ekher 10 iyem")
    assert h.gold_of(question("y", Accepted(reply=ReplyForm.UNSUPPORTED))) == "UNSUPPORTED"
    assert h.gold_of(question("z", Accepted(reply=ReplyForm.REPLY), reply_text="REPLY: Mnih!")) == "REPLY: Mnih!"
