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
THIN = ("roz", "zyarate", "rattib", "categories", "akel barra", "tandif")  # categoryen: no one says it (her, 2026-11-26)
# Each reading of a competing word, with the fewest lines it must have (plan A2: both readings written, balanced).
READINGS = {
    "ma7allet": {"own shops": 10, "shops in general": 10},
    "lezem": {"advice + spending": 5, "advice + spending, no period": 5, "pure advice": 5},
    "benzine": {"paid": 10, "prediction": 5},
    "dekhan": {"user has them": 8, "user has none": 5, "someone else's": 5},
    "3adad": {"receipts or visits": 8, "pieces of an item": 8},
    "naw3": {"kind of spending": 5, "kind of an item": 8},  # 5: half went to her category forms (2026-11-26)
    "eshtri": {"spending question": 8, "advice on what to buy": 6},
    "wa2ef": {"lead-in + spending": 8, "how to stop": 8},
    "kif": {"a query": 8, "how-to": 6},
    "tyeb": {"clothes": 10, "user has no clothes": 2},
}
UNSUPPORTED_READINGS = ("shops in general", "pure advice", "prediction", "prices in general", "someone else's",
                        "advice on what to buy", "how to stop", "how-to", "request alone", "other people",
                        "price in shops now", "okay, then a prediction", "okay, then advice")  # fmt: skip
CLARIFY_READINGS = ("user has none", "user has no clothes", "user has no rice", "shop the user never went to",
                    "no period", "kind of an item, which is better", "which brand is better", "okay, then no period",
                    "that month, nothing earlier")  # fmt: skip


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
    "lm": r"el shaher el madi|el shaher li mara2|el shaher li ata3|ekher shaher|last month|the past month",
    "tw": r"hal jem3a|hal jemaa|hay el jem3a|this week",
    "lw": r"el jem3a li mar2it|el jemaa li mar2it|el jemaa el madye|el jem3a el madye|last week",
    "yr": r"hal sene|me?n awal el sene|this year",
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
        if period == "m2":  # "el shaher li abel el madi" (the month before last): her k section's words for it
            assert months_ago(text) == 2 or "el shaher li abel el madi" in text, draft.id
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
            assert kind in ("brands", "topbrand", "lastbrand", "cheapbrand"), draft.id
        if draft.words[0] == "kamiye":  # quantity (her base word, 2026-11-26)
            assert kind == "pieces", draft.id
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
        if draft.id in WAITING:  # sent back by the app for a known reason: held out of reviewed.json until fixed
            assert not job["outcome"]["passed"], f"{draft.id} passes now: put it back in reviewed.json"
            continue
        assert job["outcome"]["passed"], (draft.id, job["outcome"])
        assert job["outcome"]["attempts"] == 1 and not job["outcome"]["problems"], draft.id
        assert w.answer_form(job["gold_reply"]) == draft.form, draft.id
        assert job.get("checked_reply", job["gold_reply"]) == w.app_reply(job["gold_reply"]), draft.id
        if draft.form == "SQL":
            assert job["outcome"]["rows"] > 0, draft.id


@needs_drafts
def test_the_review_file_puts_new_and_changed_lines_first_and_her_approved_ones_last(tmp_path):
    if not w.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = w.review(path=tmp_path / "review.md")
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)
    changed, closing = rest.split("\n## Approved before, unchanged", 1)
    kept = set(closing.split("\n\n", 2)[1].split(", "))
    before = w.approved_before()
    assert before, "her last review file is missing"
    assert all(f"`{d.id}`" in flagged for d in DRAFTS if d.flag)
    for draft in DRAFTS:
        if f"`{draft.id}`" in flagged:
            continue
        if w.unchanged(draft, before):
            assert draft.id in kept and f"`{draft.id}`" not in changed, draft.id
        else:
            assert f"`{draft.id}` {draft.question} ->" in changed and draft.id not in kept, draft.id
    assert "SELECT" not in text
    for ident in ("o11", "o11b"):  # her last edit and its other form are shown, never filed as approved
        assert f"`{ident}`" in flagged + changed, ident


