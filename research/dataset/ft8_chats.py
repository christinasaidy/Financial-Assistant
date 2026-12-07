"""Fine-tune 8 (a continuation of ft7): what ft7 got wrong on its exam, the tweets set and her chat of 2026-12-03.

    python -m research.dataset.ft8_chats --prepare   # every turn of every chat through the app's SQL step -> jobs.jsonl
    python -m research.dataset.ft8_chats --review    # -> reports/ft8_chats_review.md (flagged chats first)
    python -m research.dataset.ft8_chats --replay    # her reviewed chats -> data/ft8/chats_{train,validation}.jsonl

Built on ft7_chats (ft6_chats' draft format and app run, ft7_words' builders). The parts:
- askback / askchat / askyes: an item that is not on the user's list while a sibling or its generic name is (dog food /
  cat food, tote bag / bag): a question back naming both, never a query on the other item (on the exam's two sections
  for this, ft7 got 55 wrong that ft6 got right, mostly by querying the other item; ft7's new lines held 3 questions
  back in 402). Alone, deep in a chat, and the "yes" that answers it (then the first question on the listed item).
- whydeep: "why so much?" right after a total, with 2-5 earlier turns before it (greetings, small talk, other
  questions): every ft7 "why" line had exactly one earlier turn, and both of hers came deep in a chat.
- whynamed: "why did I spend so much on <category / shop>?" after an unrelated turn: the biggest lines of it in the
  period of the earlier total (her "ley def3a hal2ad aal shopera" was answered with an all-time total).
- onwhat: "3a shu?" right after a category or shop total: its biggest lines in that period (every "3a shu" in the old
  data was a whole-period breakdown by category, so ft7 split the month when she asked inside Shopping); after a whole
  total it stays the breakdown by category.
- smalltalk: her answer to "w ente?" (mniha, ktir mniha, mnih: no line in the old data), the answer with a question in
  it, "eh" / "eh fik" to "can I help?", "wow" / "hahaha" after an answer (the SQL step never sees the amount, so a
  neutral reply, never "Eh, ktir!"), and statements that ask nothing (never the insult apology, never a query). The
  Arabizi replies carry the man's, the woman's and the neutral form (LOCAL_FORMS): ft7's mix held 18 man's forms in
  its replies to 3 woman's, and the tweets set's first try gave a woman the man's form 21 times.
"""

import argparse
import json
import re

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft7_chats  # noqa: F401  (its builders and WHAT, into ft6_chats)
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft8"
DRAFTS = RAW_DIR / "drafts.txt"  # English (gen_ft8.py)
ARABIZI = RAW_DIR / "drafts_arabizi.txt"  # Arabizi and mixed, from the writer, for her review
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft8_chats_review.md"
PARTS = ("askback", "askchat", "askyes", "whydeep", "whynamed", "onwhat", "smalltalk")
ALONE = ("askback", "smalltalk")
TITLES = {"askback": "Asking back: the item is not on the list", "askchat": "Asking back inside a chat",
          "askyes": "\"Yes\" to a question back", "whydeep": "\"Why so much?\" deep in a chat",
          "whynamed": "\"Why so much on X?\" after another question", "onwhat": "\"3a shu?\" after a total",
          "smalltalk": "Small talk: kifik / mniha, eh, wow, statements"}  # fmt: skip

# The writer's new Arabizi replies in their three forms, [{"man": ..., "woman": ..., "not_given": ...}], each with its
# prefix ("REPLY: " / "CLARIFY: "): drafts for her review. A draft's reply is written in the man's form, word for word.
FORMS_FILE = RAW_DIR / "forms.json"
LOCAL_FORMS: list[Forms] = [Forms(f["man"], f["woman"], f["not_given"])
                            for f in (json.loads(FORMS_FILE.read_text(encoding="utf-8")) if FORMS_FILE.exists() else [])]
for _forms in LOCAL_FORMS:
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)


# Asking back (her edits of 2026-12-03): "ma la2ayt / ma edert le2e fatoura fiha / fiya / khasa bl X", "fatourit X",
# "fatoura bi X" (never "fatoura 3an X"), then 2asdak / azdak, hedged or not (barke / ymkn / yemkn), or nothing offered.
# Each one's three forms: the woman's swaps -ak for -ik; the neutral one drops "you" ("ya3ne Y?", "barke Y?").
_ASK_BACK = re.compile(r"^CLARIFY: (?P<opening>.+), (?P<hedge>(?:barke|ymkn|yemkn) )?(?P<you>2asdak|azdak) (?P<other>.+)\?$")


def ask_back_forms(text: str) -> Forms | None:
    if (m := _ASK_BACK.match(text)) is None:
        return None
    opening, hedge, other = m["opening"], m["hedge"] or "", m["other"]
    woman = f"CLARIFY: {opening}, {hedge}{m['you'][:-2]}ik {other}?"
    # no "you" in the neutral form (the app's check for users of no gender): "barke Y?", "yemkn Y?", "ya3ne Y?"
    neutral = f"CLARIFY: {opening}, {hedge or 'ya3ne '}{other}?"
    return Forms(text, woman, neutral)


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    """Draft questions that copy a test question: exact, 8 words in a row, or spelling only (ft6_words.test_copies
    without its near-duplicate check). The near-duplicate check (85% of the characters) refused "aday sarafet 3al
    <another item> hal shaher?" and the like, so the writer invented frames nobody says ("el masrouf 3al X, adde?",
    her review of 2026-12-03); a sentence that shares only its everyday frame with a test question leaks nothing."""
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    tests = w.test_questions()
    found: dict[str, list[str]] = {}
    for question in questions:
        why = [f"leak: {hit}" for hit in leaks(tests, [question])]
        why += [f"spelling copy: {hit}" for hit in near_copies(tests, [question])]
        if why:
            found[question] = why
    return found


c.test_copies = test_copies  # the review and the replay of this batch use it


def read_drafts() -> list:
    chats = [chat for path in (DRAFTS, ARABIZI) if path.exists() for chat in c.read_drafts(path, PARTS, ALONE)]
    for chat in chats:
        for turn in chat.turns:
            if turn.form == "CLARIFY" and (forms := ask_back_forms("CLARIFY: " + turn.gold.split(";", 1)[1].strip())):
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
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, "Fine-tune 8: conversations")
        print("written", REVIEW_FILE)
    else:
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft8", "chats", "ft8_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
