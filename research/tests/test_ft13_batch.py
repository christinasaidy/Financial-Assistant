"""The ft13 batch's builders and hand subscriptions (research/dataset/ft13_batch.py)."""

import json
from datetime import date

import pytest

from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w

YEAR = "receipt_date >= date_trunc('year', CURRENT_DATE)"


b = None  # imported by the fixture below, inside ft6_restored: it registers builders in ft6_chats and
# imports the later batches, which rebind ft6_chats' functions (conftest.ft6_chats_restored)


@pytest.fixture(scope="module", autouse=True)
def _module(ft6_restored):
    global b
    from research.dataset import ft13_batch as module  # noqa: PLC0415

    b = module
    yield


@pytest.fixture(scope="module")
def user3():
    return w.user_data(3)


def test_bought_most_counts_receipts_and_leaves_bills_out(user3):
    sql = b.b_topbought("", YEAR, "", user3)
    assert sql.startswith("SELECT item_name, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE ")
    assert "category NOT IN ('Utilities', 'Tax, discounts & rounding')" in sql and YEAR in sql
    assert sql.endswith("GROUP BY item_name ORDER BY times DESC, item_name LIMIT 1")
    assert "line_total" not in sql  # never money


def test_spent_most_adds_up_money_and_never_counts(user3):
    sql = b.b_topspent("3", YEAR, "", user3)
    assert sql == ("SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE " + YEAR
                   + " GROUP BY item_name ORDER BY total_spent_usd DESC LIMIT 3")  # fmt: skip
    assert "COUNT(" not in sql


@pytest.mark.parametrize(("arg", "tail"), [("", " LIMIT 1"), ("5", " LIMIT 5"), ("3rd", " LIMIT 1 OFFSET 2"),
                                           ("2nd", " LIMIT 1 OFFSET 1"), ("4th", " LIMIT 1 OFFSET 3"),
                                           ("1st", " LIMIT 1 OFFSET 0")])  # fmt: skip
def test_an_ordinal_is_that_one_place_and_a_number_is_that_many(user3, arg, tail):
    for builder in (b.b_topspent, b.b_topshopnth):  # money: never tied
        assert builder(arg, YEAR, "", user3).endswith(tail)
    for builder in (b.b_topbought, b.b_visitednth):  # counts: a place is every name with that place's count
        sql = builder(arg, YEAR, "", user3)
        assert sql.endswith(tail) if not arg.endswith(("st", "nd", "rd", "th")) else (
            sql.startswith("WITH counted AS (") and f"DESC{tail}) ORDER BY " in sql)


def test_bought_most_at_a_shop_needs_the_users_own_shop(user3):
    shop = sorted(user3.shops)[0]
    assert f"vendor = '{shop}'".replace("''", "'") in b.b_topbought("", "", shop, user3).replace("''", "'")
    with pytest.raises(w.DraftError):
        b.b_topbought("", "", "Nowhere Shop", user3)


def test_the_places_visited_by_place_leave_out_bills():
    data = w.user_data(29)
    sql = b.b_visitednth("3rd", "", "", data)
    assert "COUNT(DISTINCT receipt_id) AS visits" in sql and "'Utilities'" in sql and "LIMIT 1 OFFSET 2) ORDER BY vendor" in sql


def test_hand_subscriptions_go_to_train_users_and_one_validation_user():
    assert set(b.HAND_SUBSCRIPTIONS) - w.VALIDATION == {3, 8, 14, 21, 33, 37, 46}  # 37, 46: ft14 G8 (Netflix by hand)
    assert set(b.HAND_SUBSCRIPTIONS) & w.VALIDATION == {29}
    for number, subs in b.HAND_SUBSCRIPTIONS.items():
        w.user_data(number)  # a real batch 1-4 user
        names = [name for name, *_ in subs]
        assert len(names) == len(set(names))
        assert not set(names) & set(w.user_data(number).shops)  # no receipt from any of them


