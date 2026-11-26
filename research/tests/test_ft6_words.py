"""Fine-tune 6, batch 1 (research/dataset/ft6_words.py): the drafts of the two-meaning words and the thin words.

The draft checks read raw/ft6/batch1 (drafts.txt, and jobs.jsonl from --prepare, which ran every gold through the
app); they are skipped when the raw folder is not there (it is git-ignored).
"""

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from app.domain.assistant.answer import ReplyForm

from research.dataset import ft6_words as w

HAVE_DRAFTS = w.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch1/drafts.txt here")
DRAFTS = w.read_drafts() if HAVE_DRAFTS else []
TEST_USERS = range(900, 1000)

COMPETING = ("ma7allet", "lezem", "benzine", "dekhan", "3adad", "naw3", "shahrein", "jem3ten", "tyeb", "eshtri", "wa2ef",
             "kif")  # fmt: skip
THIN = ("roz", "zyarate", "rattib", "categoryen", "tetloble", "akel barra", "tandif")
# Each reading of a competing word, with the fewest lines it must have (plan A2: both readings written, balanced).
READINGS = {
    "ma7allet": {"own shops": 10, "shops in general": 10},
    "lezem": {"advice + spending": 5, "advice + spending, no period": 5, "pure advice": 5},
    "benzine": {"paid": 10, "prediction": 5},
    "dekhan": {"user has them": 8, "user has none": 5, "someone else's": 5},
    "3adad": {"receipts or visits": 8, "pieces of an item": 8},
    "naw3": {"kind of spending": 8, "kind of an item": 8},
    "eshtri": {"spending question": 8, "advice on what to buy": 6},
    "wa2ef": {"lead-in + spending": 8, "how to stop": 8},
    "kif": {"a query": 8, "how-to": 6},
    "tyeb": {"clothes": 10, "user has no clothes": 2},
}
UNSUPPORTED_READINGS = ("shops in general", "pure advice", "prediction", "prices in general", "someone else's",
                        "advice on what to buy", "how to stop", "how-to", "request alone", "other people",
                        "price in shops now", "okay, then a prediction", "okay, then advice")  # fmt: skip
CLARIFY_READINGS = ("advice + spending, no period", "user has none", "user has no clothes", "user has no rice",
                    "shop the user never went to", "no period", "kind of an item, which is better",
                    "which brand is better", "okay, then no period")  # fmt: skip


def mentions(draft, word: str) -> bool:
    return word in draft.words


def period_of(draft) -> str:
    return w.gold_parts(draft.gold)[2] if draft.form == "SQL" else ""


# --- the drafts ---


@needs_drafts
def test_every_draft_is_a_batch_1_to_4_user_and_its_split_follows_the_user():
    assert len(DRAFTS) >= 240
    assert not [d.id for d in DRAFTS if d.user in TEST_USERS]
    assert {d.split for d in DRAFTS if d.user in w.VALIDATION} == {"validation"}
    assert {d.split for d in DRAFTS if d.user not in w.VALIDATION} == {"train"}
    assert 0.05 <= sum(d.split == "validation" for d in DRAFTS) / len(DRAFTS) <= 0.2


@needs_drafts
@pytest.mark.parametrize("word", COMPETING)
def test_a_word_with_two_readings_has_20_lines_or_more(word):
    assert sum(mentions(d, word) for d in DRAFTS) >= 20


@needs_drafts
@pytest.mark.parametrize("word", THIN)
def test_a_thin_word_has_10_lines_or_more_and_not_only_queries(word):
    mine = [d for d in DRAFTS if mentions(d, word)]
    assert len(mine) >= 10
    assert sum(d.form == "SQL" for d in mine) / len(mine) <= w.SKEW


@needs_drafts
@pytest.mark.parametrize("word", READINGS)
def test_both_readings_of_a_word_are_written(word):
    found = Counter(d.reading for d in DRAFTS if d.words[0] == word)
    for reading, least in READINGS[word].items():
        assert found[reading] >= least, (word, reading, found)


@needs_drafts
@pytest.mark.parametrize("word, alone, last_two", [("shahrein", "m2", "l2m"), ("jem3ten", "w2", "l2w")])
def test_mn_shahrein_and_mn_jem3ten_in_both_readings(word, alone, last_two):
    periods = Counter(period_of(d) for d in DRAFTS if mentions(d, word))
    assert periods[alone] >= 10 and periods[last_two] >= 10, periods
    for draft in (d for d in DRAFTS if mentions(d, word) and d.form == "SQL"):
        from app.infrastructure.sql.query_rules import months_ago, weeks_ago

        bare = (months_ago if word == "shahrein" else weeks_ago)(draft.question) == 2
        assert bare == (period_of(draft) == alone), draft.id


