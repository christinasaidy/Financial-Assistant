"""The C3 test sets (list vs top, its answers, two readings): offline checks, no database.

The golds are run through the app by research/evaluation/c3_check.py (seeds each test user, always removes it).
"""

import re
from collections import Counter, defaultdict

from app.domain.assistant.prompt import VIEW_CATEGORIES, Gender

from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue
from research.dataset.users import TEST_USERS
from research.evaluation import c3_check, ft5_scoring, ft5_sets
from research.evaluation.ft5_sets import load_behaviours, load_chats, load_users, make_test_user, rejected_in

SETS = c3_check.load_sets()
USERS = c3_check.all_users()
LIST_TOP, READINGS, CHATS, ANSWERS = SETS.list_top, SETS.two_readings, SETS.chats, SETS.answers
TURNS = [turn for chat in CHATS for turn in chat.turns]
WORD_TURNS = [t for t in TURNS if SETS.entries[t.id].get("reading")]  # the tested turns (not the setup turns)
CATALOGUE = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
REVIEW_FILE = ft5_sets.DATA_DIR.parents[2] / "reports" / "c3_sets_review.md"

# Each word's spellings (the question must hold one) and its readings, each with the form it must get.
WORDS = {
    "ma7allet": (r"ma7all?et", {"own shops": "sql", "shops in general": "UNSUPPORTED"}),
    "lezem": (r"lezem", {"advice + spending part": "sql", "advice + spending, no period": "sql",  # her ruling, 2026-11-26
                         "pure advice": "UNSUPPORTED"}),
    "benzine": (r"benzine", {"price the user paid": "sql", "prediction": "UNSUPPORTED"}),
    "dekhan": (r"dekhan", {"user has them": "sql", "user has none": "CLARIFY", "someone else's": "UNSUPPORTED"}),
    "3adad": (r"3adad", {"receipts / visits": "sql", "pieces of an item": "sql"}),
    "naw3": (r"naw3", {"kind of spending": "sql", "kind of an item": "sql"}),
    "shahrein": (r"shahr(?:ein|ain|en)", {"mn shahrein alone": "sql", "last two months": "sql"}),
    "jem3ten": (r"jem3ten|jeme3tain|jeme3tein", {"mn jem3ten alone": "sql", "last two weeks": "sql"}),
    "tyeb": (r"\bt(?:a)?yeb|\btyb\b", {"clothes": "sql", "okay (filler)": "sql"}),  # okay = tayeb / tyb (26 Nov)
    "eshtri": (r"eshtri|shtrit", {"spending question": "sql", "advice on what to buy": "UNSUPPORTED"}),
    "wa2ef": (r"wa2ef", {"lead-in + spending": "sql", "how to stop": "UNSUPPORTED"}),
}  # fmt: skip


def entry(question):
    return SETS.entries[question.id]


def form(question) -> str:
    first = question.accept[0]
    return "sql" if first.sql else first.reply.value.upper()


def shares(questions) -> dict[str, float]:
    counts = Counter(q.language for q in questions)
    return {language: counts[language] / len(questions) for language in ft5_sets.LANGUAGES}


def test_set_sizes():
    pairs = {entry(q)["list_top_pair"] for q in LIST_TOP if "list_top_pair" in entry(q)}
    assert len(pairs) == 15 and len(LIST_TOP) == 35  # 11 list / top pairs, 4 priciest / cheapest, 5 price questions
    assert len(ANSWERS) == 23
    assert len(READINGS) == 49 and len(CHATS) == 3 and len(TURNS) == 6


def test_ids_are_unique_and_prefixed():
    ids = [q.id for q in LIST_TOP + READINGS] + [c.id for c in CHATS] + [a.id for a in ANSWERS]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"L\d{2}", q.id) for q in LIST_TOP)
    assert all(re.fullmatch(r"W\d{2}", q.id) for q in READINGS)
    assert all(re.fullmatch(r"WC\d{2}", c.id) for c in CHATS)
    assert all(re.fullmatch(r"LA\d{2}", a.id) for a in ANSWERS)


def test_language_shares():
    # Set 2 and its answers: about half Arabizi, a quarter English, a quarter mixed (as ft5).
    for questions in (LIST_TOP, ANSWERS):
        share = shares(questions)
        assert 0.45 <= share["arabizi"] <= 0.65, share
        assert 0.20 <= share["en"] <= 0.35, share
        assert 0.15 <= share["mixed"] <= 0.30, share
    # Set 3 tests Arabizi words, so every question holds one: no plain English, about a quarter mixed.
    share = shares(READINGS + TURNS)
    assert share["en"] == 0 and 0.20 <= share["mixed"] <= 0.35, share


