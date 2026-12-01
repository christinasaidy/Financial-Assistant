"""Batch 5: the 15 missing question kinds (new_kinds.py; the quarter, C10, dropped by her review: "very niche"), her decisions of 2026-11-23 (all 15 answers
in raw/batch5/new_kinds/decisions.md approved as recommended): the SQL shapes of decisions.md, the job split
(200 train + 16 validation), bills and subscriptions left out with the new clause (Q14), "no" answers kept for
yes / no (Q6), USD-only rankings (Q2), the last 3 complete months when M8 names no period (Q7), every shop for
M9 (Q8), the latest purchase's currency for a price history (Q9). Do not change an expected value to make a test
pass. The shapes are checked on a fresh plan, the answers on the saved jobs."""

import json
import random
import re
from collections import Counter
from datetime import date, timedelta

import pytest

from research.dataset import batch3, new_kinds
from research.dataset.kinds import users
from research.dataset.periods import Period
from research.dataset.rerender import read_prompt

JOBS = [json.loads(line) for line in new_kinds.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
PLAN = json.loads(json.dumps(new_kinds.plan()))  # the code as it is now: the shapes are checked on it
DATA = {n: d for n, _, d in users()}
SPLITS = {n: s for n, s, _ in users()}
NEW_CLAUSE = "category NOT IN ('Utilities', 'Tax, discounts & rounding')"
M3 = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' AND receipt_date < "
      "date_trunc('month', CURRENT_DATE)")  # fmt: skip
TRAIN = {"M1": 14, "M2": 13, "M3": 11, "M4": 13, "M5": 13, "M6": 11, "M7": 16, "M8": 13, "M9": 13, "M10": 14,
         "M11": 13, "M12": 13, "M13": 11, "M14": 13, "M15": 13}  # decisions.md's table; C10 dropped by her review


def _of(template, shape=None, jobs=None):
    return [j for j in (PLAN if jobs is None else jobs)
            if j["spec"]["template"] == template and (shape is None or j["spec"]["labels"].get("shape") == shape)]


def _bills(number):
    subs = [s for s in ("Netflix", "Shahid", "Anghami", "Spotify") if s in DATA[number].shops]
    return NEW_CLAUSE + (" AND vendor NOT IN (" + ", ".join(f"'{s}'" for s in subs) + ")" if subs else "")


def test_her_job_split_on_the_batch_3_4_users_of_each_split():
    assert [(j["job_id"], j["spec"]) for j in PLAN] == [(j["job_id"], j["spec"]) for j in JOBS]  # prepared = planned
    train = Counter(j["spec"]["template"] for j in PLAN if j["split"] == "train")
    validation = Counter(j["spec"]["template"] for j in PLAN if j["split"] == "validation")
    assert train == TRAIN and sum(train.values()) == 194
    assert not any(j["spec"]["template"] == "C10" for j in PLAN)
    assert [j["job_id"] for j in PLAN][-1] == "m-v-214"  # the ids the writer and her review know are kept
    assert validation == {t: 1 for t in TRAIN}
    assert all(SPLITS[j["user"]] == j["split"] for j in PLAN)
    per_user = Counter(j["user"] for j in PLAN if j["split"] == "train")
    assert len(per_user) == 16 and max(per_user.values()) <= 16


def test_every_target_runs_and_only_a_planned_no_is_empty():
    for job in JOBS:
        assert job["spec"]["kind"] == "sql"
        if job["spec"]["labels"].get("answer") == "no":
            assert job["values"] == [["0", "None"]], job["job_id"]
            assert not new_kinds.empty(job)
        elif job["spec"]["template"] == "M7":
            assert int(job["values"][0][0]) >= 1, job["job_id"]
    empties = [j["job_id"] for j in JOBS if new_kinds.empty(j)]
    assert len(empties) <= 5, empties  # the plan picks what the user has; an empty answer is rare and left out
    assert len([j for j in _of("M7") if j["spec"]["labels"]["answer"] == "no"]) == 6  # 5 train + 1 validation