# The words that name each period (the app checks only some periods, so the drafts' periods are checked here).
PERIOD_CUES = {
    "tm": r"hal shaher|he el shaher|hayda el shaher|heda el shaher|this month",
    "lm": r"el shaher el madi|el shaher li mara2|el shaher li ata3|last month",
    "tw": r"hal jem3a|hal jemaa|hay el jem3a|this week",
    "lw": r"el jem3a li mar2it|el jemaa li mar2it|el jemaa el madye|el jem3a el madye|last week",
    "yr": r"hal sene|mn awal el sene|this year",
    "ly": r"el sene el madye|el sene li mar2it|last year",
    "y:2026": r"2026",
    "l3m": r"ekher tlet shhour|ekher 3 shhour",
    "l6m": r"ekher 6 shhour",
    "l2m": r"(ekher|el) shah?r(ein|ain|en|eyn)|shah?r(ein|ain|en|eyn) (la hala2|la halla2|el ekhrin)",
    "l2w": r"(ekher|el) jem?e?3t(ein|ain|en)|jem?e?3t(ein|ain|en) el ekhrin",
}  # fmt: skip
ANY_PERIOD = "|".join(PERIOD_CUES.values()) + r"|mn shah?r|mn jem?e?3t|bel shaher|kel shaher|shaher b shaher|hal fatra"
IMPLICIT = ("usual", "usualqty", "howoften", "trend", "trenditem", "trendshop", "trendcat")  # their period is the rule's


@needs_drafts
def test_every_query_has_the_period_its_question_names():
    import re

    from app.infrastructure.sql.query_rules import months_ago, weeks_ago

    for draft in (d for d in DRAFTS if d.form == "SQL"):
        kind, _, period, _ = w.gold_parts(draft.gold)
        text = draft.question.lower()
        if period == "m2":
            assert months_ago(text) == 2, draft.id
        elif period == "w2":
            assert weeks_ago(text) == 2, draft.id
        elif period == "none":
            assert kind in IMPLICIT or not re.search(ANY_PERIOD, text), draft.id
        else:
            assert re.search(PERIOD_CUES[period], text), (draft.id, period)
            others = [p for p, cue in PERIOD_CUES.items() if p != period and re.search(cue, text)]
            assert not [p for p in others if not (p == "lm" and period == "l2m")], (draft.id, others)


@needs_drafts
def test_every_reading_has_the_answer_type_the_rules_give():
    for draft in DRAFTS:
        if draft.reading in UNSUPPORTED_READINGS:
            assert draft.form == "UNSUPPORTED", draft.id
        elif draft.reading in CLARIFY_READINGS:
            assert draft.form == "CLARIFY", draft.id
        elif draft.reading != "okay, thanks":
            assert draft.form == "SQL", draft.id


@needs_drafts
def test_each_reading_builds_the_query_its_meaning_needs():
    for draft in (d for d in DRAFTS if d.form == "SQL"):
        kind, arg, _, _ = w.gold_parts(draft.gold)
        if draft.words[0] == "3adad":
            assert (kind == "pieces") == (draft.reading == "pieces of an item"), draft.id
        if draft.words[0] == "naw3" and draft.reading == "kind of spending":
            assert kind in ("bycat", "topcats"), draft.id
        if draft.words[0] == "naw3" and draft.reading == "kind of an item":
            assert kind in ("brands", "lastbrand", "cheapbrand"), draft.id
        if draft.words[0] == "dekhan":
            assert arg == "cigarettes", draft.id
        if draft.words[0] == "tyeb":
            assert arg == "@clothes", draft.id
        if draft.words[0] == "tandif":
            assert arg == "@cleaning", draft.id
        if draft.words[0] == "akel barra":
            assert arg == "Dining", draft.id


@needs_drafts
def test_no_draft_copies_a_test_question():
    assert len(w.test_questions()) > 900  # the ft5 sets, ft5_extra, checks_cases, the C3 sets, the older sets
    assert w.test_copies([d.question for d in DRAFTS]) == {}


@needs_drafts
def test_no_sentence_more_than_twice_and_no_rejected_or_wrong_gender_word():
    assert w.copies([d.question for d in DRAFTS]) == {}
    assert not [d.id for d in DRAFTS if w.rejected(d.question)]
    assert not [d.id for d in DRAFTS if w.speaker_problems(d)]
    assert not [d.id for d in DRAFTS if "estanna" in d.question.lower()]  # wait = ontor (her ruling, 2026-11-26)


