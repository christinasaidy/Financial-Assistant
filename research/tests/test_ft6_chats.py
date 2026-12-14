"""Fine-tune 6, batch 3 (research/dataset/ft6_chats.py): chats for the conversation failures of her own chat.

The draft checks read raw/ft6/batch3 (drafts.txt, and jobs.jsonl from --prepare, which ran every turn of every chat
through the app); they are skipped when the raw folder is not there (it is git-ignored).
"""

import json
import re
from collections import Counter
from datetime import date
from types import SimpleNamespace

import pytest

from app.domain.assistant import checks, follow_ups
from app.domain.assistant.prompt import Exchange
from app.infrastructure.sql.query_rules import months_ago, weeks_ago

from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import history

HAVE_DRAFTS = c.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch3/drafts.txt here")
CHATS = c.read_drafts() if HAVE_DRAFTS else []
HAVE_JOBS = c.JOBS_FILE.exists()
needs_jobs = pytest.mark.skipif(not (HAVE_DRAFTS and HAVE_JOBS), reason="no raw/ft6/batch3/jobs.jsonl here")
JOBS = {j["id"]: j for j in c.read_jobs()} if HAVE_JOBS else {}
TEST_USERS = range(900, 1000)
LISTS = ("boughtat", "list", "listitems", "shops", "shopscat", "where", "places", "dates")  # the list kinds
CURRENCY = re.compile(r"_(usd|lbp)$")
# The question back for "that's wrong" with nothing said (C6, genders.FORMS; the English ones stored with it).
C6_BACK = ("CLARIFY: shu baddak ta3ref bel zabt?", "CLARIFY: shu baddik ta3rfe bel zabt?",
           "CLARIFY: shu el ma2soud bel zabt?", "CLARIFY: What exactly would you like to know?")  # fmt: skip


def parts(turn):
    return c.gold_parts(turn.gold) if turn.form == "SQL" else None


def in_part(part):
    return [chat for chat in CHATS if chat.part == part]


# --- the drafts ---


@needs_drafts
def test_each_part_has_the_chats_the_plan_asks_for():
    counted = Counter(chat.part for chat in CHATS)
    for part, wanted in c.WANTED.items():
        assert counted[part] >= wanted, part


@needs_drafts
def test_every_chat_is_a_batch_1_to_4_user_and_its_split_follows_the_user():
    assert not [chat.id for chat in CHATS if chat.user in TEST_USERS]
    assert {chat.split for chat in CHATS if chat.user in w.VALIDATION} == {"validation"}
    assert {chat.split for chat in CHATS if chat.user not in w.VALIDATION} == {"train"}
    assert 0.05 <= sum(chat.split == "validation" for chat in CHATS) / len(CHATS) <= 0.2


@needs_drafts
def test_mostly_arabizi_with_some_mixed_and_some_english():
    counted = Counter(chat.language for chat in CHATS)
    assert counted["ar"] / len(CHATS) >= 0.5
    assert counted["en"] / len(CHATS) >= 0.1
    assert counted["mix"] >= 5


@needs_drafts
def test_every_chat_has_1_to_5_earlier_turns_and_a_plain_chat_4_or_5_turns():
    assert all(1 <= len(chat.earlier) <= c.MAX_EARLIER for chat in CHATS)
    assert all(len(chat.turns) in (4, 5) for chat in in_part("plain"))


@needs_drafts
def test_no_turn_is_one_the_app_answers_itself():
    asked = [t.question for chat in CHATS for t in chat.turns]
    assert not [q for q in asked if follow_ups.is_what_else(q) or follow_ups.is_explain_again(q)]


@needs_drafts
def test_no_turn_copies_a_test_question_and_no_wording_problem():
    assert c.test_copies(c.all_questions(CHATS)) == {}
    assert {chat.id: p for chat in CHATS if (p := c.wording_problems(chat))} == {}


