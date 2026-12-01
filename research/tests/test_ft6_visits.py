"""Fine-tune 6, batch 4 (research/dataset/ft6_visits.py): visits by day, one SQL shape per kind.

The draft checks read raw/ft6/batch4 (drafts.txt, and jobs.jsonl from --prepare); they are skipped when the raw folder
is not there (it is git-ignored).
"""

import re
from collections import Counter

import pytest

from research.dataset import ft6_visits as v
from research.dataset import ft6_words as w

HAVE_DRAFTS = v.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch4/drafts.txt here")
DRAFTS = v.read_drafts() if HAVE_DRAFTS else []

# Her four examples, kept as she wrote them.
HERS = ("aya nhar rehet 3ala Dunkin el jem3a li mar2it?", "kam jem3a sarle msh rayha aa Dunkin?",
        "kam nhar rehet fiyon aa Dunkin?", "3edele kel el iyem yali reht aa Dunkin fiyon, w adesh sarafet bi kel nhar")
# Reading -> the builder every line of it uses (one SQL shape per kind).
BUILDER_OF = {"latest visit": "dayof", "visits in a period": "daysof", "time since the last visit": "since",
              "time since the movies": "sincekind",
              "days with a visit": "ndays", "times (receipts)": "visits", "day totals": "daytotals"}  # fmt: skip
PERIOD_CUES = {"tm": r"hal shaher|this month", "lm": r"el shaher li mara2|el shaher el madi|last month",
               "tw": r"hal jem(3|a)a", "lw": r"el jem(3|a)a li mar2it", "yr": r"hal sene|mn awal el sene|this year",
               "l2w": r"ekher jem3ten|ekher jeme3tein|ekher jeme3ten"}  # fmt: skip
ANY_PERIOD = "|".join(PERIOD_CUES.values())


def _sql(draft) -> str:
    return w.build_gold(draft)


# --- the drafts ---


@needs_drafts
def test_her_examples_are_lines_and_every_kind_has_enough_of_them():
    questions = {d.question for d in DRAFTS}
    assert all(q in questions for q in HERS)
    kinds = Counter(w.gold_parts(d.gold)[0] for d in DRAFTS)
    assert kinds["dayof"] + kinds["daysof"] >= 15 and kinds["dayof"] >= 8 and kinds["daysof"] >= 7  # with and without
    assert kinds["since"] >= 15 and kinds["ndays"] >= 15 and kinds["daytotals"] >= 15 and kinds["visits"] >= 5, kinds
    assert sum(d.form == "CLARIFY" for d in DRAFTS) >= 4


@needs_drafts
def test_the_drafts_are_batch_1_to_4_users_split_by_user_and_mostly_arabizi():
    assert not [d.id for d in DRAFTS if d.user >= 900]
    assert 0.05 <= sum(d.split == "validation" for d in DRAFTS) / len(DRAFTS) <= 0.2
    languages = Counter(d.language for d in DRAFTS)
    assert languages["ar"] > len(DRAFTS) / 2 and languages["mix"] >= 4 and languages["en"] >= 8, languages


@needs_drafts
def test_each_reading_uses_its_one_builder_and_a_never_visited_shop_is_asked_back():
    for draft in DRAFTS:
        if draft.reading == "shop the user never went to":
            data = w.user_data(draft.user)
            named = [s.name for s in data.catalogue.shops if s.name in draft.question]
            assert draft.form == "CLARIFY" and len(named) == 1 and named[0] in draft.gold, draft.id
            assert named[0] not in data.shops, draft.id
        elif draft.reading in NOT_QUERIES:
            assert draft.form == NOT_QUERIES[draft.reading], draft.id
        else:
            assert w.gold_parts(draft.gold)[0] == BUILDER_OF[draft.reading], draft.id


# The contrasts that are not queries (her decision on the skew, 2026-11-26).
NOT_QUERIES = {"someone else's": "UNSUPPORTED", "prediction": "UNSUPPORTED", "pure advice": "UNSUPPORTED",
               "price in shops now": "UNSUPPORTED", "no period": "CLARIFY"}  # fmt: skip
NEW_PHRASES = ("aya nhar", "kam nhar", "sarle", "kel nhar")  # under 80% queries with the mix too
OWN_PHRASES = ("iyem", "3edele", "rayha", "rayi7")  # the mix's own lines are mostly queries: the drafts alone


