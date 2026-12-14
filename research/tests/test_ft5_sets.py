"""Fine-tune 5's test sets as approved (design: research/evaluation/data/ft5_design.md, approved 2026-11-23).

Offline checks: no database. The gold is run through the app in test_ft5_run.py.
"""

import json
import re
from collections import Counter

import pytest
import sqlglot
from sqlglot import exp

from app.domain.assistant.prompt import VIEW_CATEGORIES, Gender
from app.infrastructure.sql.sql_guard import SqlGlotGuard

from research.dataset import shop_names
from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue
from research.dataset.users import GENDER_USERS
from research.evaluation import ft5_leak, ft5_scoring, ft5_sets
from research.evaluation.ft5_sets import (
    SetError,
    load_answers,
    load_behaviours,
    load_chats,
    load_names,
    load_users,
    make_test_user,
    rejected_in,
)

CHATS, NAMES, BEHAVIOURS, ANSWERS, USERS = load_chats(), load_names(), load_behaviours(), load_answers(), load_users()
TURNS = [turn for chat in CHATS for turn in chat.turns]
HELD = [q for q in NAMES if q.side == "held_out"]
EVERY = TURNS + NAMES + BEHAVIOURS
TEXTS = [q.question for q in EVERY] + [a.question for a in ANSWERS]
# The rulings part of the behaviours set, as in the design's table (section 3).
RULINGS = {
    "a named month": 3, "only USD": 2, "only LBP": 3, "paid in lira": 2, "pharmacy CLARIFY": 2,
    "el saydaliye with one pharmacy": 1, "el saydaliyet": 2, "saydaliyet X": 1, "el supermarket / el mat3am": 3,
    "ekher marra": 4, "3adatan": 5, "so far": 2, "how often": 2, "how many times": 2, "the end of": 2,
    "bi ekher el shaher alone": 1, "weekend": 2, "answer + advice": 2,
    "advice with no period": 2, "bills are not visits": 3,
}  # fmt: skip
NUMBER_WORDS = ("tlet shhour", "shahrain", "jem3ten", "ekher khames iyem", "tlet jema3", "arba3 shhour")
CATALOGUE = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))


def test_set_sizes_are_the_approved_ones():
    assert len(CHATS) == 40
    assert 120 <= len(TURNS) <= 150
    assert all(2 <= len(chat.turns) <= 5 for chat in CHATS)
    pairs = {q.pair for q in NAMES}
    assert len(pairs) == 33 and len(NAMES) == 66
    assert sum("no_accent" in q.tags for q in HELD) == 3
    assert len([q for q in BEHAVIOURS if q.id.startswith("B")]) == sum(RULINGS.values()) == 46
    assert len([q for q in BEHAVIOURS if q.id.startswith("K")]) == 34
    assert len(ANSWERS) == 40


def test_every_ruling_has_its_approved_count():
    found = Counter()
    for question in [q for q in BEHAVIOURS if q.id.startswith("B")]:
        groups = [g for g in RULINGS if question.behaviour.startswith(g)]
        assert len(groups) == 1, question.id
        found[groups[0]] += 1
    assert found == Counter(RULINGS)


def test_every_new_kind_is_asked_at_least_twice():
    kinds = Counter(re.match(r"kind (M\d+)", q.behaviour).group(1) for q in BEHAVIOURS if q.id.startswith("K"))
    assert sorted(kinds, key=lambda k: int(k[1:])) == [f"M{n}" for n in range(1, 16)]
    assert min(kinds.values()) >= 2


def test_no_unruled_or_dropped_case_is_tested():
    # Not ruled yet (2026-11-23): named years, and "el tene" = the other shop, "hedek el mat3am", comparison follow-ups.
    # Dropped by her (2026-11-23): the quarter.
    assert not [q.id for q in BEHAVIOURS if "quarter" in q.behaviour.lower()]
    for text in TEXTS:
        assert not re.search(r"quarter|robe3|rebe3|trimestre", text.lower()), text
        assert not re.search(r"(?<!\d)20\d\d(?!\d)", text), text
        assert not re.search(r"(?<!teshreen )(?<!kanoun )(?<!\w)el tene(?!\w)", text.lower()), text
        assert "hedek el mat3am" not in text.lower(), text


OPENERS = ("la2", "la la", "ma fhemet", "mish hek", "msh hek", "mesh hek", "tab", "ok", "bel 3ade", "merci", "eh",
           "sorry", "yala")  # fmt: skip
