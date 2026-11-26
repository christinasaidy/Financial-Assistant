"""Fine-tune 6, batch 4: visits by day (Christina's new part, 2026-11-26; none of these kinds is in the mix today).

    python -m research.dataset.ft6_visits --prepare   # build every SQL gold, run every draft through the app -> jobs.jsonl
    python -m research.dataset.ft6_visits --review    # -> reports/ft6_batch4_review.md (⚠ lines first)
    python -m research.dataset.ft6_visits --audit     # copies, skew, the test-set leak check

No prompt rule is added for these kinds (her decision, 2026-11-26: the model learns from examples, and every rule
lengthens the fixed prompt): each kind has ONE SQL shape, used in every line, and enough lines to learn it from.
- "aya nhar rehet 3ala X" with no period: the latest visit, its date and weekday (`dayof`);
  with a period: every visit date in it, with its weekday (`daysof`).
- "kam jem3a sarle msh rayha aa X" (how long since I last went): the last visit's date and the days, whole weeks and
  whole months since it (`since`).
- "kam nhar rehet fiyon aa X": the number of different days with a visit, COUNT(DISTINCT receipt_date) (`ndays`);
  next to "kam marra" (receipts, ft6_words' `visits`) so the two are told apart.
- "3edele kel el iyem yali reht aa X fiyon, w adesh sarafet bi kel nhar": every visit date with that day's total at
  the shop, per currency, by date (`daytotals`).
A shop is named in every line, so bills and subscriptions are never counted (a visit is a receipt from that shop).

The drafts (raw/ft6/batch4/drafts.txt) use ft6_words' format and its helpers (reading, users, periods, the app run,
the audits, the review file); this module adds its builders to ft6_words.BUILDERS. "I" words that change with the
speaker ("msh rayha" / "msh rayi7") are written in the user's own form.
"""

import argparse
import json

from research.dataset import build
from research.dataset import ft6_words as w

RAW_DIR = build.RAW_DIR / "ft6" / "batch4"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEW_FILE = w.REVIEW_FILE.parent / "ft6_batch4_review.md"
TITLE = "# Fine-tune 6, batch 4: visits by day"
KINDS = ("dayof", "daysof", "since", "ndays", "daytotals")
# The user's own "I am (not) going": hers rayha, his rayi7 / rayeh (gender_of decides; a neutral user may say either).
WOMAN_WORDS, MAN_WORDS = ("rayha",), ("rayi7", "rayeh")
AUDIT_WORDS = ("aya nhar", "aya yom", "aya iyem", "kam nhar", "kam yom", "kam marra", "kam mara", "kam jem3a",
               "kam shaher", "sarle", "rayha", "rayi7", "rayeh", "3edele", "kel nhar", "iyem", "how long", "which day",
               "how many days", "each day")  # fmt: skip


def _since(vendor: str) -> str:
    """Whole calendar months by EXTRACT (the app's guard refuses age()): the months between the two dates, one less
    when today's day of the month has not reached the last visit's."""
    last = "MAX(receipt_date)"

    def part(unit: str, day: str) -> str:
        return f"EXTRACT({unit} FROM {day})"

    months = (f"({part('YEAR', 'CURRENT_DATE')} - {part('YEAR', last)}) * 12 + {part('MONTH', 'CURRENT_DATE')} - "
              f"{part('MONTH', last)} - CASE WHEN {part('DAY', 'CURRENT_DATE')} < {part('DAY', last)} THEN 1 ELSE 0 END")
    return (f"SELECT {last} AS last_visit, CURRENT_DATE - {last} AS days_since, (CURRENT_DATE - {last}) / 7 AS "
            f"weeks_since, {months} AS months_since FROM receipts WHERE {vendor}")


def b_dayof(a, p, s, d):
    return (f"SELECT MAX(receipt_date) AS last_visit, to_char(MAX(receipt_date), 'FMDay') AS weekday FROM receipts"
            f"{w._w(w._shop(a, d))}")


def b_daysof(a, p, s, d):
    if not p:
        raise w.DraftError("daysof needs a period (with none, the question is the latest visit: dayof)")
    return (f"SELECT receipt_date, to_char(receipt_date, 'FMDay') AS weekday FROM receipts{w._w(w._shop(a, d), p)} "
            "ORDER BY receipt_date")


def b_since(a, p, s, d):
    if p:
        raise w.DraftError("since takes no period: it counts from the latest visit to today")
    return _since(w._shop(a, d))


def b_ndays(a, p, s, d):
    return f"SELECT COUNT(DISTINCT receipt_date) AS days FROM receipts{w._w(w._shop(a, d), p)}"


def b_daytotals(a, p, s, d):
    return (f"SELECT receipt_date, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts"
            f"{w._w(w._shop(a, d), p)} GROUP BY receipt_date, currency ORDER BY receipt_date")


BUILDERS = {"dayof": b_dayof, "daysof": b_daysof, "since": b_since, "ndays": b_ndays, "daytotals": b_daytotals}
WHAT = {"dayof": "the latest visit to {a}: its date and weekday", "daysof": "every visit to {a}: date and weekday",
        "since": "days, weeks and months since the latest visit to {a}", "ndays": "number of different days at {a}",
        "daytotals": "every day at {a} with that day's total"}  # fmt: skip
w.BUILDERS.update(BUILDERS)
w.WHAT.update(WHAT)


def read_drafts():
    return w.read_drafts(DRAFTS)


def speaker_problems(draft: w.Draft) -> list[str]:
    """ft6_words' "I" words in the other gender's form, and "rayha" / "rayi7" the same way."""
    from research.dataset.users import gender_of  # noqa: PLC0415

    gender = gender_of(draft.user).value
    wrong = MAN_WORDS if gender == "woman" else WOMAN_WORDS if gender == "man" else ()
    return w.speaker_problems(draft) + [word for word in wrong if w._has(draft.question, word)]


def audit(drafts=None, mix=None) -> dict:
    drafts = read_drafts() if drafts is None else drafts
    mine = [(d.question, d.form) for d in drafts]
    mix = w.mix_questions() if mix is None else mix
    return {"copies in the drafts": w.copies([d.question for d in drafts]),
            "copies in drafts + mix (drafts' sentences)": {q: n for q, n in w.copies([q for q, _ in mix + mine]).items()
                                                           if q in {d.question.lower() for d in drafts}},
            "skewed in the drafts": w.skewed(w.skew(mine, AUDIT_WORDS)),
            "skewed in the mix + drafts": w.skewed(w.skew(mix + mine, AUDIT_WORDS)),
            "test copies": w.test_copies([d.question for d in drafts]),
            "kinds": {kind: sum(w.gold_parts(d.gold)[0] == kind for d in drafts) for kind in (*KINDS, "visits")},
            "languages": {lang: sum(d.language == lang for d in drafts) for lang in w.LANGUAGES},
            "speaker forms": {d.id: speaker_problems(d) for d in drafts if speaker_problems(d)}}  # fmt: skip


def review(jobs=None, path=REVIEW_FILE) -> str:
    return w.review(jobs=w.read_jobs(JOBS_FILE) if jobs is None else jobs, path=path, before={}, drafts=read_drafts(),
                    title=TITLE, earlier=[])  # fmt: skip


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--audit"):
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
    else:
        print(json.dumps(audit(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
