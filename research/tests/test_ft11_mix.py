"""The ft11 mix's last step (research/dataset/ft11_mix.finish): her rewritten answers replace their old lines."""

import pytest

from research.dataset import ft11_mix as f

HEAD = "Write the answer to the user's question about their own receipts.\n\nToday: 2026-12-07\nThe user is a man.\n"
# Her chat of 7 December, as the old prompt showed it (research/tests/test_answer_totals.py): the two months added
OLD = HEAD + "\n".join([
    "Question: aday fara2 masrufe bi hal shaher aan l shaher el madi",
    "Result columns: month | currency | total_spent | total_spent_usd",
    "Row: 2026-11-01T00:00:00+02:00 | LBP | 9276000.00 | 103.64",
    "Row: 2026-11-01T00:00:00+02:00 | USD | 172.57 | 172.57",
    "Row: 2026-12-01T00:00:00+02:00 | LBP | 10500094.00 | 117.32",
    "Row: 2026-12-01T00:00:00+02:00 | USD | 43.83 | 43.83",
    "Column totals: total_spent_usd = 437.36",
])
SUMMED = "Bel majmou3 lal shahrein ta2riban $437.36."
# by hand: November 103.64 + 172.57 = 276.21, December 117.32 + 43.83 = 161.15, difference 115.06
REWRITE = "El masruf ken aktar bi November 2026 b ta2riban $115.06."
NO_BUDGETS = 70  # a user with no budget (users.BUDGET_USERS): the app's prompt below says "(none yet)" for them too


def _row(prompt: str, answer: str, spec: str = "b2-16-24", **labels) -> dict:
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": answer}],
            "labels": {"spec": spec, **labels}}


@pytest.fixture
def decisions(monkeypatch, ft6_restored):  # usd_answers imports the later chat batches, which rebind ft6_chats
    from research.dataset import budget_answers, usd_answers

    found = {"why": {}, "finals": {}, "kept": {}, "usd": {}, "budget": {}}
    monkeypatch.setattr(f, "why_lines", lambda: found["why"])
    monkeypatch.setattr(f, "period_finals", lambda: found["finals"])
    monkeypatch.setattr(f, "kept_period_finals", lambda: found["kept"])
    monkeypatch.setattr(usd_answers, "replacements", lambda: found["usd"])
    monkeypatch.setattr(budget_answers, "replacements", lambda: found["budget"])
    return found


# Her decision of 2026-12-09: a follow-up that keeps last week's period says the period (review line t02622)
KEPT = HEAD + "\n".join([
    "Earlier questions in this chat (oldest first):",
    "- aday akalet 3and Malak el Tawouk ekher jemaa?",
    "Question: la2 mish hek azdi, badi adesh dafa3et honik",
    "Result columns: vendor | currency | total_spent",
    "Row: Malak el Tawouk | USD | 4.50",
])
NO_PERIOD = "Sarafte 3and Malak el Tawouk $4.50."
SAID = "Ekher jemaa, sarafte 3and Malak el Tawouk $4.50."
KEPT_KEY = ("train", "k1-t-9", "la2 mish hek azdi, badi adesh dafa3et honik", NO_PERIOD)


def test_her_kept_period_answer_says_the_period(decisions):
    decisions["kept"][KEPT_KEY] = SAID
    rows, report = f.finish([_row(KEPT, NO_PERIOD, spec="k1-t-9")], "train")
    assert rows[0]["messages"][-1]["content"] == SAID
    assert rows[0]["messages"][0]["content"] == KEPT and rows[0]["labels"]["kept_period_said"] is True
    assert report["kept period: her answers"] == 1


def test_the_same_old_answer_to_another_question_is_left_alone(decisions):
    decisions["kept"][KEPT_KEY] = SAID
    other = KEPT.replace("la2 mish hek azdi, badi adesh dafa3et honik", "w adde def3a 3andon?")
    with pytest.raises(f.MixError, match="kept-period answers that match no line"):
        f.finish([_row(other, NO_PERIOD, spec="k1-t-9")], "train")
    rows, _ = f.finish([_row(other, NO_PERIOD, spec="k1-t-9")], "validation")  # her line is for train only
    assert rows[0]["messages"][-1]["content"] == NO_PERIOD


