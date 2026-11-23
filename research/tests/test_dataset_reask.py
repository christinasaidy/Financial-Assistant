"""Batch 5: the thin new kinds asked again by other users (reask.py; plan item A1, her OK of 2026-11-23). The rules:
her approved lines word for word, no shop / item / brand filter and no literal date, the same split, another user
of the same gender, the bills clause rebuilt for that user, a category / both pharmacies / the 21st or later when
the line needs it, the first 2 users with an answer kept. Do not change an expected value to make a test pass.
These tests read the saved jobs."""

import json
import re

from research.dataset import build, reask
from research.dataset.answers_build import REJECTED
from research.dataset.kinds import _not_bills
from research.dataset.pharmacies import BOTH
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of
from research.dataset.words import users

JOBS = [json.loads(line) for line in reask.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
DATA = {n: d for n, _, d in users()}
SPLITS = {n: s for n, s, _ in users()}
POOL = reask.candidates()
SOURCE = {(c["spec"], c["question"]): c for c in POOL}


def _rows(tmp_path):
    report = reask.replay(out_dir=tmp_path)
    rows = [json.loads(x) for split in ("train", "validation")
            for x in (tmp_path / f"reask_{split}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, rows


def test_the_saved_jobs_give_these_lines_and_empty_answers_are_left_out(tmp_path):
    report, rows = _rows(tmp_path)
    assert report == {"train": {"L3": 24, "L5": 12, "N1": 73, "N10": 48, "N12": 4, "N2": 26, "N4": 50, "N5": 36,
                                "N6": 36, "N7": 18, "N9": 24, "PH3": 3},
                      "validation": {"L3": 4, "N1": 4, "N10": 6, "N2": 6, "N4": 6, "N5": 6, "N6": 6, "N9": 6},
                      "empty, left out": 24}  # fmt: skip
    assert all(r["labels"]["result_rows"] > 0 for r in rows)


def test_only_the_names_free_new_kinds_are_asked_again():
    assert {c["labels"]["template"] for c in POOL} == {"N1", "N2", "N4", "N5", "N6", "N7", "N9", "N10", "N12", "L3",
                                                        "L5", "PH3"}  # fmt: skip
    for c in POOL:
        rest = reask._BILLS.sub("", c["sql"]).replace(reask._BOTH_PHARMACIES, "")
        assert not re.search(r"\b(vendor|item_name|brand) (=|IN|NOT IN|LIKE|ILIKE)\b", rest), c["sql"]
        assert not re.search(r"'\d{4}-\d\d-\d\d'", c["sql"]), c["sql"]
        assert not any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", c["question"], re.IGNORECASE) for w in REJECTED)


def test_each_job_is_its_line_word_for_word_on_another_user_of_its_split_and_gender():
    for job in JOBS:
        line = SOURCE[(job["from_spec"], job["question"])]
        assert SPLITS[job["user"]] == job["split"] == line["split"]
        assert job["user"] != line["user"] == job["from_user"]
        assert gender_of(job["user"]) == gender_of(line["user"])
        assert job["labels"]["template"] == line["labels"]["template"]


def test_only_the_bills_clause_changes_and_it_is_the_new_users_own():
    rebuilt = 0
    for job in JOBS:
        line = SOURCE[(job["from_spec"], job["question"])]
        mine = _not_bills(DATA[job["user"]])
        assert reask._BILLS.sub("X", job["target"]) == reask._BILLS.sub("X", line["sql"])
        for clause in reask._BILLS.findall(job["target"]):
            assert clause == mine
        rebuilt += job["target"] != line["sql"]
    assert rebuilt > 50  # users have different subscriptions, so many clauses do change


def test_a_line_moves_only_to_a_user_who_can_ask_it():
    for job in JOBS:
        d = DATA[job["user"]]
        for category in re.findall(r"category = '([^']+)'", job["target"]):
            assert category in d.categories, job["job_id"]
        if "Pharmacie" in job["target"]:
            assert sorted(s for s in d.shops if s.startswith("Pharmacie")) == list(BOTH)
        if "INTERVAL '20 days'" in job["target"]:
            assert d.today.day >= 21


def test_each_line_keeps_at_most_two_users_and_never_its_own_user_twice(tmp_path):
    _, rows = _rows(tmp_path)
    by_line = {}
    for job in JOBS:
        by_line.setdefault(job["line"], []).append(job["user"])
    assert all(len(u) == len(set(u)) <= reask.TRIED for u in by_line.values())
    kept = {}
    for r in rows:
        key = (r["labels"]["from_spec"], read_prompt(r["messages"][0]["content"]).question)
        kept[key] = kept.get(key, 0) + 1
    assert max(kept.values()) == reask.KEPT


def test_kept_takes_the_first_two_with_an_answer_per_line():
    jobs = [{"job_id": "a", "line": 0, "rows": 0}, {"job_id": "b", "line": 0, "rows": 2},
            {"job_id": "c", "line": 0, "rows": 1}, {"job_id": "d", "line": 0, "rows": 4},
            {"job_id": "e", "line": 1, "rows": 3}]  # fmt: skip
    keep, empty = reask.kept(jobs)
    assert [j["job_id"] for j in keep] == ["b", "c", "e"]
    assert empty == ["a"]


def test_a_line_reads_back_with_its_new_users_names_and_day(tmp_path):
    _, rows = _rows(tmp_path)
    jobs = {j["job_id"]: j for j in JOBS}
    for row in rows[:20]:
        job = jobs[row["labels"]["spec"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == job["question"] and parts.today.isoformat() == job["today"]
        assert row["messages"][1]["content"] == job["target"]
        assert row["labels"]["part"] == "reask" and row["labels"]["user"] == job["user"]


def _data_dir_with(tmp_path, change):
    """A copy of the four sources whose first kinds line is changed by `change(row)`."""
    for source in reask.SOURCES:
        for split in ("train", "validation"):
            text = (build.DATA_DIR / "batch5" / f"{source}_{split}.jsonl").read_text(encoding="utf-8")
            if source == "kinds" and split == "train":
                rows = [json.loads(x) for x in text.splitlines()]
                rows[0] = change(rows[0])
                text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            (tmp_path / "batch5").mkdir(exist_ok=True)
            (tmp_path / "batch5" / f"{source}_{split}.jsonl").write_text(text, encoding="utf-8")
    return tmp_path


def _first_bills_line():
    """The first kinds line in the pool whose bills clause names subscriptions (so it reaches the check)."""
    taken = next(c for c in POOL if c["source"] == "kinds" and c["split"] == "train" and "NOT IN" in c["sql"])
    return next(r for r in map(json.loads, (build.DATA_DIR / "batch5" / "kinds_train.jsonl").read_text(
        encoding="utf-8").splitlines()) if r["labels"]["spec"] == taken["spec"]
                and read_prompt(r["messages"][0]["content"]).question == taken["question"])  # fmt: skip


def test_a_bills_clause_that_is_not_its_users_own_stops_the_build(tmp_path):
    line = _first_bills_line()

    def wrong(row):
        sql = reask._BILLS.sub("category <> 'Utilities' AND vendor NOT IN ('Not Theirs')", line["messages"][1]["content"])
        return {**line, "messages": [line["messages"][0], {**line["messages"][1], "content": sql}]}

    try:
        reask.candidates(_data_dir_with(tmp_path, wrong))
    except reask.WordsError as error:
        assert line["labels"]["spec"] in str(error)
    else:
        raise AssertionError("a wrong bills clause was taken")


def test_a_shop_filter_or_a_literal_date_keeps_a_line_out(tmp_path):
    first = json.loads((build.DATA_DIR / "batch5" / "kinds_train.jsonl").read_text(encoding="utf-8").splitlines()[0])
    question = read_prompt(first["messages"][0]["content"]).question
    assert any(c["question"] == question and c["spec"] == first["labels"]["spec"] for c in POOL)
    for extra in (" AND vendor = 'Spinneys'", " AND receipt_date >= '2026-01-01'"):
        def change(row, extra=extra):
            sql = row["messages"][1]["content"].replace(" WHERE ", " WHERE 1 = 1" + extra + " AND ", 1)
            return {**row, "messages": [row["messages"][0], {**row["messages"][1], "content": sql}]}

        pool = reask.candidates(_data_dir_with(tmp_path, change))
        assert not any(c["question"] == question and c["spec"] == first["labels"]["spec"] for c in pool), extra


def test_fits_needs_the_category_both_pharmacies_and_the_21st():
    """Every user drawn today has the categories, so the plan alone cannot show the category rule: asked directly."""
    from datetime import date
    from types import SimpleNamespace

    woman = next(n for n, s, _ in users() if s == "train" and gender_of(n).value == "woman")
    other = next(n for n, s, _ in users() if s == "train" and n != woman and gender_of(n) == gender_of(woman))
    line = {"split": "train", "user": woman, "question": "q", "category": "Dining", "pharmacies": False, "late": False}
    user = SimpleNamespace(categories=["Dining"], shops=list(BOTH), today=date(2026, 5, 21))
    assert reask._fits(line, other, "train", user, set())
    assert not reask._fits(line, other, "train", SimpleNamespace(**{**vars(user), "categories": ["Groceries"]}), set())
    assert not reask._fits({**line, "pharmacies": True}, other, "train",
                           SimpleNamespace(**{**vars(user), "shops": ["Pharmacie Nassar"]}), set())  # fmt: skip
    assert not reask._fits({**line, "late": True}, other, "train",
                           SimpleNamespace(**{**vars(user), "today": date(2026, 5, 20)}), set())  # fmt: skip
    assert not reask._fits(line, other, "validation", user, set())
    assert not reask._fits(line, woman, "train", user, set())
    assert not reask._fits(line, other, "train", user, {(other, "q")})