@needs_drafts
def test_a_cant_find_question_back_is_asked_only_of_a_user_without_it():
    for draft in DRAFTS:
        data = w.user_data(draft.user) if draft.reading in ("user has none", "user has no clothes", "user has no rice",
                                                            "shop the user never went to", "user has them") else None
        if data is None:
            continue
        if draft.reading == "user has none":
            assert "cigarettes" not in data.items, draft.id
        if draft.reading == "user has them":
            assert "cigarettes" in data.items, draft.id
        if draft.reading == "user has no clothes":
            assert not [i for i in data.items if data.catalogue.item(i).group == "clothes"], draft.id
        if draft.reading == "user has no rice":
            assert "rice" not in data.items, draft.id
        if draft.reading == "shop the user never went to":
            shop = draft.gold.rsplit(" ", 1)[-1]
            assert shop not in data.shops, draft.id


@needs_drafts
def test_every_gold_went_through_the_app_and_was_taken_as_it_is():
    if not w.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in w.read_jobs()}
    assert set(jobs) == {d.id for d in DRAFTS}, "the jobs are not the drafts: prepare again"
    for draft in DRAFTS:
        job = jobs[draft.id]
        assert (job["question"], job["gold"], job["user"]) == (draft.question, draft.gold, draft.user), draft.id
        assert job["outcome"]["passed"], (draft.id, job["outcome"])
        assert job["outcome"]["attempts"] == 1 and not job["outcome"]["problems"], draft.id
        assert w.answer_form(job["gold_reply"]) == draft.form, draft.id
        if draft.form == "SQL":
            assert job["outcome"]["rows"] > 0, draft.id


@needs_drafts
def test_the_review_file_lists_the_flagged_lines_first_and_every_line(tmp_path):
    if not w.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = w.review(path=tmp_path / "review.md")
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## ", 1)
    assert all(f"`{d.id}`" in flagged for d in DRAFTS if d.flag)
    assert all(f"`{d.id}` {d.question} ->" in rest for d in DRAFTS)
    assert "SELECT" not in text


# --- the code ---


def test_the_test_questions_come_from_every_test_set():
    found = set(w.test_questions())
    for question in ("adesh def3a ajar lal beyt hal shaher?",  # ft5_extra
                     "aday sarafet 3al roz hal shaher?",  # checks_cases
                     "aya ma7alet rehet 3alayon bi teshreen el awal?",  # c3_list_top
                     "3and aya ma7allet jebet ketchup?",  # c3_two_readings
                     "aday sarafit el shaher li ata3"):  # the older test set  # fmt: skip
        assert question in found


def test_a_copy_of_a_test_question_is_found_in_each_way():
    tests = w.test_questions()
    assert "3and aya ma7allet jebet ketchup?" in tests
    exact = w.test_copies(["3and aya ma7allet jebet ketchup?"])
    assert any(why.startswith("leak") for why in exact["3and aya ma7allet jebet ketchup?"])
    spelling = w.test_copies(["3and aya ma7alet jebet ketchup?"])  # one letter less
    assert any(why.startswith("spelling copy") for why in spelling["3and aya ma7alet jebet ketchup?"])
    near = w.test_copies(["kif tghayar se3r el benzine hal sene?"])  # her test: "kif tghayar se3r el benzine?"
    assert any(why.startswith("near-duplicate") for why in near["kif tghayar se3r el benzine hal sene?"])
    assert w.test_copies(["aya naw3 sabon jale 3am eshtere aktar shi?"]) == {}


def test_rejected_spellings_are_found_as_whole_words():
    assert w.rejected("aday sarafet bel jem3at el ekhrin") == ["jem3at"]
    assert w.rejected("shu jebet li fet") == ["li fet"]
    assert w.rejected("aday sarafet hal jem3a") == []


def test_the_validation_users_are_the_batches_own():
    from research.dataset import batch3, batch4, build

    assert w.VALIDATION == set(build.VALIDATION_USERS) | set(batch3.VALIDATION) | set(batch4.VALIDATION)