def test_a_kept_period_answer_with_a_number_the_prompt_lacks_is_refused(decisions):
    decisions["kept"][KEPT_KEY] = "Ekher jemaa, sarafte 3and Malak el Tawouk $5.40."
    with pytest.raises(f.MixError, match="5.40"):
        f.finish([_row(KEPT, NO_PERIOD, spec="k1-t-9")], "train")


def test_her_rewrite_replaces_the_answer_that_added_the_two_months(decisions):
    decisions["finals"][("train", "b2-16-24", SUMMED)] = {"final": REWRITE, "final_gender": "woman"}
    rows, report = f.finish([_row(OLD, SUMMED)], "train")
    prompt, answer = rows[0]["messages"][0]["content"], rows[0]["messages"][-1]["content"]
    assert answer == REWRITE
    assert "437.36" not in prompt and "= 115.06" in prompt  # the app's totals now, the sum gone
    assert "The user is a woman." in prompt and "The user is a man." not in prompt  # her edit's gender
    assert rows[0]["labels"]["gender"] == "woman"
    assert report["period totals: her rewrites"] == 1


def test_an_old_answer_left_with_a_number_the_new_prompt_lacks_is_refused(decisions):
    with pytest.raises(f.MixError, match="437.36"):  # no rewrite for it: the sum is no longer in the prompt
        f.finish([_row(OLD, SUMMED)], "train")


def test_her_drop_leaves_the_line_out_and_a_drop_already_gone_is_fine(decisions):
    decisions["finals"][("train", "b2-16-24", SUMMED)] = {"decision": "dropped"}
    decisions["finals"][("train", "b2-23-24", "gone already")] = {"decision": "dropped"}
    rows, report = f.finish([_row(OLD, SUMMED)], "train")
    assert rows == [] and report["period totals: dropped by her"] == 2


def test_a_rewrite_that_matches_no_line_is_refused(decisions):
    decisions["finals"][("train", "b2-16-24", "an answer the mix no longer has")] = {"final": REWRITE}
    with pytest.raises(f.MixError, match="match no line"):
        f.finish([_row(OLD.replace("437.36", "276.21"), "x")], "train")


def test_a_prompt_the_app_wrote_after_e1_is_not_rerendered(decisions):
    rows, _ = f.finish([_row(OLD, "Ta2riban $437.36.", app_prompt=True)], "train")
    assert rows[0]["messages"][0]["content"] == OLD


def test_the_why_rewrite_replaces_prompt_and_answer_and_each_must_be_found(decisions):
    new_prompt = HEAD + "Question: lesh?\nResult columns: item_name | line_total_usd | times\nRow: espresso | 4.50 | 18"
    decisions["why"]["why-1"] = {"split": "train", "gender": "woman", "prompt": new_prompt,
                                 "answer": "Tole3 hal2ad li2an jebet espresso 18 marra."}
    old = HEAD + "Question: lesh?\nResult columns: item_name | line_total_usd\nRow: espresso | 4.50"
    rows, report = f.finish([_row(old, "Eh ktir.", spec="why-1")], "train")
    assert rows[0]["messages"][0]["content"] == new_prompt
    assert rows[0]["messages"][-1]["content"] == "Tole3 hal2ad li2an jebet espresso 18 marra."
    assert report["why so much: her rewrites"] == 1
    with pytest.raises(f.MixError, match="why rewrites"):
        f.finish([_row(old, "Eh ktir.", spec="other")], "train")


def test_the_row_count_is_an_allowed_number_as_in_the_app():
    prompt = HEAD + "Question: lesh?\nResult columns: item_name | line_total_usd\n" + "\n".join(
        f"Row: item{n} | {n}.25" for n in range(1, 11))
    assert f.number_problem(prompt, "The biggest 10 lines.") is None
    assert f.number_problem(prompt, "The biggest 13 lines.") is not None  # 12 would pass: today is 2026-12-07


