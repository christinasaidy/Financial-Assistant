"""Fine-tune 7 (a continuation of ft6), conversations: the single-question kinds of ft7_words inside chats, follow-ups
that keep or drop what the turn before said, chats where a query finds nothing, and reactions to an answer (her request
of 2026-12-02: "make sure all these examples have a place alone, in multi step convos, covering situations where the
query result returns nothing").

    python -m research.dataset.ft7_chats --prepare   # every turn of every chat through the app's SQL step -> jobs.jsonl
    python -m research.dataset.ft7_chats --review    # -> reports/ft7_chats_review.md (flagged chats first)
    python -m research.dataset.ft7_chats --replay    # her reviewed chats -> data/ft7/chats_{train,validation}.jsonl

Built on ft6_chats (its draft format, history as the app saves it, the app run of every turn), with ft7_words'
builders added. The parts:
- followup: a ft7 kind as the turn before and a follow-up that changes one thing ("w el shaher el madi?"), or a ft7
  kind as the follow-up of a related question ("How much on Shopping this month?" -> "why so much?" keeps both);
- everyshop: "where did I buy it?" after a total for a period lists every shop it was bought at in that period, with how
  many times (b_where), never the latest purchase only (her pepsi chat, 2026-12-01);
- lastmonth: "and last month?" after a how-often question is that month's count (ft6 missed it);
- dropshops: "and everything together?" after a shop's total keeps the period and drops the shop;
- empty: a turn whose query finds nothing on purpose ("~" in the drafts): the app answers it itself with its no-match
  line, and the next turn goes on from there; or the final turn finds nothing (the query is still the right one);
- reaction: the user reacts to an answer ("c'est trop", "no comment", "lae too much hek", "an bayn ktir", her list) ->
  a short REPLY; "w er / wer / wayr / w ayr lay hal2ad saref" after a total asks WHY (the breakdown of that total);
- rude: insults and swearing (bekrahak, ks emak, ayre fik, inta ghabe, kos ekhtak), alone or after a bad or canned
  answer -> a short REPLY (after a bad answer, a short sorry and an offer to try again: her call, 2-12-2026);
- short: one-word turns the data lacked (counted 2026-12-02: "no" 6 lines, all after a question back, never lae / lah;
  a bare "why" 0; "ok" ending a chat 11, mostly merci): lae / la2 / lah / la / no ending a chat -> a short REPLY;
  ley / lay / leh / lesh / laysh after a total -> its breakdown (as "w er lay hal2ad"); ok / okay / k / tamam / tayeb /
  meshe / khalas / cool after an answer -> a short closing REPLY, never a new answer.
"""

import argparse

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft7_words as f7

RAW_DIR = build.RAW_DIR / "ft7" / "chats"
DRAFTS = RAW_DIR / "drafts.txt"  # English
ARABIZI = RAW_DIR / "drafts_arabizi.txt"  # Arabizi and mixed, from the writer, for her review
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft7_chats_review.md"
PARTS = ("followup", "everyshop", "lastmonth", "dropshops", "empty", "reaction", "rude", "short")
TITLES = {"followup": "A ft7 kind inside a conversation", "everyshop": "\"Where did I buy it?\" lists every shop",
          "lastmonth": "\"And last month?\" after how often", "dropshops": "Everything together, same period",
          "empty": "A query that finds nothing", "reaction": "Reactions to an answer",
          "rude": "Insults and swearing", "short": "One-word turns: no, why, ok"}  # fmt: skip
c.BUILDERS.update(f7.BUILDERS)
c.WHAT.update(f7.WHAT)


def read_drafts() -> list:
    return [chat for path in (DRAFTS, ARABIZI) if path.exists() for chat in c.read_drafts(path, PARTS, ("empty", "rude"))]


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
        c.review(c.read_jobs(JOBS_FILE), REVIEW_FILE, read_drafts(), TITLES, "Fine-tune 7: conversations")
        print("written", REVIEW_FILE)
    else:
        print(c.replay(REVIEWED, JOBS_FILE, build.DATA_DIR / "ft7", "chats", "ft7_chats"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
