"""The ft14 batch: every turn after the first is a row, its history the turns before it, its role from the drafts."""

from datetime import date
from collections import Counter

import pytest

from research.dataset import ft6_chats as c

b = None  # imported by the fixture below, inside ft6_restored: it imports the later batches, which rebind
# ft6_chats' functions (conftest.ft6_chats_restored); imported here at collection, it broke test_ft6_chats' test_copies


@pytest.fixture(scope="module", autouse=True)
def _module(ft6_restored):
    global b
    from research.dataset import ft14_batch as module  # noqa: PLC0415

    b = module
    yield


def _turn(question, gold, reply, flag="", form="SQL", rows=1):
    return {"question": question, "gold": gold, "wrong": False, "flag": flag, "gold_reply": reply,
            "shown": "Hayde el natije: ..." if form == "SQL" else "", "outcome": {"rows": rows, "form": form}}  # fmt: skip


def _job(ident="z1", turns=None, passed=True):
    turns = turns or [_turn("shu jebet mn Hibou hal shaher?", "boughtat;Hibou;tm", "SELECT a"),
                      _turn("merci", "reply;Walaw!", "REPLY: Walaw!", form="REPLY", rows=None),
                      _turn("adesh sarafet 3al groceries hal sene", "cat;Groceries;yr", "SELECT c", flag=b.NEW_SUBJECT),
                      _turn("w el sene el madye?", "cat;Groceries;ly", "SELECT d")]  # fmt: skip
    return {"id": ident, "part": "keep", "user": 12, "language": "ar", "role": "dependent", "today": "2026-03-19",
            "names": {"items": ["tuna"], "vendors": ["Hibou"], "categories": ["Groceries"]}, "turns": turns,
            "passed": passed}  # fmt: skip


def test_every_turn_after_the_first_is_a_row_with_the_turns_before_it():
    job = _job()
    rows = b.examples([job], {"z1": [t["question"] for t in job["turns"]]})
    assert [r["labels"]["spec"] for r in rows] == ["ft14-z1-t2", "ft14-z1-t3", "ft14-z1-t4"]
    assert [r["labels"]["history"] for r in rows] == [1, 2, 3]
    assert [r["messages"][1]["content"] for r in rows] == ["REPLY: Walaw!", "SELECT c", "SELECT d"]
    # the third turn starts its own subject; the others answer the turns before them
    assert [r["labels"]["history_role"] for r in rows] == ["dependent", "independent", "dependent"]
    assert [r["labels"]["period"] for r in rows] == ["none", "yr", "ly"]
    last = rows[-1]["messages"][0]["content"]
    assert "Question: shu jebet mn Hibou hal shaher?" in last and "Question: merci" in last
    assert last.endswith("Question: w el sene el madye?\nReply:")
    assert "Question: w el sene el madye?" not in rows[1]["messages"][0]["content"]  # no later turn leaks in


def test_two_chats_that_share_their_first_turns_give_that_row_once():
    first = _job("z1")
    second = _job("z2", first["turns"][:2] + [_turn("adesh sarafet hal shaher", "total;;tm", "SELECT x")])
    rows = b.examples([first, second], {j["id"]: [t["question"] for t in j["turns"]] for j in (first, second)})
    answers = Counter(r["messages"][1]["content"] for r in rows)
    assert answers["REPLY: Walaw!"] == 1 and answers["SELECT x"] == 1 and len(rows) == 4


def test_a_failed_a_changed_or_an_unknown_chat_is_refused_and_a_dropped_one_gives_nothing():
    job = _job()
    questions = [t["question"] for t in job["turns"]]
    assert b.examples([job], {"z1": None}) == []
    with pytest.raises(c.DraftError):
        b.examples([_job(passed=False)], {"z1": questions})
    with pytest.raises(c.DraftError):
        b.examples([job], {"z1": questions[:-1] + ["w el shaher el madi?"]})
    with pytest.raises(c.DraftError):
        b.examples([job], {"z9": questions})


def test_set_b_lines_are_caught_but_a_bare_thanks_is_anyones():
    chats = [c.Chat("x1", "keep", 12, "ar", (c.Turn("merci", "reply;Walaw!"),
                                             c.Turn("Adesh  sarafet 3al dining?", "cat;Dining;"))),
             c.Chat("x2", "keep", 12, "ar", (c.Turn("adesh sarafet 3al shopping", "cat;Shopping;"),
                                             c.Turn("w hal shaher?", "cat;Shopping;tm")))]  # fmt: skip
    found = b.set_b_copies(chats, frozenset({"merci", "adesh sarafet 3al dining?"}))
    assert found == ["x1: Adesh  sarafet 3al dining?"]