def test_a_stored_query_prompt_gets_the_rule_as_the_app_writes_it_now():
    from datetime import date

    from app.domain.assistant.prompt import Gender, UserNames, build_prompt

    now = build_prompt("adde el fare2 ben hal shaher w el shaher el madi?", UserNames(items=("pepsi",), vendors=(
        "Spinneys",), categories=("Groceries",)), date(2026, 12, 8), (), gender=Gender.WOMAN)
    old_rule = "- Compute every difference, percentage or average in the query itself.\n"
    new_rule = (old_rule.rstrip("\n") + " Two months, weeks or years compared can be\n  one row per period instead: the "
                "app gives each period's total and the difference.\n")
    assert new_rule in now  # the app's prompt has her option A (2026-12-08)
    stored = now.replace(new_rule, old_rule)
    assert f.current_prompt(stored, NO_BUDGETS) == now


def test_a_prompt_stored_before_prices_were_compared_in_dollars_gets_the_new_price_rule():  # her decision, 2026-12-10
    from datetime import date

    from app.domain.assistant.prompt import Gender, UserNames, build_prompt

    now = build_prompt("wen arkhas el heinz?", UserNames(items=("ketchup",), vendors=("O&C",), categories=()),
                       date(2026, 12, 10), (), gender=Gender.MAN)
    assert "in USD (line_total_usd / quantity" in now
    stored = now.replace("  both without a size), in USD (line_total_usd / quantity, so lira and dollar prices compare); "
                         "also return how many\n  purchases each figure is based on.\n",
                         "  both without a size) and the same currency; also return how many purchases each figure "
                         "is based on.\n")
    assert stored != now
    old_rule = "- Compute every difference, percentage or average in the query itself.\n"
    both_old = stored.replace(old_rule.rstrip("\n") + " Two months, weeks or years compared can be\n  one row per period "
                              "instead: the app gives each period's total and the difference.\n", old_rule)
    assert both_old != stored
    assert f.current_prompt(stored, NO_BUDGETS) == now
    assert f.current_prompt(both_old, NO_BUDGETS) == now
    with pytest.raises(f.MixError):
        f.current_prompt(stored.replace("and the same currency", "and any currency"), NO_BUDGETS)


def _app_prompt(vendors, subscriptions, history=()):
    from datetime import date

    from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt

    names = UserNames(items=("pepsi",), vendors=vendors, categories=("Groceries", "Subscriptions"), brands=("pepsi",),
                      subscriptions=subscriptions)  # fmt: skip
    return build_prompt("aymta lezem edfa3 netflix?", names, date(2026, 12, 10),
                        tuple(Exchange(q, r) for q, r in history), gender=Gender.WOMAN)  # fmt: skip


def _before_the_line(prompt: str) -> str:
    lines = prompt.split("\n")
    return "\n".join(line for line in lines if not line.startswith("The user's subscriptions: "))


def test_a_prompt_stored_before_the_subscriptions_line_gets_its_users_paid_subscription_shops():  # 2026-12-10
    now = _app_prompt(("Spinneys", "Spotify", "Netflix", "Ishtirak el Hay"), ("Netflix", "Spotify"),
                      history=[("aday sarafet 3al Spotify?", "SELECT 1")])
    stored = _before_the_line(now)
    assert stored != now
    assert f.current_prompt(stored, NO_BUDGETS) == now
    assert f.current_prompt(now, NO_BUDGETS) == now  # once is enough


def test_a_user_who_paid_no_subscription_shop_gets_none_yet():
    now = _app_prompt(("Spinneys", "Ishtirak el Hay"), ())
    assert "The user's subscriptions: (none yet)" in now
    assert f.current_prompt(_before_the_line(now), NO_BUDGETS) == now


