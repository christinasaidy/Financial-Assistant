"""Batch 5: "how often do I buy X" for an item, with no period (how_often.py), her rulings of 2026-11-23: times per
month over the last 3 complete months, as the shops' B13; her 7 wordings with 3am / aam and jib / jeeb, beshtre and
beshtere both correct; about 2/3 Arabizi or mixed, 1/3 English; the past "kam marra shtarayt X" is not touched; not
bills, subscriptions or services. Do not change an expected value to make a test pass. These tests read the saved
jobs."""

import json
import re
from collections import Counter
from datetime import date

from research.dataset import build, how_often
from research.dataset.answers_build import REJECTED
from research.dataset.checks import near_duplicate
from research.dataset.kinds import users
from research.dataset.rerender import read_prompt

JOBS = [json.loads(line) for line in how_often.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
DATA = {n: d for n, _, d in users()}
SPLITS = {n: s for n, s, _ in users()}
MONTHS = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' AND receipt_date < "
          "date_trunc('month', CURRENT_DATE)")  # fmt: skip
# Her approved wordings (2026-11-23), X the item word, with her spellings
APPROVED = {
    r"kam marra (3am|aam) (jib|jeeb) (?P<x>.+) 3adatan\?": "arabizi",
    r"kam marra bel shaher (3am|aam) (jib|jeeb) (?P<x>.+)\?": "arabizi",
    r"3adatan kam marra (3am|aam) (jib|jeeb) (?P<x>.+)\?": "arabizi",
    r"how often (3am|aam) (jib|jeeb) (?P<x>.+)\?": "mixed",
    r"How often do I buy (?P<x>.+)\?": "english",
    r"kam marra beshtre (?P<x>.+) bel shaher\?": "arabizi",
    r"kam marra beshtere (?P<x>.+) bel shaher\?": "arabizi",
}