PERIOD_WORDS = ("year", "month", "week", "sene", "shaher", "jem3a", "jemaa", "mn awal", "men awal", "mbereh", "lyom",
                "teshreen", "kanoun", "ayloul", "nisan", "adar", "shbat", "tammouz", "ab", "ayar", "7zayran", "weekend",
                "january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december")  # fmt: skip


def fronted(text: str) -> bool:
    """English-style topic fronting (her rule, 2026-11-23): a short head (at most 5 words) before the first , or :
    that is neither a time nor a discourse opener ("kousa, mn wen 3am jiba?")."""
    head = re.split(r"[,:]", text, maxsplit=1)
    if len(head) < 2 or len(head[0].split()) > 5:
        return False
    words = head[0].lower().strip()
    if words.startswith(OPENERS):
        return False
    return not any(re.search(rf"(?<!\w){w}(?!\w)", words) for w in PERIOD_WORDS)


def test_no_topic_fronting_in_arabizi_or_mixed_questions():
    lines = [q.question for q in EVERY if q.language != "en"] + [a.question for a in ANSWERS if a.language != "en"]
    assert [t for t in lines if fronted(t)] == []
    assert fronted("kousa, mn wen 3am jiba?") and fronted("Toters w Uber, how much each?")
    assert not fronted("el shaher el madi, aday sarafet?") and not fronted("tab, w Hibou?")


def test_test_users_are_never_training_users():
    training = {n for numbers in GENDER_USERS.values() for n in numbers}
    for user in USERS.values():
        assert 900 <= user.number <= 999
        assert user.number not in training


def test_held_out_names_are_held_out_and_of_the_shops_kind():
    held = USERS["T3H"]
    assert held.base == "T3" and held.number == USERS["T3"].number and held.today == USERS["T3"].today
    plan = make_test_user(USERS["T3"], CATALOGUE)
    for old, new in held.rename.items():
        assert old in plan.shops
        assert new in shop_names.pool(shop_names.SHOPS[old]["kind"], held_out=True), new
    assert len(set(held.rename.values())) == len(held.rename)
    for shop in {r.shop for r in plan.receipts}:  # every printed shop is renamed; bills, taxis and the like are not
        assert (shop in held.rename) == (shop_names.SHOPS[shop]["kind"] in shop_names.PRINTED), shop


def test_the_held_out_side_differs_only_in_the_names():
    for control, held in zip(NAMES[::2], NAMES[1::2]):
        assert (control.pair, control.side, held.side) == (held.pair, "control", "held_out")
        assert [a.reply for a in control.accept] == [a.reply for a in held.accept]
        for a, b in zip(control.accept, held.accept):
            if a.sql:
                assert b.sql == ft5_sets.renamed(a.sql, USERS["T3H"].rename)
        renamed = USERS["T3H"].rename
        for old, new in renamed.items():
            if old.lower() in control.question.lower():
                assert old.lower() not in held.question.lower(), control.pair


def test_language_shares():
    for name, items in (("chats", TURNS), ("names", HELD), ("behaviours", BEHAVIOURS), ("answers", ANSWERS)):
        share = Counter(q.language for q in items)
        n = len(items)
        assert share["arabizi"] / n >= 0.55, name
        assert share["en"] / n >= 0.15, name
        assert share["mixed"] / n >= 0.05, name
    turns = Counter(t.language for t in TURNS)
    assert turns["mixed"] / len(TURNS) >= 0.15


@pytest.mark.parametrize("word, least", [("sho", 8), ("shu", 8), ("mish", 4), ("mesh", 4), ("bs", 4), ("bas", 4)])
def test_spelling_floors(word, least):
    assert sum(bool(re.search(rf"(?<!\w){word}(?!\w)", t.lower())) for t in TEXTS) >= least


def test_numbers_as_words_and_lower_case_shops():
    assert sum(any(w in t.lower() for w in NUMBER_WORDS) for t in TEXTS) >= 6
    assert sum("lower_case" in q.tags for q in TURNS + HELD + BEHAVIOURS) >= 10


def test_no_rejected_spelling_anywhere():
    replies = [q.reply_text or "" for q in EVERY] + [a.reference for a in ANSWERS]
    assert [t for t in TEXTS + replies if rejected_in(t)] == []
    assert rejected_in("aday sarfet hal shaher") == ["sarfet"]  # the check itself works


def test_refused_follow_ups_are_unsupported_and_short():
    refused = [t for t in TURNS if t.behaviour.startswith("refused")]
    assert len(refused) >= 6
    for turn in refused:
        assert [a.reply.value for a in turn.accept] == ["unsupported"]
        assert turn.turn > 1 and len(turn.question.split()) <= 5