@needs_drafts
def test_no_phrase_of_these_kinds_is_mostly_queries():
    mine = [(d.question, d.form) for d in DRAFTS]
    assert w.skewed(w.skew(mine, NEW_PHRASES + OWN_PHRASES)) == {}
    assert w.skewed(w.skew(w.mix_questions() + mine, NEW_PHRASES)) == {}
    for phrase in NEW_PHRASES:
        forms = {d.form for d in DRAFTS if w._has(d.question, phrase)}
        assert {"SQL", "UNSUPPORTED", "CLARIFY"} <= forms, phrase
    import json  # flagged until she reviews them; after that, in her reviewed lines

    reviewed = json.loads(v.REVIEWED.read_text(encoding="utf-8")) if v.REVIEWED.exists() else {}
    assert all(d.flag or reviewed.get(d.id) == d.question for d in DRAFTS
               if d.reading in ("someone else's", "prediction", "pure advice"))
    for phrase in ("aya nhar", "kam nhar", "kel nhar"):  # "hal fatra" asked back (since-last takes no period)
        assert [d for d in DRAFTS if d.reading == "no period" and "hal fatra" in d.question and w._has(d.question, phrase)
                and d.form == "CLARIFY"], phrase


@needs_drafts
def test_aya_nhar_is_the_latest_visit_with_no_period_and_every_visit_with_one():
    for draft in (d for d in DRAFTS if d.words[0] == "aya nhar" and d.form == "SQL"):
        kind, _, period, _ = w.gold_parts(draft.gold)
        assert (kind == "dayof") == (period == "none"), draft.id


@needs_drafts
def test_kam_marra_stands_next_to_kam_nhar_for_the_same_user_shop_and_period():
    days = {(d.user, *w.gold_parts(d.gold)[1:3]) for d in DRAFTS if w.gold_parts(d.gold)[0] == "ndays"}
    times = [d for d in DRAFTS if w.gold_parts(d.gold)[0] == "visits"]
    assert len(times) >= 5
    for draft in times:
        assert (draft.user, *w.gold_parts(draft.gold)[1:3]) in days, draft.id
        assert re.search(r"kam marr?a|how many times", draft.question.lower()), draft.id
    for draft in (d for d in DRAFTS if w.gold_parts(d.gold)[0] == "ndays"):
        assert re.search(r"kam (nhar|yom)|how many (different )?days|different days", draft.question.lower()), draft.id


@needs_drafts
def test_every_query_has_the_period_its_question_names():
    for draft in (d for d in DRAFTS if d.form == "SQL"):
        period = w.gold_parts(draft.gold)[2]
        text = draft.question.lower()
        if period == "none":
            assert not re.search(ANY_PERIOD, text), draft.id
        else:
            assert re.search(PERIOD_CUES[period], text), (draft.id, period)


@needs_drafts
def test_the_speakers_own_words_take_the_users_gender_and_no_line_is_copied_or_rejected():
    assert not {d.id: v.speaker_problems(d) for d in DRAFTS if v.speaker_problems(d)}
    assert not [d.id for d in DRAFTS if w.rejected(d.question) or w.wrong_request_forms(d.question)]
    assert w.copies([d.question for d in DRAFTS]) == {}
    assert not [d.id for d in DRAFTS if re.search(r"ma fik|at least|you can't", d.question.lower())]


@needs_drafts
def test_no_draft_copies_a_test_question():
    assert w.test_copies([d.question for d in DRAFTS]) == {}


@needs_drafts
def test_every_gold_went_through_the_app_and_was_taken_as_it_is():
    if not v.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in w.read_jobs(v.JOBS_FILE)}
    assert set(jobs) == {d.id for d in DRAFTS}, "the jobs are not the drafts: prepare again"
    for draft in DRAFTS:
        job = jobs[draft.id]
        assert (job["question"], job["gold"], job["user"]) == (draft.question, draft.gold, draft.user), draft.id
        assert job["outcome"]["passed"] and job["outcome"]["attempts"] == 1, (draft.id, job["outcome"])
        if draft.form == "SQL":
            assert job["outcome"]["rows"] > 0, draft.id


@needs_drafts
def test_the_review_lists_every_line_flagged_ones_first(tmp_path):
    if not v.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = v.review(path=tmp_path / "review.md")
    assert text.startswith(v.TITLE) and "Every line is new." in text and "Approved before" not in text
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)
    assert all(f"`{d.id}`" in flagged for d in DRAFTS if d.flag)
    assert all(f"`{d.id}` {d.question} ->" in flagged + rest for d in DRAFTS)
    assert "SELECT" not in text


# --- the code ---


def _draft(gold: str, user: int = 4) -> w.Draft:
    return w.Draft("x1", ("aya nhar",), "r", user, "ar", gold, "q")