@pytest.mark.parametrize("today", [date(2026, 6, 29), date(2026, 12, 30), date(2026, 3, 1), date(2027, 1, 27)])
def test_a_hand_subscription_is_due_after_the_users_today_each_on_its_own_day(today):
    days = [b._next_payment(today, offset) for offset in range(2)]
    assert all(day > today for day in days) and days[0] != days[1]


def test_a_chat_id_may_be_used_once_across_the_two_drafts_files(tmp_path):
    one, two = tmp_path / "a.txt", tmp_path / "b.txt"
    one.write_text("@ x-1 | identity | 3 | ar\n= inta claude? | reply;La2, ana Fatourati.\n", encoding="utf-8")
    two.write_text("@ x-2 | identity | 3 | ar\n= shu esmak? | reply;Ana Fatourati.\n", encoding="utf-8")
    assert [chat.id for chat in b.read_drafts((one, two, tmp_path / "missing.txt"))] == ["x-1", "x-2"]
    two.write_text(two.read_text(encoding="utf-8").replace("x-2", "x-1"), encoding="utf-8")
    with pytest.raises(c.DraftError):
        b.read_drafts((one, two))


def test_talk_after_talk_needs_an_earlier_turn_but_identity_may_stand_alone(tmp_path):
    path = tmp_path / "d.txt"
    path.write_text("@ x-1 | talkchain | 3 | ar\n= tyb | reply;Eh?\n", encoding="utf-8")
    with pytest.raises(c.DraftError):
        b.read_drafts((path,))


def test_ghayro_after_the_top_one_is_the_next_five_without_it(user3):
    assert b.b_topspent("+1", YEAR, "", user3).endswith("ORDER BY total_spent_usd DESC LIMIT 5 OFFSET 1")
    assert b.b_visitednth("+3", "", "", user3).endswith("LIMIT 5 OFFSET 3")


# --- the talk replies' checks ---

from app.domain.assistant.prompt import Gender  # noqa: E402
from research.dataset.users import GENDERS  # noqa: E402


def _user(gender):
    return next(number for number, g in sorted(GENDERS.items()) if g is gender)


def _talk(ident, question, gold, part="feelings", user=None):
    return c.Chat(ident, part, user or _user(Gender.MAN), "ar", (c.Turn(question, gold),))


def test_a_reply_used_three_times_in_the_batch_is_a_problem_and_twice_is_not():
    twice = [_talk(f"t-{n}", "merci", "reply;Walaw!") for n in range(2)]
    assert b.talk_problems(twice) == {}
    thrice = [*twice, _talk("t-2", "shokran", "reply;Walaw!")]
    assert set(b.talk_problems(thrice)) == {"t-0", "t-1", "t-2"}


def test_an_opinion_on_prices_is_a_problem_but_a_life_worth_more_is_not():
    found = b.talk_problems([_talk("t-1", "ya wayle", "reply;Eh, kel shi ghali hal iyem.", "talkchain")])
    assert "opinion 'ghali'" in found["t-1"][0]
    calm = _talk("t-2", "badde mout", "reply;El masari bt2ala2, bas el 7aye aghla. Embrace 3al 1564.", "distress")
    assert b.talk_problems([calm]) == {}


def test_a_long_reply_is_a_problem_except_for_distress_up_to_its_own_cap():
    long = "Hayda ktir sa3eb. Please e7ke ma3 sa7eb aw 7ada mn el 3ayle hala2, w fi Embrace 3al 1564 bi ay wa2et, el yom w bokra."
    assert len(long) > 110
    assert "characters" in b.talk_problems([_talk("t-1", "ouf", "reply;" + long)])["t-1"][0]
    assert b.talk_problems([_talk("t-2", "badde mout", "reply;" + long, "distress")]) == {}