def test_a_builder_that_passed_no_subscriptions_is_corrected_but_a_listed_one_stays():
    paid = _app_prompt(("Spinneys", "Shahid"), ())  # written by a builder whose stored names had none
    assert f.current_prompt(paid, NO_BUDGETS) == _app_prompt(("Spinneys", "Shahid"), ("Shahid",))
    by_hand = _app_prompt(("Spinneys",), ("Claude Max",))  # entered by hand, no receipt: kept as the app gave it
    assert f.current_prompt(by_hand, NO_BUDGETS) == by_hand


def _budgets_prompt(budgets):
    from datetime import date

    from app.domain.assistant.prompt import Gender, UserNames, build_prompt

    names = UserNames(items=("pepsi",), vendors=("Spinneys",), categories=("Groceries", "Health"), budgets=budgets)
    return build_prompt("kif masrufe 3al groceries hal shaher?", names, date(2026, 12, 11), (), gender=Gender.MAN)


def _without_budgets_line(prompt: str) -> str:
    return "\n".join(line for line in prompt.split("\n") if not line.startswith("The user's budgets this month: "))


def test_a_prompt_stored_before_the_budgets_line_gets_the_five_budgets_every_earlier_user_has():  # 2026-12-11
    five = ("Dining", "Groceries", "Household", "Shopping", "Transport")  # budgets_subs.plan, by hand
    now = _budgets_prompt(five)
    assert 'The user\'s budgets this month: "Dining", "Groceries", "Household", "Shopping", "Transport"' in now
    stored = _without_budgets_line(now)
    assert stored != now
    assert f.current_prompt(stored, 3) == now
    assert f.current_prompt(now, 3) == now  # once is enough
    assert f.current_prompt(_budgets_prompt(()), 3) == now  # a builder that passed no budgets is corrected


def test_a_user_with_budgets_of_their_own_gets_their_own_line():
    assert f.current_prompt(_without_budgets_line(_budgets_prompt(())), 71) == _budgets_prompt(("Groceries",))
    assert f.current_prompt(_budgets_prompt(("Groceries",)), 77) == _budgets_prompt(())  # 77 has none
    assert f.current_prompt(_without_budgets_line(_budgets_prompt(())), 73) == _budgets_prompt(("Health", "Shopping"))


def test_the_budgets_line_is_read_back_from_a_prompt():
    from research.dataset.rerender import read_prompt

    assert list(read_prompt(_budgets_prompt(("Health", "Shopping"))).names.budgets) == ["Health", "Shopping"]
    assert list(read_prompt(_budgets_prompt(())).names.budgets) == []
    assert list(read_prompt(_without_budgets_line(_budgets_prompt(("Health",)))).names.budgets) == []


def test_the_short_prompt_replaces_only_the_rules_and_is_the_prompt_the_pod_test_used():  # her call, 2026-12-08
    from datetime import date

    from app.domain.assistant import prompt as p
    from research.evaluation.short_prompt import SHORT_INSTRUCTIONS, short_instructions

    names = p.UserNames(items=("pepsi",), vendors=("Spinneys",), categories=("Groceries",))
    history = ()
    long = p.build_prompt("aya ma7al arkhas lal pepsi?", names, date(2026, 3, 2), history, gender=p.Gender.MAN)
    with short_instructions():
        expected = p.build_prompt("aya ma7al arkhas lal pepsi?", names, date(2026, 3, 2), history, gender=p.Gender.MAN)
    assert f.short_prompt(long) == expected
    assert expected.startswith(SHORT_INSTRUCTIONS) and len(expected) < len(long) - 10_000
    assert long[long.index("\nToday: "):] == expected[expected.index("\nToday: "):]
    assert p.INSTRUCTIONS != SHORT_INSTRUCTIONS  # the app's prompt is left as it is
    with pytest.raises(f.MixError):
        f.short_prompt(long.replace("You answer questions", "You answer the questions", 1))


