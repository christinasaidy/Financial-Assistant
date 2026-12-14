"""Reading the model's replies and checking the numbers in its answers. Decisions and examples approved by the user
on 2026-11-03; do not change an expected value to make a test pass."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from app.domain.assistant import answer as answers
from app.domain.assistant.answer import ReplyForm, check_numbers, read_reply
from app.domain.assistant.errors import UnusableReply

# --- The four reply forms ---


@pytest.mark.parametrize(
    ("raw", "form", "text"),
    [
        ("SELECT SUM(total) FROM receipts", ReplyForm.SQL, "SELECT SUM(total) FROM receipts"),
        ("  select 1  \n", ReplyForm.SQL, "select 1"),
        ("```sql\nSELECT 1\n```", ReplyForm.SQL, "SELECT 1"),
        ("```\nSELECT 1\n```", ReplyForm.SQL, "SELECT 1"),
        ("WITH t AS (SELECT 1) SELECT * FROM t", ReplyForm.SQL, "WITH t AS (SELECT 1) SELECT * FROM t"),
        ("CLARIFY: Did you mean laban?", ReplyForm.CLARIFY, "Did you mean laban?"),
        ("clarify:   The last what?", ReplyForm.CLARIFY, "The last what?"),
        ("UNSUPPORTED", ReplyForm.UNSUPPORTED, ""),
        ("Unsupported.", ReplyForm.UNSUPPORTED, ""),
        ("REPLY: Hi! Ask me about your spending.", ReplyForm.REPLY, "Hi! Ask me about your spending."),
    ],
)
def test_the_four_forms_are_read(raw, form, text):
    assert read_reply(raw) == answers.ModelReply(form, text)


@pytest.mark.parametrize(
    "raw",
    [None, "", "   ", "You spent $8.00", "Sure! SELECT 1", "CLARIFY:", "REPLY:   ", "UNSUPPORTED because budgets"],
)
def test_anything_else_cannot_be_used(raw):
    with pytest.raises(UnusableReply):
        read_reply(raw)


# --- Numbers: only standalone numbers are checked (round 3, Q2) ---


def test_standalone_numbers_are_found_with_separators_and_decimals():
    assert answers.numbers_in("$13.50 and 1,450,000 LBP, about $29.70 in total.") == [
        Decimal("13.50"), Decimal("1450000"), Decimal("29.70"),
    ]  # fmt: skip


def test_digits_inside_arabizi_words_are_letters_not_numbers():
    assert answers.numbers_in("Dafa3et $3.75 3al laban hal sha3er, 2addesh ma7al") == [Decimal("3.75")]


def test_e8_arabizi_answer_passes_and_a_wrong_amount_does_not():
    allowed = [Decimal("3.75"), Decimal("3.75")]
    check_numbers("Dafa3et $3.75 3al laban hal shahr.", allowed, "the result")
    with pytest.raises(UnusableReply, match="3.80"):
        check_numbers("Dafa3et $3.80 3al laban hal shahr.", allowed, "the result")


def test_rounding_to_the_places_written_matches():
    allowed = [Decimal("16.2011173184"), Decimal("1000.000")]
    check_numbers("about $16.20, or about $16, for 1000 g", allowed, "the result")


def test_e2_combined_total_comes_from_the_usd_column_total():
    columns = ["currency", "total_spent", "total_spent_usd"]
    rows = [("USD", Decimal("13.50"), Decimal("13.50")), ("LBP", Decimal("1450000"), Decimal("16.2011173184"))]
    totals = answers.column_totals(columns, rows)
    allowed = [*answers.result_numbers(rows), *totals.values()]
    check_numbers(
        "Last month you spent $13.50 and 1,450,000 LBP on Groceries, about $29.70 in total.", allowed, "the result"
    )
    with pytest.raises(UnusableReply, match="29.71"):  # E19: a wrong rounding is caught
        check_numbers("You spent $13.50 and 1,450,000 LBP, about $29.71 in total.", allowed, "the result")


def test_column_totals_need_two_rows_and_skip_text_and_dates():
    rows = [("USD", Decimal("1.25"), date(2026, 11, 1)), ("LBP", 3, date(2026, 10, 25))]
    assert answers.column_totals(["currency", "amount", "day"], rows) == {"amount": Decimal("4.25")}
    assert answers.column_totals(["amount"], [(Decimal("8.00"),)]) == {}


# Two periods (2026-12-08, her chat: "aday fara2 masrufe bi hal shaher aan l shaher el madi" answered "bel majmou3
# ya3ne ta2riban $437.36", the two months added). Her rows of 7 December 2026, at 20:13.
TWO_MONTHS = (["month", "currency", "total_spent", "total_spent_usd"],
              [(datetime(2026, 11, 1), "LBP", Decimal("9276000.00"), Decimal("103.6424581005586592")),
               (datetime(2026, 11, 1), "USD", Decimal("172.57"), Decimal("172.57")),
               (datetime(2026, 12, 1), "LBP", Decimal("10500094.00"), Decimal("117.3194860335195530")),
               (datetime(2026, 12, 1), "USD", Decimal("43.83"), Decimal("43.83"))])  # fmt: skip


def test_two_periods_get_each_total_and_the_difference_never_the_sum():
    totals = answers.column_totals(*TWO_MONTHS)
    assert totals == {
        "total_spent_usd (November 2026)": Decimal("276.2124581005586592"),
        "total_spent_usd (December 2026)": Decimal("161.1494860335195530"),
        "total_spent_usd (difference between November 2026 and December 2026)": Decimal("115.0629720670391062"),
    }
    assert all(answers.is_usd_total(name) for name in totals)  # all shown to the answer step
    allowed = [*answers.result_numbers(TWO_MONTHS[1]), *totals.values()]
    check_numbers("Hal shaher ≈ $161.15, w el shaher el madi ≈ $276.21: sarafte a2al b ta2riban $115.06.", allowed,
                  "the result")  # fmt: skip
    with pytest.raises(UnusableReply, match="437.36"):
        check_numbers("bel majmou3 ya3ne ta2riban $437.36", allowed, "the result")


def test_a_month_by_month_list_gets_no_total_across_months():
    columns = ["month", "total_spent_usd"]
    rows = [(datetime(2026, 1, 1), Decimal("316.61")), (datetime(2026, 2, 1), Decimal("301.67")),
            (datetime(2026, 3, 1), Decimal("528.36"))]  # fmt: skip
    assert answers.column_totals(columns, rows) == {}
    weeks = [("2026-11-23T00:00:00+02:00", Decimal(10)), ("2026-11-30T00:00:00+02:00", Decimal(4))]
    assert answers.column_totals(["week", "total_spent_usd"], weeks) == {
        "total_spent_usd (difference between the week of 23 November 2026 and the week of 30 November 2026)": Decimal(6)}


def test_a_period_column_is_found_by_its_timestamps_whatever_its_name():  # not a list of names (2026-12-08)
    renamed = (["period", *TWO_MONTHS[0][1:]], TWO_MONTHS[1])
    assert answers.column_totals(*renamed) == answers.column_totals(*TWO_MONTHS)
    years = [(datetime(2025, 1, 1), Decimal(100)), (datetime(2026, 1, 1), Decimal(40))]
    assert answers.column_totals(["y", "total_spent_usd"], years) == {
        "total_spent_usd (difference between 2025 and 2026)": Decimal(60)}


def test_a_list_of_plain_dates_is_still_totalled():  # receipt_date is a date, never a period split
    columns = ["receipt_date", "item_name", "currency", "line_total_usd"]
    rows = [(date(2026, 11, 1), "laban", "USD", Decimal("3.50")), (date(2026, 12, 1), "bread", "USD", Decimal("1.25"))]
    assert answers.column_totals(columns, rows) == {"line_total_usd": Decimal("4.75")}


# Two questions in one query (2026-11-26, "aday sarafet 3al benzine w shu jebet mn Carrefour?"): a `part` column says
# which question each row answers, so each part is totalled on its own and never the two together (on test user T1,
# the mixed $164.08 passed the number check before).
TWO_PARTS = (["part", "item_name", "currency", "amount", "amount_usd"],
             [("fuel", None, "LBP", Decimal("12542000.00"), Decimal("140.1340782122905028")),
              ("Carrefour", "beans", "USD", Decimal("9.90"), Decimal("9.90")),
              ("Carrefour", "butter", "USD", Decimal("4.10"), Decimal("4.10")),
              ("Carrefour", "feta", "USD", Decimal("4.25"), Decimal("4.25"))])  # fmt: skip


def test_two_parts_are_totalled_each_on_its_own():
    totals = answers.column_totals(*TWO_PARTS)
    assert totals == {"amount (Carrefour)": Decimal("18.25"), "amount_usd (Carrefour)": Decimal("18.25")}
    allowed = [*answers.result_numbers(TWO_PARTS[1]), *totals.values()]
    check_numbers("12,542,000 LBP 3al benzine (ta2riban $140.13), w $18.25 3and Carrefour.", allowed, "the result")
    with pytest.raises(UnusableReply, match="158.38"):
        check_numbers("Sarafet $158.38 bel majmou3.", allowed, "the result")


def test_a_total_is_usd_by_its_column_name():
    assert answers.is_usd_total("amount_usd (Carrefour)") and answers.is_usd_total("total_spent_usd")
    assert not answers.is_usd_total("amount (Carrefour)")


def test_dates_in_the_result_allow_their_day_month_and_year():
    allowed = answers.result_numbers([(date(2026, 11, 1), "Spinneys", Decimal("3.75"))])
    check_numbers("You last paid $3.75 at Spinneys on 1 November 2026 (1/11).", allowed, "the result")


def test_numbers_inside_text_cells_are_allowed():
    check_numbers("You bought 7 up twice.", answers.result_numbers([("7 up", 2)]), "the result")


def test_e5_numbers_written_in_the_sql_are_allowed():
    sql = "SELECT ROUND(AVG(unit_price / size_amount * 100), 2) AS average_price_per_100 FROM purchases"
    allowed = [Decimal("0.36"), *answers.numbers_in(sql)]
    check_numbers("Per 100 g of laban you paid on average $0.36.", allowed, "the result")


def test_clarify_and_reply_may_only_repeat_numbers_from_the_question():
    question = "how much did I spend on my top 3 items?"
    check_numbers("Your top 3 items by amount or by count?", answers.numbers_in(question), "the question")
    with pytest.raises(UnusableReply, match="50"):
        check_numbers("Sure! You spent about $50 this week.", answers.numbers_in("hi"), "the question")


# --- Results and fixed messages ---


@pytest.mark.parametrize("rows", [[], [(None,)], [(None, None), (None, None)]])
def test_no_rows_or_only_nulls_means_nothing_matched(rows):
    assert answers.is_empty_result(rows)


def test_a_zero_is_still_an_answer():
    assert not answers.is_empty_result([(Decimal(0),)])


def test_fixed_messages_are_the_approved_texts():
    assert answers.NO_MATCHES == "I couldn't find any confirmed receipts matching that."
    assert answers.UNSUPPORTED == (
        "I can answer questions about your confirmed receipts: what you spent, on what, where and when, "
        "and what you paid for items. For budgets, see the Budgets screen."
    )
    assert answers.FAILURE == "Sorry, I couldn't answer that. Try asking it a different way."
    assert answers.NOT_AVAILABLE == "The assistant isn't available right now."
    assert answers.TABLE_INTRO == "Here are the results:"
    assert answers.review_note(1) == "1 receipt is still waiting for your review and isn't included."
    assert answers.review_note(2) == "2 receipts are still waiting for your review and aren't included."


def test_a_table_is_saved_as_exact_text():
    rows = [(date(2026, 10, 5), "Spinneys", Decimal("16.2011173184"), None, 2)]
    assert answers.as_text(rows) == (("2026-10-05", "Spinneys", "16.2011173184", None, "2"),)


def test_splits_by_period_says_which_results_get_period_totals():  # used to re-render training prompts (E1)
    assert answers.splits_by_period(*TWO_MONTHS)
    assert not answers.splits_by_period(["category", "currency", "total_spent_usd"],
                                        [("Dining", "LBP", Decimal(1)), ("Groceries", "USD", Decimal(2))])  # fmt: skip


def test_prices_and_average_receipts_are_never_added_up():  # 2026-12-10: two shops' prices summed to "10.33"
    prices = (["vendor", "item_name", "purchase_count", "average_price_usd", "more_than_cheapest_usd"],
              [("Spinneys", "shower gel", 1, Decimal("5.03"), Decimal("0.00")),
               ("Bou Khalil", "shower gel", 1, Decimal("5.30"), Decimal("0.27"))])
    assert answers.column_totals(*prices) == {"purchase_count": Decimal("2")}
    receipts = (["currency", "receipts", "average_receipt", "average_receipt_usd"],
                [("LBP", 5, Decimal("859000.00"), Decimal("9.60")), ("USD", 10, Decimal("30.92"), Decimal("30.92"))])
    assert answers.column_totals(*receipts) == {"receipts": Decimal("15")}
    spent = (["currency", "total_spent", "total_spent_usd"],
             [("LBP", Decimal("900000"), Decimal("10.05")), ("USD", Decimal("20.00"), Decimal("20.00"))])
    assert answers.column_totals(*spent)["total_spent_usd"] == Decimal("30.05")  # amounts still add up


def test_a_figure_for_all_the_rows_repeated_on_each_is_never_added_up():  # 2026-12-10: "why so much", 9 lines of 1 receipt
    why = (["item_name", "currency", "line_total", "line_total_usd", "lines_in_all", "receipts_in_all", "spent_usd_in_all"],
           [("chicken sandwich", "LBP", Decimal("2520000"), Decimal("28.16"), 9, 1, Decimal("92.02")),
            ("coffee", "LBP", Decimal("1440000"), Decimal("16.09"), 9, 1, Decimal("92.02"))])
    assert answers.column_totals(*why) == {"line_total": Decimal("3960000"), "line_total_usd": Decimal("44.25")}
    assert answers.adds_up("spent_usd_in_all (Carrefour)") is False and answers.adds_up("in_all_shops") is True