def _rows(tmp_path):
    report = how_often.replay(out_dir=tmp_path)
    rows = [json.loads(x) for split in ("train", "validation")
            for x in (tmp_path / f"how_often_{split}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, rows


def _wording(question: str) -> tuple[str, re.Match]:
    found = [(pattern, m) for pattern in APPROVED if (m := re.fullmatch(pattern, question))]
    assert len(found) == 1, question
    return found[0]


def _three_months(today: date) -> tuple[date, date]:
    first = date(today.year, today.month, 1)
    start = first
    for _ in range(3):
        start = date(start.year - (start.month == 1), 12 if start.month == 1 else start.month - 1, 1)
    return start, first


def test_the_saved_jobs_give_these_lines_and_empty_answers_are_left_out(tmp_path):
    report, rows = _rows(tmp_path)
    assert report == {"train": {"arabizi": 23, "english": 13, "mixed": 4}, "validation": {"arabizi": 3, "english": 1},
                      "empty, left out": []}  # fmt: skip
    assert all(r["labels"]["result_rows"] == 1 for r in rows)
    assert how_often._empty({"rows": 1, "value": ["0", "0.0"]}) and how_often._empty({"rows": 0, "value": None})
    assert not how_often._empty({"rows": 1, "value": ["2", "0.7"]})


def test_the_target_is_the_shops_b13_with_the_item_on_purchases():
    for job in JOBS:
        item = job["item"].replace("'", "''")
        assert job["target"] == (f"SELECT COUNT(DISTINCT receipt_id) AS times, ROUND(COUNT(DISTINCT receipt_id) / 3.0, "
                                 f"1) AS times_per_month FROM purchases WHERE item_name = '{item}' AND {MONTHS}")
    # B13 as stored and fixed (fixes.py): the same shape, visits of a shop on receipts
    b13 = ("SELECT COUNT(DISTINCT receipt_id) AS visits, ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS visits_per_month "
           f"FROM receipts WHERE vendor = 'Burger House' AND {MONTHS}")
    mine = how_often.target("Burger House")
    assert mine == b13.replace("visits", "times").replace("FROM receipts", "FROM purchases").replace("vendor =", "item_name =")


def test_the_last_3_complete_months():
    assert _three_months(date(2026, 11, 23)) == (date(2026, 8, 1), date(2026, 11, 1))
    assert how_often.three_months(date(2026, 11, 23)) == (date(2026, 8, 1), date(2026, 11, 1))
    assert how_often.three_months(date(2026, 1, 5)) == (date(2025, 10, 1), date(2026, 1, 1))
    assert how_often.three_months(date(2026, 3, 31)) == (date(2025, 12, 1), date(2026, 3, 1))


def test_the_app_counts_the_receipts_with_the_item_in_those_3_months_and_divides_by_3():
    for job in JOBS:
        d = DATA[job["user"]]
        start, end = _three_months(d.today)
        times = sum(1 for r in d.user.receipts if start <= r.day < end and any(li.item == job["item"] for li in r.lines))
        assert times >= 2, job["job_id"]  # bought on at least 2 receipts in those months
        assert job["value"] == [str(times), str(round(times / 3, 1))], job["job_id"]


def test_batch_3_4_users_of_their_own_split_spread_and_no_bill_subscription_or_service():
    assert {SPLITS[j["user"]] for j in JOBS if j["split"] == "train"} == {"train"}
    assert {SPLITS[j["user"]] for j in JOBS if j["split"] == "validation"} == {"validation"}
    assert Counter(j["split"] for j in JOBS) == {"train": 40, "validation": 4}
    per_user = Counter(j["user"] for j in JOBS)
    assert max(per_user.values()) <= 3 and len(per_user) == 20  # every batch 3-4 user
    assert len({(j["user"], j["item"]) for j in JOBS}) == len(JOBS)
    assert len({j["item"] for j in JOBS if j["split"] == "train"}) >= 35
    for job in JOBS:
        item = DATA[job["user"]].catalogue.item(job["item"])
        assert item.category not in ("Utilities", "Subscriptions") and not item.vendors, job["item"]
        assert job["item"] not in ("taxi ride", "parking", "car wash", "haircut", "pool entry", "gym membership",
                                   "cinema ticket", "delivery fee", "water", "fuel"), job["item"]  # fmt: skip


def test_only_her_wordings_all_of_them_with_her_spellings_in_turn_and_a_third_english():
    used, spellings = Counter(), Counter()
    for job in JOBS:
        pattern, m = _wording(job["question"])
        assert APPROVED[pattern] == job["language"], job["question"]
        used[pattern] += 1
        if m.groups()[:2] and m.group(1) in ("3am", "aam"):
            spellings[(pattern, m.group(1), m.group(2))] += 1
    assert set(used) == set(APPROVED)
    english = sum(1 for j in JOBS if j["language"] == "english")
    assert 0.28 <= english / len(JOBS) <= 0.36  # about 1 in 3
    for word in ("3am", "aam", "jib", "jeeb"):
        assert sum(n for (_, a, j), n in spellings.items() if word in (a, j)) >= 6, word
    for pattern in (p for p in APPROVED if "(3am|aam)" in p):  # each wording gets more than one spelling
        assert len({(a, j) for (p, a, j) in spellings if p == pattern}) >= 3, pattern
    for job in JOBS:  # the past count over all receipts is not these lines
        assert not re.search(r"(?<!\w)(shtarayt|shtrit|jebet|jebt)(?!\w)", job["question"])


def test_the_item_is_said_as_her_approved_lines_say_it_and_its_english_name_in_english():
    assert how_often.arabizi_words("flour") == ("t7in", "ta7in")
    assert how_often.arabizi_words("vitamins") == ()  # her lines say it only in English
    assert "baskawit" not in how_often.arabizi_words("biscuits")  # rejected
    for job in JOBS:
        _, m = _wording(job["question"])
        x = m.group("x")
        assert x == job["word"]
        item = DATA[job["user"]].catalogue.item(job["item"])
        if job["language"] == "english":
            assert x == job["item"]
        elif job["language"] == "arabizi":
            assert x != job["item"] and x in item.spellings, job["question"]
            assert how_often.said_in_arabizi()[job["item"]][x] >= 2
        else:
            assert x in how_often.arabizi_words(job["item"]) or (x == job["item"] and not how_often.arabizi_words(x))
        assert not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", job["question"], re.IGNORECASE) for w in REJECTED)


def test_no_line_is_near_a_test_question():
    held_out = build.test_questions(None)
    assert not [j["question"] for j in JOBS if near_duplicate(j["question"], held_out)]


def test_a_line_reads_back_with_its_users_names_day_and_the_rule(tmp_path):
    _, rows = _rows(tmp_path)
    by_spec = {j["job_id"]: j for j in JOBS}
    for row in rows:
        job = by_spec[row["labels"]["spec"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == job["question"] and parts.today.isoformat() == job["today"]
        assert job["item"] in parts.names.items
        assert row["messages"][1]["content"] == job["target"]
        assert row["labels"] == {"template": "B13i", "kind": "sql", "language": job["language"], "user": job["user"],
                                 "split": job["split"], "spec": job["job_id"], "part": "how_often",
                                 "period": "last_3_complete_months", "item": job["item"], "result_rows": 1}  # fmt: skip
    assert '"how often do I buy <item>" with no period is per month' in rows[0]["messages"][0]["content"]


def test_bills_subscriptions_services_water_and_fuel_are_never_asked_even_when_bought_often():
    refused = Counter()
    for number, d in DATA.items():
        for name in d.items:
            item = d.catalogue.item(name)
            often = how_often.receipts_with(d, name) >= 2
            never = (item.category in ("Utilities", "Subscriptions") or item.vendors or name in (
                "taxi ride", "parking", "car wash", "haircut", "pool entry", "gym membership", "cinema ticket",
                "delivery fee", "argile", "water", "fuel", "heated tobacco device"))  # fmt: skip
            if often and never:
                assert not how_often.can_ask(d, name), (number, name)
                refused[item.category if item.category in ("Utilities", "Subscriptions") else name] += 1
    assert {"Utilities", "Subscriptions", "water", "fuel", "taxi ride"} <= set(refused)  # the rule is really tried


def test_the_english_line_never_needs_an_a():
    for job in JOBS:
        if job["language"] == "english":
            assert job["item"] not in ("jacket", "croissant", "burger", "toy", "light bulb", "cable", "toothbrush",
                                       "dress", "salad", "crepe", "sponge"), job["question"]  # fmt: skip
    assert {"croissant", "cable", "salad", "crepe"} & {j["item"] for j in JOBS if j["language"] != "english"}


def test_a_line_near_a_test_question_is_not_planned():
    near = JOBS[0]["question"]
    assert near not in [j["question"] for j in how_often.plan(held_out=(near,))]