def test_both_readings_of_every_word():
    seen: dict[str, Counter] = defaultdict(Counter)
    for question in READINGS + WORD_TURNS:
        word, reading = entry(question)["word"], entry(question)["reading"]
        spelling, readings = WORDS[word]
        assert re.search(spelling, question.question.lower()), (question.id, word)
        assert reading in readings, (question.id, reading)
        assert form(question) == readings[reading], (question.id, reading, form(question))
        seen[word][reading] += 1
    for word, (_, readings) in WORDS.items():
        assert set(seen[word]) == set(readings), word
        assert all(seen[word][r] >= 2 for r in readings), (word, seen[word])
        users = {q.user for q in READINGS + WORD_TURNS if entry(q)["word"] == word}
        assert len(users) >= 2, word


def test_both_spellings_of_ma7allet_in_both_readings():
    # the ft5 lesson: no spelling may sit in one answer type
    for reading in ("own shops", "shops in general"):
        texts = [q.question for q in READINGS if entry(q)["word"] == "ma7allet" and entry(q)["reading"] == reading]
        assert any("ma7allet" in t for t in texts) and any(re.search(r"ma7alet", t) for t in texts), reading


def test_list_top_pairs_are_balanced():
    pairs: dict[str, list] = defaultdict(list)
    for question in LIST_TOP:
        if "list_top_pair" in entry(question):
            pairs[entry(question)["list_top_pair"]].append(question)
    for pair, questions in pairs.items():
        wordings = sorted(entry(q)["wording"] for q in questions)
        assert wordings == ["list", "top"], pair
        assert len({q.user for q in questions}) == 1 and len({q.language for q in questions}) == 1, pair
        for question in questions:
            sqls = [a.sql for a in question.accept if a.sql]
            if entry(question)["wording"] == "list":
                assert "top" not in entry(question)
                assert all(c3_check.limit_of(sql) is None for sql in sqls), question.id
            else:
                assert c3_check.limit_of(sqls[0]) == entry(question)["top"], question.id
    tops = Counter(entry(q)["top"] for q in LIST_TOP if entry(q).get("wording") == "top")
    assert tops[1] >= 5 and sum(n for top, n in tops.items() if top > 1) >= 4, tops
    plural = [q for q in LIST_TOP if q.behaviour.startswith("list: PLURAL")]
    assert len(plural) >= 2 and all(q.language == "en" or "aktar shi" in q.question for q in plural)


def test_priciest_and_cheapest_pairs():
    tops = [q for q in LIST_TOP if "price per unit" in q.behaviour or "MAX(line_total_usd" in q.behaviour
            or "MIN(line_total_usd" in q.behaviour]  # fmt: skip
    assert len(tops) == 4
    assert Counter(q.language for q in tops) == {"arabizi": 2, "mixed": 1, "en": 1}
    assert any("arkhas" in q.question for q in tops) and any(entry(q)["top"] == 3 for q in tops)
    for question in tops:
        sql = question.accept[0].sql
        assert "line_total_usd / quantity" in sql and "vendor = '" in sql, question.id


def test_price_of_one_item_at_one_shop():
    prices = [q for q in LIST_TOP if "price_group" in entry(q)]
    wordings = Counter(entry(q)["wording"] for q in prices)
    assert wordings == {"latest": 2, "usual": 2, "all shops": 1}
    one_shop = [q for q in prices if entry(q)["wording"] != "all shops"]
    assert Counter(q.language for q in one_shop) == {"arabizi": 2, "mixed": 1, "en": 1}
    assert all("vendor = '" in a.sql for q in one_shop for a in q.accept)
    contrast = next(q for q in prices if entry(q)["wording"] == "all shops")
    assert all("vendor" not in a.sql for a in contrast.accept)
    partner = next(q for q in one_shop if entry(q)["price_group"] == entry(contrast)["price_group"])
    assert partner.user == contrast.user


def test_advice_clarify_and_names_checks_are_as_ft5():
    for question in READINGS:
        if entry(question)["reading"] == "advice + spending, no period":  # all receipts (her ruling, 2026-11-26)
            assert question.accept[0].sql and "receipt_date" not in question.accept[0].sql
        assert not question.checks.clarify_names and not question.checks.exact_columns
        assert not question.expect_empty


def test_dekhan_readings_fit_the_users():
    plans = {key: make_test_user(user, CATALOGUE) for key, user in USERS.items()}
    for question in READINGS:
        if entry(question)["word"] != "dekhan":
            continue
        has = "cigarettes" in plans[question.user].items
        assert has == (entry(question)["reading"] != "user has none") or entry(question)["reading"] == "someone else's"
    assert any(q.user == "T4" and entry(q)["reading"] == "someone else's" for q in READINGS)