@needs_drafts
def test_no_final_question_more_than_twice_and_never_twice_with_the_same_history():
    assert w.copies([chat.final.question for chat in CHATS]) == {}
    assert c.same_history_copies(CHATS) == {}


@needs_drafts
def test_her_chat_shops_and_items_are_not_used():
    hers = ("ABC", "H&M", "Sushi Co", "Roadster", "Cafe Younes", "Dunkin", "Burger House", "Spinneys")
    asked = " ".join(t.question + " " + t.gold for chat in CHATS for t in chat.turns)
    assert not [name for name in hers if name.lower() in asked.lower()]
    assert not [word for word in ("dekhan", "bayd", "banadura", "benzine", "pizza", "spaghetti", "fuel")
                if re.search(rf"(?<![a-z]){word}(?![a-z])", asked.lower())]  # fmt: skip


@needs_drafts
def test_the_follow_up_words_vary():
    counts = c.variant_counts(CHATS)
    for group in ("last month", "this month", "this week / last week", "this year", "two ago", "and / then", "shop",
                  "currency", "wrong", "trend"):  # fmt: skip
        used = {v: n for v, n in counts[group].items() if n}
        assert len(used) >= 3, group
    last_month = {v: n for v, n in counts["last month"].items() if v != "last month"}
    assert max(last_month.values()) / sum(last_month.values()) <= 0.6


@needs_drafts
def test_a_wrong_reply_is_only_an_earlier_turn_of_a_retry_chat():
    wrong = [(chat.part, n == len(chat.turns) - 1) for chat in CHATS for n, t in enumerate(chat.turns) if t.wrong]
    assert wrong and {part for part, _ in wrong} == {"retry"} and not any(final for _, final in wrong)


# --- what each part teaches ---


@needs_drafts
def test_a_follow_up_after_a_list_keeps_the_list_and_changes_one_thing():
    for chat in in_part("list"):
        before, after = parts(chat.earlier[-1]), parts(chat.final)
        assert before[0] in LISTS, chat.id
        assert after[0] == before[0], chat.id  # the list's kind, never a total
        changed = [i for i in (1, 2, 3) if before[i] != after[i]]
        assert len(changed) == 1, chat.id


@needs_drafts
def test_only_usd_or_only_lbp_is_kept_unless_the_follow_up_names_a_currency():
    for chat in in_part("currency"):
        final = parts(chat.final)
        named = bool(re.search(r"dollar|lira|lbp|lebnene|usd", chat.final.question.lower()))
        currency = CURRENCY.search(final[0])
        assert currency, chat.id
        if named:
            word = "lbp" if re.search(r"lira|lbp|lebnene", chat.final.question.lower()) else "usd"
            assert currency.group(1) == word, chat.id
        else:
            before = next(parts(t) for t in reversed(chat.earlier) if t.form == "SQL")
            assert CURRENCY.search(before[0]).group(1) == currency.group(1), chat.id


@needs_drafts
def test_mn_shahrein_alone_is_that_month_and_with_la_hala2_the_last_two():
    seen = Counter()
    for chat in CHATS:
        for turn in chat.turns:
            if turn.form != "SQL":
                continue
            period = parts(turn)[2]
            if months_ago(turn.question) == 2:
                assert period == "m2", (chat.id, turn.question)
                seen["month"] += 1
            elif weeks_ago(turn.question) == 2:
                assert period == "w2", (chat.id, turn.question)
                seen["week"] += 1
            elif re.search(r"mn (shahrein|shahrain|shahren) la", turn.question):
                assert period == "l2m", (chat.id, turn.question)
                seen["two months"] += 1
            elif re.search(r"mn (jem3ten|jeme3ten|jeme3tain) la", turn.question):
                assert period == "l2w", (chat.id, turn.question)
                seen["two weeks"] += 1
    assert seen["month"] >= 8 and seen["week"] >= 3 and seen["two months"] >= 2 and seen["two weeks"] >= 2


