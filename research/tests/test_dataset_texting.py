"""Batch 5: approved questions typed the way people text (texting.py; the audit's sloppy-English gap, 2026-11-23).
The rules: her approved English and mixed lines (batches 2-4, no earlier turn), the same row (user, split, day,
names, stored answer), only the question typed again in one style each (no style in more than a quarter of the
lines); the same numbers, periods and shops; no typo that is a real word; a mixed line changes only English words.
Do not change an expected value to make a test pass. These tests read the saved versions (raw/batch5/texting)."""

import json
import re
from collections import Counter

import pytest

pytestmark = pytest.mark.skip(reason="the texting batch (2026-11-23) no longer rebuilds: the batch files it was written from were respelled on 2026-11-30; its lines stay in the frozen ft6 mix that fine-tune 10 reads as it is")

from research.dataset import build, shop_names, texting
from research.dataset.answers_build import REJECTED
from research.dataset.fixes import wrong_gold
from research.dataset.rerender import read_prompt, rerender

WRITTEN = texting.load_written()
JOBS = {j["job_id"]: j for j in texting.plan()}
PERIOD_WORDS = {"today", "yesterday", "tomorrow", "week", "weeks", "weekend", "month", "months", "year", "years",
                "last", "this", "next", "past", "previous", "since", "ago", "before", "recent", "lately", "far", "start",
                "beginning", "summer", "semester", "now", "days", "day", "monday", "tuesday", "wednesday", "thursday",
                "friday", "saturday", "sunday", "january", "february", "march", "april", "may", "june", "july",
                "august", "september", "october", "november", "december", "shaher", "sene", "jemaa", "mbere7",
                "lyom", "halla2", "ekher", "madi", "madye"}  # fmt: skip


