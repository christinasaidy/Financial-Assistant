"""Fine-tune 10: variants of her own constructions (her decision of 2026-12-05: her sentences are training lines, and
each construction training lacked gets variants, so the model learns the pattern, not the sentence).

    python -m research.dataset.ft10_chats --prepare   # every turn through the app's SQL step -> raw/ft10/jobs.jsonl
    python -m research.dataset.ft10_chats --review    # -> reports/ft10_review.md (the ft9 chats and these, one file)
    python -m research.dataset.ft10_chats --replay    # her reviewed chats -> data/ft10/chats_{train,validation}.jsonl

The writer keeps her words and changes only the names, the period and her own spellings (raw/ft10/brief.md): no new
frames. ft6_chats' draft format; three builders the drafts need are added here, each the training lines' own form.
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_requests as rq
from research.dataset import ft6_words as w
from research.dataset import ft8_chats as f8
from research.dataset import ft9_chats as f9
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft10"
ARABIZI = RAW_DIR / "drafts_arabizi.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft10_review.md"
PARTS = ("hers",)
TITLES = {"hers": "Your constructions, with other names and periods"}
FORMS_FILE = RAW_DIR / "forms.json"
for _forms in ([Forms(x["man"], x["woman"], x["not_given"]) for x in json.loads(FORMS_FILE.read_text(encoding="utf-8"))]
               if FORMS_FILE.exists() else []):  # fmt: skip
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)


def b_priciestall(a, p, s, d):
    """ "aktar shi def3a ha2o / priciest thing jebto" with no item named: the training lines' form (S7a)."""
    return (f"SELECT item_name, MAX(line_total_usd / quantity) AS price_usd FROM purchases{c._w(p)} "
            "GROUP BY item_name ORDER BY price_usd DESC LIMIT 1")


def b_lastshop(a, p, s, d):
    """ "aymata ekher mara reht fiya X": the last visit to a shop, the training lines' form."""
    return f"SELECT MAX(receipt_date) AS last_time FROM receipts{c._w(w._shop(a, d), p)}"


c.BUILDERS.update({"priciestall": b_priciestall, "lastshop": b_lastshop, "ghele": rq.b_ghele})
c.WHAT.update({"priciestall": "the priciest thing bought", "lastshop": "the last visit to {a}",
               "ghele": "how much {a}'s price went up"})  # what the review says each one gives


HER_LINES = build.DATA_DIR / "her" / "lines_train.jsonl"


def her_sentences() -> set[str]:
    """Every question of hers in training (her_lines.py: her own turns and their earlier ones)."""
    import re  # noqa: PLC0415

    found: set[str] = set()
    if HER_LINES.exists():
        for line in HER_LINES.read_text(encoding="utf-8").splitlines():
            found |= set(re.findall(r"^Question: (.*)$", json.loads(line)["messages"][0]["content"], re.M))
    return found


# Forms she wrote herself in reports/ft10_review.md ("kef/kif tghayar ... se3r el benzine?"): kept although one is also a
# question of the repo's sets (its score there is no longer unseen; the report says so).
WRITTEN_IN_HER_REVIEW = frozenset({"kif tghayar se3r el burger?", "kef tghayar se3r el benzine?",
                                   "kif tghayar se3r el benzine?"})


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    """ft8's copy check, against every test question except hers: her sentences are training lines now (her decision
    of 2026-12-05), and these drafts are variants of them on purpose."""
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    hers = her_sentences()
    # held-out C is her rewrite of the repo's sets ("kif tghayar se3r el burger?" -> her "kef t8ayar se3r el burger?"):
    # a repo test question that is hers in another spelling, or shares 8 words with one of hers, is the same item
    tests = [q for q in w.test_questions() if q not in hers and not leaks([q], list(hers)) and not near_copies([q], list(hers))]
    found: dict[str, list[str]] = {}
    for question in questions:
        if question in WRITTEN_IN_HER_REVIEW:
            continue
        why = [f"leak: {hit}" for hit in leaks(tests, [question])]
        why += [f"spelling copy: {hit}" for hit in near_copies(tests, [question])]
        if why:
            found[question] = why
    return found


c.test_copies = test_copies  # this batch's review and replay


def read_drafts() -> list:
    chats = c.read_drafts(ARABIZI, PARTS, PARTS) if ARABIZI.exists() else []  # a first turn may stand alone
    for chat in chats:
        for turn in chat.turns:
            if turn.form == "CLARIFY" and (forms := f8.ask_back_forms("CLARIFY: " + turn.gold.split(";", 1)[1].strip())):
                if forms not in c.LOCAL_FORMS:
                    c.LOCAL_FORMS.append(forms)
    return chats


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = c.prepare(read_drafts(), JOBS_FILE)
        failed = [job for job in jobs if not job["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            bad = next((t for t in job["turns"] if not t["outcome"]["passed"]), job["turns"][-1])
            print(" ", job["id"], bad["question"], "->", bad["outcome"])
    elif args.review:  # one file: the ft9 chats (her neutral reactions in) and these variants
        jobs = [*c.read_jobs(f9.JOBS_FILE), *c.read_jobs(JOBS_FILE)]
        c.review(jobs, REVIEW_FILE, [*f9.read_drafts(), *read_drafts()], {**f9.TITLES, **TITLES},
                 "Fine-tune 10: the ft9 chats and your constructions")  # fmt: skip
        print("written", REVIEW_FILE)
    else:
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft10", "chats", "ft10_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