def test_a_user_line_in_the_other_genders_words_is_a_problem():
    woman, man, none = _user(Gender.WOMAN), _user(Gender.MAN), _user(Gender.NOT_GIVEN)
    assert b.talk_problems([_talk("t-1", "ana ktir te3bene", "reply;Ya3tik el 3afye! Rte7 shwe.", user=woman)]) == {}
    assert "te3bene" in b.talk_problems([_talk("t-2", "ana ktir te3bene", "reply;Ouf!", user=man)])["t-2"][0]
    assert "ze3lan" in b.talk_problems([_talk("t-3", "ana ze3lan", "reply;Yi, sorry!", user=none)])["t-3"][0]
    assert b.talk_problems([_talk("t-4", "el sheghel ze3ajne", "reply;Yi, sorry!", user=none)]) == {}


def test_the_review_reads_every_drafts_files_jobs_in_one_and_refuses_a_missing_one(tmp_path, monkeypatch):
    monkeypatch.setattr(b, "RAW_DIR", tmp_path)
    for name in ("talk", "queries", "budgets", "variants", "afterinsult", "thick", "thickans"):
        (tmp_path / f"jobs_{name}.jsonl").write_text(f'{{"id": "{name}"}}\n', encoding="utf-8")
    with pytest.raises(c.DraftError, match="answers"):
        b.combined_jobs(tmp_path / "jobs.jsonl")
    (tmp_path / "jobs_answers.jsonl").write_text('{"id": "answers"}\n', encoding="utf-8")
    out = b.combined_jobs(tmp_path / "jobs.jsonl")
    assert [line[8:-2] for line in out.read_text(encoding="utf-8").splitlines()] == [
        "talk", "queries", "answers", "budgets", "variants", "afterinsult", "thick", "thickans"]


def test_a_spelling_copy_counts_as_its_chat_and_her_apology_may_repeat(tmp_path):  # her ft13 review, 2026-12-11
    assert b.base_id("t13-identity-17-v12") == "t13-identity-17" and b.base_id("t13-identity-17") == "t13-identity-17"
    drafts = tmp_path / "drafts.txt"
    who = "reply;Ana Fatourati, a Qwen model."
    lines = [f"@ t13-identity-01{v} | identity | 3 | ar\n= {q} | {who}" for v, q in
             (("", "min sana3ak"), ("-v1", "min 3emlak"), ("-v2", "min khala2ak"))]
    lines += [f"@ t13-insults-0{n} | insults | 3 | ar\n= kol khara | reply;Sorry iza ma 3reft jewbak mazbout!"
              for n in range(4)]
    drafts.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert b.talk_problems(b.read_drafts((drafts,))) == {}
    lines.append(f"@ t13-identity-02 | identity | 3 | ar\n= meen enta | {who}")
    lines.append(f"@ t13-identity-03 | identity | 3 | ar\n= inta min | {who}")
    drafts.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert "t13-identity-03" in b.talk_problems(b.read_drafts((drafts,)))  # three chats: one too many


def test_a_what_else_skips_what_the_turn_before_showed(tmp_path):  # 2026-12-11: "aktar 3 items" then +1
    drafts = tmp_path / "drafts.txt"
    chats = [("q13-ghayro-01", "topspent;;yr;", "topspent;+1;yr;"), ("q13-ghayro-02", "topspent;3;lm;", "topspent;+3;lm;"),
             ("q13-ghayro-03", "topbought;2nd;yr;", "topbought;+2;yr;"), ("q13-ghayro-04", "total;;yr;", "topspent;+1;yr;"),
             ("q13-ghayro-05", "topspent;3;lm;", "topspent;+1;lm;"), ("q13-ghayro-06", "visitednth;4th;;", "visitednth;+1;;")]
    drafts.write_text("".join(f"@ {i} | ghayro | 3 | ar\n> shu aktar | {a}\n= w ghayro? | {g}\n" for i, a, g in chats),
                      encoding="utf-8")
    assert sorted(b.skip_problems(b.read_drafts((drafts,)))) == ["q13-ghayro-05", "q13-ghayro-06"]
    assert b.shown_before("+5") == 10  # a second "w ghayro?" after five more
    assert b.skip_problems(b.read_drafts()) == {}  # the batch itself