def test_the_drafts_spread_one_to_six_turns_and_mark_only_questions_as_new_subjects():
    chats = b.read_drafts()
    follow_ups = [chat for chat in chats if chat.part in b.FOLLOW_UP_TITLES and chat.part not in b.ALONE]
    alone = [chat for chat in chats if chat.part in b.ALONE]  # one-question chats (g14, 2026-12-13): her Foodies lines were asked alone
    assert alone and all(len(chat.earlier) == 0 for chat in alone)
    spread = Counter(len(chat.earlier) for chat in follow_ups)
    assert set(spread) == {1, 2, 3, 4, 5, 6} and max(len(ch.earlier) for ch in chats) <= c.MAX_EARLIER
    # The thin 3-6 buckets get most of ft14's own chats. The later batches (subspend .. g16, ft15-ft17) are short on
    # purpose: her one-question lines and "akid? / kezeb" pushback after one answer. Counted over every file, their
    # 153 g16 chats moved the share to 49% with the long chats unchanged (1,058 -> 1,059).
    ft14_files = {f"drafts_{name}.txt" for name in b.FILES[: b.FILES.index("longchats") + 1]}
    ft14_ids = {chat.id for chat in b.read_drafts(tuple(p for p in b.DRAFTS if p.name in ft14_files))}
    ft14_spread = Counter(len(chat.earlier) for chat in follow_ups if chat.id in ft14_ids)
    assert sum(ft14_spread[n] for n in (3, 4, 5, 6)) >= sum(ft14_spread.values()) / 2
    marked = [turn for chat in chats for turn in chat.turns if turn.flag == b.NEW_SUBJECT]
    # a new subject is a question, a refusal or a question back (none answers the turn before); never a talk reply
    assert marked and all(turn.form in ("SQL", "UNSUPPORTED", "CLARIFY") for turn in marked)
    assert all(chat.turns[0].flag != b.NEW_SUBJECT for chat in chats)  # the first turn is never a row
    if b.SET_B.exists():
        assert b.set_b_copies(chats) == []


def test_the_three_follow_up_lookups_her_failures_needed():
    over = c.build_gold(c.Turn("w over 20$?", "receipts;>20;tm;"), 30)
    assert over.endswith("AND total_usd > 20") and "COUNT(*) AS receipt_count" in over
    assert "total_usd >" not in c.build_gold(c.Turn("kam fatoura?", "receipts;;tm;"), 30)
    with pytest.raises(c.DraftError, match="not an amount"):
        c.build_gold(c.Turn("x", "receipts;croissant;tm;"), 30)
    at = c.build_gold(c.Turn("how many croissants?", "pieces;croissant;yr;Cafe Younes"), 30)
    assert "item_name = 'croissant' AND vendor = 'Cafe Younes'" in at and "SUM(quantity)" in at
    assert "vendor" not in c.build_gold(c.Turn("kam croissant?", "pieces;croissant;yr"), 30)
    week = c.build_gold(c.Turn("aday m3adal bl jem3a", "weekavg;;yr;"), 30)
    assert "date_trunc('week', receipt_date) AS week" in week and "AVG(week_total_usd)" in week
    assert "date_trunc('year', CURRENT_DATE)" in week


@pytest.mark.parametrize("today, start, end", [
    (date(2027, 1, 16), "2027-01-16", "2027-01-18"),  # a Saturday: this weekend (the C36 test's gold)
    (date(2026, 1, 11), "2026-01-10", "2026-01-12"),  # a Sunday: this weekend
    (date(2026, 1, 14), "2026-01-10", "2026-01-12"),  # a Wednesday: the last one
])
def test_the_weekend_is_this_one_on_a_saturday_or_sunday_else_the_last(today, start, end):
    from research.dataset import ft6_chats as c
    assert c.period_sql("wknd", today) == f"receipt_date >= '{start}' AND receipt_date < '{end}'"


def test_the_end_of_this_month_starts_on_the_21st_and_ekher_shaher_stays_last_month():
    from research.dataset import ft6_chats as c
    etm = c.period_sql("etm", date(2026, 9, 28))
    assert "date_trunc('month', CURRENT_DATE) + INTERVAL '20 days'" in etm and "+ INTERVAL '1 month'" in etm
    assert c.period_sql("lm", date(2026, 9, 28)).startswith("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'")


def _asked(question, form):
    return {"question": question, "outcome": {"form": form}}


def test_a_turn_the_app_answers_itself_is_found():
    after_query = [_asked("shu 3 aktar shaghlet jebton?", "SQL")]
    assert b.app_takes_turn(after_query, "w ghayro")  # assistant_service._what_else
    assert b.app_takes_turn(after_query, "ma fhemet, shra7le aktar")  # _explain_again
    assert not b.app_takes_turn(after_query, "w el be2e?")  # not in follow_ups' list: the model writes it
    assert not b.app_takes_turn([_asked("hi", "REPLY")], "w ghayro")  # no query before: the model gets it
    assert not b.app_takes_turn([_asked("kam?", "SQL"), _asked("hi", "REPLY")], "ma fhemet")  # not right after one


def test_a_one_question_chat_trains_its_only_turn_and_others_skip_the_first():
    jobs = [j for j in c.read_jobs(b.jobs_file("g14"))]
    reviewed = {j["id"]: [t["question"] for t in j["turns"]] for j in jobs}
    rows = b.examples(jobs, reviewed)
    by_part = Counter(r["labels"]["chat_kind"] for r in rows)
    alone = [j for j in jobs if j["part"] in b.ALONE]
    assert by_part["shortalone"] == len(alone) and all(len(j["turns"]) == 1 for j in alone)
    two = [j for j in jobs if j["part"] not in b.ALONE]
    assert sum(by_part[p] for p in by_part if p not in b.ALONE) == sum(len(j["turns"]) - 1 for j in two)