def test_a_line_is_unchanged_only_with_her_wording_and_the_answer_she_saw(tmp_path):
    path = tmp_path / "round1.md"
    path.write_text("- ⚠ `x1` aday sarafet? -> SQL: total spent, this month  her note here\n  why: x\n"
                    "- `x1` aday sarafet/dafa3et? -> SQL: total spent, this month\n- `109` lezem et2akad\n",
                    encoding="utf-8")  # fmt: skip
    before = w.her_round(path)
    assert before["x1"]["questions"] == ["aday sarafet?", "aday sarafet/dafa3et?"] and before["109"]["does"] == []
    same = w.Draft("x1", ("benzine",), "paid", 1, "ar", "total;;tm", "aday sarafet?")
    assert w.unchanged(same, before)
    assert not w.unchanged(w.Draft("x1", ("benzine",), "paid", 1, "ar", "total;;tm", "aday dafa3et?"), before)
    assert not w.unchanged(w.Draft("x1", ("benzine",), "paid", 1, "ar", "total;;lm", "aday sarafet?"), before)
    assert not w.unchanged(w.Draft("x2", ("benzine",), "paid", 1, "ar", "total;;tm", "aday sarafet?"), before)
    assert w.her_round(tmp_path / "none.md") == {}


# --- her round-1 review and today's decisions (2026-11-26) ---


@needs_drafts
def test_her_words_never_come_back_and_no_question_has_a_slash():
    for draft in DRAFTS:
        assert not [word for word in w.NEVER if w._has(draft.question, word)], draft.id  # zawrate, zawra, categoryen
        assert "categoryen" not in draft.words, draft.id
        assert "/" not in draft.question, draft.id  # her slashes are alternatives: each on its own line
    assert w.NEVER == ("zawrate", "zawra", "categoryen", "defe3t")


# Her seven forms for the top category (under k05); "rah/ra7" and "jeze2/7essa" each on their own line.
HER_K05 = ("Aya category saraft 3alaya aktar shi hal sene?", "Hal sene aktar masroufe ra7 3a aya category?",
           "aa shu rah akbar part mn masroufe", "aa shu ra7 akbar part mn masroufe",
           "Farjine aktar category saraft 3laya hal sene.", "3a aya category saraft aktar masari hal sene?",
           "B aya category saraft aktar masari hal sene?", "Aya category akhadet akbar jeze2 men masroufe hal sene?")  # fmt: skip


@needs_drafts
def test_her_k05_forms_are_lines_that_answer_the_top_category():
    by_question = {d.question: d for d in DRAFTS}
    for question in HER_K05:
        kind, arg, period, _ = w.gold_parts(by_question[question].gold)
        assert (kind, arg) == ("topcats", "1"), question
        assert (period == "none") == ("hal sene" not in question.lower()), question  # "aa shu ra7 akbar part": none
    assert [d for d in DRAFTS if "akbar 7essa men masroufe" in d.question]


# Decision 1: a spending question with "lezem" (advice) and no period is answered as if the advice were not there.
NO_PERIOD_LEZEM = {"l10": "item;sushi", "l11": "item;energy drink", "l12": "item;kaak", "l15": "shop;Bou Khalil",
                   "l13": "shop;Uber",  # "adesh sert def3a" = so far: all receipts, at Uber
                   "l14": "usual;cigarettes"}  # "aday 3am esrof 3a eelab el dekhan" is habitual: per month, as b08


@needs_drafts
def test_a_lezem_question_with_no_period_is_answered_as_without_the_advice():
    by_id = {d.id: d for d in DRAFTS}
    for ident, gold in NO_PERIOD_LEZEM.items():
        assert by_id[ident].gold == gold, ident
    assert "adesh sert def3a" in by_id["l13"].question and "aday 3am esrof" in by_id["l14"].question
    for draft in (d for d in DRAFTS if d.reading == "advice + spending, no period"):
        assert draft.form == "SQL" and period_of(draft) == "none", draft.id
    for draft in (d for d in DRAFTS if "hal fatra" in d.question.lower()):
        assert draft.form == "CLARIFY", draft.id  # "lately" with no period is still asked back (its own rule)


REQUEST_KINDS = ("book", "pay", "transfer", "remind", "send", "call")  # words: request + kind + verb