def test_chat_history_is_the_gold():
    for chat in CHATS:
        for number, turn in enumerate(chat.turns):
            assert len(turn.history) == number
            for earlier, exchange in zip(chat.turns, turn.history):
                assert exchange.question == earlier.question
                expected = earlier.accept[0].sql or earlier.reply_text or "UNSUPPORTED"
                assert exchange.reply == expected
                if earlier.accept[0].reply is not None and earlier.accept[0].reply.value == "clarify":
                    assert exchange.reply.startswith("CLARIFY: ")


def test_pharmacy_clarifies_name_both_pharmacies():
    for q in EVERY:
        if q.behaviour.startswith("pharmacy CLARIFY"):
            assert len(q.checks.clarify_names) == 2
            assert all(name.lower() in (q.reply_text or "").lower() for name in q.checks.clarify_names), q.id


def test_visits_leave_out_bills_subscriptions_and_their_rounding_lines():
    for q in EVERY:
        for a in q.accept:
            if a.sql and "COUNT(DISTINCT receipt_id)" in a.sql and "category_spending" in a.sql and "vendor IN" not in a.sql:
                # her call of 2026-12-05: the Subscriptions category and rides are left out too
                assert ("category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN ("
                        in a.sql), q.id  # fmt: skip


def test_only_usd_and_only_lbp_ask_for_exact_columns():
    for q in EVERY:
        only = re.match(r"(correction: )?only (USD|LBP)", q.behaviour) or "keeps only" in q.behaviour and (
            "USD" in q.behaviour or "LBP" in q.behaviour)  # fmt: skip
        assert q.checks.exact_columns == bool(only), q.id


def _literals(sql: str) -> set[str]:
    tree = sqlglot.parse_one(sql, read="postgres")
    return {lit.this for lit in tree.find_all(exp.Literal) if lit.is_string}


def test_every_gold_is_safe_and_names_only_what_the_user_has():
    guard = SqlGlotGuard()
    plans = {key: make_test_user(user, CATALOGUE) for key, user in USERS.items()}
    categories = set(CATALOGUE.default_categories) | set(CATALOGUE.private_categories) | set(VIEW_CATEGORIES)
    fixed = {"USD", "LBP", "g", "ml", "pcs", "month", "week", "year", ""}
    golds = [(q.user, a.sql) for q in EVERY for a in q.accept if a.sql] + [(a.user, a.sql) for a in ANSWERS]
    for user, sql in golds:
        guard.check(sql)
        plan = plans[user]
        known = set(plan.shops) | set(plan.items) | categories | fixed
        for literal in _literals(sql):
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d+( (day|week|month|year)s?)?", literal):
                continue
            assert literal in known, (user, literal, sql)


def test_answer_items_are_consistent():
    genders = Counter(a.gender for a in ANSWERS)
    assert genders == {Gender.WOMAN: 16, Gender.MAN: 16, Gender.NOT_GIVEN: 8}
    speaker = {"woman": Gender.WOMAN, "man": Gender.MAN, "not given": Gender.NOT_GIVEN}
    for item in ANSWERS:
        assert speaker[USERS[item.user].speaker] == item.gender, item.id
        assert ft5_scoring.wrong_gender_words(item.reference, item.gender) == (), item.id
        folded = " ".join(item.reference.lower().split())
        assert all(any(o.lower() in folded for o in fact.split("|")) for fact in item.must), item.id
        if item.language != "mixed":
            assert ft5_scoring.language_of(item.reference) in (item.language, "unclear"), item.id


def test_pass_marks_are_the_approved_ones():
    assert ft5_scoring.PASS_MARKS == {
        "chats": {"turns": 0.85, "whole_chats": 26, "refused": (5, 6)},
        "names": {"held_out": 0.90, "most_name_failures": 2},
        "behaviours": {"overall": 0.80, "hard_most_wrong": 1},
        "answers": {"numbers_first_try": 38, "must": 36, "gender": 40, "language": 40},
        "regression": {"below_fine_tune_4": 3},
    }


def test_frozen_files_have_not_changed():
    if not ft5_sets.FREEZE_FILE.exists():
        pytest.skip("Not frozen yet (after her review: python -m research.evaluation.ft5_sets --freeze)")
    import json

    assert ft5_sets.hashes() == json.loads(ft5_sets.FREEZE_FILE.read_text(encoding="utf-8"))


# --- the loader refuses malformed sets ---


