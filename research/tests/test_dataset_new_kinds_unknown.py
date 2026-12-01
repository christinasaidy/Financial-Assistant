"""Batch 5: the new kinds' approved shop questions asked by users who never went to that shop (new_kinds_unknown.py),
for the mix's 15% CLARIFY + UNSUPPORTED floor (2026-11-23). The rules: her approved Arabizi / mixed versions word for
word, another user of the same split and gender without that shop, her approved "no receipt from X" reply (C2) with
the user's first shop of the same kind, at most 2 users a line. Do not change an expected value to make a test pass.
These tests read the saved jobs."""

import json

from research.dataset import new_kinds, new_kinds_unknown as nu
from research.dataset.kinds import _is_bill_shop, users
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of

JOBS = [json.loads(line) for line in nu.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
DATA = {n: d for n, _, d in users()}
SPLITS = {n: s for n, s, _ in users()}
REVIEWED = json.loads(new_kinds.REVIEWED.read_text(encoding="utf-8"))


def _rows(tmp_path, **kwargs):
    report = nu.replay(out_dir=tmp_path, **kwargs)
    rows = [json.loads(x) for s in ("train", "validation")
            for x in (tmp_path / f"new_kinds_unknown_{s}.jsonl").read_text(encoding="utf-8").splitlines()]  # fmt: skip
    return report, rows


def test_the_saved_jobs_give_these_lines(tmp_path):
    report, rows = _rows(tmp_path)
    assert report == {"train": {"M11": 8, "M12": 18, "M7": 24}, "validation": {}, "left out": {}}
    assert all(r["labels"]["kind"] == "clarify" and r["labels"]["template"] == "C2" for r in rows)
    assert {r["labels"]["language"] for r in rows} <= {"arabizi", "mixed"}  # only these count for the floor


def test_each_line_is_her_approved_version_on_another_user_of_its_split_and_gender_without_the_shop():
    for job in JOBS:
        approved = [v["question"] for v in new_kinds.kept_versions(REVIEWED[job["from_spec"]]) if v["language"] != "english"]
        assert job["question"] in approved
        assert job["user"] != job["from_user"] and SPLITS[job["user"]] == SPLITS[job["from_user"]] == job["split"]
        assert gender_of(job["user"]) == gender_of(job["from_user"])
        assert job["shop"] not in DATA[job["user"]].shops and job["shop"] not in job["names"]["vendors"]
    lines = {}
    for job in JOBS:
        lines.setdefault((job["from_spec"], job["question"]), []).append(job["user"])
    assert max(len(v) for v in lines.values()) <= 2 and all(len(set(v)) == len(v) for v in lines.values())


def test_the_reply_is_her_no_receipt_question_with_the_users_first_shop_of_that_kind():
    for job in JOBS:
        d = DATA[job["user"]]
        kind = d.shop(job["shop"]).kind
        same = sorted(s for s in d.shops if d.shop(s).kind == kind and not _is_bill_shop(d, s))
        expected = f"CLARIFY: ma la2ayt fatoura bi {job['shop']}" + (f", 2asdak {same[0]}?" if same else "")
        assert nu.reply(job) == expected, job["job_id"]


def test_a_line_leaking_a_test_question_is_left_out(tmp_path):
    report, rows = _rows(tmp_path, leak_tests=(JOBS[0]["question"],))
    left = sum(1 for j in JOBS if j["question"] == JOBS[0]["question"])
    assert report["left out"] == {"near or leaking a test question": left} and len(rows) == len(JOBS) - left
    for r in rows:
        assert read_prompt(r["messages"][0]["content"]).question != JOBS[0]["question"]


def test_her_alternatives_are_asked_too(tmp_path):
    jobs = [json.loads(line) for line in new_kinds.JOBS_FILE.read_text(encoding="utf-8").splitlines()]
    shop_job = next(j for j in jobs if j["spec"]["template"] == "M7" and j["spec"]["labels"].get("shape") == "shop")
    reviewed = dict(REVIEWED)
    first = dict(reviewed[shop_job["job_id"]][0], her_alternatives=["w rehet aa X hal jem3a?"])
    reviewed[shop_job["job_id"]] = [first, *reviewed[shop_job["job_id"]][1:]]
    (tmp_path / "reviewed.json").write_text(json.dumps(reviewed), encoding="utf-8")
    found = nu.candidates(reviewed_file=tmp_path / "reviewed.json")
    hers = [c for c in found if c["question"] == "w rehet aa X hal jem3a?"]
    assert len(hers) == 1 and hers[0]["from_her"] and hers[0]["from_spec"] == shop_job["job_id"]