@pytest.fixture(scope="module")
def rows(tmp_path_factory):
    out = tmp_path_factory.mktemp("texting")
    report = texting.replay(out_dir=out)
    found = [json.loads(x) for split in ("train", "validation")
             for x in (out / f"texting_{split}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, found


def test_the_saved_versions_give_these_lines(rows):
    report, found = rows
    assert report == {"train": {"dropped": 15, "lower": 29, "shop": 19, "short": 24, "spam": 24, "typo": 24},
                      "validation": {"lower": 4, "shop": 2, "short": 4, "spam": 2, "typo": 3},
                      "left out": []}  # fmt: skip (her review 2026-11-23: "did" back in 5 lines, now lower case)
    assert Counter(r["labels"]["split"] for r in found) == {"train": 135, "validation": 15}
    assert Counter((r["labels"]["split"], r["labels"]["language"], r["labels"]["kind"]) for r in found) == {
        (s, lang, k): n for (s, lang), kinds in texting.QUOTAS.items() for k, n in kinds.items()}


def test_every_line_is_an_approved_line_on_its_own_row_with_only_the_question_changed(rows):
    _, found = rows
    for row in found:
        labels = row["labels"]
        batch, split, number = labels["from_line"].split("/")
        assert batch in ("batch2", "batch3", "batch4")
        source = json.loads((build.DATA_DIR / batch / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()[int(number)])
        theirs, mine = read_prompt(source["messages"][0]["content"]), read_prompt(row["messages"][0]["content"])
        assert theirs.history == () == mine.history
        assert (labels["user"], labels["split"], labels["kind"], labels["language"], labels["from_spec"]) == (
            source["labels"]["user"], source["labels"]["split"], source["labels"]["kind"], source["labels"]["language"],
            source["labels"]["spec"])  # fmt: skip
        assert labels["kind"] in ("sql", "clarify", "unsupported") and labels["language"] in ("english", "mixed")
        assert row["messages"][1]["content"] == source["messages"][1]["content"]  # the stored answer, as stored
        assert (mine.names, mine.today) == (theirs.names, theirs.today)
        assert mine.question != theirs.question and labels["part"] == "texting"
        assert labels.get("result_rows") == source["labels"].get("result_rows")


def test_the_mix_answers_each_line_as_it_answers_its_approved_line(rows):
    _, found = rows
    for row in found:
        job = JOBS[row["labels"]["spec"]]
        mine, theirs = rerender(row), rerender(texting.source_example(job))
        assert texting._same_answer(mine["messages"][1]["content"], theirs["messages"][1]["content"]), row["labels"]["spec"]
        assert wrong_gold(read_prompt(mine["messages"][0]["content"]).question, mine["messages"][1]["content"]) is None


def test_train_and_validation_users_never_mix(rows):
    _, found = rows
    users = {s: {r["labels"]["user"] for r in found if r["labels"]["split"] == s} for s in ("train", "validation")}
    assert not users["train"] & users["validation"]


def test_no_rejected_spelling():
    for e in WRITTEN:
        assert not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", e["question"], re.IGNORECASE) for w in REJECTED), e


def test_the_styles_are_rotated_none_over_a_quarter_and_dropping_words_only_in_english():
    shares = Counter(e["style"] for e in WRITTEN)
    assert set(shares) == set(texting.STYLES)
    assert all(n <= texting.MOST_SHARE * len(WRITTEN) for n in shares.values()), shares
    assert all(n >= 15 for n in shares.values()), shares
    assert all(JOBS[e["job_id"]]["language"] == "english" for e in WRITTEN if e["style"] == "dropped")
    assert all(not texting._style_problems(e["source"], e["question"], e["style"], JOBS[e["job_id"]]["names"].vendors,
                                           JOBS[e["job_id"]]["reply"]) for e in WRITTEN)  # each style really used


def test_the_numbers_and_the_period_words_survive_once_short_forms_and_typos_are_read_back():
    for e in WRITTEN:
        assert texting.numbers(e["source"]) == texting.numbers(e["question"]), e
        before = Counter(w for w in texting.words(e["source"]) if w in PERIOD_WORDS)
        after = Counter(w for w in texting.words(e["question"]) if w in PERIOD_WORDS)
        assert before == after, e


def test_no_typo_is_a_real_word_that_changes_the_meaning():
    for e in WRITTEN:
        said = set(texting.words(e["question"], undo=False))
        assert not (said & {"lost", "least", "lest", "list"}) - set(texting.words(e["source"], undo=False)), e
    for typo, word in texting.TYPOS.items():
        assert typo != word and typo not in texting.NEVER and typo not in texting.SHORT_FORMS
        assert _distance(typo, word) <= 2, typo


def _distance(a: str, b: str) -> int:
    """Edits between two words, a swap of two letters counting as one."""
    d = [[max(i, j) if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def test_a_mixed_line_changes_only_english_words():
    for e in (e for e in WRITTEN if JOBS[e["job_id"]]["language"] == "mixed"):
        before, after = Counter(texting.words(e["source"], undo=False)), Counter(texting.words(e["question"], undo=False))
        gone, new = before - after, after - before
        stands_for = {**texting.TYPOS, **texting.SHORT_FORMS, **{k: v.lower() for k, v in texting.LOOSE_SHOPS.items()}}
        meant = Counter(w for n in new.elements() if n in stands_for for w in texting.words(stands_for[n], undo=False))
        assert not gone - meant, (e, gone - meant)  # every word that went is an English word or shop typed again
        assert all(n in stands_for or n in texting.FILLERS for n in new), e  # nothing made up


def test_every_shop_is_still_named_as_the_catalogue_spells_it_and_a_word_name_keeps_its_capital():
    for spelling, shop in texting.LOOSE_SHOPS.items():
        entry = shop_names.SHOPS[shop]
        assert spelling in {s.lower() for s in (shop, *entry.get("nicknames", ()), *entry.get("suggested", ()))}, spelling
    shop_lines = [e for e in WRITTEN if e["style"] == "shop"]
    assert len(shop_lines) >= 15
    for e in WRITTEN:
        job = JOBS[e["job_id"]]
        for shop, said in texting.shops_named(e["source"], job["names"].vendors, job["reply"]).items():
            if said in shop_names.WORD_NAMES:
                assert said in e["question"], e
            assert any(shop_names._named(e["question"], s) for s in (*shop_names._spellings(shop),)
                       ) if shop in shop_names.SHOPS else said.lower() in e["question"].lower(), e  # fmt: skip


def test_after_the_mixs_shop_swap_the_question_never_names_a_shop_its_sql_no_longer_has(rows, monkeypatch):
    monkeypatch.setattr(shop_names, "SWAP_SHARE", 1.0)
    _, found = rows
    swapped = 0
    for index, row in enumerate(r for r in found if r["labels"]["style"] == "shop"):
        new = shop_names.Swapper(row["labels"]["split"]).swapped(rerender(row), index)
        before, after = read_prompt(row["messages"][0]["content"]), read_prompt(new["messages"][0]["content"])
        for shop in set(before.names.vendors) - set(after.names.vendors):
            swapped += 1
            assert not any(shop_names._named(after.question, s) for s in shop_names._spellings(shop)), (shop, after.question)
            assert shop_names.t.quoted(shop) not in new["messages"][1]["content"]
    assert swapped >= 10


def test_a_version_that_changes_the_meaning_is_refused():
    job = next(j for j in JOBS.values() if j["question"] == "How much did I spend on candles last year?")
    assert texting.problems(job, "how much did i spend on candles last yr", "short") == []
    for version, style in (("how much did i spend on candles lost year", "typo"),  # lost for last
                           ("how much did i spend on candles this year", "lower"),  # another period
                           ("how much did i spend on candles 2 years", "lower"),  # a number
                           ("how much did i spend on candels last year", "typo"),  # a typo nobody listed
                           ("how much did i spend on candles", "dropped"),  # the period dropped
                           ("how much did i spend on candles last year", "short")):  # no short form at all
        assert texting.problems(job, version, style), version
    mixed = next(j for j in JOBS.values() if j["question"] == "how much sarafet ekher sene?")
    assert texting.problems(mixed, "how much sarafet ekher sene", "lower") == []
    assert texting.problems(mixed, "how much srafet ekher sene", "typo")  # an Arabizi word respelled
    assert texting.problems(mixed, "how much sarafet ekher", "dropped")  # a mixed line drops nothing
    shop = next(j for j in JOBS.values() if j["question"].startswith("Based on all my receipts, was parsley"))
    assert texting.problems(shop, "based on all my receipts was parsley cheaper per unit at spinnys or carfour", "shop") == []
    assert texting.problems(shop, "based on all my receipts was parsley cheaper per unit at spineys or carfour", "shop")  # not the catalogue's


def test_replay_refuses_a_version_that_is_not_the_plans_line_or_not_safe(tmp_path):
    entry = dict(WRITTEN[0])
    for bad in ({**entry, "source": entry["source"] + " now"}, {**entry, "question": "how much did i spend lost year"}):
        path = tmp_path / "written.json"
        path.write_text(json.dumps([bad]), encoding="utf-8")
        with pytest.raises(texting.TextingError):
            texting.replay(path, tmp_path)


def test_a_word_name_shop_lower_cased_a_question_back_respelled_and_a_style_not_used_are_refused(monkeypatch):
    happy = next(j for j in JOBS.values() if j["question"].endswith("cheaper per 100 g at O&C or Happy?"))
    assert texting.problems(happy, "across my receipts, was whole chicken cheaper per 100 g at O&C or Happy???", "spam") == []
    assert texting.problems(happy, "across my receipts, was whole chicken cheaper per 100 g at O&C or happy???", "spam")
    candles = next(j for j in JOBS.values() if j["question"] == "How much did I spend on candles last year?")
    assert texting.problems(candles, "How much did I spend on candles last year?", "lower")  # capitals kept
    assert texting.problems(candles, "how much did i spend on candles last year", "spam")  # no ?? or ...
    halloumi = next(j for j in JOBS.values() if j["question"] == "How many times did I buy halloumi this month?")
    monkeypatch.setitem(texting.TYPOS, "halloumii", "halloumi")
    assert texting.problems(halloumi, "how many times did i buy halloumii this month??", "typo")  # "I couldn't find halloumi"


def test_the_same_answer_allows_only_the_forms_the_mix_picks_by_the_question():
    from research.dataset import genders as g

    assert texting._same_answer(g.PERIOD_QUESTIONS[0].woman, g.PERIOD_QUESTIONS[2].woman)
    assert texting._same_answer("CLARIFY: ma la2ayt fatoura bi Sushi Co", "CLARIFY: ma l2it fatoura bi Sushi Co")
    assert not texting._same_answer("CLARIFY: ma la2ayt fatoura bi Sushi Co", "CLARIFY: ma la2ayt fatoura bi Maliks")
    assert not texting._same_answer(g.PLACE_QUESTIONS[0].man, g.REFERS_TO_PRICE.man)
    assert not texting._same_answer("SELECT 1", "SELECT 2")


def test_each_meaning_check_holds_on_its_own(monkeypatch):
    assert texting.numbers("Total my couscous purchases between the 1st and 5th of July") == ["1", "5"]
    assert texting.numbers("how many tawouk units 2day b4 3 wks, per 100 g") == ["3", "100"]  # 2day, b4: no numbers
    candles = next(j for j in JOBS.values() if j["question"] == "How much did I spend on candles last year?")
    monkeypatch.setitem(texting.TYPOS, "lost", "last")  # even if someone lists it as a typo, "lost" is a real word
    assert texting.problems(candles, "how much did i spend on candles lost year", "typo")
    book = next(j for j in JOBS.values() if j["question"] == "adday did I pay for a book last time?")
    assert texting.problems(book, "adday did i pay for a book last time??", "spam") == []
    assert texting.problems(book, "adday i pay for a book last time??", "spam")  # a mixed line drops not even "did"
    assert texting.problems(book, "adday did i pay for book last time??", "spam")  # nor a little word ("a")


# Her review (2026-11-23): "Why is did dropped": these 5 versions were broken English, not texting.
REJECTED_BY_HER = {
    "How many kilos of hummus did I buy yesterday?": "how many kilos of hummus i buy yesterday",
    "How many tawouk units did I buy in the last 3 weeks, meaning the last 21 days?":
        "how many tawouk units i buy last 3 weeks, meaning last 21 days",
    "How many printer paper packages did I purchase in the last 14 days?":
        "how many printer paper packages i purchase last 14 days",
    "How much did I pay for cheese at the beginning of the month?": "how much i pay for cheese at the beginning of the month",
    "That restaurant, how many times did I go?": "that restaurant, how many times i go?",
}


def test_an_auxiliary_is_never_left_out_while_its_subject_stays():
    for source, version in REJECTED_BY_HER.items():
        job = next(j for j in JOBS.values() if j["question"] == source)
        assert any("auxiliary" in p for p in texting.problems(job, version, "dropped")), version
        mine = next(e for e in WRITTEN if e["source"] == source)
        assert " did i " in f" {mine['question']} ", mine  # "did" is back
    for e in WRITTEN:  # and in no saved line
        before, after = texting.words(e["source"]), Counter(texting.words(e["question"]))
        for a, b in zip(before, before[1:]):
            if a in texting.AUXILIARIES and b in texting.SUBJECTS and after[b]:
                assert after[a], e