@needs_drafts
def test_requests_the_app_cannot_carry_out():
    from app.domain.assistant.app_messages import receipt_screen

    ordering = [d for d in DRAFTS if d.words[0] == "tetloble"]
    assert 2 <= sum(d.reading == "request alone" for d in ordering) <= 3
    assert sum(d.reading == "request + question" for d in ordering) >= 4
    others = [d for d in DRAFTS if d.words[0] == "request"]
    assert len(others) >= 30 and set(REQUEST_KINDS) <= {d.words[1] for d in others}
    for draft in ordering + others:
        assert draft.reading in ("request alone", "request + question"), draft.id
        assert draft.form == ("UNSUPPORTED" if draft.reading == "request alone" else "SQL"), draft.id
        assert receipt_screen(draft.question) is None, draft.id  # add / scan / change / delete a receipt: a later part
    asked = sum(d.reading == "request + question" for d in others) / len(others)
    assert 0.25 <= asked <= 0.45, asked  # about a third carry a spending question
    languages = Counter(d.language for d in others)
    assert languages["ar"] > len(others) / 2 and languages["mix"] >= 3 and languages["en"] >= 3, languages
    assert not [d.id for d in ordering + others if w.wrong_request_forms(d.question)]  # her round-2 rulings
    assert not [d.id for d in others if d.language == "ar" and w._has(d.question, "call")]  # call = de2 la / tosil


# Her round-2 complaint: no one says "you can't X, but ..." before asking; and no lead-in used more than twice.
REFUSAL = ("ma fik", "ma fike", "iza ma fik", "eza ma fik", "at least", "if you can't", "you can't")
JOINS = {  # each natural join of a request and a question, at most twice
    "the question first": r"\?\s*(w )?(badi|bade) tetloble|\? w dfa3le",
    "X? w <question>": r"\? w (adesh|aday|shu|kam) ",
    "badi X, bas awal shi": r"^bad[ie] .*, bas awal shi",
    "X, w <question>": r", w (adesh|aday|kam|aymta|shu) ",
    "X? w kamen 2ele": r"\? w kamen 2ele",
    "X, w 2ele": r", w 2ele",
    "two messages": r"\. (adesh|aday|shu|kam) ",
    "awal shi 2ele ..., w ba3den X": r"^awal shi 2ele .*, w ba3den",
}


@needs_drafts
def test_a_request_with_a_question_never_assumes_the_refusal_and_its_joins_vary():
    import re

    asked = [d for d in DRAFTS if d.reading == "request + question"]
    assert len(asked) >= 14
    for draft in asked:
        assert not [p for p in REFUSAL if p in draft.question.lower()], draft.id
    for name, pattern in JOINS.items():
        found = [d.id for d in asked if re.search(pattern, d.question.lower())]
        assert len(found) <= 2, (name, found)


def test_the_request_forms_she_ruled_wrong_are_found():
    assert w.wrong_request_forms("edfa3le fatourit el kahraba") == ["edfa3le"]
    assert w.wrong_request_forms("e7jezle tawle bi Lakkis") == ["e7jezle"]
    assert w.wrong_request_forms("can you e7jezle a flight la Paris?") == []  # she left q05 as it is
    assert w.wrong_request_forms("ettesel bi Toters") == ["ettesel"] and w.wrong_request_forms("zakerne el ijar") == ["ijar"]
    assert w.wrong_request_forms("dfa3le fatourit el kahraba, 7jezle tawle, de2 la Toters, el ajar") == []


def test_her_last_review_counts_the_lines_she_saw_and_the_ones_listed_by_id(tmp_path):
    review, drafts = tmp_path / "review.md", tmp_path / "drafts.txt"
    review.write_text("- ⚠ `q1` 7jezle tawle -> UNSUPPORTED  (new)\n", encoding="utf-8")
    drafts.write_text("q1 | request | request alone | 1 | ar | unsupported | e7jezle tawle\n"
                      "m1 | ma7allet | own shops | 1 | ar | total;;tm | aday sarafet?\n", encoding="utf-8")  # fmt: skip
    before = w.approved_before(review, drafts)
    assert before["q1"]["questions"] == ["7jezle tawle"]  # her edit, not the draft she saw
    assert before["m1"] == {"questions": ["aday sarafet?"], "does": ["SQL: total spent, this month"]}
    assert w.unchanged(w.Draft("q1", ("request",), "request alone", 1, "ar", "unsupported", "7jezle tawle"), before)
    assert not w.unchanged(w.Draft("q1", ("request",), "request alone", 1, "ar", "unsupported", "e7jezle tawle"), before)


