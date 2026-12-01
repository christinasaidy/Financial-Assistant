"""Fine-tune 6: kinds of product that are not one of the user's categories (her part, approved 2026-11-27).

    python -m research.dataset.ft6_kinds --prepare   # build every SQL gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft6_kinds --review    # -> reports/ft6_kinds_review.md (⚠ lines first)
    python -m research.dataset.ft6_kinds --audit     # copies, skew, the test-set leak check
    python -m research.dataset.ft6_kinds --replay    # her reviewed lines -> data/ft6/kinds_{train,validation}.jsonl

The audit before (2026-11-27): "clothes" 1 line (English), medicine 0, fruits / vegetables 0-2, makeup 0, skincare 3,
snacks 8. prompt.py's rule already says it: a kind of product that is not one of the user's categories filters
item_name IN the user's items of that kind; "@<kind>" (ft6_words._items) takes them from the app's own word table, so
the meaning check sees exactly the items it asks for. No new prompt rule; one SQL shape per question kind, for every
product kind: the total (item), the list (listitems), the count of receipts (times), where it is bought (where) and the
latest purchase (`lastof`, added here). A user with none of the kind is asked back in her not-found forms; a category
word (beauty, health, household, shopping) is the category itself.

The drafts (raw/ft6/kinds/drafts.txt) use ft6_words' format, helpers and app run; this module adds `lastof`.
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_words as w

RAW_DIR = build.RAW_DIR / "ft6" / "kinds"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEW_FILE = w.REVIEW_FILE.parent / "ft6_kinds_review.md"
REVIEWED = RAW_DIR / "reviewed.json"
SPEC_PREFIX = "ft6-k"  # batch 1's specs are ft6-<id>, batch 4's ft6-v<id>
TITLE = "# Fine-tune 6: kinds of product (clothes, medicine, fruits, vegetables, makeup, skincare, snacks, ...)"
KINDS = ("clothes", "medicine", "fruits", "vegetables", "makeup", "skincare", "snacks", "cleaning", "electronics",
         "stationery")  # fmt: skip
SHAPES = {"kind total": "item", "kind list": "listitems", "kind count": "times", "kind where": "where",
          "kind latest": "lastof", "kind top shop": "wheretop", "a category word": "cat"}  # fmt: skip
AUDIT_WORDS = ("tyeb", "malebis", "clothes", "dawa", "adwiye", "edewye", "medicine", "fweke", "fawakeh", "fruit",
               "khodra", "khodar", "vegetables", "makeup", "maquillage", "skincare", "snacks", "na2rashe", "tandif",
               "tondif", "electronics", "kartasiye", "2artasiye", "stationery", "beauty", "health", "household",
               "shopping")  # fmt: skip


def b_lastof(a, p, s, d):
    if p:
        raise w.DraftError("lastof takes no period: it is the latest purchase")
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases{w._w(w._item_filter(a, d))} "
            "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


BUILDERS = {"lastof": b_lastof}
WHAT = {"lastof": "the latest purchase of {a}"}
w.BUILDERS.update(BUILDERS)
w.WHAT.update(WHAT)


def read_drafts():
    return w.read_drafts(DRAFTS)


def audit(drafts=None, mix=None) -> dict:
    drafts = read_drafts() if drafts is None else drafts
    mine = [(d.question, d.form) for d in drafts]
    mix = w.mix_questions() if mix is None else mix
    return {"copies in the drafts": w.copies([d.question for d in drafts]),
            "copies in drafts + mix (drafts' sentences)": {q: n for q, n in w.copies([q for q, _ in mix + mine]).items()
                                                           if q in {d.question.lower() for d in drafts}},
            "skewed in the drafts": w.skewed(w.skew(mine, AUDIT_WORDS)),
            "skewed in the mix + drafts": w.skewed(w.skew(mix + mine, AUDIT_WORDS)),
            "counts in the mix before": {word: dict(c) for word, c in w.skew(mix, AUDIT_WORDS).items()},
            "test copies": w.test_copies([d.question for d in drafts]),
            "lines per kind": {kind: sum(w.gold_parts(d.gold)[1] == f"@{kind}" or d.words[0] == kind for d in drafts)
                               for kind in KINDS},
            "languages": {lang: sum(d.language == lang for d in drafts) for lang in w.LANGUAGES},
            "speaker forms": {d.id: w.speaker_problems(d) for d in drafts if w.speaker_problems(d)}}  # fmt: skip


def review(jobs=None, path=REVIEW_FILE) -> str:
    return w.review(jobs=w.read_jobs(JOBS_FILE) if jobs is None else jobs, path=path, before={}, drafts=read_drafts(),
                    title=TITLE, earlier=[])  # fmt: skip


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = w.prepare(read_drafts(), JOBS_FILE)
        failed = [j for j in jobs if not j["outcome"]["passed"]]
        print(len(jobs), "drafts;", len(failed), "not passed")
        for job in failed:
            print(" ", job["id"], job["question"], "->", job["outcome"])
    elif args.review:
        review()
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1))
    else:
        print(w.replay(REVIEWED, JOBS_FILE, w.DATA_DIR, "kinds", SPEC_PREFIX))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