def test_the_new_user_is_a_test_user():
    extra = load_users(c3_check.USERS_FILE)
    ft5_numbers = {u.number for u in load_users().values()}
    assert set(extra) == {"T4"}
    assert all(u.number in TEST_USERS and u.number not in ft5_numbers for u in extra.values())


def test_golds_name_only_what_the_user_has():
    plans = {key: make_test_user(user, CATALOGUE) for key, user in USERS.items()}
    categories = set(CATALOGUE.default_categories) | set(CATALOGUE.private_categories) | set(VIEW_CATEGORIES)
    golds = [(q.user, a.sql) for q in LIST_TOP + READINGS + TURNS for a in q.accept if a.sql]
    golds += [(a.user, a.sql) for a in ANSWERS]
    for user, sql in golds:
        known = set(plans[user].shops) | set(plans[user].items) | categories | c3_check.FIXED
        for literal in c3_check.literals(sql):
            assert literal[:1].isdigit() or literal in known, (user, literal)


def test_no_rejected_spelling_and_no_def3a_from_a_man():
    texts = [q.question for q in LIST_TOP + READINGS + TURNS] + [a.question for a in ANSWERS]
    texts += [a.reference for a in ANSWERS] + [q.reply_text for q in LIST_TOP + READINGS if q.reply_text]
    assert not [t for t in texts if rejected_in(t)]
    for question in LIST_TOP + READINGS + TURNS + ANSWERS:
        if USERS[question.user].speaker == "man":
            assert not re.search(r"\b(def3a|defaa)\b", question.question), question.id


def test_answer_items():
    speaker = {"woman": Gender.WOMAN, "man": Gender.MAN, "not given": Gender.NOT_GIVEN}
    assert {a.gender for a in ANSWERS} == set(speaker.values())
    for item in ANSWERS:
        assert speaker[USERS[item.user].speaker] == item.gender, item.id
        assert ft5_scoring.wrong_gender_words(item.reference, item.gender) == (), item.id
        folded = " ".join(item.reference.lower().split())
        assert all(any(o.lower() in folded for o in fact.split("|")) for fact in item.must), item.id
        if item.language != "mixed":
            assert ft5_scoring.language_of(item.reference) in (item.language, "unclear"), item.id
        if not item.behaviour.startswith("price"):
            assert len(item.must) >= 2, item.id  # a list: every row's name


def test_no_question_copies_a_frozen_one():
    def norm(text):
        return " ".join(re.sub(r"[^\w ]", " ", text.lower()).split())

    extra = ft5_sets.DATA_DIR / "ft5_extra.json"
    frozen = ft5_sets.question_texts() + [q.question for q in load_behaviours(extra)]
    frozen += [t.question for chat in load_chats(extra) for t in chat.turns]
    frozen = {norm(t) for t in frozen}
    ours = [q.question for q in LIST_TOP + READINGS + TURNS] + [a.question for a in ANSWERS]
    assert not [t for t in ours if norm(t) in frozen and len(norm(t).split()) > 3]


def test_every_arabizi_or_mixed_line_is_in_her_review_file():
    text = " ".join(REVIEW_FILE.read_text(encoding="utf-8").split())
    lines = [(q.id, q.question) for q in LIST_TOP + READINGS + TURNS + ANSWERS if q.language != "en"]
    missing = [ident for ident, line in lines if ident not in text or " ".join(line.split()) not in text]
    assert not missing


# --- the check script's own helpers ---


def test_limit_and_ranking_helpers():
    sql = "SELECT vendor FROM receipts GROUP BY vendor ORDER BY COUNT(DISTINCT receipt_id) DESC LIMIT 3"
    assert c3_check.limit_of(sql) == 3 and c3_check.limit_of("SELECT vendor FROM receipts") is None
    ranked, width = c3_check.ranking_sql(sql)
    assert width == 1 and "LIMIT" not in ranked.upper() and "rank_key_0" in ranked


def test_row_names_take_the_column_that_tells_rows_apart():
    from datetime import date

    rows = [(date(2026, 10, 23), "Medco"), (date(2026, 11, 5), "Medco")]
    assert c3_check.row_names(["receipt_date", "vendor"], rows) == ["23 October 2026", "5 November 2026"]
    assert c3_check.row_names(["vendor", "visits"], [("Coral", 3), ("IPT", 2)]) == ["Coral", "IPT"]


def test_okay_is_never_spelled_tyeb():  # her ruling, 2026-11-26: tyeb is only clothes; okay is tayeb or tyb
    for question in READINGS + WORD_TURNS:
        if entry(question)["word"] == "tyeb" and entry(question)["reading"] == "okay (filler)":
            assert not re.search(r"\btyeb\b", question.question.lower()), question.id
