"""Fine-tune 7 (a continuation of ft6), single questions: the shapes the ft6 data lacks (repair list of 2026-12-02,
counted over ft6's training mix the same day).

    python -m research.dataset.ft7_words --prepare   # build every SQL gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft7_words --review    # -> reports/ft7_words_review.md (flagged lines first)
    python -m research.dataset.ft7_words --audit     # copies, skew, the test-set leak check
    python -m research.dataset.ft7_words --replay    # her reviewed lines -> data/ft7/words_{train,validation}.jsonl

Built like ft6_visits: the drafts (raw/ft7/words/drafts.txt) use ft6_words' format and helpers; this module adds its
builders to ft6_words.BUILDERS. No prompt rule is added (her decision of 2026-11-26): each kind has ONE SQL shape.
- `listbrand`: the lines of an item (at a shop, in a period) with the brand after the item, so the answer can say it.
  ft6's data had 252 item lists and none with the brand ("shu jebet chips" never fetched "master", her chat).
- `boughtatbrand`: what was bought at a shop, the same with the brand.
- `whyspent`: "why did I spend so much on X": the 10 biggest lines of X (a category, a shop or an item) in the period,
  biggest first. ft6's data had 15 "why" questions, all about a period, none about one category, shop or item ("ley
  hal2ad def3a shopping" was answered "Eh, ktir!"). The argument is "cat:<category>", "shop:<shop>" or an item.
Every other kind here (usual quantity, the visits / totals, the "last week" spellings, a question inside a complaint)
uses ft6_words' own builders, so ft7 teaches the shapes ft6 was trained on.
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w

RAW_DIR = build.RAW_DIR / "ft7" / "words"
DRAFTS = RAW_DIR / "drafts.txt"  # English (generated from phrasing tables)
ARABIZI = RAW_DIR / "drafts_arabizi.txt"  # Arabizi and mixed, from the writer, for her review
HERS = RAW_DIR / "drafts_her.txt"  # her review of 2026-12-02: her alternatives and her new questions
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEW_FILE = w.REVIEW_FILE.parent / "ft7_words_review.md"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft7"
SPEC_PREFIX = "ft7-w"
TITLE = "# Fine-tune 7: single questions"
KINDS = ("listbrand", "boughtatbrand", "whyspent")
AUDIT_WORDS = ("lesh", "leh", "ley", "why", "hal2ad", "halad", "brand", "marka", "naw3", "haydik el jem3a",
               "el jem3a yali madit", "el jem3a el madye", "el osbu3 el madi", "last week", "3adatan", "usually")
BIGGEST = 10  # "why so much": the lines that made it


def b_listbrand(a, p, s, d):
    return (f"SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases"
            f"{w._w(w._item_filter(a, d), w._shop(s, d) if s else '', p)} ORDER BY receipt_date")


def b_boughtatbrand(a, p, s, d):
    return (f"SELECT receipt_date, item_name, brand, currency, line_total FROM purchases{w._w(w._shop(a, d), p)} "
            "ORDER BY receipt_date")


def _why_condition(a: str, d) -> str:
    if a.startswith("cat:"):
        return f"category = {w.t.quoted(a[4:])}"
    if a.startswith("shop:"):
        return w._shop(a[5:], d)
    return w._item_filter(a, d)


def b_whyspent(a, p, s, d):
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total, line_total_usd FROM purchases"
            f"{w._w(_why_condition(a, d), p)} ORDER BY line_total_usd DESC LIMIT {BIGGEST}")


def b_shopoften(a, p, s, d):
    """ "How often do I go to <shop>" with no period: visits in the last 3 complete months, and per month (the
    two-column shape the data teaches, fixes.py)."""
    return ("SELECT COUNT(DISTINCT receipt_id) AS visits, ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS visits_per_month "
            f"FROM receipts{w._w(w._shop(a, d), w.PERIODS['c3m'])}")


# ft6_requests' price builders under names of their own (ft6_words has another b_usualat: an item list at a shop).
BUILDERS = {"listbrand": b_listbrand, "boughtatbrand": b_boughtatbrand, "whyspent": b_whyspent,
            "shopoften": b_shopoften, "usualprice": r.b_usualat, "latestat": r.b_latestat,
            "lastreceipt": r.b_lastreceipt}
WHAT = {"listbrand": "every line of {a}, with its brand", "boughtatbrand": "what was bought at {a}, with the brands",
        "whyspent": "the {n} biggest lines of {a}, biggest first".replace("{n}", str(BIGGEST)),
        "shopoften": "visits to {a} in the last 3 complete months, and per month",
        "usualprice": "the usual price of {a}: average, lowest and highest", "latestat": "the latest price of {a}",
        "lastreceipt": "the latest receipt from {a}"}  # fmt: skip
w.BUILDERS.update(BUILDERS)
w.WHAT.update(WHAT)


def read_drafts():
    return [draft for path in (DRAFTS, ARABIZI, HERS) if path.exists() for draft in w.read_drafts(path)]


def audit(drafts=None, mix=None) -> dict:
    drafts = read_drafts() if drafts is None else drafts
    mine = [(d.question, d.form) for d in drafts]
    mix = w.mix_questions() if mix is None else mix
    return {"copies in the drafts": w.copies([d.question for d in drafts]),
            "copies in drafts + mix (drafts' sentences)": {q: n for q, n in w.copies([q for q, _ in mix + mine]).items()
                                                           if q in {d.question.lower() for d in drafts}},
            "skewed in the drafts": w.skewed(w.skew(mine, AUDIT_WORDS)),
            "test copies": w.test_copies([d.question for d in drafts]),
            "kinds": {kind: sum(w.gold_parts(d.gold)[0] == kind for d in drafts)
                      for kind in sorted({w.gold_parts(d.gold)[0] for d in drafts})},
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
        print(w.replay(REVIEWED, JOBS_FILE, DATA_DIR, "words", SPEC_PREFIX))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