@needs_drafts
def test_a_follow_up_with_no_period_keeps_the_previous_one():
    for chat in CHATS:
        if chat.role != "dependent" or chat.form != "SQL" or chat.part == "retry":
            continue
        before = next((parts(t) for t in reversed(chat.earlier) if t.form == "SQL"), None)
        if not checks.names_a_period(chat.final.question, own_time=False):
            assert parts(chat.final)[2] == before[2], chat.id


@needs_drafts
def test_trend_chats_end_in_a_trend_or_a_price_history_of_the_same_kind():
    for chat in in_part("trend"):
        before, after = parts(chat.earlier[-1]), parts(chat.final)
        assert after[0].startswith("trend") or after[0] == "history", chat.id
        assert before[0].startswith("trend") == after[0].startswith("trend"), chat.id
        assert before[2] == after[2], chat.id  # the period is kept


@needs_drafts
def test_a_retry_asks_back_only_when_the_user_names_nothing_to_fix():
    finals = Counter()
    for chat in in_part("retry"):
        said = chat.final.question
        names_something = (checks.names_a_period(said, own_time=False) or bool(re.search(
            r"kam mara|adesh|aday|how many|mata3em|restaurants|masari|azdi|(?<!what )i meant|3am ehki", said.lower())))
        if chat.form == "CLARIFY":
            assert not names_something, chat.id
            assert c.build_gold(chat.final, chat.user) in C6_BACK
        else:
            assert names_something, chat.id
        finals[chat.form] += 1
    assert finals["CLARIFY"] >= 4 and finals["SQL"] >= 12


@needs_drafts
def test_a_retry_keeps_the_first_questions_filters_and_fixes_one_thing():
    """The fix is never the wrong earlier query again, and keeps what the first question named."""
    for chat in in_part("retry"):
        if chat.form != "SQL":
            continue
        first = chat.turns[0]
        assert not (first.wrong and first.gold == chat.final.gold), chat.id
        if first.wrong:
            continue  # its gold is what the model wrongly did; the final one is what the question asked
        before, after = parts(first), parts(chat.final)
        assert sum(before[i] != after[i] for i in (0, 1, 2, 3)) >= 1, chat.id
        assert before[2] == after[2] or checks.names_a_period(chat.final.question, own_time=False), chat.id


@needs_drafts
def test_an_independent_final_states_what_it_needs_as_the_history_rules_say():
    """history.py's own rule for chats that ignore their history: no period after one, no filter after one."""
    for chat in CHATS:
        if chat.role != "independent":
            continue
        assert chat.form == "SQL" and not any(t.wrong for t in chat.turns), chat.id
        source = next(t for t in reversed(chat.earlier) if t.form == "SQL")
        src, fin = parts(source), parts(chat.final)
        assert fin[2] != "none" or src[2] == "none", chat.id
        assert fin[1] or fin[3] or not (src[1] or src[3]), chat.id
        assert (src[0], src[1], src[3]) != (fin[0], fin[1], fin[3]), chat.id


# --- the app ---


@needs_jobs
def test_every_turn_went_through_the_app_and_was_taken_at_once_with_rows():
    assert set(JOBS) == {chat.id for chat in CHATS}
    for chat in CHATS:
        job = JOBS[chat.id]
        assert [t["question"] for t in job["turns"]] == [t.question for t in chat.turns], chat.id
        assert [t["gold"] for t in job["turns"]] == [t.gold for t in chat.turns], chat.id
        assert job["passed"], chat.id
        for n, entry in enumerate(job["turns"]):
            assert entry["outcome"]["attempts"] == 1 and not entry["outcome"]["problems"], (chat.id, n)
            assert entry["outcome"]["history"] == n, (chat.id, n)  # the app keeps every earlier turn
            if entry["outcome"]["form"] == "SQL":
                assert entry["outcome"]["rows"] > 0 and entry["shown"], (chat.id, n)