@needs_drafts
def test_her_hedek_el_shaher_follow_up_asks_which_month_in_the_users_form():
    from research.dataset.users import gender_of

    mine = [d for d in DRAFTS if d.reading == "that month, nothing earlier"]
    assert "aday kamiyet el croissant yali jebta hedek el shaher" in {d.question for d in mine}
    assert {gender_of(d.user).value for d in mine} == {"man", "woman", "not given"}
    expected = {"man": "CLARIFY: aya shaher azdak?", "woman": "CLARIFY: aya shaher azdik?",
                "not given": "CLARIFY: aya shaher bel zabt?"}  # fmt: skip
    for draft in mine:
        assert w.build_gold(draft) == expected[gender_of(draft.user).value], draft.id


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
    assert w.rejected("aday sarafet bel 3alla2at el ekhrin") == ["3alla2at"]
    # "jem3at" is allowed in a question now (her, 2026-11-29: "its fine not too much tho"); replies keep jema3
    assert w.rejected("aday sarafet bel jem3at el ekhrin") == []
    assert w.rejected("shu jebet li fet") == ["li fet"]
    assert w.rejected("aday sarafet hal jem3a") == []


def test_the_validation_users_are_the_batches_own():
    from research.dataset import batch3, batch4, build
    from research.dataset.users import BUDGET_USERS

    batches = set(build.VALIDATION_USERS) | set(batch3.VALIDATION) | set(batch4.VALIDATION)
    copies = {number for number, (copied, _) in BUDGET_USERS.items() if copied in batches}  # with budgets of their own
    assert w.VALIDATION == batches | copies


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
    top = w.build_gold(_draft("topbrand;fuel"))  # "aya naw3 dekhan beshtere aktar shi": the top one only
    assert top == w.build_gold(_draft("brands;fuel")) + " LIMIT 1" and top.endswith("ORDER BY times DESC, brand LIMIT 1")
    assert w.describe(_draft("topbrand;cigarettes")) == "SQL: the brand of cigarettes bought most"


def test_a_question_back_is_written_in_the_users_form_and_checked_by_the_app_in_the_neutral_one():
    man, woman, neither = 1, 3, 5  # gender_of: man, woman, not given

    def gold(user: int, text: str = "aya shaher azdak?") -> str:
        return w.build_gold(w.Draft("a", ("kamiye",), "r", user, "ar", f"clarify;{text}", "q"))

    assert [gold(man), gold(woman), gold(neither)] == ["CLARIFY: aya shaher azdak?", "CLARIFY: aya shaher azdik?",
                                                       "CLARIFY: aya shaher bel zabt?"]  # fmt: skip
    assert w.app_reply("CLARIFY: aya shaher azdak?") == "CLARIFY: aya shaher bel zabt?"  # the app knows no gender
    assert w.app_reply("CLARIFY: aya shaher azdik?") == "CLARIFY: aya shaher azdik?"
    assert w.app_reply("SELECT 1") == "SELECT 1"
    assert gold(man, "shu baddak ta3ref?") == "CLARIFY: shu baddak ta3ref?"
    for user in (woman, neither):
        with pytest.raises(w.DraftError):
            gold(user, "shu baddak ta3ref?")  # a masculine reply with no forms is never given to her or a neutral user
    assert gold(woman, "3an aya fatra bel zabt?") == "CLARIFY: 3an aya fatra bel zabt?"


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
    assert w.examples([job], {"x9": None}) == []  # a dropped id need not be in the jobs
    labels = found[0]["labels"]
    assert labels["spec"] == "ft6-x1" and labels["template"] == "W6-benzine" and labels["period"] == "this_month"
    assert (labels["kind"], labels["language"], labels["user"]) == ("sql", "arabizi", 1)