def test_a_yes_is_bought_in_the_period_and_a_no_is_something_the_user_has_but_not_then():
    for job in _of("M7"):
        d, labels = DATA[job["user"]], job["spec"]["labels"]
        what = labels.get("item") or labels.get("shop")
        assert what in (d.items if labels["shape"] == "item" else d.shops)
        period = batch3.period_named(d, labels["period"], random.Random(0))
        bought = any((what in {li.item for li in r.lines}) if labels["shape"] == "item" else r.shop == what
                     for r in d.receipts_in(period))  # fmt: skip
        assert bought == (labels["answer"] == "yes"), job["job_id"]


def test_a_named_day_is_never_today_or_the_two_days_before_and_new_is_never_the_first_month():
    for number, d in DATA.items():
        for seed in range(40):
            spec = new_kinds.named_day(d, random.Random(seed), False)
            if spec:
                day = date.fromisoformat(spec.labels["period"].removeprefix("day_"))
                assert d.today - timedelta(days=60) <= day < d.today - timedelta(days=2), (number, day)
        first_month = Period("x", "", d.first_day, d.first_day + timedelta(days=40), "", ())
        later = Period("y", "", d.first_day + timedelta(days=32), d.today, "", ())
        assert new_kinds.too_early(d, first_month) and not new_kinds.too_early(d, later)


def test_new_shops_and_things_are_not_asked_in_the_first_month(monkeypatch):
    d = DATA[36]
    first_month = Period("x", "receipt_date >= '2025-08-01'", d.first_day, d.first_day + timedelta(days=40), "", ())
    monkeypatch.setattr(new_kinds, "_period", lambda data, kind, rng: first_month)
    assert new_kinds.new_things(d, random.Random(0), "x", False) is None
    assert new_kinds.new_things(d, random.Random(0), "x", True) is None


def test_bills_are_left_out_with_her_new_clause():
    left_out = 0
    for job in PLAN:
        target = job["spec"]["target"] or ""
        assert "category <> 'Utilities'" not in target
        if "NOT IN ('Utilities'" in target:
            assert _bills(job["user"]) in target, job["job_id"]
            left_out += 1
    assert left_out == len(_of("M8")) + len(_of("M12", "new shops")) + len(_of("M13", "shops"))
    assert new_kinds.not_bills(DATA[36]) == "category NOT IN ('Utilities', 'Tax, discounts & rounding') AND vendor NOT IN ('Shahid')"