@needs_jobs
def test_check_4_sends_back_the_old_shortcut_wherever_it_applies():
    """A total after a purchase list, or both currencies after "bel dollar / bel lira", on a short follow-up."""
    applies = 0
    for chat in CHATS:
        job = JOBS[chat.id]
        before = chat.earlier[-1]
        if "shortcut" not in job or not checks.is_short_follow_up(chat.final.question):
            continue
        listed = parts(before)[0] in ("boughtat", "list", "listitems") and not checks.asks_a_measure(
            chat.final.question)
        kept_currency = checks.names_a_currency(before.question) and not checks.names_a_currency(chat.final.question)
        if listed or kept_currency:
            applies += 1
            assert job["shortcut"]["sent_back"], chat.id
    assert applies >= 30


# --- the code ---


def test_a_chat_is_read_with_its_turns_flags_and_role(tmp_path):
    path = tmp_path / "drafts.txt"
    path.write_text("# a comment\n@ x1 | list | 12 | ar | ⚠ why\n> shu jebet? | list;;tm\n= w ekher shaher? | list;;lm"
                    " | ⚠ new\n\n@ x2 | retry | 12 | en | indep\n> how much? | !total;;tm\n= wrong | clarify;"
                    "What exactly would you like to know?\n", encoding="utf-8")  # fmt: skip
    first, second = c.read_drafts(path)
    assert (first.id, first.flag, first.role, first.final.flag, len(first.earlier)) == ("x1", "why", "dependent", "new", 1)
    assert (second.role, second.turns[0].wrong, second.turns[0].gold, second.form) == ("independent", True,
                                                                                       "total;;tm", "CLARIFY")


@pytest.mark.parametrize("text", [
    "@ x | list | 12 | ar\n= a | list;;tm\n= b | list;;tm\n",  # two finals
    "@ x | list | 12 | ar\n> a | list;;tm\n",  # no final
    "@ x | list | 12 | ar\n= a | list;;tm\n> b | list;;tm\n",  # the final not last
    "@ x | list | 12 | ar\n> a | !list;;tm\n= b | list;;tm\n",  # a wrong reply outside a retry chat
    "@ x | retry | 12 | ar\n> a | list;;tm\n= b | !list;;tm\n",  # a wrong final reply
    "@ x | list | 12 | ar\n" + "> a | list;;tm\n" * (c.MAX_EARLIER + 1) + "= b | list;;tm\n",  # one earlier turn past the app's 6
    "@ x | talk | 12 | ar\n> a | list;;tm\n= b | list;;tm\n",  # an unknown part
    "@ x | list | 950 | ar\n> a | list;;tm\n= b | list;;tm\n",  # a test user
    "@ x | list | 12 | ar | indip\n> a | list;;tm\n= b | list;;tm\n",  # an unknown header field
])
def test_a_bad_chat_is_refused(tmp_path, text):
    path = tmp_path / "drafts.txt"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(c.DraftError):
        c.read_drafts(path)


def test_a_month_named_without_a_year_is_the_latest_one():
    today = date(2026, 3, 19)
    assert c.period_sql("mon:11", today) == "receipt_date >= '2025-11-01' AND receipt_date < '2025-12-01'"
    assert c.period_sql("mon:3", today) == "receipt_date >= '2026-03-01' AND receipt_date < '2026-04-01'"
    assert c.period_sql("mon:12", date(2027, 12, 5)) == "receipt_date >= '2027-12-01' AND receipt_date < '2028-01-01'"
    assert c.period_sql("m2", today) == w.PERIODS["m2"]
    with pytest.raises(c.DraftError):
        c.period_sql("someday", today)