def test_periods_follow_the_prompt_rules():
    assert w.period_sql("m2").startswith("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '2 months'")
    assert "- INTERVAL '1 month'" in w.period_sql("m2").split(" AND ", 1)[1]
    assert w.period_sql("w2").endswith("receipt_date < date_trunc('week', CURRENT_DATE) - INTERVAL '1 week'")
    assert w.period_sql("l2w") == "receipt_date > CURRENT_DATE - 14 AND receipt_date <= CURRENT_DATE"
    assert w.period_sql("y:2026") == "receipt_date >= '2026-01-01' AND receipt_date < '2027-01-01'"
    assert w.period_sql("none") == ""
    with pytest.raises(w.DraftError):
        w.period_sql("someday")


def _draft(gold: str, user: int = 1, form_text: str = "q") -> w.Draft:
    return w.Draft("x1", ("benzine",), "paid", user, "ar", gold, form_text)


def test_builders_write_the_shapes_the_prompt_teaches():
    data = w.user_data(1)
    clean = sorted(i for i in data.items if data.catalogue.item(i).group == "cleaning")
    assert w.build_gold(_draft("item;@cleaning;yr")) == (
        "SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE "
        f"item_name IN ({', '.join(repr(i) for i in clean)}) AND receipt_date >= date_trunc('year', CURRENT_DATE) "
        "GROUP BY currency")
    assert w.build_gold(_draft("history;fuel;yr")) == (
        "SELECT receipt_date, vendor, currency, COALESCE(unit_price, line_total / quantity) / size_amount * 1000 AS "
        "price_per_litre FROM purchases WHERE item_name = 'fuel' AND size_unit = 'ml' AND currency = (SELECT currency "
        "FROM purchases WHERE item_name = 'fuel' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1) AND receipt_date "
        ">= date_trunc('year', CURRENT_DATE) ORDER BY receipt_date")
    assert w.build_gold(_draft("trend")) == (
        "SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts WHERE "
        "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP BY month ORDER BY month")
    assert w.build_gold(_draft("topcats;2;lm")).endswith("ORDER BY total_spent_usd DESC LIMIT 2")
    assert "WHERE item_name = 'fuel' AND brand IS NOT NULL" in w.build_gold(_draft("brands;fuel"))
    assert "category NOT IN ('Utilities', 'Tax, discounts & rounding')" in w.build_gold(_draft("places;;tm"))
    assert w.build_gold(_draft("unsupported")) == "UNSUPPORTED"
    assert w.build_gold(_draft("clarify;3an aya fatra bel zabt?")) == "CLARIFY: 3an aya fatra bel zabt?"
    with pytest.raises(w.DraftError):
        w.build_gold(_draft("item;cigarettes;tm"))  # user 1 never bought any
    with pytest.raises(w.DraftError):
        w.build_gold(_draft("shop;Nowhere Shop;tm"))
    with pytest.raises(w.DraftError):
        w.build_gold(_draft("item;@clothes;tm"))  # user 1 has no clothes


def test_the_review_line_describes_a_query_in_words():
    assert w.describe(_draft("item;@cleaning;m2")) == "SQL: spent on cleaning items, the month two months ago"
    assert w.describe(_draft("visits;Stories;l2w")) == "SQL: visits to Stories, the last two weeks"
    assert w.describe(_draft("unsupported")) == "UNSUPPORTED"


def _attempt(problem=None):
    return SimpleNamespace(problem=problem)


def test_a_gold_passes_only_when_the_app_takes_it_at_once_with_rows():
    sql = _draft("total;;tm")
    good = SimpleNamespace(result=SimpleNamespace(rows=[("USD", 10, 10)]), reply=None, attempts=[_attempt()])
    assert w._outcome(good, sql, "SELECT ...")["passed"]
    empty = SimpleNamespace(result=SimpleNamespace(rows=[(None, None, None)]), reply=None, attempts=[_attempt()])
    assert not w._outcome(empty, sql, "SELECT ...")["passed"]
    repaired = SimpleNamespace(result=good.result, reply=None, attempts=[_attempt("sent back"), _attempt()])
    assert not w._outcome(repaired, sql, "SELECT ...")["passed"]
    twice = SimpleNamespace(result=good.result, reply=None, attempts=[_attempt(), _attempt()])
    assert not w._outcome(twice, sql, "SELECT ...")["passed"]  # asked twice: not taken at once
    asked = w.Draft("x2", ("lezem",), "no period", 1, "ar", "clarify;3an aya fatra bel zabt?", "q")
    reply = SimpleNamespace(result=None, reply=SimpleNamespace(form=ReplyForm.CLARIFY, text="3an aya fatra bel zabt?"),
                            attempts=[_attempt()])  # fmt: skip
    assert w._outcome(reply, asked, "CLARIFY: 3an aya fatra bel zabt?")["passed"]
    changed = SimpleNamespace(result=None, reply=SimpleNamespace(form=ReplyForm.CLARIFY, text="mn emta la emta bel zabt?"),
                              attempts=[_attempt()])  # fmt: skip
    assert not w._outcome(changed, asked, "CLARIFY: 3an aya fatra bel zabt?")["passed"]
    refused = SimpleNamespace(result=None, reply=SimpleNamespace(form=ReplyForm.UNSUPPORTED, text=""), attempts=[_attempt()])
    assert not w._outcome(refused, asked, "CLARIFY: 3an aya fatra bel zabt?")["passed"]