def test_one_sql_shape_per_kind():
    week = w.period_sql("lw")
    assert _sql(_draft("dayof;Dunkin")) == ("SELECT MAX(receipt_date) AS last_visit, to_char(MAX(receipt_date), "
                                            "'FMDay') AS weekday FROM receipts WHERE vendor = 'Dunkin'")  # fmt: skip
    assert _sql(_draft("daysof;Dunkin;lw")) == ("SELECT receipt_date, to_char(receipt_date, 'FMDay') AS weekday FROM "
                                                f"receipts WHERE vendor = 'Dunkin' AND {week} ORDER BY receipt_date")
    assert _sql(_draft("ndays;Dunkin")) == "SELECT COUNT(DISTINCT receipt_date) AS days FROM receipts WHERE vendor = 'Dunkin'"
    assert _sql(_draft("daytotals;Dunkin;lw")) == (
        "SELECT receipt_date, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts "
        f"WHERE vendor = 'Dunkin' AND {week} GROUP BY receipt_date, currency ORDER BY receipt_date")
    since = _sql(_draft("since;Dunkin"))
    assert since.startswith("SELECT MAX(receipt_date) AS last_visit, CURRENT_DATE - MAX(receipt_date) AS days_since, "
                            "(CURRENT_DATE - MAX(receipt_date)) / 7 AS weeks_since, ")
    assert since.endswith(" AS years_since FROM receipts WHERE vendor = 'Dunkin'") and "age(" not in since
    assert " AS months_since, " in since
    assert "CASE WHEN EXTRACT(DAY FROM CURRENT_DATE) < EXTRACT(DAY FROM MAX(receipt_date)) THEN 1 ELSE 0 END" in since
    with pytest.raises(w.DraftError):
        _sql(_draft("daysof;Dunkin"))  # with no period it is the latest visit (dayof)
    with pytest.raises(w.DraftError):
        _sql(_draft("since;Dunkin;lw"))
    with pytest.raises(w.DraftError):
        _sql(_draft("dayof;Nowhere Shop"))
    assert set(v.BUILDERS) <= set(w.BUILDERS) and set(v.WHAT) <= set(w.WHAT)


def test_the_months_since_counts_whole_calendar_months():
    """The months expression, worked by hand in Python the way PostgreSQL evaluates it."""

    def months(today, last):
        return (today.year - last.year) * 12 + today.month - last.month - (1 if today.day < last.day else 0)

    from datetime import date

    assert months(date(2026, 3, 10), date(2026, 1, 15)) == 1  # not yet two months
    assert months(date(2026, 3, 15), date(2026, 1, 15)) == 2
    assert months(date(2026, 1, 5), date(2025, 12, 20)) == 0
    since = _sql(_draft("since;Dunkin"))
    assert ("(EXTRACT(YEAR FROM CURRENT_DATE) - EXTRACT(YEAR FROM MAX(receipt_date))) * 12 + EXTRACT(MONTH FROM "
            "CURRENT_DATE) - EXTRACT(MONTH FROM MAX(receipt_date)) - CASE") in since  # the same formula


def test_the_movies_take_the_same_since_shape_on_the_users_cinemas():
    since, movies = _sql(_draft("since;Dunkin")), _sql(_draft("sincekind;cinema", 1))
    head = since.rsplit(" FROM receipts", 1)[0]
    assert movies == f"{head} FROM receipts WHERE vendor IN ('Grand Cinemas', 'Vox Cinemas')"  # user 1's two cinemas
    with pytest.raises(w.DraftError):
        _sql(_draft("sincekind;cinema;lm", 1))
    with pytest.raises(w.DraftError):
        _sql(_draft("sincekind;cinema", 11))  # user 11 has no cinema


def test_the_years_since_count_whole_years():
    from datetime import date

    def years(today, last):  # the SQL's formula, worked by hand
        return today.year - last.year - (1 if today.month * 100 + today.day < last.month * 100 + last.day else 0)

    assert years(date(2026, 3, 10), date(2025, 3, 15)) == 0  # not yet a year
    assert years(date(2026, 3, 15), date(2025, 3, 15)) == 1
    assert years(date(2027, 1, 5), date(2025, 12, 20)) == 1
    since = _sql(_draft("since;Dunkin"))
    assert ("EXTRACT(YEAR FROM CURRENT_DATE) - EXTRACT(YEAR FROM MAX(receipt_date)) - CASE WHEN EXTRACT(MONTH FROM "
            "CURRENT_DATE) * 100 + EXTRACT(DAY FROM CURRENT_DATE) < EXTRACT(MONTH FROM MAX(receipt_date)) * 100 + "
            "EXTRACT(DAY FROM MAX(receipt_date)) THEN 1 ELSE 0 END AS years_since") in since