def test_the_shapes_of_decisions_md():
    for job in _of("M1", "trend"):
        assert job["spec"]["target"].startswith("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS "
                                                "total_spent_usd FROM receipts WHERE ")  # one USD number a month (her Q1)
        assert job["spec"]["target"].endswith(" GROUP BY month ORDER BY month")
        if job["spec"]["labels"]["period"] == "none":
            assert "WHERE receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP" in job["spec"]["target"]
    for job in _of("M1", "highest") + _of("M15", "top day"):  # rankings in USD only (Q2)
        assert "SUM(total_usd) AS total_spent_usd" in job["spec"]["target"] and "currency" not in job["spec"]["target"]
        assert job["spec"]["target"].endswith("ORDER BY total_spent_usd DESC LIMIT 1")
    for job in _of("M2"):
        assert f"{M3} GROUP BY currency" in job["spec"]["target"] and "/ 3.0, 2) AS usual_per_month" in job["spec"]["target"]
    for job in _of("M3", "receipt"):
        assert job["spec"]["target"] == ("SELECT receipt_date, vendor, currency, total, total_usd FROM receipts ORDER BY "
                                         "receipt_date DESC, receipt_id DESC LIMIT 1")
    for job in _of("M4"):
        assert "100.0 * SUM(amount_usd)" in job["spec"]["target"] and "amount)" not in job["spec"]["target"]
    for job in _of("M5"):
        shops = job["spec"]["labels"]["shops"]
        assert ("vendor IN (" + ", ".join(f"'{s}'" for s in shops) + ")") in job["spec"]["target"]
        assert job["spec"]["target"].endswith("GROUP BY vendor, currency ORDER BY vendor, currency")
    for job in _of("M7"):
        assert re.match(r"SELECT COUNT\(DISTINCT receipt_id\) AS (times|visits), MAX\(receipt_date\) AS last_date FROM ",
                        job["spec"]["target"])
    for job in _of("M8", "weekend"):
        assert "EXTRACT(ISODOW FROM receipt_date) IN (6, 7) THEN 'weekend'" in job["spec"]["target"]
        assert "ROUND(SUM(amount_usd) / COUNT(DISTINCT receipt_date), 2) AS per_day_usd" in job["spec"]["target"]
    for job in _of("M8"):  # no period named: the last 3 complete months (Q7)
        if job["spec"]["labels"]["period"] == "none":
            assert job["spec"]["target"].count(M3) == 1
    for job in _of("M9"):  # every shop, all receipts (Q8)
        assert job["spec"]["target"] == (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE "
                                         f"item_name = '{job['spec']['labels']['item']}' GROUP BY vendor ORDER BY times DESC, vendor")
    for job in _of("M10", "history"):  # the latest purchase's currency (Q9)
        item = job["spec"]["labels"]["item"]
        assert (f"currency = (SELECT currency FROM purchases WHERE item_name = '{item}' ORDER BY receipt_date DESC, "
                "receipt_id DESC LIMIT 1) ORDER BY receipt_date") in job["spec"]["target"]
    for job in _of("M10", "pricier"):
        assert job["spec"]["target"].endswith("WHERE latest_price > first_price ORDER BY change_percent DESC LIMIT 3")
    for job in _of("M11"):
        assert "date_trunc('week', receipt_date) AS week" in job["spec"]["target"]
    for job in _of("M12", "new shops") + _of("M12", "new items"):
        assert " HAVING MIN(receipt_date) >= " in job["spec"]["target"]
        assert "WHERE receipt_date" not in job["spec"]["target"]  # the first receipt of ALL receipts
    for job in _of("M13"):
        assert "HAVING COUNT(DISTINCT receipt_id) = 1" in job["spec"]["target"]
    for job in _of("M14", "smallest"):
        assert job["spec"]["target"].endswith("ORDER BY total_usd ASC, receipt_id LIMIT 1")
    for job in _of("M15", "date") + _of("M15", "date items"):
        day = job["spec"]["labels"]["period"].removeprefix("day_")
        assert f"WHERE receipt_date = '{day}'" in job["spec"]["target"]
        assert date.fromisoformat(day) < date.fromisoformat(job["today"])


def test_the_app_agrees_with_the_planned_receipts():
    def _of(template, shape=None):  # the saved jobs: their values come from the app
        return [j for j in JOBS if j["spec"]["template"] == template
                and (shape is None or j["spec"]["labels"].get("shape") == shape)]  # fmt: skip

    for job in _of("M9"):
        d, item = DATA[job["user"]], job["spec"]["labels"]["item"]
        counts = Counter(r.shop for r in d.user.receipts if any(li.item == item for li in r.lines))
        assert {v: int(n) for v, n in job["values"]} == dict(counts)
        assert len(counts) >= 2
    for job in _of("M5"):
        assert {row[0] for row in job["values"]} == set(job["spec"]["labels"]["shops"])
    for job in _of("M3", "receipt"):
        assert job["values"][0][0] == max(r.day for r in DATA[job["user"]].user.receipts).isoformat()
    for job in _of("M12", "first"):
        d, shop = DATA[job["user"]], job["spec"]["labels"]["shop"]
        days = [r.day for r in d.user.receipts if r.shop == shop]
        assert job["values"] == [[min(days).isoformat(), str(len(days))]]
    for job in _of("M13", "items"):
        if job["spec"]["labels"]["period"] == "none":
            times = Counter(n for r in DATA[job["user"]].user.receipts for n in {li.item for li in r.lines})
            assert {row[0] for row in job["values"]} == {n for n, c in times.items() if c == 1} or len(job["values"]) == 20
    for job in _of("M10", "pricier"):
        d = DATA[job["user"]]
        period = new_kinds._period(d, job["spec"]["labels"]["period"], __import__("random").Random(0))
        assert {row[0] for row in job["values"]} <= set(new_kinds.rises(d, period))
    for job in _of("M8", "weekend"):
        assert {row[0] for row in job["values"]} <= {"weekend", "weekdays"}