def test_one_currency_builders_return_only_that_value():
    data = w.user_data(12)
    p = w.PERIODS["lm"]
    assert c.BUILDERS["total_usd"]("", p, "", data) == f"SELECT SUM(total_usd) AS total_spent_usd FROM receipts WHERE {p}"
    assert c.BUILDERS["shop_lbp"]("Coral", p, "", data) == (
        f"SELECT SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE vendor = 'Coral' AND {p}")
    assert c.BUILDERS["shops_lbp"]("", p, "", data) == (
        f"SELECT vendor, SUM(total_lbp) AS total_spent_lbp FROM receipts WHERE {p} GROUP BY vendor "
        "ORDER BY total_spent_lbp DESC")
    assert c.BUILDERS["cat_usd"]("Groceries", p, "", data) == (
        f"SELECT SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category = 'Groceries' AND {p}")
    assert c.BUILDERS["item_usd"]("tuna", p, "Hibou", data) == (
        f"SELECT SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE item_name = 'tuna' AND vendor = 'Hibou' "
        f"AND {p}")


def test_the_shop_builders_are_ft6_words_ones_when_no_shop_is_named():
    data = w.user_data(37)
    assert c.BUILDERS["history"]("croissant", "", "", data) == w.BUILDERS["history"]("croissant", "", "", data)
    assert c.BUILDERS["listitems"]("croissant", "", "", data) == w.BUILDERS["listitems"]("croissant", "", "", data)
    at = c.BUILDERS["history"]("croissant", "", "Wooden Bakery", data)
    assert at.count("vendor = 'Wooden Bakery'") == 2  # the latest currency is the shop's, and so are the rows


def test_the_history_is_what_the_app_keeps_and_carries_what_was_shown():
    pairs = [(f"question {n} " + "x" * 900, f"SELECT {n}", f"shown {n}") for n in range(8)]
    kept = c.as_exchanges(pairs)
    expected = history.as_exchanges([(q, r) for q, r, _ in pairs])
    assert [(e.question, e.reply) for e in kept] == [(e.question, e.reply) for e in expected]
    assert len(kept) == 6 and kept[-1].shown == "shown 7"
    short = c.as_exchanges([(f"q{n}", f"SELECT {n}", "") for n in range(8)])
    assert [e.question for e in short] == [f"q{n}" for n in range(2, 8)]  # at most 6 exchanges, the oldest dropped
    back = c.as_exchanges([("ghalat", "CLARIFY: shu el ma2soud bel zabt?", "")])
    assert back == [Exchange("ghalat", "CLARIFY: shu el ma2soud bel zabt?", "shu el ma2soud bel zabt?")]


def test_a_question_back_is_in_the_users_form_and_checked_by_the_app_in_the_neutral_one():
    turn = c.Turn("ghalat", "clarify;shu baddak ta3ref bel zabt?")
    assert c.build_gold(turn, 12) == "CLARIFY: shu baddak ta3ref bel zabt?"  # a man
    assert c.build_gold(turn, 14) == "CLARIFY: shu baddik ta3rfe bel zabt?"  # a woman
    assert c.build_gold(turn, 16) == "CLARIFY: shu el ma2soud bel zabt?"  # not given
    assert c.app_reply(c.drafted(turn)) == "CLARIFY: shu el ma2soud bel zabt?"  # what the app is asked to take
    assert c.drafted(turn) == "CLARIFY: shu baddak ta3ref bel zabt?"
    assert c.app_reply("SELECT 1") == "SELECT 1"
    with pytest.raises(c.DraftError):
        c.build_gold(c.Turn("x", "clarify;baddak tshuf shi?"), 14)


def test_the_shortcut_is_the_total_or_both_currencies():
    assert c.shortcut(c.Turn("q", "boughtat;Hibou;lm")) == "shop;Hibou;lm"
    assert c.shortcut(c.Turn("q", "list;;tw")) == "total;;tw;"
    assert c.shortcut(c.Turn("q", "shop_usd;Hibou;lm")) == "shop;Hibou;lm;"
    assert c.shortcut(c.Turn("q", "bycat_lbp;;tm")) == "bycat;;tm;"
    assert c.shortcut(c.Turn("q", "trend;;yr")) is None
    assert c.shortcut(c.Turn("q", "clarify;x")) is None


