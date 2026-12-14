"""A check to run before any training mix (her 2026-12-13 point: "we figure it out too late"): what a mix teaches after
each kind of reply, and whether laughing has become the default answer.

1. After each kind of reply (a query, a talk reply, a question back, a refusal), the share of each kind that comes next.
   New rows added to a base mix must not thin any of the base's shares: the ft14 drafts first had no refusal and no
   question back at all, so "after talk, more talk" would have grown (ft13 after a talk reply: talk 283, refusal 26).
2. Talk replies that open with a laugh to a line with no laugh in it: ft13 had 76 of 95 ("ana zeh2an ktir -> Hahaha"),
   and its talk failures in her chats were laughs (H022-H024 "Hahaha, ...", H069 "Hahaha, Deal!", H070).

Answer-step rows (the prompt "Write the answer to the user's question ...") are not read: they are not a reply to the
chat, and with no "Earlier in this chat" block every one of them counted as a query after nothing (mix13: 2,865 rows).

Usage: python -m research.dataset.mix_check BASE.jsonl ADDED.jsonl [ADDED2.jsonl ...]
"""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KINDS = ("QUERY", "TALK", "ASK", "REFUSE")
FIRST = "(first)"  # a row with no earlier reply in the chat
HISTORY = "\nEarlier in this chat:\n"
ANSWER_STEP = "Write the answer to the user's question"  # how the app's answer prompt opens (ft11_answers)
LAUGH = re.compile(r"haha|hehe|lol|😂|🤣|😄|emzah|joke|nekte|funny", re.IGNORECASE)
# a share may lose up to this part of itself before it counts as thinned (ft13's 70.4% query after a question back
# moving to 69.1% is noise; its 3.4% refusal after talk moving to 2.1% is not)
TOLERANCE = 0.10


@dataclass(frozen=True)
class Row:
    question: str
    reply: str
    previous: str  # the kind of the reply just before, or FIRST


def kind_of(reply: str) -> str:
    reply = reply.strip()
    if reply.startswith("REPLY"):
        return "TALK"
    if reply.startswith("CLARIFY"):
        return "ASK"
    if reply.startswith("UNSUPPORTED"):
        return "REFUSE"
    return "QUERY"


def row_of_messages(messages: list[dict]) -> Row:
    """One training row (the app's prompt: earlier Question / Reply pairs, then the question)."""
    prompt, reply = messages[-2]["content"], messages[-1]["content"]
    at = prompt.rfind("\nQuestion: ")
    question = prompt[at + len("\nQuestion: "):].removesuffix("\nReply:").strip()
    earlier = []
    if HISTORY in prompt:
        history = prompt.split(HISTORY, 1)[1]
        earlier = re.findall(r"^Reply: (.*)$", history[: history.rfind("\nQuestion: ")], re.MULTILINE)
    return Row(question, reply, kind_of(earlier[-1]) if earlier else FIRST)


def is_answer_step(messages: list[dict]) -> bool:
    return messages[-2]["content"].lstrip().startswith(ANSWER_STEP)


def rows_of_jsonl(path: Path) -> list[Row]:
    """The query-step rows of a mix file (answer-step rows left out)."""
    with path.open(encoding="utf-8") as lines:
        chats = [json.loads(line)["messages"] for line in lines if line.strip()]
    return [row_of_messages(messages) for messages in chats if not is_answer_step(messages)]


def after_shares(rows: list[Row]) -> dict[str, dict[str, float]]:
    """For each kind of reply before (and FIRST), the share of each kind that comes next."""
    counts = Counter((row.previous, kind_of(row.reply)) for row in rows)
    shares = {}
    for before in (FIRST, *KINDS):
        total = sum(counts[(before, now)] for now in KINDS)
        shares[before] = {now: counts[(before, now)] / total if total else 0.0 for now in KINDS}
    return shares


def thinned(base: list[Row], added: list[Row], tolerance: float = TOLERANCE) -> list[tuple[str, str, float, float]]:
    """(before, now, base share, base+added share) for every share the added rows cut by more than `tolerance` of
    itself."""
    old, new = after_shares(base), after_shares(base + added)
    return [(before, now, old[before][now], new[before][now]) for before in old for now in KINDS
            if old[before][now] > 0 and new[before][now] < old[before][now] * (1 - tolerance)]  # fmt: skip


def laugh_without_a_laugh(rows: list[Row]) -> list[Row]:
    """Talk replies that open with a laugh to a line that has none."""
    return [row for row in rows if kind_of(row.reply) == "TALK"
            and row.reply.removeprefix("REPLY:").strip().lower().startswith(("haha", "hehe"))
            and not LAUGH.search(row.question)]  # fmt: skip


def report(base: list[Row], added: list[Row]) -> tuple[str, bool]:
    """The check's text and whether it passed (no share thinned, the added rows teach no laugh to a laughless line)."""
    lines = [f"base {len(base)} rows, added {len(added)} rows", "", "after a reply of kind -> share of next kinds "
             "(base | base+added)"]  # fmt: skip
    old, new = after_shares(base), after_shares(base + added)
    for before in old:
        cells = "  ".join(f"{now} {old[before][now]:6.1%} | {new[before][now]:6.1%}" for now in KINDS)
        lines.append(f"  {before:8} {cells}")
    thin = thinned(base, added)
    lines += ["", f"thinned shares: {len(thin)}"]
    lines += [f"  after {b} -> {n}: {o:.1%} -> {w:.1%}" for b, n, o, w in thin]
    laughs = laugh_without_a_laugh(added)
    lines += ["", f"added talk replies opening with a laugh to a line without one: {len(laughs)}"]
    lines += [f"  {row.question} -> {row.reply}" for row in laughs[:20]]
    return "\n".join(lines), not thin and not laughs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("base", type=Path)
    parser.add_argument("added", type=Path, nargs="+")
    args = parser.parse_args()
    text, passed = report(rows_of_jsonl(args.base), [row for path in args.added for row in rows_of_jsonl(path)])
    print(text)
    print("\nPASSED" if passed else "\nNOT PASSED")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
