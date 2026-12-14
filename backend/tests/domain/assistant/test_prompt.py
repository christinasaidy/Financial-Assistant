"""The prompts and the chat history sent with a question. Decisions approved by the user on 2026-11-03; do not
change an expected value to make a test pass."""

import pytest

from datetime import date, datetime, timezone
from decimal import Decimal

from app.domain.assistant.conversation import AnswerDetails, AnswerKind, Attempt, Message, MessageRole, Step
from app.domain.assistant.prompt import (
    GENDER_LINES,
    Exchange,
    Gender,
    UserNames,
    build_answer_prompt,
    build_prompt,
    history_result,
    recent_exchanges,
    repair_prompt,
)

NAMES = UserNames(items=["laban", "water", "water heater"], vendors=["Spinneys", "Carrefour"],
                  categories=["Groceries", "Dining", "Uncategorized", "Tax, discounts & rounding"])  # fmt: skip
_ids = iter(range(1, 10**6))
TODAY = date(2026, 11, 3)


def question(text: str) -> Message:
    return Message(next(_ids), MessageRole.USER, text, datetime(2026, 11, 3, tzinfo=timezone.utc))


def reply(content: str, kind: AnswerKind = AnswerKind.ANSWER, sql: str | None = None) -> Message:
    return Message(next(_ids), MessageRole.ASSISTANT, content, datetime(2026, 11, 3, tzinfo=timezone.utc),
                   AnswerDetails(kind, sql=sql))  # fmt: skip


# --- The SQL step's prompt (round 2, Q6) ---


def test_the_prompt_has_the_views_the_users_names_the_chat_and_the_question_last():
    history = [Exchange("How much did I spend on groceries this month?", "SELECT 1")]
    prompt = build_prompt("and last month?", NAMES, TODAY, history, gender=Gender.NOT_GIVEN)

    for view in ("receipts(receipt_id", "purchases(receipt_id", "category_spending(receipt_id"):
        assert view in prompt
    assert 'The user\'s items: "laban", "water", "water heater"' in prompt
    assert 'The user\'s vendors: "Spinneys", "Carrefour"' in prompt
    assert '"Tax, discounts & rounding"' in prompt
    assert "Question: How much did I spend on groceries this month?\nReply: SELECT 1" in prompt
    assert prompt.endswith("Question: and last month?\nReply:")


def test_the_prompt_gives_the_date_and_weekday_it_was_asked_on():
    """Changed with the user on 2026-11-05 (it used to hold no date): "October" needs the year, so the date and
    weekday are part of the input; relative dates still use CURRENT_DATE."""
    prompt = build_prompt("how much in October?", NAMES, date(2025, 1, 31), gender=Gender.NOT_GIVEN)
    assert "Today: 2025-01-31 (Friday)" in prompt
    assert date.today().isoformat() not in prompt  # the date given, never the computer's clock
    assert "CURRENT_DATE" in prompt
    assert "A month or day named without a year means the most recent one up to today" in prompt


def test_the_prompt_states_the_users_gender_after_the_date():
    """Decided with the user on 2026-11-17 (batch 5): woman, man or not given; the app sends not given until sign-up
    asks for it."""
    lines = {gender: build_prompt("kifak?", NAMES, TODAY, gender=gender).splitlines() for gender in Gender}
    assert "The user is a woman." in lines[Gender.WOMAN]
    assert "The user is a man." in lines[Gender.MAN]
    assert "The user's gender is not given." in lines[Gender.NOT_GIVEN]
    for gender, prompt_lines in lines.items():
        today = prompt_lines.index("Today: 2026-11-03 (Tuesday)")
        assert prompt_lines[today + 1].startswith("The user")
        assert sum(line.startswith(("The user is a", "The user's gender")) for line in prompt_lines) == 1