def test_history_reads_the_vague_lines_as_c3_and_c4_and_each_sql_lines_period():
    def job(gold: str, reply: str, reading: str = "r") -> dict:
        return {"words": ["zyarate"], "reading": reading, "gold": gold, "gold_reply": reply}

    assert w.history_labels(job("clarify;x", "CLARIFY: 3an aya fatra bel zabt?"), "kam zyara hal fatra?") == (
        "C4", "hal fatra")  # never given earlier exchanges, never one itself (history.NEVER_GIVEN / NEVER_EARLIER)
    assert w.history_labels(job("clarify;x", "CLARIFY: aya shaher azdak?", "that month, nothing earlier"),
                            "aday kamiyet el croissant yali jebta hedek el shaher") == ("C3", "none")  # fmt: skip
    assert w.history_labels(job("item;sushi", "SELECT 1"), "aday dafa3et 3aley?") == ("W6-zyarate", "none")
    assert w.history_labels(job("visits;Stories;l2w", "SELECT 1"), "q") == ("W6-zyarate", "last_2_weeks")
    assert w.history_labels(job("item;fuel;y:2026", "SELECT 1"), "q") == ("W6-zyarate", "y_2026")
    assert w.history_labels(job("unsupported", "UNSUPPORTED"), "q hal fatra") == ("W6-zyarate", "none")
    # the other batches' names for the same periods (batch 4 and 5 labels)
    named = {"tm": "this_month", "lm": "last_month", "tw": "this_week", "lw": "last_week", "ly": "last_year"}
    assert {key: w.PERIOD_LABELS[key] for key in named} == named
    assert set(w.PERIOD_LABELS) == set(w.PERIODS) - {"c3m", "trend"}
    assert len(set(w.PERIOD_LABELS.values())) == len(w.PERIOD_LABELS)


# Her approved lines the app still sends back, held out of reviewed.json (null) until the app is fixed.
WAITING: dict[str, str] = {}  # f05 ("akel el kaleb") came back once the word table had it (2026-11-26)


# Her edits of batch-1 questions inside the answers review (raw/ft6/answers/review_round1_her_edits.md), her slashes
# on their own lines and her extra "3tine the months ..." line.
ANSWERS_REVIEW_EDITS = {
    "t11": "3tine my shops 7asab aday def3a bi kel wahad last month",
    "t11b": "show me my shops 7asab aday def3a bi kel wahad last month",
    "x06": "kif tghayar masroufe 3al akel barra bayn shaher w shaher?",
    "x06b": "kif tghayar masroufe 3al akel barra bain shaher w shaher?",
    "m24": "kam marra rehet 3a kel ma7al el shaher li mara2?",
    "m24b": "kam marra rehet 3a kel wa7ad mn el ma7allet el shaher li mara2?",
    "t05": "farjine my supermarkets from most to least spent this year",
    "t06": "3tine el eshhor 7asab adesh sarafet mn awal el sene",
    "t06b": "3tine el eshhor 7asab adesh sert sarfe mn awal el sene",
    "t06c": "3tine the months hasab kif sarafet bi kel wahad menon mn awal el sene la halae",
    "t10": "farjine fwatir taba3 hal shaher mn l aghla",
    "f05": "shu ken se3r akel el kaleb kel marra shtrito?",
    "m09": "Which ma7alet did I spend money at this month?",
    "m02": "bi aya mahalet sarafet the past month?",
    "m11": "3edele kel el mahalet li dafa3et fiyon ekher shaher",
    "t02b": "3tine fwatire taba3 ekher shaher mn el aghla la el arkhas",
    "t02c": "ratible el fwatir taba3 ekher shaher mn el aghla la el arkhas",
    "t02d": "rattib fwatire taba3 ekher shaher mn el aghla la el arkhas",
    "t02e": "farjine el fwatir taba3 ekher shaher mn el aghla la el arkhas",
    "t02f": "3edele fwatire taba3 ekher shaher mn el aghla la el arkhas",
    "t02g": "3ed el fwatir taba3 ekher shaher mn el aghla la el arkhas",
    "t04": "el mata3em li akalet fiyon 7asab kam marra rehet hal sene",  # "doesn't have to include rattib"
    "t04b": "rattib el mata3em li akalet fiyon 7asab kam marra rehet hal sene",
    "t03": "shu el ghrad li jebta hal shaher 7asab adesh dafa3et 3alayon",
    "t03b": "sho hene el ghrad li jebta hal shaher 7asab adesh dafa3et aalayon",
    "t03c": "rateble el ghrad li jebta hal shaher 7asab adesh dafa3et 3layon",  # t03b's approved form, kept
    "t03d": "ratib el ghrad li jebta hal shaher 7asab adesh dafa3et 3layon",  # she kept it in another answer (list-036)
    "ks17": "badde tafasil masroufe el shaher li mara2, kel naw3 la7alo ma3 el majmou3 taba3o",
    "a18": "kam farouj jebet el shaher li ata3?",  # her single-letter form (farrouj is right too; plural frarij)
    "k15b": "aya naw3 akel el kleb jebet ekher marra?",
    # her answers of 2026-11-27 (the fixer): "defe3", never "defe3t"
    "ks04": "el shaher li abel el madi, adde defe3 3a kel category?",
    "ks10": "adde defe3 3a kel category b ekher jem3ten?",
    "ks22": "el shaher li abel el madi, adde defe3 3a kel naw3 masrouf?",
    "k19c": "aya naw3 sponge lezem jib?",  # same words, now UNSUPPORTED: buying advice is refused (her, 2026-11-27)
    # "kel naw3 la7alo" is not the most natural (her, 2026-11-26): half of the train ones in her category forms
    "ks11": "farjine masarife hal shaher m2asame 7asab el categories",
    "ks12": "el shaher el madi, adde saraft 3al akel barra, el benzin, w ghayron? badde kel category la7ala",
    "ks13": "break down my spending for last week, category category",
    "ks14": "el shaher li abel el madi, farjine masroufe 7asab el categories w adde majmou3 kel category",  # k15 with her "akel el kleb" (2026-11-26)
}


