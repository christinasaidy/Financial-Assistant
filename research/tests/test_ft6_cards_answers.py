"""Fine-tune 6: the answers of the last cards' new kinds (research/dataset/ft6_cards_answers.py).

Her question (2026-11-29): are the new kinds taught how to answer, or only how to query? These are the answer step's
examples for them, reviewed by her. The job checks read raw/ft6/cards_answers (jobs.jsonl from --prepare, which ran
every gold through the app, and her reviewed.json); they are skipped when it is not there.
"""

import json

import pytest

from research.dataset import ft6_cards_answers as ca
from research.dataset import mix

HAVE_JOBS = ca.JOBS_FILE.exists() and ca.REVIEWED.exists()
needs_jobs = pytest.mark.skipif(not HAVE_JOBS, reason="no raw/ft6/cards_answers/jobs.jsonl here")


def _reviewed() -> dict[str, str]:
    return {k: v for k, v in json.loads(ca.REVIEWED.read_text(encoding="utf-8")).items() if v}


def _stored() -> dict[str, list[dict]]:
    return {split: [json.loads(line) for line in
                    (ca.DATA_DIR / f"cards_answers_{split}.jsonl").read_text(encoding="utf-8").splitlines()]
            for split in ("train", "validation")}  # fmt: skip


@needs_jobs
def test_every_reviewed_answer_passes_the_apps_own_checks():
    reviewed = _reviewed()
    assert len(reviewed) >= 40
    assert ca.check(written=reviewed) == {}


@needs_jobs
def test_an_amount_that_is_not_in_the_result_is_refused():
    assert ca.check(written={"ca-vs1": "Tene aktar ma7al saraft fi hayda shaher howe: O&C, $99.99."})


@needs_jobs
def test_a_womans_form_to_a_man_is_refused():
    job = next(job for job in ca.read_jobs() if job["job_id"] == "ca-vc6")
    assert job["gender"] == "man"
    assert ca.check(jobs=[job], written={"ca-vc6": "Masroufik hal sene bel lira: 101,591,600 LBP, men 42 fatoura."})


@needs_jobs
def test_the_stored_lines_are_her_reviewed_answers_each_on_its_users_split():
    stored = _stored()
    rows = [row for rows in stored.values() for row in rows]
    assert {row["labels"]["job_id"]: row["messages"][-1]["content"] for row in rows} == _reviewed()
    for split, lines in stored.items():
        assert all(row["labels"]["split"] == split and row["labels"]["kind"] == "answer" for row in lines)


def test_the_mix_reads_them():
    assert "ft6/cards_answers_{split}.jsonl" in mix.ANSWER_SOURCES