def test_loader_refuses_a_bad_chat(tmp_path):
    bad = tmp_path / "chats.json"
    bad.write_text('{"chats": [{"id": "X", "user": "T1", "language": "arabizi", "turns": ['
                   '{"question": "a", "accept": [{"reply": "CLARIFY"}]}, {"question": "b", "accept": [{"reply": "UNSUPPORTED"}]}]}]}',
                   encoding="utf-8")  # fmt: skip
    with pytest.raises(SetError, match="history_reply"):
        load_chats(bad)
    bad.write_text('{"chats": [{"id": "X", "user": "T1", "language": "french", "turns": []}]}', encoding="utf-8")
    with pytest.raises(SetError):
        load_chats(bad)


def test_a_chat_holds_up_to_seven_turns(tmp_path):
    """6 earlier turns: the app's own history (DEFAULT_HISTORY_EXCHANGES); her ft7 chat failed 6 turns in."""
    def chat(n):
        turns = ", ".join('{"question": "q%d", "accept": [{"reply": "REPLY"}], "history_reply": "REPLY: ok"}' % i
                          for i in range(n))
        return '{"chats": [{"id": "X", "user": "T1", "language": "arabizi", "turns": [%s]}]}' % turns

    path = tmp_path / "c.json"
    path.write_text(chat(7), encoding="utf-8")
    assert len(load_chats(path)[0].turns) == 7
    path.write_text(chat(8), encoding="utf-8")
    with pytest.raises(SetError, match="2 to 7 turns"):
        load_chats(path)


def test_loader_reads_the_reply_not_check(tmp_path):
    path = tmp_path / "r.json"
    path.write_text('{"questions": [{"id": "B", "user": "T1", "language": "arabizi", "question": "wow", '
                    '"accept": [{"reply": "REPLY"}], "checks": {"reply_not": ["eh, ktir"]}}]}', encoding="utf-8")
    assert load_behaviours(path)[0].checks.reply_not == ("eh, ktir",)

def test_loader_refuses_a_clarify_check_without_its_text(tmp_path):
    bad = tmp_path / "b.json"
    bad.write_text('{"questions": [{"id": "B", "user": "T1", "language": "en", "question": "q", '
                   '"accept": [{"reply": "CLARIFY"}], "checks": {"clarify_names": ["A"]}}]}', encoding="utf-8")
    with pytest.raises(SetError, match="reply_text"):
        load_behaviours(bad)


def test_loader_refuses_a_non_test_user(tmp_path):
    bad = tmp_path / "u.json"
    bad.write_text('{"users": {"T": {"number": 12, "today": "2026-11-26", "speaker": "woman"}}}', encoding="utf-8")
    with pytest.raises(SetError, match="900-999"):
        load_users(bad)


# --- the leak check's own logic (on made-up data; the real check is test_ft5_leak.py, run by the lead) ---


def test_leak_check_finds_copies_and_long_shared_runs(tmp_path):
    training = ["Aday sarafet 3and Carrefour hal shaher?", "w el tene?",
                "please tell me exactly how much I spent at the bakery near home"]  # fmt: skip
    tests = ["aday   sarafet 3and carrefour hal shaher", "w el tene?", "aday sarafet 3and Hibou hal shaher?",
             "so tell me exactly how much I spent at the bakery near work"]  # fmt: skip
    found = ft5_leak.leaks(tests, training)
    assert len(found) == 2
    assert found[0].startswith("in training: aday")
    assert "shares 8 words" in found[1]
    rows = tmp_path / "x_train.jsonl"
    rows.write_text('{"messages": [{"role": "user", "content": "rules\\nEarlier in this chat:\\nQuestion: one\\n'
                    'Reply: SELECT 1\\n\\nQuestion: two\\nReply:"}, {"role": "assistant", "content": "SELECT 2"}]}\n',
                    encoding="utf-8")  # fmt: skip
    assert ft5_leak.training_questions(tmp_path) == ["one", "two"]


# --- her key fixes (approved 2026-11-26), kept outside the frozen files ---

KEY_FIXES = ft5_sets.load_key_fixes()
APPROVED_FIXES = {("chats", "C05.1"), ("chats", "C05.2"), ("chats", "C27.1"), ("behaviours", "B26"),
                  ("behaviours", "B32"), ("behaviours", "K19"), ("behaviours", "K01"), ("behaviours", "B47"),
                  ("chats", "C26.3"), ("chats", "C31.2"), ("old155", "Q147"),
                  ("behaviours", "B44"), ("behaviours", "B45"),  # B44/B45: her advice ruling, 2026-11-27
                  # her yes of 2026-12-13: B07 "dafa3et bl lira" = paid in lira; B18 a category's spending reads its budget
                  ("behaviours", "B07"), ("behaviours", "B18"),
                  ("chats", "C13.3")}  # her yes of 2026-12-13: "and my budget?" = this month's budgets  # fmt: skip


