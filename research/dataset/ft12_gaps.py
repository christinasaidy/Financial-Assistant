"""The ft12 gap batch (2026-12-10): examples for what ft11 got wrong on the exam, the test sets and her chats of 7
December, each traced to training lines that were missing or taught the opposite (reports/dataset_records/PROGRESS.md):

- brands: a brand named alone is filtered on the brand only (her ruling of 2026-11-29). The mix had 672 brand+item
  totals against 64 brand-only ones, and no brand-only shop comparison or price change, so ft11 put an item beside
  every brand ("wayn a3red el ajax" -> chocolate spread). Lines for each price question with the brand alone ("#brand"
  in a gold: ft6_words), a few that say the item too (both kept), and a brand that covers two of the user's items in a
  price question, which is really ambiguous: asked back;
- places: "which places did I go to most" (plural, no number) is every place by visits (B47: 1 line against 170
  singular ones that are the top one); "3a aya ma7al 3am ruh 3adatan" with no "aktar" is the top one (B27: every such
  line said "aktar shi"); "shu el matare7 el mekhtelfe" is the list of places, not a count (B48: 0 lines);
- context: an item or shop carried over a "meshe" / "ok" / "merci" turn (her H052: 7 lines); "X w Y nafs el shi" runs
  the earlier question again on both (her H102: 3 lines, none with a turn between);
- retry: "bel X asde Y" says what a word of the earlier question meant, and that question is run again with it (her
  H048: 0 lines); the earlier reply read the word another way ("!" in the drafts);
- nogender: a question back to a user whose gender is not given offers the near item with "ya3ne / yemkn / barke"
  and never "2asdak" (13 of ft11's exam ask-backs: about 10 neutral Arabizi lines against 124 gendered ones).

    python -m research.dataset.ft12_gaps --prepare   # every chat through the app (seed, run, remove)
    python -m research.dataset.ft12_gaps --review    # -> reports/ft12_gaps_review.md (her review)
    python -m research.dataset.ft12_gaps --replay    # her reviewed chats -> data/ft12/gaps_{train,validation}.jsonl
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft11_rules  # noqa: F401  (registers ft10's, ft11's and the thin rules' builders)
from research.dataset import templates as t

RAW_DIR = build.RAW_DIR / "ft12_gaps"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft12_gaps_review.md"
PARTS = ("brands", "places", "context", "retry", "nogender")
ALONE = ("brands", "places", "nogender")  # single questions; context and retry lines have an earlier turn
TITLES = {"brands": "A brand named alone: the brand only, in every price question",
          "places": "Places: which places most (all of them), where I usually go (the top one), the different shops",
          "context": "Carried over a short reply, and \"X w Y nafs el shi\"",
          "retry": "\"bel X asde Y\": what a word of the earlier question meant",
          "nogender": "Questions back with no gender: ya3ne / yemkn / barke, never 2asdak"}  # fmt: skip


def b_biggestcat(a, p, s, d):
    """ "akbar fatoura bel deken": the biggest receipt with that category's lines in the period (her H047-H048 gold)."""
    kind = f"receipt_id IN (SELECT receipt_id FROM category_spending WHERE category = {t.quoted(a)})"
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{w._w(p, kind)} "
            "ORDER BY total_usd DESC LIMIT 1")


c.BUILDERS.update({"biggestcat": b_biggestcat})
c.WHAT.update({"biggestcat": "the biggest receipt with {a} in it"})


def read_drafts() -> list:
    return c.read_drafts(DRAFTS, PARTS, ALONE)


REVIEWED_BY_HER = True  # she reviewed reports/ft12_gaps_review.md and ft12_gaps_review_2.md (2026-12-10)
# the two-item brands g-b308..b347 too: reports/ft12_brand_items_review_v2.md, no edits (2026-12-10)
UNREVIEWED: tuple[str, ...] = ()


def write_reviewed(chats: list | None = None, path: Path = REVIEWED) -> int:
    if not REVIEWED_BY_HER:
        raise c.DraftError("the ft12 gap batch waits for her review (reports/ft12_gaps_review.md)")
    chats = read_drafts() if chats is None else chats
    reviewed = {chat.id: [turn.question for turn in chat.turns] for chat in chats if chat.id not in UNREVIEWED}
    path.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(reviewed)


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
    elif args.review:
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, "The ft12 gaps: what ft11 got wrong")
        print("written", REVIEW_FILE)
    else:
        print(write_reviewed(), "reviewed chats")
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft12", "gaps", "ft12_gaps"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
