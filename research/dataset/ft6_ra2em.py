"""Fine-tune 6, review batch 5: follow-ups about the number in the last answer ("ra2em"), and receipt counts (approved
by Christina on 2026-11-26; the lead's brief of the same day).

    python -m research.dataset.ft6_ra2em --prepare   # every turn of every chat through the app's SQL step -> jobs.jsonl
    python -m research.dataset.ft6_ra2em --review    # -> reports/ft6_ra2em_review.md (flagged chats first)
    python -m research.dataset.ft6_ra2em --audit     # copies, the variant table, skew, leaks: drafts, and drafts + mix
    python -m research.dataset.ft6_ra2em --replay    # her reviewed chats -> data/ft6/ra2em_{train,validation}.jsonl

The same flow and draft format as batch 3 (research/dataset/ft6_chats.py, whose code this uses), with two parts:
- ra2em (chats): turn 1 is a spending question with its SQL; the final turn asks about the number it gave:
  1. "is that all my spending?" -> SQL: all spending in the earlier turn's period;
  2. "for this month or last month?" -> REPLY naming the earlier query's period in words;
  3. "with tax or without?" -> REPLY: totals include tax, as printed on the receipts;
  4. "before the discount or after?" -> REPLY: after, it is what was paid;
  5. "where did that number come from? show me" -> SQL: the receipts behind it (the same filters: date, vendor, currency,
     total, by date); for an item, its purchase lines;
  6. "is that number really right? it feels like a lot" -> the same SQL as 5.
- count (single lines): "kam fetoura sar 3ande ..." -> the receipt count; "3edele el fwatir yali 3ande ..." -> the
  receipts (date, vendor, currency, total, by date); most with a period, some with none (all receipts).
- contrast (single lines, the builder's addition): "how much tax did I pay" -> SQL on the 'Tax, discounts & rounding'
  category, so "tax" and "discount" are not only in replies (the skew audit: tax would be 90% REPLY).
No new prompt rule: one shape per kind, taught by examples.

Decisions (the builder's):
- The period REPLY (2) names the period in words, with no digits: the app's own check sends back a REPLY that states a
  number the question does not have (answer.check_numbers), so "mn 1 la 26 teshreen el tene" could never pass. The
  lead may want the app to allow dates there; until then, words ("mn awalo la lyom").
- The new REPLY texts have their forms here (LOCAL_FORMS: man, woman, not given), registered with ft6_chats so the
  user gets their form and the app is checked with the neutral one; the lead copies them to genders.py.
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import templates as t
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft6" / "batch5"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_ra2em_review.md"
PARTS = ("ra2em", "count", "contrast")
ALONE = ("count", "contrast")
TITLES = {"ra2em": "Follow-ups about the number in the last answer", "count": "Receipt counts and lists",
          "contrast": "Tax and discount amounts (queries, so the words are not only replies)"}
WANTED = {"ra2em": 60, "count": 20}
HEADING = "Fine-tune 6, batch 5: \"hayda el ra2em\" follow-ups, and receipt counts"

# The new replies (⚠ all new Arabizi, for her review). (man, woman, not given); most say no "you", so one form.
PERIOD_REPLIES = {
    "tm": ("REPLY: Hayda la hal shaher, mn awalo la lyom.", "REPLY: La hal shaher, mn awal el shaher la hala2."),
    "lm": ("REPLY: Hayda lal shaher el madi kello.", "REPLY: La ekher shaher, kello."),
    "tw": ("REPLY: Hayda la hal jemaa, mn nhar el tanayn la lyom.", "REPLY: La hay el jem3a, mn el tanayn la hala2."),
    "lw": ("REPLY: Hayda lal jemaa el madye kella, mn el tanayn lal a7ad.",),
    "yr": ("REPLY: Hayda la hal sene, mn awala la lyom.",),
}
PERIOD_REPLIES_ENGLISH = {
    "tm": "REPLY: That's for this month, from the start of the month until today.",
    "lm": "REPLY: That's for last month, the whole month.",
    "tw": "REPLY: That's for this week, from Monday until today.",
    "lw": "REPLY: That's for last week, Monday to Sunday.",
    "yr": "REPLY: That's for this year, from January until today.",
}
# Her approved pieces ("Eh, ma3 el tax", "metel ma maktoub / tole3", "bel / 3al fatoura") in all eight ways, so no reply is
# in train more than twice (the fixer's copy cap, 2026-11-27); "Eh, ..." on the yes / no questions.
TAX_REPLIES = tuple(f"REPLY: {eh}ma3 el tax, metel ma {verb} {at} fatoura." .replace("REPLY: ma3", "REPLY: Ma3")
                    for eh in ("Eh, ", "") for verb in ("maktoub", "tole3") for at in ("bel", "3al"))
TAX_REPLY_ENGLISH = "REPLY: Yes, it includes tax, as printed on the receipts."
DISCOUNT_MAN = "REPLY: Ba3d el discount: hayda li dafa3et 3al fatoura."
DISCOUNT_REPLIES = (DISCOUNT_MAN, "REPLY: Ba3d el discount, ya3ne li ndafa3 3al fatoura.",
                    "REPLY: Ba3d el discount: hayda li ndafa3 3al fatoura.")
DISCOUNT_REPLY_ENGLISH = "REPLY: After the discount: it's what was paid."
LOCAL_FORMS = [
    Forms(DISCOUNT_MAN, "REPLY: Ba3d el discount: hayda li dafa3te 3al fatoura.",
          "REPLY: Ba3d el discount: hayda li ndafa3 3al fatoura."),
]
c.LOCAL_FORMS.extend(f for f in LOCAL_FORMS if f not in c.LOCAL_FORMS)
VARIANTS = {
    "number": ("ra2em", "raem", "ra2m"),
    "this / that": ("hayda", "hal ", "heda"),
    "count": ("sar 3ande", "sar eende", "sar aande"),
    "list": ("yali 3ande", "yali eendi", "yali eende", "li 3ande", "yeha"),
    "receipt": ("fetoura", "fatoura", "fwatir"),
    "week": ("jemaa", "jem3a"),
}
AUDIT_WORDS = ("ra2em", "raem", "ra2m", "tax", "discount", "tafasil", "mazbout", "fetoura", "fwatir", "3ande", "eende",
               "kel masroufe")  # fmt: skip


def b_listcat(a, p, s, d):
    """The purchase lines of one category, by date (behind a category total)."""
    return (f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases"
            f"{t._where(f'category = {t.quoted(a)}', p)} ORDER BY receipt_date")  # fmt: skip


c.BUILDERS.setdefault("listcat", b_listcat)
c.WHAT.setdefault("listcat", "every purchase in the category {a}")


def read_drafts(path: Path = DRAFTS) -> list[c.Chat]:
    return c.read_drafts(path, PARTS, ALONE)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = c.prepare(read_drafts(), JOBS_FILE)
        failed = [j for j in jobs if not j["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    elif args.review:
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, HEADING)
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(c.audit(read_drafts(), variants=VARIANTS, words=AUDIT_WORDS), ensure_ascii=False, indent=1,
                         default=str))  # fmt: skip
    else:
        print(c.replay(REVIEWED, JOBS_FILE, c.DATA_DIR, "ra2em", "ft6_ra2em"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