def test_key_fixes_are_exactly_the_approved_ones():
    assert set(KEY_FIXES) == APPROVED_FIXES
    assert ft5_sets.KEY_FIXES_FILE.name not in {p.name for p in ft5_sets.SET_FILES}  # never part of the freeze


def test_answer_key_fixes_are_exactly_the_approved_ones():
    # her yes of 2026-12-13: "marra we7de" for A06
    assert ft5_sets.load_answer_key_fixes() == {
        "A06": {"marra wa7de|mara wa7de|1 marra": ("marra we7de", "mara we7de", "marra wehde", "mara wehde")}}


def test_an_answer_key_fix_must_name_a_real_item_and_one_of_its_facts(tmp_path):
    path = tmp_path / "fixes.json"
    for entry, error in (({"id": "A999", "why": "w", "must_also": {"x": ["y"]}}, "no such answer item"),
                         ({"id": "A06", "why": "w", "must_also": {"once": ["y"]}}, "not one of its must facts"),
                         ({"id": "A06", "must_also": {"Sushi Co": ["y"]}}, "reason")):  # fmt: skip
        path.write_text(json.dumps({"fixes": [], "answer_fixes": [entry]}), encoding="utf-8")
        with pytest.raises(SetError, match=error):
            ft5_sets.load_answer_key_fixes(path)


def test_key_fixes_point_at_real_questions_and_are_safe():
    by_id = {("chats", t.id): t for t in TURNS} | {("behaviours", q.id): q for q in BEHAVIOURS}
    plans = {key: make_test_user(user, CATALOGUE) for key, user in USERS.items()}
    categories = set(CATALOGUE.default_categories) | set(CATALOGUE.private_categories) | set(VIEW_CATEGORIES)
    for key, extra in KEY_FIXES.items():
        if key[0] == "old155":
            assert all(a.sql is None for a in extra), key  # the old set is rescored from its saved replies
            continue
        question = by_id[key]
        plan = plans[question.user]
        known = set(plan.shops) | set(plan.items) | categories | {"USD", "LBP", "month"}
        for accepted in extra:
            SqlGlotGuard().check(accepted.sql)
            assert accepted not in question.accept, key
            for literal in _literals(accepted.sql):
                assert re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d+( (day|week|month|year)s?)?", literal) or literal in known, (key, literal)


def test_with_key_fixes_adds_after_the_frozen_accepts():
    question = next(q for q in BEHAVIOURS if q.id == "K19")
    fixed = ft5_sets.with_key_fixes(question, "behaviours", KEY_FIXES)
    assert fixed.accept[: len(question.accept)] == question.accept  # the expected stand-in still answers the gold
    assert fixed.accept[len(question.accept):] == KEY_FIXES[("behaviours", "K19")]
    assert ft5_sets.with_key_fixes(question, "chats", KEY_FIXES) is question  # fixes are per set
    other = next(q for q in BEHAVIOURS if q.id == "K03")
    assert ft5_sets.with_key_fixes(other, "behaviours", KEY_FIXES) is other


def test_how_often_fixes_only_round_the_frozen_key():
    by_id = {("chats", t.id): t for t in TURNS} | {("behaviours", q.id): q for q in BEHAVIOURS}
    for key in [("chats", "C05.1"), ("chats", "C05.2"), ("chats", "C27.1"), ("behaviours", "B26"),
                ("behaviours", "B32")]:  # fmt: skip
        (fix,) = KEY_FIXES[key]
        frozen = by_id[key].accept[0].sql
        assert fix.sql == frozen.replace("SELECT COUNT(DISTINCT receipt_id) / 3.0",
                                         "SELECT ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1)"), key  # fmt: skip


def test_a_key_fix_needs_its_reason(tmp_path):
    path = tmp_path / "fixes.json"
    path.write_text('{"fixes": [{"set": "chats", "id": "C05.1", "also": [{"reply": "REPLY"}]}]}', encoding="utf-8")
    with pytest.raises(SetError):
        ft5_sets.load_key_fixes(path)
    path.write_text('{"fixes": [{"set": "nope", "id": "C05.1", "why": "x", "also": [{"reply": "REPLY"}]}]}',
                    encoding="utf-8")  # fmt: skip
    with pytest.raises(SetError):
        ft5_sets.load_key_fixes(path)


def test_a_question_is_fixed_only_once(tmp_path):
    path = tmp_path / "fixes.json"
    one = '{"set": "chats", "id": "C05.1", "why": "x", "also": [{"reply": "REPLY"}]}'
    path.write_text(f'{{"fixes": [{one}, {one}]}}', encoding="utf-8")
    with pytest.raises(SetError):
        ft5_sets.load_key_fixes(path)
