"""Fine-tune 6, review batch 6: two more chat parts (approved by Christina on 2026-11-27; the lead's brief of the day).

    python -m research.dataset.ft6_chats2 --prepare   # every turn through the app's SQL step -> raw/ft6/batch6/jobs.jsonl
    python -m research.dataset.ft6_chats2 --review    # -> reports/ft6_chats2_review.md (flagged chats first)
    python -m research.dataset.ft6_chats2 --audit     # copies, skew, leaks
    python -m research.dataset.ft6_chats2 --replay    # her reviewed chats -> data/ft6/chats2_{train,validation}.jsonl

The flow and draft format of batch 3 (research/dataset/ft6_chats.py, whose code this uses):
- explain: "ma fhemet / shra7le / shu ya3ne / sorry?" right AFTER the assistant asked back. The app's own "explain
  again" runs only after an answer (follow_ups.is_explain_again, AssistantService._explain_again), so after a question
  back the model gets it. Turn 1 needs one of her approved questions back (the period, "akel", "kanoun", "teshreen",
  "el saydaliye" with two pharmacies); the gold is the SAME question asked more simply, never the first one again
  word for word. The simpler forms are new Arabizi (⚠), in the user's gender form (LOCAL_FORMS).
- refused: English short follow-ups about another person, income, a budget or the future ("and my wife?", "what about
  next month?") -> UNSUPPORTED, after an English spending question (Arabizi has 78, English had 0).
"""

import argparse
import json
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset.genders import PERIOD_QUESTIONS, Forms

RAW_DIR = build.RAW_DIR / "ft6" / "batch6"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_chats2_review.md"
PARTS = ("explain", "refused")
TITLES = {"explain": "\"ma fhemet\" after a question back: the same question, said more simply",
          "refused": "English short follow-ups the receipts cannot answer"}  # fmt: skip
WANTED = {"explain": 15, "refused": 20}
HEADING = "Fine-tune 6, batch 6: \"ma fhemet\" after a question back, and English refused follow-ups"

# The simpler questions back (⚠ all new Arabizi, for her review): (man, woman, not given).
SIMPLER = [
    Forms("CLARIFY: ya3ne aya shaher aw aya jemaa azdak?", "CLARIFY: ya3ne aya shaher aw aya jemaa azdik?",
          "CLARIFY: ya3ne aya shaher aw aya jemaa?"),
    Forms("CLARIFY: ya3ne aya wa7de azdak: {x} wala {y}?", "CLARIFY: ya3ne aya wa7de azdik: {x} wala {y}?",
          "CLARIFY: ya3ne aya wa7de: {x} wala {y}?"),
    # Her replacement (2026-11-27), in her two orders: "ya3ne aya fatra" / "aan aya fatra", never "aya aan fatra".
    Forms("CLARIFY: ya3ne aya fatra badak ta3eref: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: ya3ne aya fatra badik ta3erfe: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: ya3ne aya fatra: shaher aw jemaa?"),
    Forms("CLARIFY: aan aya fatra badak ta3eref: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: aan aya fatra badik ta3erfe: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: yaane aya fatra: shaher aw jemaa?"),
]
# What a user says after a question back, beyond "ma fhemet" (her list in e01, round 1): the app passes them all to the
# model there (it only explains again after an answer), and the gold is the same simpler question back. Also the
# question again, as it was or in capitals.
# "Whatever / it doesn't matter" after the period question back: answered over all receipts (her option b,
# 2026-11-27): the first question's query with no date filter, never a third question back.
ANY_PERIOD = ("7ayala", "ma btefro2", "msh fer2a", "mish fer2a")
HER_TURNS = ("shu yaane", "sho azdak", "??", "ma fhemet ya bro", "sho khrit", "shu khrit", "wade7le shu azdak", "huh",
             "ma fhemt aalayk", "7ayala", "ma btefro2", "msh fer2a", "mish fer2a")  # fmt: skip
# The same for everyone (no "you"): the period, akel, kanoun, teshreen, the two pharmacies.
SAME = ("CLARIFY: ya3ne hal shaher, ekher shaher, aw fatra tenye?", "CLARIFY: ya3ne hal jemaa, hal shaher aw hal sene?",
        "CLARIFY: ya3ne mata3em aw supermarket?", "CLARIFY: ya3ne akel barra aw akel el bayt?",
        "CLARIFY: ya3ne December aw January?", "CLARIFY: ya3ne kanoun el awal (December) aw kanoun el tene (January)?",
        "CLARIFY: ya3ne October aw November?", "CLARIFY: ya3ne teshreen el awal (October) aw teshreen el tene (November)?",
        "CLARIFY: ya3ne {x} wala {y}?", "CLARIFY: ya3ne aya shaher? aw aya jemaa?",
        "CLARIFY: ya3ne hal shaher aw ekher shaher?", "CLARIFY: ya3ne aya fatra bel zabt: jemaa, shaher, sene?")  # fmt: skip
# Her approved period questions back (genders.PERIOD_QUESTIONS), so a draft can name any of them in the man's form.
LOCAL_FORMS = [*PERIOD_QUESTIONS[1:]]
for forms in LOCAL_FORMS:
    if forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(forms)
VARIANTS = {"did not understand": ("ma fhemet", "shra7le", "shar7le", "shu ya3ne", "sho ya3ne", "shu yaane", "sorry"),
            "refused": ("wife", "husband", "brother", "sister", "mom", "dad", "friend", "salary", "income", "budget",
                        "next month", "next week", "tomorrow", "next year")}  # fmt: skip
AUDIT_WORDS = ("ma fhemet", "shra7le", "shu ya3ne", "sorry", "ya3ne", "wife", "husband", "salary", "budget",
               "next month", "tomorrow")  # fmt: skip


def read_drafts(path: Path = DRAFTS) -> list[c.Chat]:
    return c.read_drafts(path, PARTS)


def _register_simpler(chats: list[c.Chat]) -> None:
    """The pharmacy forms carry the user's two pharmacy names: each one written in the drafts is added as a form."""
    for chat in chats:
        for turn in chat.turns:
            text = c.drafted(turn) if turn.form == "CLARIFY" else ""
            for forms in (SIMPLER[1],):
                head, tail = forms.man.split("{x}")
                if text.startswith(head) and " wala " in text:
                    x, y = text[len(head):].rstrip("?").split(" wala ")
                    filled = Forms(*(f.format(x=x, y=y) for f in (forms.man, forms.woman, forms.not_given)))
                    if filled not in c.LOCAL_FORMS:
                        c.LOCAL_FORMS.append(filled)
    for forms in (SIMPLER[0], *SIMPLER[2:]):
        if forms not in c.LOCAL_FORMS:
            c.LOCAL_FORMS.append(forms)


def chats() -> list[c.Chat]:
    found = read_drafts()
    _register_simpler(found)
    return found


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = c.prepare(chats(), JOBS_FILE)
        failed = [j for j in jobs if not j["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    elif args.review:
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, chats(), TITLES, HEADING)
        print("written", REVIEW_FILE)
    elif args.audit:
        print(json.dumps(c.audit(chats(), variants=VARIANTS, words=AUDIT_WORDS), ensure_ascii=False, indent=1,
                         default=str))  # fmt: skip
    else:
        chats()
        print(c.replay(REVIEWED, JOBS_FILE, c.DATA_DIR, "chats2", "ft6_chats2"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