# Her decisions of 2026-12-09 (ft11_mix._decided); expected SQL written by hand from QUERY_RULES' own forms
LIST = ("SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending "
        "WHERE receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + "
        "INTERVAL '1 month' GROUP BY category, currency ORDER BY total_spent_usd DESC")  # fmt: skip
TOP = ("SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category <> 'Tax, discounts & "
       "rounding' AND receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', "
       "CURRENT_DATE) + INTERVAL '1 month' GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip
PIECES = ("SELECT SUM(quantity * size_amount) FILTER (WHERE size_unit = 'pcs') AS pieces, COUNT(*) FILTER (WHERE "
          "size_amount IS NULL) AS purchases_without_size FROM purchases WHERE item_name = 'hangers' AND receipt_date >= "
          "date_trunc('year', CURRENT_DATE)")  # fmt: skip


def _query_row(spec: str, question: str, gold: str) -> dict:
    return _row(f"You answer questions...\n\nQuestion: {question}\nReply:", gold, spec=spec, kind="sql")


def test_aktar_shi_becomes_the_top_category_without_tax():
    rows, n = f._decided([_query_row("ft6-cd-m27", "3am jareb to save shwe, 2ele 3a shu sarafet aktar shi hal shaher",
                                     LIST)], "train")  # fmt: skip
    assert n == 1 and rows[0]["messages"][-1]["content"] == TOP
    # a top-3 and a ranking that already leaves Tax out end the same way, the period kept
    assert f.top_category(TOP.replace("LIMIT 1", "LIMIT 3")) == TOP


def test_how_many_hangers_counts_what_was_bought_not_the_pieces():
    rows, _ = f._decided([_query_row("19-22", "How many hangers did I buy this year", PIECES)], "train")
    assert rows[0]["messages"][-1]["content"] == ("SELECT SUM(quantity) AS quantity_bought FROM purchases WHERE "
                                                  "item_name = 'hangers' AND receipt_date >= date_trunc('year', "
                                                  "CURRENT_DATE)")  # fmt: skip


def test_a_named_service_filters_by_its_vendor_or_asks_back():
    sql = "SELECT SUM(quantity) AS quantity_bought FROM purchases WHERE item_name = 'music subscription' AND x"
    rows, _ = f._decided([_query_row("26-7", "Count the total units of anghami I bought yesterday.", sql),
                          _query_row("20-1", "Count how many times I bought a shahid sub during the summer.", sql)],
                         "train")  # fmt: skip
    assert rows[0]["messages"][-1]["content"] == sql.replace("subscription'", "subscription' AND vendor = 'Anghami'")
    assert rows[1]["messages"][-1]["content"].startswith("CLARIFY:") and rows[1]["labels"]["kind"] == "clarify"


def test_lines_the_decisions_do_not_name_are_left_alone():
    advice = _query_row("ft6-ch-r-ad07", "Where is most of my money going? How can I cut back?", LIST)
    other = _query_row("ft6-cd-m27", "another question", LIST)  # same spec, different question
    rows, n = f._decided([advice, other], "train")
    assert n == 0 and [r["messages"][-1]["content"] for r in rows] == [LIST, LIST]


def test_a_shape_the_fix_does_not_expect_is_refused():
    with pytest.raises(f.MixError):
        f.top_one("SELECT vendor, SUM(total_usd) AS spent FROM receipts GROUP BY vendor ORDER BY spent DESC")


def test_a_number_in_a_column_name_is_allowed_as_the_app_allows_it_from_the_sql():  # 2026-12-10, prices in USD
    prompt = HEAD + ("Question: aya tahine arkhas?\nResult columns: brand | purchase_count | average_price_per_100_usd\n"
                     "Row: al wadi | 1 | 0.75\nRow: al kamal | 2 | 0.80\n")
    assert f.number_problem(prompt, "Al wadi arkhas: $0.75 la kel 100 g, w al kamal $0.80.") is None
    assert f.number_problem(prompt, "Al wadi arkhas: $0.75 la kel 250 g.") is not None