def test_the_rules_say_a_new_question_replaces_what_it_names_and_keeps_what_it_leaves_out():
    """The prompt line approved by the user on 2026-11-18 (her R6 decision), next to the follow-up rule."""
    prompt = build_prompt("tab w aday saref 3a l akel?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    follow_up = prompt.index("Use earlier questions in the chat to fill in what a follow-up leaves out")
    rule = prompt.index("In a chat, what the new question says replaces the earlier item, shop, period or measure;"
                        " what it leaves out\n  comes from the earlier question.")  # fmt: skip
    assert follow_up < rule < prompt.index("Today:")


def test_a_user_with_no_receipts_gets_empty_lists():
    prompt = build_prompt("hi", UserNames([], [], ["Groceries"]), TODAY, gender=Gender.NOT_GIVEN)
    assert "The user's items: (none yet)" in prompt


def test_the_prompt_lists_the_users_brands_right_after_their_items():  # approved 2026-11-30
    names = UserNames(items=["laban", "water"], vendors=["Spinneys"], categories=["Groceries"],
                      brands=["almarai", "rim"])  # fmt: skip
    lines = build_prompt("hi", names, TODAY, gender=Gender.NOT_GIVEN).split("\n")
    at = lines.index('The user\'s items: "laban", "water"')
    assert lines[at + 1] == 'The user\'s brands: "almarai", "rim"'
    assert lines[at + 2] == 'The user\'s vendors: "Spinneys"'
    assert [line for line in lines if line.startswith("The user's brands")] == [lines[at + 1]]


def test_a_user_with_no_brands_gets_none_yet_and_the_default_is_no_brands():
    assert "The user's brands: (none yet)" in build_prompt("hi", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert UserNames(["a"], ["b"], ["c"]).brands == []


def test_the_prompt_lists_the_users_subscriptions_after_their_categories():  # 2026-12-10: her Claude Max had no receipt
    names = UserNames(items=["laban"], vendors=["Spinneys"], categories=["Groceries"], brands=[],
                      subscriptions=["Claude Max", "Netflix"])  # fmt: skip
    lines = build_prompt("hi", names, TODAY, gender=Gender.NOT_GIVEN).split("\n")
    at = lines.index('The user\'s categories: "Groceries"')
    assert lines[at + 1] == 'The user\'s subscriptions: "Claude Max", "Netflix"'
    assert lines.index(lines[at + 1]) < lines.index("Question: hi")


def test_a_user_with_no_subscriptions_gets_none_yet_and_the_default_is_none():
    assert "The user's subscriptions: (none yet)" in build_prompt("hi", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert UserNames(["a"], ["b"], ["c"]).subscriptions == []


def test_the_brand_rule_says_to_use_a_brand_exactly_as_listed():  # approved 2026-11-30
    prompt = build_prompt("hi", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert ("\n- Filter on brand = '<brand>' only when the user names a brand, using a brand exactly as listed "
            "below.\n") in prompt  # fmt: skip
    assert "names a brand.\n" not in prompt


def test_a_repair_shows_the_reply_that_failed_and_why():
    prompt = build_prompt("water?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    repaired = repair_prompt(prompt, "SELECT 1 FROM purchases WHERE item_name ILIKE '%water%'", "Item names must match")
    assert repaired.startswith(prompt)
    assert "ILIKE '%water%'" in repaired and "Item names must match" in repaired
    assert repaired.endswith("Reply:")


# --- The chat history (round 1, Q9; round 3, Q11) ---


def test_the_sql_is_sent_as_the_model_wrote_it_with_current_date():
    written = "SELECT SUM(total) FROM receipts WHERE receipt_date >= date_trunc('month', CURRENT_DATE)"
    ran = "SELECT SUM(total) FROM receipts WHERE receipt_date >= DATE_TRUNC('MONTH', CAST('2026-11-03' AS DATE))"
    details = AnswerDetails(AnswerKind.ANSWER, sql=ran, attempts=(
        Attempt(Step.SQL, "m", "SELECT 1 FROM receipt_items", "Only the receipts, ... views can be queried"),
        Attempt(Step.SQL, "m", f"```sql\n{written}\n```"),
        Attempt(Step.ANSWER, "m", "You spent $22.00 this month."),
    ))  # fmt: skip
    answer = Message(next(_ids), MessageRole.ASSISTANT, "You spent $22.00 this month.",
                     datetime(2026, 11, 3, tzinfo=timezone.utc), details)  # fmt: skip
    assert recent_exchanges([question("this month?"), answer], 6, 6000) == [Exchange("this month?", written)]


def test_each_exchange_is_the_question_and_the_sql_never_the_numbers_shown():
    messages = [question("groceries this month?"), reply("You spent $8.00.", sql="SELECT 8"), question("and last?")]
    assert recent_exchanges(messages, 6, 6000) == [Exchange("groceries this month?", "SELECT 8")]
    # what was shown is kept for the app's checks only (C1, 2026-11-25), and never goes into the model's prompt
    exchanges = recent_exchanges(messages, 6, 6000)
    assert exchanges[0].shown == "You spent $8.00."
    assert "$8.00" not in build_prompt("and last?", NAMES, TODAY, exchanges, gender=Gender.NOT_GIVEN)


def answered(content: str, sql: str, result: str | None) -> Message:
    return Message(next(_ids), MessageRole.ASSISTANT, content, datetime(2026, 11, 3, tzinfo=timezone.utc),
                   AnswerDetails(AnswerKind.ANSWER, sql=sql, result=result))  # fmt: skip


def test_with_results_each_query_is_followed_by_its_result_and_never_by_the_sentence_shown():  # 2026-12-04
    messages = [question("benzine hal shaher?"), answered("Dafa3et $84.00.", "SELECT 84", "USD | 84.00 | 84.00"),
                question("hi"), reply("Ahla!", AnswerKind.REPLY), question("wow")]  # fmt: skip
    exchanges = recent_exchanges(messages, 6, 6000, with_results=True)
    assert [e.result for e in exchanges] == ["USD | 84.00 | 84.00", ""]
    prompt = build_prompt("wow", NAMES, TODAY, exchanges, gender=Gender.NOT_GIVEN)
    assert ("Question: benzine hal shaher?\nReply: SELECT 84\nResult: USD | 84.00 | 84.00\n"
            "Question: hi\nReply: REPLY: Ahla!\n\nQuestion: wow") in prompt  # fmt: skip
    assert "Dafa3et" not in prompt


def test_results_stay_out_while_the_setting_is_off_and_older_answers_have_none():
    messages = [question("benzine?"), answered("$84.00.", "SELECT 84", "USD | 84.00"), question("w er")]
    assert "Result:" not in build_prompt("w er", NAMES, TODAY, recent_exchanges(messages, 6, 6000),
                                         gender=Gender.NOT_GIVEN)  # fmt: skip
    older = [question("benzine?"), answered("$84.00.", "SELECT 84", None), question("w er")]
    assert recent_exchanges(older, 6, 6000, with_results=True) == [Exchange("benzine?", "SELECT 84")]


def test_the_character_cap_counts_the_results():
    messages = [question("a" * 10), answered("x", "S" * 10, "R" * 50), question("b" * 10),
                answered("y", "T" * 10, "R" * 50), question("c")]  # fmt: skip
    assert len(recent_exchanges(messages, 6, 139, with_results=True)) == 1
    assert len(recent_exchanges(messages, 6, 139)) == 2


def test_a_result_shows_its_first_three_rows_values_as_the_answer_prompt_writes_them():
    assert history_result([("USD", Decimal("84"), Decimal("84.0000"))]) == "USD | 84 | 84"
    assert history_result([("USD", Decimal("16.2011"), None)]) == "USD | 16.20 | null"
    rows = [(date(2026, 11, day), "Spinneys", Decimal("5.50")) for day in range(1, 7)]
    assert history_result(rows) == ("2026-11-01 | Spinneys | 5.50; 2026-11-02 | Spinneys | 5.50; "
                                    "2026-11-03 | Spinneys | 5.50 (and 3 more rows)")  # fmt: skip
    assert history_result([]) == "nothing found"
    long = history_result([("x" * 400,)])
    assert len(long) == 300 and long.endswith("...")


def test_clarify_reply_and_unsupported_are_sent_with_their_prefix_and_failures_are_left_out():
    """Changed requirement, approved by the user on 2026-11-17 (it used to send the bare text): a clarifying question
    or short reply keeps its CLARIFY: / REPLY: prefix, as in training, so the model can tell its own question from
    an answer."""
    messages = [
        question("milk?"), reply("Did you mean laban?", AnswerKind.CLARIFY),
        question("hi"), reply("Hi! Ask me about your spending.", AnswerKind.REPLY),
        question("budget?"), reply("I can answer ...", AnswerKind.UNSUPPORTED),
        question("???"), reply("Sorry, I couldn't answer that.", AnswerKind.ERROR),
    ]  # fmt: skip
    assert recent_exchanges(messages, 6, 6000) == [
        Exchange("milk?", "CLARIFY: Did you mean laban?"),
        Exchange("hi", "REPLY: Hi! Ask me about your spending."),
        Exchange("budget?", "UNSUPPORTED"),
    ]


def test_an_answered_clarify_reaches_the_prompt_as_the_model_wrote_it():
    messages = [question("aday sarafet bi awal el shaher?"), reply("azdik mn emta la emta?", AnswerKind.CLARIFY)]
    prompt = build_prompt("mn 1 la 5 hal shaher", NAMES, TODAY, recent_exchanges(messages, 6, 6000),
                          gender=Gender.WOMAN)  # fmt: skip
    assert ("Question: aday sarafet bi awal el shaher?\nReply: CLARIFY: azdik mn emta la emta?\n\n"
            "Question: mn 1 la 5 hal shaher\nReply:") in prompt  # fmt: skip


def test_a_question_left_without_an_answer_is_skipped():
    messages = [question("lost"), question("groceries?"), reply("$8", sql="SELECT 8"), question("now")]
    assert recent_exchanges(messages, 6, 6000) == [Exchange("groceries?", "SELECT 8")]


def test_at_most_six_exchanges_the_oldest_dropped_first():
    messages = []
    for n in range(8):
        messages += [question(f"q{n}"), reply("x", sql=f"SELECT {n}")]
    kept = recent_exchanges(messages, 6, 6000)
    assert [e.question for e in kept] == ["q2", "q3", "q4", "q5", "q6", "q7"]


def test_the_character_cap_drops_whole_exchanges_oldest_first():
    messages = [question("a" * 50), reply("x", sql="S" * 50), question("b" * 10), reply("x", sql="T" * 10)]
    assert recent_exchanges(messages, 6, 99) == [Exchange("b" * 10, "T" * 10)]
    assert len(recent_exchanges(messages, 6, 120)) == 2


# --- The answer step's prompt ---


def test_the_answer_prompt_shows_amounts_to_the_cent_and_the_usd_total():
    prompt = build_answer_prompt(
        "and last month?",
        ["currency", "total_spent", "total_spent_usd"],
        [("USD", Decimal("13.50"), Decimal("13.50")), ("LBP", Decimal("1450000.00"), Decimal("16.2011173184"))],
        {"total_spent_usd": Decimal("29.7011173184")},
        3,
        False,
        date(2026, 11, 3),
        gender=Gender.NOT_GIVEN,
    )
    assert "Row: LBP | 1450000.00 | 16.20" in prompt  # stored amounts as they are
    assert "Column totals: total_spent_usd = 29.70" in prompt
    assert "Number of receipts used: 3" in prompt
    assert "Today: 2026-11-03" in prompt
    assert "cut off" not in prompt


def test_the_answer_prompt_states_the_users_gender_after_the_date():
    """Decided with the user on 2026-11-17: the gender line in both prompts (batch 5 trains the answer step)."""
    for gender in Gender:
        lines = build_answer_prompt("aday sarafet?", ["total"], [(Decimal("1.00"),)], {}, None, False,
                                    date(2026, 11, 3), gender=gender).splitlines()  # fmt: skip
        today = lines.index("Today: 2026-11-03")
        assert lines[today + 1] == GENDER_LINES[gender] and lines[today + 2] == "Question: aday sarafet?"


def test_year_buckets_are_shown_as_the_year_and_other_dates_as_before():
    """Her app chat of 2026-12-14: "compare last year to this year" with only 2026 receipts returned two 2026 rows
    (LBP, USD), shown as 2026-01-01T00:00:00+02:00; ft17 called one of them "last year". Shown as 2026 it did not."""
    beirut = timezone.utc  # the offset does not matter: midnight on 1 January in the timestamp's own zone
    year_2026, year_2025 = datetime(2026, 1, 1, tzinfo=beirut), datetime(2025, 1, 1, tzinfo=beirut)
    rows = [(year_2026, "LBP", Decimal("23166094.00")), (year_2026, "USD", Decimal("271.38"))]
    prompt = build_answer_prompt("compare last year to this year", ["year", "currency", "total_spent"], rows, {}, 25,
                                 False, date(2026, 12, 14), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert "Row: 2026 | LBP | 23166094.00\nRow: 2026 | USD | 271.38" in prompt
    two_years = build_answer_prompt("?", ["year", "total"], [(year_2025, Decimal("1.00")), (year_2026, Decimal("2.00"))],
                                    {}, None, False, date(2026, 12, 14), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert "Row: 2025 | 1.00\nRow: 2026 | 2.00" in two_years
    # month buckets, a mix of a year and a month, and plain dates stay as the training showed them
    month = datetime(2026, 3, 1, tzinfo=beirut)
    months = build_answer_prompt("?", ["month", "total"], [(year_2026, Decimal("1.00")), (month, Decimal("2.00"))],
                                 {}, None, False, date(2026, 12, 14), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert f"Row: {year_2026.isoformat()} | 1.00\nRow: {month.isoformat()} | 2.00" in months
    days = build_answer_prompt("?", ["receipt_date", "total"], [(date(2026, 1, 1), Decimal("1.00"))], {}, None, False,
                               date(2026, 12, 14), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert "Row: 2026-01-01 | 1.00" in days


def test_small_figures_keep_enough_places_and_a_cut_off_result_is_announced():
    prompt = build_answer_prompt("price per ml?", ["per_ml"], [(Decimal("0.00375"),)] * 3, {}, None, True,
                                 date(2026, 11, 3), gender=Gender.NOT_GIVEN)  # fmt: skip
    assert "Row: 0.0038" in prompt
    assert "only the first 3 rows are shown" in prompt
    assert "Number of receipts used" not in prompt  # unknown (e.g. a UNION): not claimed


def test_the_prompt_states_the_week_and_price_conventions():
    prompt = build_prompt("how much last week?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"Last week" is the previous Monday to Sunday' in prompt  # approved 2026-11-05
    assert "per 100 g or 100 ml (unit price / size_amount * 100)" in prompt  # decision 8, 2026-11-07


def test_the_prompt_states_the_period_and_counting_conventions():  # approved 2026-11-05, after the pilot
    prompt = build_prompt("did I spend more this month or last?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert "return each period as the first day of its month: date_trunc('month', receipt_date) AS month" in prompt
    assert '"how many times", "how often" and "how many visits" count receipts: COUNT(DISTINCT receipt_id)' in prompt
    assert '"How many <items> did I buy" adds up the quantity: SUM(quantity)' in prompt


# --- Periods, sizes and comparisons (approved 2026-11-07, worked examples with today 2027-02-10) ---


def test_the_prompt_states_the_rolling_periods_with_current_date():
    prompt = build_prompt("adde sarafet ekher 7 iyem?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"Today": receipt_date = CURRENT_DATE. "Yesterday": receipt_date = CURRENT_DATE - 1.' in prompt
    assert ("\"This week\" is this Monday to Sunday:\n  receipt_date >= date_trunc('week', CURRENT_DATE) AND "
            "receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'") in prompt  # fmt: skip
    assert '"The last N days" is today and the N-1 days before it; "the last N weeks" is the last N*7 days' in prompt
    assert "receipt_date > CURRENT_DATE - 7 AND receipt_date <= CURRENT_DATE" in prompt
    assert '"The last N months" starts the day after the same date N months ago' in prompt
    assert "receipt_date > CURRENT_DATE - INTERVAL '3 months' AND receipt_date <= CURRENT_DATE" in prompt
    assert "\"Since the start of the year\" is this year so far: receipt_date >= date_trunc('year', CURRENT_DATE)" in prompt


def test_the_prompt_states_the_named_periods_written_out():
    prompt = build_prompt("adde sarafet hal weekend?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"on Monday": the most recent Monday up to today' in prompt
    assert "the weekend (Saturday and Sunday: this one\n  if today is Saturday or Sunday, otherwise the last one)" in prompt
    assert "summer (June to August)" in prompt
    assert ("A range includes its first and\n  last day: \"1 to 15 October\" is receipt_date >= '2026-10-01' AND "
            "receipt_date < '2026-10-16'.") in prompt  # fmt: skip


def test_the_prompt_states_the_arabizi_period_words_and_when_to_ask_back():
    prompt = build_prompt("adde sarafet bi kanoun?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"jem3a" alone is a week ("hal jem3a" this week, "el jem3a li mar2it" last week); "nhar el jem3a" is\n  Friday.' in prompt
    # teshreen like kanoun (her ruling, 2026-11-23: "teshreen has teshreen el awal w teshreen el tene"); the quarter
    # was dropped by her the same day ("very niche time frame and confusing")
    assert ('"Kanoun el awal" is December and "kanoun el tene" January; "teshreen el awal" is October and "teshreen el\n'
            '  tene" November. Reply CLARIFY for "kanoun" or "teshreen" alone, a semester, or "the start of the year" (bi '
            'awal el\n  sene) without "since".') in prompt  # fmt: skip
    assert "(b ekher teshreen el awal)" in prompt and "shaher teshreen)" not in prompt
    assert "quarter" not in prompt


def test_the_prompt_states_the_unit_price_and_size_conventions():
    prompt = build_prompt("kam kilo rez jebt?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert "A unit price is COALESCE(unit_price, line_total / quantity). Per kilo or litre: unit price / size_amount * 1000." in prompt
    assert "per 100 g or 100 ml (unit price / size_amount * 100); per piece for sizes in pcs" in prompt
    assert "by unit price for lines with no size" in prompt
    # Changed requirement, her decision of 2026-12-10: prices compared between shops are in USD, not per currency
    assert "Compare only lines with the same size_unit (or\n  both without a size), in USD (line_total_usd / quantity" in prompt
    assert "SUM(quantity * size_amount) FILTER (WHERE size_unit = 'g') / 1000" in prompt
    assert "a dozen is 12 pieces" in prompt
    assert "COUNT(*) FILTER (WHERE size_amount IS NULL) AS purchases_without_size" in prompt


def test_the_prompt_states_how_to_filter_a_kind_of_product():  # approved 2026-11-07
    prompt = build_prompt("adde sarafet 3al tyeb hal shaher?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert ("- A kind of product that is not one of the user's categories (clothes, electronics, medicine, cleaning "
            "products,\n  snacks): filter item_name IN the user's items of that kind, e.g. item_name IN ('t-shirt', "
            "'socks'). Use\n  category = '<name>' only for one of the user's own categories.") in prompt  # fmt: skip


def test_the_prompt_states_the_batch3_conventions():  # approved 2026-11-15, worked examples with today 2027-02-10
    prompt = build_prompt("3edele kel shi sarafto abel mbere7", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"The day before yesterday": receipt_date = CURRENT_DATE - 2.' in prompt
    assert ('"Since <a weekday>" (and "<weekday> el madi") is the most recent such day before today, never today '
            '(asked\n  on a Tuesday, "since Tuesday" starts last week\'s Tuesday), up to today: '
            "receipt_date >= '<that date>'.\n  \"Since yesterday\": receipt_date >= CURRENT_DATE - 1.") in prompt  # fmt: skip
    assert 'Reply CLARIFY for "lately" (hal fatra) with no period.' in prompt
    assert ("- A kind of shop: restaurants are the vendors of Dining spending, supermarkets of Groceries spending; use\n"
            "  category_spending, e.g. COUNT(DISTINCT receipt_id) ... WHERE category = 'Dining'.") in prompt  # fmt: skip
    # Changed requirement, approved by the user on 2026-11-19 (batch 5): bills and subscriptions are not visits;
    # on 2026-11-23: a bill's rounding line is not a visit either; on 2026-12-05: the Subscriptions category (Duolingo
    # was listed among her "ma7alet") and ride apps are not places, a delivery app is.
    assert ('- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I '
            "spent\n  most at\" adds up money. Bills, subscriptions and rides are not visits: leave out the categories "
            "'Utilities',\n  'Subscriptions' and 'Tax, discounts & rounding' (a bill's rounding line), the user's Netflix, "
            "Shahid, Anghami or\n  Spotify, and their rides, Uber, Bolt or Allo Taxi (a delivery app is a place), e.g. FROM "
            "category_spending WHERE\n  category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND "
            "vendor NOT IN ('Anghami', 'Bolt').") in prompt  # fmt: skip
    assert ('- "List what I bought / spent": the purchases, with receipt_date, vendor, item_name, currency and '
            "line_total, by\n  date.") in prompt  # fmt: skip
    assert ("- The cheapest or priciest shop for an item, with no shops named: compare every shop it was bought at "
            "(the same\n  per-size rules), cheapest first.") in prompt  # fmt: skip
    assert ('- "For the same brand" at two shops: group by brand and vendor, keeping only brands bought at both.'
            in prompt)  # fmt: skip
    # Changed requirement, approved by the user on 2026-11-19 (batch 5): the two purchases are in the same currency
    # (the rule had compared 420,000 LBP with $4.20), and the currency is returned.
    assert ('- A price change ("did the price go up, by how much, in percent"): the latest purchase against the one '
            "before\n  it in the same currency, per kilo or litre when it has a size in g or ml, otherwise by unit price; "
            "return the\n  currency, both prices, their dates and the percent change. \"The average price went down\" "
            "compares this month's\n  average with last month's.") in prompt  # fmt: skip
    assert ('- "Since when have I been buying X": the first purchase\'s date, and how many times since.' in prompt)
    # a category or the total too (her new-kinds decisions, 2026-11-23)
    assert ('- "How much / how many do I usually buy or spend a month" (on an item, a category or in total): the last 3'
            "\n  complete months added up and divided by 3 (months with none count as 0).") in prompt  # fmt: skip


def test_the_prompt_states_the_batch4_conventions():  # approved 2026-11-16, worked examples with today 2028-01-12
    prompt = build_prompt("aymata ekher mara akalet sushi", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert ('  "Last year" (el sene el madye, el sene li mar2it) is the previous calendar year:\n'
            "  receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' AND receipt_date < "
            "date_trunc('year', CURRENT_DATE)\n") in prompt  # fmt: skip
    assert ('  "The last N years" works like the last N months ("mn sentain la hala2", "ekher sentain": the last 2 '
            "years).\n") in prompt  # fmt: skip
    assert '  "The last few weeks" (ekher kam jem3a) is the last 3 weeks.\n' in prompt
    assert ('  "Since summer" (mn el sayfiye) starts on 1 June of the most recent summer: '
            "receipt_date >= '<that date>'.\n") in prompt  # fmt: skip
    assert '  Reply CLARIFY for "the beginning of the month" (bi awal el shaher).\n' in prompt
    # Items too, and "how many times did I buy" stays all of them (her ruling, 2026-11-23)
    assert ('  "How often do I go to <shop>" or "how often do I buy <item>" with no period is per month: the last 3 '
            "complete\n  months' visits (or receipts with the item) divided by 3. \"How many times did I buy <item>\" "
            "counts them all.\n") in prompt  # fmt: skip
    # The pharmacy line, reworded by her rulings of 2026-11-22 (test_the_pharmacy_rule_asks_which_when_the_user_has_two)
    assert '  A pharmacy (pharmacie): "saydaliyet X" / "Pharmacie X" is that one shop;' in prompt
    assert '- "When was the last time I bought X / went to <shop>": the latest date, MAX(receipt_date).\n' in prompt
    assert ('- "When did I go to <shop> / buy X" in a period: list the dates (receipt_date, vendor), by date.\n'
            in prompt)  # fmt: skip
    assert ("- A summary of a period (tolkhis, telkhis, mlakhas, lakhesle) is spending by category for that "
            "period.\n") in prompt  # fmt: skip


def test_the_prompt_states_the_brand_conventions():  # approved 2026-11-16
    prompt = build_prompt("aya brand roz arkhasle?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert ('- The cheapest brand of an item ("aya brand / aya naw3 X arkhas / awfar"): compare every brand it was '
            "bought in\n  (the same per-size rules), cheapest first; leave out lines with no brand.\n") in prompt  # fmt: skip
    assert ("- Which brand or kind is better (ahsan, afdal): reply CLARIFY; receipts show prices, not quality.\n"
            in prompt)  # fmt: skip


def test_the_rules_tell_a_list_of_shops_from_the_top_one_and_name_the_new_query_kinds():
    """Part 4's rule lines (approved by the user on 2026-11-22), after "List what I bought / spent"."""
    prompt = build_prompt("aya mata3em rehet 3layon hal shaher?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    listed = prompt.index('- "List what I bought / spent"')
    rules = [
        '- "Which shops / restaurants did I go to" (aya mata3em, 3edele el mahalet): every vendor with its total, most first.'
        '\n  "The most" (aktar shi) is the top one only.',
        '- "What did I buy at <shop>": that vendor\'s purchases',
        '- "Which items did I spend the most on": items by their USD total, most first; 3 when no number is given.',
        "- The priciest or cheapest things I bought (aghla / arkhas osas, ghrad)",
        '- "The biggest receipt" (aghla fatoura): the receipt with the highest total_usd',
        '- "How much do I usually pay per visit at <shop>": the average receipt total per currency',
        '- "How many different shops / places": COUNT(DISTINCT vendor), leaving out bills, subscriptions and rides',
    ]
    positions = [prompt.index(rule) for rule in rules]
    assert listed < positions[0] and positions == sorted(positions) and positions[-1] < prompt.index("Today:")


def test_the_rules_say_last_time_and_usually_are_not_always_a_price():
    """The shortcut rules (approved by the user on 2026-11-22), right after the last-receipt rule."""
    prompt = build_prompt("ekher marra rehet 3a Spinneys, adde sarafet?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    last_receipt = prompt.index('- "My last receipt" (ekher fatoura)')  # any shop since 2026-11-23
    last_time = prompt.index('- "The last time" (ekher marra) is not always a price')
    usually = prompt.index('- "Usually / on average" (3adatan, m3adal, bel 3ade) is not always a price')
    assert last_receipt < last_time < usually < prompt.index("Today:")
    assert '"What I\n  usually buy" (aam jib, 3am jibon) is the items on the most receipts' in prompt


def test_the_pharmacy_rule_asks_which_when_the_user_has_two():
    """Her rulings (2026-11-22): "saydaliyet X" is one shop, "el saydaliyet" all of them, "el saydaliye" with two asks."""
    prompt = build_prompt("aday sarafet bel saydaliye?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert '"saydaliyet X" / "Pharmacie X" is that one shop' in prompt
    assert '"el saydaliye" / "the pharmacy" with no\n  name: CLARIFY which, naming them, when the user has more than one' in prompt
    assert "vendor IN the user's shops whose name says Pharmacie." not in prompt


def test_a_question_about_all_spending_keeps_only_the_earlier_period():
    """Her ruling (2026-11-23), after fine-tune 4 kept "laban" in "3a shu sarafet hal shaher?"."""
    prompt = build_prompt("3a shu sarafet hal shaher?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert "keeps only the earlier period, never the earlier item, shop or category" in prompt
    assert '("w marti?", "w el shaher el jeye?") is UNSUPPORTED' in prompt
    assert prompt.index("what it leaves out") < prompt.index("keeps only the earlier period") < prompt.index("Today:")


def test_the_prompt_lists_the_lbp_columns_and_answers_in_lira_like_in_dollars():
    """Her rulings (2026-11-23); the columns come from migration 0009."""
    prompt = build_prompt("aday sarafet bel lira?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert "receipts(receipt_id, receipt_date, vendor, currency, total, total_usd, total_lbp)" in prompt
    assert "line_total_usd, brand, line_total_lbp)" in prompt and "amount, amount_usd, amount_lbp)" in prompt
    assert 'In lira ("bel lira", "bl lira", "bel LBP"),\n  return only the LBP value' in prompt
    assert "for the receipts paid in lira (\"li dafa3to bel lira\"), use currency = 'LBP'." in prompt


def test_a_question_that_also_asks_for_advice_answers_the_answerable_part():
    """Her rulings: answerable + advice -> answer the answerable part (2026-11-23); with no period, as the same question
    without the advice, never "ask the period" (2026-11-26, ft6 batch 1 review)."""
    prompt = build_prompt("wayn 3am yekhtefe ma3ashe? w kif bwafir?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    assert ('  when the question also asks for advice ("w kif bwafir?", "lezem khafef?"), answer the part the receipts can\n'
            "  answer as if it were asked alone (with no period, the same as without the advice).\n") in prompt  # fmt: skip
    assert "CLARIFY the period" not in prompt


def test_the_new_kinds_rules_follow_the_last_receipt_rule():
    """Her new-kinds decisions (2026-11-23): share in USD, items named together, yes / no, the weekend, where I
    usually buy, price history, firsts, bought once, receipt stats; weeks and the 6-month trend."""
    prompt = build_prompt("aday sarafet bel weekend?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    start = prompt.index('- "My last receipt" (ekher fatoura): the latest receipt (from <shop>, if named)')
    for rule in ('- A share ("what percent of my spending"', "- Two or more shops, categories or items named together",
                 "- A yes / no question", "- The weekend (Saturday and Sunday: EXTRACT(ISODOW FROM receipt_date) IN",
                 '- "Where do I usually buy X"', "- An item's price history", '- "When did I first go to <shop>"',
                 '- "What did I buy only once" (marra wa7de)', '- "My average receipt"'):
        assert start < prompt.index(rule) < prompt.index("Today:"), rule
    assert "Weeks the same way: date_trunc('week', receipt_date) AS week." in prompt
    assert "with no period, the last 6 complete months and this one" in prompt


def test_the_chat_gap_rules_come_after_the_whole_spending_rule():
    """Her chat-gap decisions (2026-11-23): there / that shop / the other one, after a comparison (a new month is
    another side), back to an older question, and food alone asks back."""
    prompt = build_prompt("w ma3 ayyar?", NAMES, TODAY, gender=Gender.NOT_GIVEN)
    start = prompt.index("- A new question about all spending")
    for rule in ('- "There" (honik, hunik, la 3endon) and "that shop / restaurant"',
                 '"The other one" (el tene, 3and el tene) is\n  the other of two shops named earlier.',
                 '- After a comparison ("this month or last month?", "Spinneys or Carrefour?")',
                 '("w ma3 Bou Khalil?", "2aren ma3on ayyar") is added as another side.',
                 '"back to the first question" (berja3 la awal su2al) asks it again.',
                 'Food alone ("w 3al akel?") asks\n  back: eating out or groceries.'):
        assert start < prompt.index(rule) < prompt.index("Today:"), rule
    assert "rje3" not in prompt


def test_the_answer_prompt_lists_the_chats_earlier_questions_only_when_there_are_some():
    """Her decision (2026-11-23): the answer step sees the chat's earlier questions, so "w el shaher el madi?" can be
    answered about the right thing; with none the prompt is exactly as before (the stored answer examples)."""
    args = ("w el shaher el madi?", ["currency", "total_spent"], [("USD", Decimal("8.00"))], {}, None, False, TODAY)
    alone = build_answer_prompt(*args, gender=Gender.NOT_GIVEN)
    assert build_answer_prompt(*args, gender=Gender.NOT_GIVEN, earlier_questions=()) == alone
    assert "Earlier questions" not in alone
    chat = build_answer_prompt(*args, gender=Gender.NOT_GIVEN, earlier_questions=("aday sarafet 3al laban hal shaher?",))
    assert ("Earlier questions in this chat (the question below may follow on from them; name what it is about):\n"
            "- aday sarafet 3al laban hal shaher?\nQuestion: w el shaher el madi?\n") in chat  # fmt: skip
    assert chat.replace("Earlier questions in this chat (the question below may follow on from them; name what it is "
                        "about):\n- aday sarafet 3al laban hal shaher?\n", "") == alone  # fmt: skip


@pytest.mark.parametrize("signed_up, said", [("female", "woman"), ("male", "man"), ("prefer_not_to_say", "not given"),
                                             (None, "not given")])  # fmt: skip
def test_the_sign_up_gender_becomes_the_prompts(signed_up, said):  # 2026-11-27
    from app.domain.assistant.prompt import prompt_gender
    from app.domain.users.user import Gender as UserGender

    assert prompt_gender(UserGender(signed_up) if signed_up else None).value == said


def test_the_answer_step_is_told_the_days_the_query_looked_at():  # her call, 2026-12-05 (ft8: "aktar ma7alet" + "hal shaher")
    from app.domain.assistant.prompt import period_words

    today = date(2026, 12, 3)
    assert period_words(False, None, today) == "all receipts"
    assert period_words(True, (date(2026, 12, 1), date(2026, 12, 31)), today) == (
        "1 December 2026 to 31 December 2026 (this month)")
    assert period_words(True, (date(2026, 11, 1), date(2026, 11, 30)), today) == (
        "1 November 2026 to 30 November 2026 (last month)")
    assert period_words(True, (date(2026, 12, 2), date(2026, 12, 2)), today) == "2 December 2026 (yesterday)"
    assert period_words(True, (date(2026, 11, 30), date(2026, 12, 6)), today) == (
        "30 November 2026 to 6 December 2026 (this week)")
    assert period_words(True, (date(2026, 6, 1), None), today) == "from 1 June 2026"
    assert period_words(True, None, today) == "only some dates (as the question says)"
    prompt = build_answer_prompt("aktar ma7alet reht 3alaya", ["vendor", "visits"], [["Spinneys", 2]], {}, 2, False,
                                 today, gender=Gender.WOMAN, earlier_questions=("laweyn re7t hal shaher ana",),
                                 period="all receipts")  # fmt: skip
    assert "Question: aktar ma7alet reht 3alaya\nPeriod: all receipts\nResult columns: vendor | visits" in prompt
    assert "Period:" not in build_answer_prompt("q", ["n"], [[1]], {}, 1, False, today, gender=Gender.WOMAN)