def test_visits_leave_out_bills_subscriptions_and_rides():  # her ft13 review: "allo taxi is not a place"
    sql = b.b_visitednth("4th", "", None, w.user_data(3))
    assert "'Subscriptions'" in sql and "'Utilities'" in sql
    ride_user = next(n for n in range(1, 52) if {"Uber", "Bolt", "Allo Taxi"} & set(w.user_data(n).shops))
    assert "vendor NOT IN (" in b.b_visitednth("2nd", "", None, w.user_data(ride_user))


def test_a_budget_asked_about_with_none_gets_her_rent_forms_for_any_category():  # 2026-12-11
    forms = b.no_budget_forms("CLARIFY: ma 3endak budget lal health.")
    assert (forms.man, forms.woman, forms.not_given) == (
        "CLARIFY: ma 3endak budget lal health.", "CLARIFY: ma 3endik budget lal health.", "CLARIFY: ma fi budget lal health.")
    none = b.no_budget_forms("CLARIFY: ma 3endak wala budget hal shaher.")
    assert (none.woman, none.not_given) == ("CLARIFY: ma 3endik wala budget hal shaher.",
                                            "CLARIFY: ma fi wala budget hal shaher.")
    assert b.no_budget_forms("CLARIFY: ma 3endak fatoura bi X.") is None


def test_a_chat_whose_last_turn_the_app_answers_itself_is_no_sql_line(tmp_path, monkeypatch):
    inputs = tmp_path / "answer_inputs.json"
    inputs.write_text('[{"id": "q-1", "what_else": true}, {"id": "q-2"}]', encoding="utf-8")
    assert b.app_takes(inputs) == {"q-1"}
    monkeypatch.setattr(b, "REVIEWED_BY_HER", True)
    chats = [c.Chat(ident, "ghayro", 1, "ar", (c.Turn("w ghayro?", "topspent;+1;yr;"),)) for ident in ("q-1", "q-2")]
    assert b.write_reviewed(chats, tmp_path / "reviewed.json", b.app_takes(inputs)) == 1
    assert list(json.loads((tmp_path / "reviewed.json").read_text(encoding="utf-8"))) == ["q-2"]
    with pytest.raises(c.DraftError, match="inputs"):
        b.app_takes(tmp_path / "none.json")


def test_the_review_flags_a_what_else_turn_only_where_the_app_taking_it_is_not_the_point(tmp_path):
    turns = (c.Turn("aktar 5 items sarafet 3alayon hal sene", "topspent;5;yr;"), c.Turn("w ghayro?", "topspent;+1;yr;"))
    chats = [c.Chat(ident, "ghayro", 3, "ar", turns) for ident in ("g-1", "g-2")]
    jobs = [{"id": ident, "passed": True, "turns": []} for ident in ("g-1", "g-2")]
    text = c.review(jobs, tmp_path / "review.md", chats, {"ghayro": "Ghayro"}, "h", app_takes=frozenset({"g-1"}))
    flagged = text.split("## ⚠ Flagged", 1)[1].split("\n## ", 1)[0]
    assert "g-2" in flagged and "the app answers it itself" in flagged  # not on purpose: still flagged
    assert "g-1" not in flagged and "g-1" in text  # on purpose (its answer step is the example): listed, not flagged


def test_a_counted_place_gives_every_name_tied_at_that_place():  # her q13-ordinals-40 question, 2026-12-11
    counted = "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending GROUP BY vendor"
    assert b._counted_place(counted, "vendor", "visits", "4th") == (
        "WITH counted AS (SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending GROUP BY vendor) "
        "SELECT vendor, visits FROM counted WHERE visits = (SELECT visits FROM counted ORDER BY visits DESC LIMIT 1 "
        "OFFSET 3) ORDER BY vendor")
    assert b._counted_place(counted, "vendor", "visits", "3") is None  # the top 3: a list, not a place
    assert b._counted_place(counted, "vendor", "visits", "") is None