def test_the_writer_gets_every_job_with_its_words(tmp_path):
    paths = new_kinds.write_jobs(JOBS, tmp_path)
    written = [j for p in paths for j in json.loads(p.read_text(encoding="utf-8"))]
    assert [j["job_id"] for j in written] == [j["job_id"] for j in JOBS]
    assert all(len(json.loads(p.read_text(encoding="utf-8"))) <= 27 for p in paths)
    for w, job in zip(written, JOBS):
        assert w["must_mention_one_of_each"] == job["spec"]["mentions"] and w["asks"] == job["spec"]["description"]
        assert w["answer"] == job["spec"]["labels"].get("answer") and w["speaker"] in ("woman", "man", "not given")
    assert (new_kinds.WRITE_DIR / "brief.md").exists()


def _versions(job, bad=False, unsure=False):
    words = " ".join(group[0] for group in job["spec"]["mentions"])
    first = {"language": "mixed", "question": f"{words}?", "confident": not unsure}
    if bad:
        first["question"] = "aday sarafet?"
    return [first, {"language": "arabizi", "question": f"w {words}?", "confident": True},
            {"language": "english", "question": f"so {words}?", "confident": True}]


def test_her_review_file_puts_the_flagged_lines_first():
    versions = {j["job_id"]: _versions(j, bad=(i == 3), unsure=(i == 7)) for i, j in enumerate(JOBS)}
    versions[JOBS[11]["job_id"]][1]["question"] += " bel 3 jem3at"  # a rejected spelling
    text = new_kinds.review(versions, JOBS, held_out=())
    flagged = text.split("## M1 ")[0]
    assert f"`{JOBS[3]['job_id']}.1`" in flagged and "does not mention" in flagged
    assert f"`{JOBS[7]['job_id']}.1`" in flagged and "writer unsure" in flagged
    assert f"`{JOBS[11]['job_id']}.2`" in flagged and "rejected spelling 'jem3at'" in flagged
    assert flagged.count("⚠") == 3
    for i in (3, 7, 11):  # a flagged line shows what its job means, as the others do
        assert f"— {JOBS[i]['spec']['description']}" in flagged
    with pytest.raises(ValueError):
        new_kinds.review(dict(list(versions.items())[:-1]), JOBS, held_out=())


def test_the_writers_why_is_the_reason_and_m3_never_says_the_last_one_saved():
    versions = {j["job_id"]: _versions(j) for j in JOBS}
    versions[JOBS[7]["job_id"]][0].update(confident=False, why='"wa7ad wa7ad" (one by one)')
    m3 = next(j for j in JOBS if j["spec"]["template"] == "M3")
    versions[m3["job_id"]][1]["question"] = "shu ekher fatoura sajalta?"
    flagged = new_kinds.review(versions, JOBS, held_out=()).split("## M1 ")[0]
    assert '⚠ "wa7ad wa7ad" (one by one)' in flagged and "writer unsure" not in flagged
    assert f"`{m3['job_id']}.2`" in flagged and "not the last one saved ('sajalta')" in flagged
    words = " ".join(g[0] for g in m3["spec"]["mentions"])
    for said in ("hatayta", "li sajalta", "the last one I saved"):  # the writer's forms
        assert new_kinds.version_problems(m3, {"language": "arabizi", "question": f"{words} {said}"}), said
    assert not new_kinds.version_problems(m3, {"language": "arabizi", "question": words})
    other = next(j for j in JOBS if j["spec"]["template"] == "M14")  # counting receipts saved is fine elsewhere
    assert not new_kinds.version_problems(other, {"language": "arabizi", "question": " ".join(
        g[0] for g in other["spec"]["mentions"]) + " sajalta"})