def test_a_turn_passes_only_when_the_app_takes_it_at_once_with_rows():
    from app.domain.assistant.answer import ReplyForm

    ok = SimpleNamespace(problem=None)
    sql = c.Turn("q", "total;;tm")
    result = SimpleNamespace(rows=[(1,)])
    assert c._outcome(SimpleNamespace(attempts=[ok], result=result, reply=None), sql, "x")["passed"]
    assert not c._outcome(SimpleNamespace(attempts=[ok], result=SimpleNamespace(rows=[(0,)]), reply=None), sql,
                          "x")["passed"]  # fmt: skip
    assert not c._outcome(SimpleNamespace(attempts=[SimpleNamespace(problem="Keep the list"), ok], result=result,
                                          reply=None), sql, "x")["passed"]  # fmt: skip
    back = c.Turn("q", "clarify;shu baddak ta3ref bel zabt?")
    reply = SimpleNamespace(form=ReplyForm.CLARIFY, text="shu el ma2soud bel zabt?")
    assert c._outcome(SimpleNamespace(attempts=[ok], result=None, reply=reply), back,
                      "CLARIFY: shu el ma2soud bel zabt?")["passed"]  # fmt: skip
    assert not c._outcome(SimpleNamespace(attempts=[ok], result=None, reply=reply), back,
                          "CLARIFY: shu baddak ta3ref bel zabt?")["passed"]  # fmt: skip


def test_a_short_test_question_copied_exactly_is_found():
    assert "w el shaher el madi?" in c.test_copies(["w el shaher el madi?", "tab w bi tamouz shu jebet mn honik?"])


def test_the_app_answers_what_else_and_explain_again_itself_but_not_a_correction():
    assert c.app_answers_itself("w ghayro?") and c.app_answers_itself("ma fhemet")
    assert not c.app_answers_itself("ghalat") and not c.app_answers_itself("la2 msh hek azdi, bas el mata3em")


def _job(passed=True):
    turns = [{"question": "shu jebet mn Hibou hal shaher?", "gold": "boughtat;Hibou;tm", "wrong": False,
              "gold_reply": "SELECT a", "shown": "Hayde el natije: ...", "outcome": {"rows": 2, "form": "SQL"}},
             {"question": "w ekher shaher?", "gold": "boughtat;Hibou;lm", "wrong": False, "gold_reply": "SELECT b",
              "shown": "", "outcome": {"rows": 1, "form": "SQL"}}]  # fmt: skip
    return {"id": "z1", "part": "list", "user": 12, "language": "ar", "role": "dependent", "today": "2026-03-19",
            "names": {"items": ["tuna"], "vendors": ["Hibou"], "categories": ["Groceries"]}, "turns": turns,
            "passed": passed}  # fmt: skip


def test_replay_builds_the_chat_as_the_app_sends_it_and_refuses_a_changed_or_failed_one():
    job = _job()
    (row,) = c.examples([job], {"z1": ["shu jebet mn Hibou hal shaher?", "w ekher shaher?"]})
    prompt = row["messages"][0]["content"]
    assert "Earlier in this chat:\nQuestion: shu jebet mn Hibou hal shaher?\nReply: SELECT a\n" in prompt
    assert prompt.endswith("Question: w ekher shaher?\nReply:") and "Hayde el natije" not in prompt
    assert row["messages"][1]["content"] == "SELECT b"
    labels = row["labels"]
    assert (labels["spec"], labels["history"], labels["history_role"], labels["kind"], labels["split"],
            labels["period"]) == ("ft6-ch-z1", 1, "dependent", "sql", "train", "lm")  # fmt: skip
    assert c.examples([job], {"z1": None}) == []
    with pytest.raises(c.DraftError):
        c.examples([job], {"z1": ["shu jebet mn Hibou hal shaher?", "w el shaher li mara2?"]})
    with pytest.raises(c.DraftError):
        c.examples([_job(passed=False)], {"z1": ["shu jebet mn Hibou hal shaher?", "w ekher shaher?"]})
    with pytest.raises(c.DraftError):
        c.examples([job], {"z9": []})


