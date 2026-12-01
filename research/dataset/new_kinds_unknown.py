"""Batch 5: the new kinds' approved shop questions asked by users who never went to that shop (2026-11-23).

    python -m research.dataset.new_kinds_unknown --plan      # the lines and the users they move to
    python -m research.dataset.new_kinds_unknown --prepare   # seed each user for its app names (removed after)
    python -m research.dataset.new_kinds_unknown --replay    # -> data/batch5/new_kinds_unknown_{split}.jsonl

With the 595 new-kind SQL lines the mix's CLARIFY + UNSUPPORTED share of the Arabizi / mixed training questions fell
under its 15% floor (mix.BOUNDARY_SHARE: 14.9%). As kinds.unknown_shop and reask.py: her approved Arabizi and mixed
versions of the new kinds that name one shop (M7 "did I go to X", M11 "this week vs last week at X", M12 "when did I
first go to X") are asked again, word for word, by up to 2 other users of the same split and gender who have no
receipt from that shop. The gold reply is the approved "no receipt from X" question back (C2, replies.users_reply:
"ma la2ayt fatoura bi X, 2asdak Y?" with the user's first shop of the same kind as Y, or the plain form when they
have none; the mix gives each gender its approved form). No new wording: only her approved lines and reply forms.
Every line passes the stored questions' checks and the test-set leak check (research.evaluation.ft5_leak).
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import UserNames, build_prompt

from research.dataset import build, new_kinds
from research.dataset import templates as t
from research.dataset.answers_build import REJECTED
from research.dataset.checks import Version, near_duplicate, problems
from research.dataset.kinds import _is_bill_shop, users
from research.dataset.replies import users_reply
from research.dataset.templates import Spec
from research.dataset.users import gender_of, remove_user, seed_user
from research.dataset.words import WordsError, _catalogue

RAW_DIR = build.RAW_DIR / "batch5" / "new_kinds_unknown"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-new-kinds-unknown"
ASKED = (("M7", "shape", "shop"), ("M11", "compared", "shop"), ("M12", "shape", "first"))  # one shop named
PER_LINE = 2  # other users per line
MOST_PER_USER = 6


def candidates(jobs_file: Path = new_kinds.JOBS_FILE, reviewed_file: Path = new_kinds.REVIEWED) -> list[dict]:
    """Her approved Arabizi and mixed versions (her alternatives included) of the new kinds that name one shop."""
    jobs = {j["job_id"]: j for j in map(json.loads, jobs_file.read_text(encoding="utf-8").splitlines())}
    reviewed = json.loads(reviewed_file.read_text(encoding="utf-8"))
    found = []
    for job_id, versions in reviewed.items():
        job = jobs.get(job_id)
        if job is None:
            continue
        spec, labels = job["spec"], job["spec"]["labels"]
        if not any(spec["template"] == template and labels.get(key) == value for template, key, value in ASKED):
            continue
        for version in new_kinds.kept_versions(versions):
            if version["language"] == "english":
                continue
            found.append({"from_spec": job_id, "from_user": job["user"], "split": job["split"], "shop": labels["shop"],
                          "template": spec["template"], "language": version["language"],
                          "question": version["question"], "from_her": bool(version.get("from_her"))})  # fmt: skip
    return found


def suggestion(data, shop: str) -> str | None:
    """The user's first shop (by name) of the same kind, as kinds.unknown_shop; None when they have none."""
    kind = data.shop(shop).kind
    same = sorted(s for s in data.shops if data.shop(s).kind == kind and not _is_bill_shop(data, s))
    return same[0] if same else None


def spec_for(data, shop: str) -> Spec:
    catalogue_shop = next(s for s in data.catalogue.shops if s.name == shop)
    hint = suggestion(data, shop)
    return Spec("C2", "clarify", f"Asks about {shop}, where they have no receipts.", None,
                (t.shop_words(catalogue_shop),), "Say they have no receipts from it.",
                labels={"shop": shop, "suggestion": hint, "asked": "new kinds"})  # fmt: skip