def test_her_new_words_pass_the_word_groups():  # her rulings and review of 2026-11-23
    def job_with(word):
        return next(j for j in PLAN if any(word in g for g in j["spec"]["mentions"]))

    for key, word in (("jdid", "awal mara"), ("jdid", "la awal mara"), ("household", "ghrad el bet"),
                      ("this week", "hay el jemaa"), ("this week", "haydi el jemaa"),
                      ("last week", "el jem3a li mara2it"), ("last week", "el jem3a el abla"),
                      ("m3adal", "bl aade"), ("m3adal", "bel aade"), ("arkhas", "asghar"), ("arkhas", "aghar")):
        job = job_with(key)
        rest = " ".join(g[0] for g in job["spec"]["mentions"] if key not in g)
        found = new_kinds.version_problems(job, {"language": "arabizi", "question": f"{rest} {word}"})
        assert not any("does not mention" in p for p in found), (word, found)


def test_her_spellings_only_and_ride_apps_are_ridden_not_gone_to():
    for job in PLAN:
        for group in job["spec"]["mentions"]:
            assert group and not {w.lower() for w in group} & {"tamsmouz", "jem3a li fetit", "el shaher el mara2",
                                                               "fwetir el bet", "mas7ou2 ghasil", "poudre ghasil",
                                                               "ferchet snen", "teshreen el tani", "kanoun el tani"}
    rides = 0
    for job in _of("M7", "shop") + _of("M5") + _of("M12", "first"):
        d, labels = DATA[job["user"]], job["spec"]["labels"]
        for shop in labels.get("shops") or [labels["shop"]]:
            if d.shop(shop).kind == "taxi":
                rides += 1
                assert f"went to {shop}" not in job["spec"]["description"]
                assert re.search(r"\bride\b", job["spec"]["description"])  # "a ride app" / "ride or delivery apps"
    assert rides >= 5


def test_review_and_replay_skip_removed_versions_and_add_her_alternatives(tmp_path):
    reviewed = {j["job_id"]: _versions(j) for j in JOBS}
    one, two = JOBS[5], JOBS[9]
    reviewed[one["job_id"]][1].update(removed=True, removed_why="she removed it")
    words = " ".join(g[0] for g in two["spec"]["mentions"])
    reviewed[two["job_id"]][0]["her_alternatives"] = [f"{words} la wa7do?", f"{words} shaher b shaher?"]
    reviewed["m-t-194"] = [{"language": "english", "question": "Q3?", "confident": True, "removed": True}]  # a C10 job
    text = new_kinds.review(reviewed, JOBS, held_out=())
    assert f"`{one['job_id']}.2`" not in text and f"`{one['job_id']}.3`" in text
    assert f"`{two['job_id']}.1a` (mixed) {words} la wa7do? (hers)" in text and f"`{two['job_id']}.1b`" in text
    (tmp_path / "reviewed.json").write_text(json.dumps(reviewed), encoding="utf-8")
    new_kinds.replay(tmp_path / "reviewed.json", out_dir=tmp_path, held_out=())
    rows = [json.loads(x) for s in ("train", "validation") for x in (tmp_path / f"new_kinds_{s}.jsonl").read_text(
        encoding="utf-8").splitlines()]  # fmt: skip
    per_job = Counter(r["labels"]["spec"] for r in rows)
    assert per_job[one["job_id"]] == 2 and per_job[two["job_id"]] == 5
    hers = [r for r in rows if r["labels"].get("from_her")]
    assert len(hers) == 2 and all(r["messages"][1]["content"] == two["spec"]["target"] for r in hers)
    assert {read_prompt(r["messages"][0]["content"]).question for r in hers} == set(reviewed[two["job_id"]][0]["her_alternatives"])
    with pytest.raises(ValueError):  # a version for a job that is not planned, not removed
        new_kinds.review({**reviewed, "m-t-195": [{"language": "english", "question": "Q3?"}]}, JOBS, held_out=())