@needs_drafts
def test_her_additions_kam_sene_and_the_movies_are_in():
    mine = {d.id: d for d in DRAFTS}
    sene = [d for d in DRAFTS if "kam sene sarle" in d.question and d.form == "SQL"]
    assert 3 <= len(sene) <= 5 and all(w.gold_parts(d.gold)[0] == "since" for d in sene)
    assert any((w.user_data(d.user).today - max(r.day for r in w.user_data(d.user).user.receipts
                                               if r.shop == w.gold_parts(d.gold)[1])).days >= 365 for d in sene)
    assert mine["s25"].question == "aday sarle ma aam ruh aal movies"
    movies = [d for d in DRAFTS if d.reading == "time since the movies"]
    assert len(movies) >= 3 and {w.gold_parts(d.gold)[:2] for d in movies} == {("sincekind", "cinema")}


@needs_drafts
def test_jemaa_is_written_as_well_as_jem3a_and_neither_sits_in_one_answer_type():
    singular = Counter("jemaa" if w._has(d.question, "jemaa") else "jem3a" for d in DRAFTS
                       if w._has(d.question, "jemaa") or w._has(d.question, "jem3a"))
    assert 0.35 <= singular["jemaa"] / sum(singular.values()) <= 0.65, singular  # about half
    assert w.skewed(w.skew([(d.question, d.form) for d in DRAFTS], ("jem3a", "jemaa"))) == {}
    assert [d for d in DRAFTS if w._has(d.question, "jeme3tein")] and [d for d in DRAFTS if w._has(d.question, "jem3ten")]


@needs_drafts
def test_reviewed_holds_every_line_and_the_replay_only_her_reviewed_lines():
    import json

    if not v.REVIEWED.exists():
        pytest.skip("no reviewed.json yet")
    reviewed = json.loads(v.REVIEWED.read_text(encoding="utf-8"))
    assert reviewed == {d.id: d.question for d in DRAFTS}  # nothing was dropped
    files = [w.DATA_DIR / f"visits_{split}.jsonl" for split in ("train", "validation")]
    if not all(f.exists() for f in files):
        pytest.skip("run --replay first")
    rows = [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]
    assert sorted(r["labels"]["spec"] for r in rows) == sorted(v.SPEC_PREFIX + i for i in reviewed)
    for row in rows:
        ident = row["labels"]["spec"].removeprefix(v.SPEC_PREFIX)
        assert f"Question: {reviewed[ident]}" in row["messages"][0]["content"], ident


def test_rayha_and_rayi7_follow_the_speakers_gender():
    man, woman, neither = 1, 3, 5
    line = lambda user, q: w.Draft("x", ("sarle",), "r", user, "ar", "since;Dunkin", q)  # noqa: E731
    assert v.speaker_problems(line(man, "kam jem3a sarle msh rayha aa Dunkin?")) == ["rayha"]
    assert v.speaker_problems(line(woman, "kam jem3a sarle msh rayi7 aa Dunkin?")) == ["rayi7"]
    assert v.speaker_problems(line(woman, "kam shaher sarle msh rayeh 3a Dunkin?")) == ["rayeh"]
    assert v.speaker_problems(line(woman, "kam jem3a sarle msh rayha aa Dunkin?")) == []
    assert v.speaker_problems(line(man, "kam jem3a sarle msh ray7a aa Dunkin?")) == ["ray7a"]  # her forms too
    assert v.speaker_problems(line(woman, "kam jem3a sarle msh rayih aa Dunkin?")) == ["rayih"]
    assert v.speaker_problems(line(neither, "kam jem3a sarle msh rayha aa Dunkin?")) == []
    assert v.speaker_problems(line(man, "aday def3a?")) == ["def3a"]  # ft6_words' own words still count


def test_the_replay_gives_this_parts_own_spec_prefix():
    job = {"id": "a01", "words": ["aya nhar"], "reading": "latest visit", "user": 4, "language": "ar",
           "gold": "dayof;Dunkin", "question": "aya nhar rehet 3ala Dunkin?", "gold_reply": "SELECT 1",
           "today": "2025-07-03", "names": {"items": ["coffee"], "vendors": ["Dunkin"], "categories": ["Dining"]},
           "outcome": {"passed": True, "rows": 1}}  # fmt: skip
    (row,) = w.examples([job], {"a01": "aya nhar rehet 3ala Dunkin?"}, v.SPEC_PREFIX)
    assert row["labels"]["spec"] == "ft6-va01"  # never batch 1's ft6-a01
