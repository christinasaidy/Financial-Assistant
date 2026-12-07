"""Fine-tune 9 (a continuation of ft8): her ft8 chat and test D of 2026-12-03 ("ley hal2ad def3a shopping" -> "Eh, ktir!"),
and the brand questions ft8 lost on the exam (S06: 392 -> 357).

    python -m research.dataset.ft9_chats --prepare   # every turn of every chat through the app's SQL step -> jobs.jsonl
    python -m research.dataset.ft9_chats --review    # -> reports/ft9_chats_review.md (flagged chats first)
    python -m research.dataset.ft9_chats --replay    # her reviewed chats -> data/ft9/chats_{train,validation}.jsonl

Built on ft8_chats (its copy check, its ask-back forms, ft6_chats' draft format). The parts:
- whyverb: "ley / lesh hal2ad + a verb" (defe3 / def3a / dafa3et / sarafet / tole3), the verb last as she writes it, with
  or without the category or shop ("ley hal2ad def3a shopping"), "ouf / aanjad / ya allah" before it, right after a
  total or deep in a chat -> the biggest lines of that total (a whole total: by category). Batch 5 taught three such
  lines as a reaction ("ley hal2ad defe3" -> "Eh, ktir!"); ft9_mix answers them with the query now (her call of
  2026-12-03: it can be a sigh too, but showing the lines is never wrong and "Eh, ktir!" is when she wants them).
- shock: in the same kind of chats, an exclamation with no ley / lesh ("hal2ad?!", "aanjad", "w er") stays a reaction
  (her approved replies), "wow / waw" a neutral offer: the contrast with whyverb.
- brand: a question about a brand (alone, or after the item it is on) filters by the brand (brand = '<the brand>'),
  never by the item it belongs to (ft8 answered "Panadol" with item_name = 'painkillers').
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft8_chats as f8
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft9"
DRAFTS = RAW_DIR / "drafts.txt"  # English (gen_ft9.py)
ARABIZI = RAW_DIR / "drafts_arabizi.txt"  # Arabizi and mixed, from the writer, for her review
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft9_chats_review.md"
PARTS = ("whyverb", "shock", "brand")
ALONE = ("brand",)
TITLES = {"whyverb": "\"ley hal2ad def3a\": why so much, the verb last", "shock": "An exclamation stays a reaction",
          "brand": "A brand is a brand filter"}  # fmt: skip

FORMS_FILE = RAW_DIR / "forms.json"  # the writer's new replies in their three forms, as ft8's forms.json
LOCAL_FORMS: list[Forms] = [Forms(x["man"], x["woman"], x["not_given"])
                            for x in (json.loads(FORMS_FILE.read_text(encoding="utf-8")) if FORMS_FILE.exists() else [])]
for _forms in LOCAL_FORMS:
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)


def read_drafts() -> list:
    chats = [chat for path in (DRAFTS, ARABIZI) if path.exists() for chat in c.read_drafts(path, PARTS, ALONE)]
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
    elif args.review:
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, "Fine-tune 9: conversations")
        print("written", REVIEW_FILE)
    else:
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft9", "chats", "ft9_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