def test_replay_reads_her_reviewed_versions_and_keeps_a_no(tmp_path):
    reviewed = {j["job_id"]: _versions(j) for j in JOBS}
    reviewed[JOBS[0]["job_id"]][2]["question"] += " qwertyuiop asdfghjkl zxcvbnm, one of a kind"
    (tmp_path / "reviewed.json").write_text(json.dumps(reviewed), encoding="utf-8")
    near = reviewed[JOBS[0]["job_id"]][2]["question"]
    report = new_kinds.replay(tmp_path / "reviewed.json", out_dir=tmp_path, held_out=(near,))
    rows = [json.loads(x) for s in ("train", "validation") for x in (tmp_path / f"new_kinds_{s}.jsonl").read_text(
        encoding="utf-8").splitlines()]  # fmt: skip
    empties = sum(new_kinds.empty(j) for j in JOBS)
    assert report["left out"] == ({"empty answer": empties} if empties else {}) | {"near a test question": 1}
    assert len(rows) == 3 * (len(JOBS) - empties) - 1
    by_id = {j["job_id"]: j for j in JOBS}
    for row in rows:
        job, reply = by_id[row["labels"]["spec"]], row["messages"][1]["content"]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.today.isoformat() == job["today"] and row["labels"]["part"] == "new_kinds"
        assert row["labels"]["template"] == job["spec"]["template"] and row["labels"]["split"] == job["split"]
        assert reply == job["spec"]["target"]
    assert any(r["labels"].get("answer") == "no" for r in rows)


def test_her_reviewed_versions_give_these_lines(tmp_path):  # her review and 30-line sample, 2026-11-23
    report = new_kinds.replay(out_dir=tmp_path)
    # 5 lines leak fine-tune 5's test set (ft5_leak; the test side stays, her review): left out (2026-11-23)
    assert report == {"train": {"M1": 45, "M10": 41, "M11": 40, "M12": 39, "M13": 34, "M14": 40, "M15": 39, "M2": 40,
                                "M3": 33, "M4": 39, "M5": 39, "M6": 35, "M7": 48, "M8": 39, "M9": 39},
                      "validation": {t: 3 for t in TRAIN}, "left out": {"leaks a fine-tune 5 test question": 5}}  # fmt: skip
    assert sorted(j for j, _, _ in new_kinds.LEAKED) == ["m-t-14", "m-t-21", "m-t-27", "m-t-91", "m-t-97"]
    rows = [json.loads(x) for s in ("train", "validation") for x in (tmp_path / f"new_kinds_{s}.jsonl").read_text(
        encoding="utf-8").splitlines()]  # fmt: skip
    by_id = {j["job_id"]: j for j in JOBS}
    assert sum(1 for r in rows if r["labels"].get("from_her")) == 14
    assert not any(new_kinds.test_leaks(read_prompt(r["messages"][0]["content"]).question, new_kinds.ft5_questions())
                   for r in rows)
    for r in rows:
        job = by_id[r["labels"]["spec"]]
        assert r["messages"][1]["content"] == job["spec"]["target"] and SPLITS[r["labels"]["user"]] == r["labels"]["split"]
        assert r["labels"]["result_rows"] or job["spec"]["labels"].get("answer") == "no"
    assert sum(1 for r in rows if not r["labels"]["result_rows"]) == 18  # the 6 "no" jobs, 3 lines each


def test_replay_leaves_out_an_empty_answer_and_refuses_a_version_failing_a_check():
    sql = next(j for j in JOBS if j["spec"]["labels"].get("answer") is None)
    no = next(j for j in JOBS if j["spec"]["labels"].get("answer") == "no")
    emptied = {**sql, "rows": 0}
    reviewed = {j["job_id"]: _versions(j) for j in (emptied, no)}
    out, left = new_kinds.examples([emptied, no], reviewed)
    assert left == {"empty answer": 1} and {r["labels"]["spec"] for r in out} == {no["job_id"]}  # a "no" stays
    reviewed[no["job_id"]][0]["question"] = "aday sarafet?"  # misses its word groups
    with pytest.raises(ValueError):
        new_kinds.examples([no], {no["job_id"]: reviewed[no["job_id"]]})


def test_a_leak_is_also_found_in_the_question_as_the_mix_fixes_it():
    test = "aday sarafet hal shaher bel majmou3 3a kel shi"
    assert new_kinds.test_leaks("aday sarfet hal shaher bel majmou3 3a kel shi", (test,))  # sarfet -> sarafet in the mix
    assert not new_kinds.test_leaks("aday sarafet ekher shaher", (test,))