def plan() -> list[dict]:
    rng = random.Random(SEED)
    people = users()
    used, jobs = Counter(), []
    for index, c in enumerate(candidates()):
        fits = [(n, d) for n, s, d in people if s == c["split"] and n != c["from_user"]
                and gender_of(n) == gender_of(c["from_user"]) and c["shop"] not in d.shops
                and any(shop.name == c["shop"] for shop in d.catalogue.shops)
                and used[n] < MOST_PER_USER]  # fmt: skip
        rng.shuffle(fits)
        fits.sort(key=lambda f: used[f[0]])
        for number, d in fits[:PER_LINE]:
            used[number] += 1
            spec = spec_for(d, c["shop"])
            jobs.append({"job_id": f"u-{len(jobs)}", "line": index, "user": number, "split": c["split"],
                         "today": d.today.isoformat(), **{k: c[k] for k in ("from_spec", "from_user", "template",
                                                                            "language", "question", "shop", "from_her")},
                         "spec": asdict(spec)})  # fmt: skip
    return jobs


def reply(job: dict) -> str:
    spec = new_kinds.spec_from(job["spec"])
    rng = random.Random(f"{SEED}/replies/{job['job_id']}")
    return users_reply(Version(job["language"], job["question"], "CLARIFY: -"), spec, _catalogue(job["user"]), rng).reply


def line_problems(job: dict, leak_tests: tuple[str, ...]) -> list[str]:
    spec = new_kinds.spec_from(job["spec"])
    found = problems(Version(job["language"], job["question"], reply(job)), spec, _catalogue(job["user"]))
    found += [f"rejected spelling {w!r}" for w in REJECTED
              if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", job["question"], re.IGNORECASE)]  # fmt: skip
    found += [f"leaks a test question: {leak}" for leak in new_kinds.test_leaks(job["question"], leak_tests)]
    return found


def prepare(jobs_file: Path = JOBS_FILE) -> list[dict]:
    """Each user seeded for the names the app gives the prompt (and removed); the shop must not be among them."""
    jobs = plan()
    settings = build.load_settings()
    data = {n: d for n, _, d in users()}
    for number in sorted({j["user"] for j in jobs}):
        user = data[number].user
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, build.ExpectedAnswersModel([]), user.today, Path(storage))
            user_id = seed_user(services, user)
            try:
                names = asdict(services.assistant.prompt_names(user_id))
            finally:
                remove_user(services, user_id)
        for job in (j for j in jobs if j["user"] == number):
            if job["shop"] in names["vendors"]:
                raise WordsError(f"{job['job_id']}: {job['shop']} is in user {number}'s list")
            job["names"] = names
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def replay(jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR, held_out: tuple[str, ...] | None = None,
           leak_tests: tuple[str, ...] | None = None) -> dict:  # fmt: skip
    jobs = [json.loads(line) for line in jobs_file.read_text(encoding="utf-8").splitlines()]
    same = ("job_id", "user", "question", "spec")
    if [{k: j[k] for k in same} for j in jobs] != [{k: j[k] for k in same} for j in json.loads(json.dumps(plan()))]:
        raise WordsError("the saved jobs are not the plan: prepare again")
    held_out = build.test_questions(None) if held_out is None else held_out
    leak_tests = new_kinds.ft5_questions() if leak_tests is None else leak_tests
    out, left = {"train": [], "validation": []}, Counter()
    for job in jobs:
        if near_duplicate(job["question"], held_out) or new_kinds.test_leaks(job["question"], leak_tests):
            left["near or leaking a test question"] += 1
            continue
        if found := line_problems(job, leak_tests):
            raise WordsError(f"{job['job_id']}: {job['question']!r}: {'; '.join(found)}")
        prompt = build_prompt(job["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]), (),
                              gender=gender_of(job["user"]))  # fmt: skip
        labels = {**job["spec"]["labels"], "template": "C2", "kind": "clarify", "language": job["language"],
                  "user": job["user"], "split": job["split"], "spec": job["job_id"], "part": "new_kinds_unknown",
                  "from_spec": job["from_spec"], "from_user": job["from_user"], "from_template": job["template"],
                  **({"from_her": True} if job["from_her"] else {})}  # fmt: skip
        out[job["split"]].append({"messages": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": reply(job)}], "labels": labels})
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"new_kinds_unknown_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {split: dict(sorted(Counter(r["labels"]["from_template"] for r in rows).items())) for split, rows in out.items()} | {
        "left out": dict(left)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--prepare", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        for j in jobs:
            print(j["job_id"], j["user"], j["shop"], "->", j["spec"]["labels"]["suggestion"], "|", j["question"])
        print(len(jobs), "jobs", dict(Counter(j["split"] for j in jobs)), Counter(j["user"] for j in jobs).most_common(3))
    elif args.prepare:
        print(len(prepare()), "jobs")
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