def test_the_audits_count_copies_and_skew():
    pairs = [("lezem a3mel", "UNSUPPORTED")] * 5 + [("w lezem", "SQL")]
    assert w.skewed(w.skew(pairs, ("lezem",))) == {"lezem": ("UNSUPPORTED", 0.83, 6)}
    assert w.skewed(w.skew(pairs[:4] + [("lezem x", "SQL")], ("lezem",))) == {}  # 4 of 5 is not over 80%
    assert w.skewed(w.skew(pairs[:4], ("lezem",))) == {}  # fewer than 5 uses
    assert w.skew([("kif bwa2ef", "UNSUPPORTED")], ("wa2ef", "kif"))["wa2ef"] == Counter()  # whole words only
    assert w.copies(["Aday sarafet?", "aday sarafet", "aday  sarafet?"]) == {"aday sarafet": 3}
    assert w.copies(["Aday sarafet?", "aday sarafet"]) == {}


def test_replay_takes_only_her_reviewed_lines_and_refuses_a_changed_or_failed_one():
    job = {"id": "x1", "words": ["benzine"], "reading": "paid", "user": 1, "language": "ar", "gold": "total;;tm",
           "question": "aday sarafet hal shaher?", "gold_reply": "SELECT 1", "today": "2025-03-21",
           "names": {"items": ["fuel"], "vendors": ["Total"], "categories": ["Transport"]},
           "outcome": {"passed": True, "rows": 1}}  # fmt: skip
    found = w.examples([job], {"x1": "aday sarafet hal shaher?"})
    assert len(found) == 1 and found[0]["messages"][1]["content"] == "SELECT 1"
    assert found[0]["labels"]["split"] == "train" and found[0]["labels"]["word"] == "benzine"
    assert "Question: aday sarafet hal shaher?" in found[0]["messages"][0]["content"]
    assert w.examples([job], {"x1": None}) == []
    with pytest.raises(w.DraftError):
        w.examples([job], {"x1": "aday dafa3et hal shaher?"})
    with pytest.raises(w.DraftError):
        w.examples([{**job, "outcome": {"passed": False, "rows": 0}}], {"x1": "aday sarafet hal shaher?"})
    with pytest.raises(w.DraftError):
        w.examples([job], {"x9": "?"})


def test_a_draft_line_is_read_with_its_flag_and_bad_lines_are_refused(tmp_path):
    path = tmp_path / "d.txt"
    path.write_text("# comment\nq1 | roz+ma7allet | rice | 3 | ar | last;rice | aymta? | ⚠ why not\n", encoding="utf-8")
    (draft,) = w.read_drafts(path)
    assert draft.words == ("roz", "ma7allet") and draft.flag == "why not" and draft.form == "SQL"
    path.write_text("q1 | roz | rice | 3 | ar | last;rice | a?\nq1 | roz | rice | 3 | ar | last;rice | b?\n",
                    encoding="utf-8")  # fmt: skip
    with pytest.raises(w.DraftError):
        w.read_drafts(path)
    path.write_text("q1 | roz | rice | 950 | ar | last;rice | a?\n", encoding="utf-8")
    with pytest.raises(w.DraftError):
        w.read_drafts(path)


def test_speaker_words_follow_the_users_gender():
    man, woman, neither = 1, 3, 5  # gender_of: man, woman, not given
    assert w.speaker_problems(w.Draft("a", ("x",), "r", man, "ar", "unsupported", "aday def3a?")) == ["def3a"]
    assert w.speaker_problems(w.Draft("a", ("x",), "r", woman, "ar", "unsupported", "aday defe3?")) == ["defe3"]
    assert w.speaker_problems(w.Draft("a", ("x",), "r", neither, "ar", "unsupported", "aday defe3?")) == ["defe3"]
    assert w.speaker_problems(w.Draft("a", ("x",), "r", woman, "ar", "unsupported", "aday def3a?")) == []