def test_the_review_file_puts_flagged_chats_first(tmp_path):
    chats = [c.Chat("a1", "list", 12, "ar", (c.Turn("shu jebet hal jemaa?", "list;;tw"),
                                             c.Turn("w el jemaa el madye?", "list;;lw"))),
             c.Chat("a2", "list", 12, "ar", (c.Turn("shu jebet hal jemaa?", "list;;tw"),
                                             c.Turn("w mn shahrein?", "list;;m2", "⚠ mine")))]  # fmt: skip
    jobs = [{"id": "a1", "passed": True, "turns": []}, {"id": "a2", "passed": True, "turns": []}]
    text = c.review(jobs, tmp_path / "review.md", chats)
    flagged, rest = text.split("## A follow-up after a list")
    assert "`a2`" in flagged and "mine" in flagged and "`a1`" in rest
    assert "**w el jemaa el madye?** → SQL: everything bought, last week" in rest


def test_the_audit_counts_parts_copies_and_variants():
    chats = [c.Chat(f"a{n}", "list", 12, "ar", (c.Turn("shu jebet hal jemaa?", "list;;tw"),
                                                c.Turn("w el jemaa el madye?", "list;;lw"))) for n in range(3)]  # fmt: skip
    found = c.audit(chats, mix=[("w el jemaa el madye?", "SQL")])
    assert found["counts by part"] == {"list": 3}
    assert found["copies with the same history"] == {"w el jemaa el madye (after 1 turns)": 3}
    assert found["variants"]["this week / last week"]["el jemaa el madye"] == 3


def test_wording_problems_find_a_speaker_form_a_rejected_spelling_and_a_turn_the_app_answers_but_keep_her_spelling():
    chat = c.Chat("b1", "list", 12, "ar", (c.Turn("adesh def3a 3al baskawit hal sene?", "total;;yr"),
                                           c.Turn("w ghayro?", "list;;yr"), c.Turn("shu jebet mn Carrefour el shaher li ata3?", "list;;lm")))
    found = " / ".join(c.wording_problems(chat))
    assert "turn 1: speaker form def3a" in found and "turn 1: rejected spelling baskawit" in found
    assert "turn 2: the app answers it itself" in found
    assert "turn 3" not in found  # "shu" stays: ft6 rows keep her exact wording (the lead, 2026-11-27)


def test_the_app_is_asked_a_question_back_in_the_neutral_form_with_the_chat_so_far():
    from app.domain.assistant.answer import ReplyForm

    standin, seen = c.StandIn(), []

    def run_question(user_id, question, history):
        seen.append((standin.answer, [e.question for e in history]))
        reply = SimpleNamespace(form=ReplyForm.CLARIFY, text=standin.answer.split(": ", 1)[1])
        return SimpleNamespace(attempts=[SimpleNamespace(problem=None)], result=None, reply=reply)

    services = SimpleNamespace(assistant=SimpleNamespace(run_question=run_question))
    turn = c.Turn("ghalat", "clarify;shu baddak ta3ref bel zabt?")
    found, shown, checked = c._app_turn(services, 1, standin, turn, c.build_gold(turn, 14),
                                        [("shu jebet hal jemaa?", "SELECT 1", "Hayde el natije:")])  # fmt: skip
    assert seen == [("CLARIFY: shu el ma2soud bel zabt?", ["shu jebet hal jemaa?"])]
    assert found["passed"] and found["history"] == 1 and shown == "shu el ma2soud bel zabt?"