@needs_drafts
def test_reviewed_holds_every_line_as_she_approved_it_and_the_dropped_ones_as_null():
    if not w.REVIEWED.exists():
        pytest.skip("no reviewed.json yet")
    reviewed = json.loads(w.REVIEWED.read_text(encoding="utf-8"))
    dropped = {d.id for d in w.read_drafts(w.RAW_DIR / "drafts_round1.txt")} - {d.id for d in DRAFTS}
    assert len(dropped) == 14 and {i for i, q in reviewed.items() if q is None} == dropped | set(WAITING)
    assert {i: q for i, q in reviewed.items() if q is not None} == {d.id: d.question for d in DRAFTS
                                                                    if d.id not in WAITING}
    before = w.approved_before(w.RAW_DIR / "review_round3_her_edits.md", w.RAW_DIR / "drafts_round3.txt")
    her_last = {"o11": "tetloble pizza please, w how much did I spend on it last month?",  # her "totloble/tetloble"
                "o11b": "totloble pizza please, w how much did I spend on it last month?",
                # her words unchanged; its answer is now the brand (her instruction of 2026-11-29: terea is the
                # cigarette brand whatever the flavour; on her own receipt only brand = 'terea' finds it)
                "w08": "badi wa2ef el iqos, adesh def3a 3al terrea hal sene?",
                **ANSWERS_REVIEW_EDITS}  # fmt: skip
    for draft in DRAFTS:
        assert w.unchanged(draft, before) or her_last.get(draft.id) == draft.question, draft.id


@needs_drafts
def test_the_replayed_files_are_only_her_reviewed_lines():
    files = {split: w.DATA_DIR / f"words_{split}.jsonl" for split in ("train", "validation")}
    if not w.REVIEWED.exists() or not all(f.exists() for f in files.values()):
        pytest.skip("run --replay first")
    reviewed = json.loads(w.REVIEWED.read_text(encoding="utf-8"))
    rows = {split: [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines()] for split, f in files.items()}
    seen = []
    for split, mine in rows.items():
        for row in mine:
            ident = row["labels"]["spec"].removeprefix(w.SPEC_PREFIX)
            assert reviewed[ident] is not None and row["labels"]["split"] == split, ident
            assert f"Question: {reviewed[ident]}" in row["messages"][0]["content"], ident
            seen.append(ident)
    assert sorted(seen) == sorted(i for i, q in reviewed.items() if q is not None)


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
