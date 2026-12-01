"""The copy cap (plan B2, 2026-11-25; approved for fine-tune 6 on 2026-11-26): no question more than twice in the
training split.

A copy is the same question (lower case, spacing, accents and a closing ?.! taken out) with the same earlier turns in
front. A chat with other earlier turns is not a copy: a follow-up's gold depends on them ("w el marra el abla"), and
an "ignore it" chat teaches the history rule. History never adds rows either (history.py replaces a stored line with
itself plus turns in front), so counting those versions would count one stored line twice. Most copies are one
sentence asked by many users: batch 1's generator reused sentences across users, the re-asked thin kinds (reask.py)
ask the approved kinds' sentences again, and the small talk.

Of each copied question, the two kept are picked to keep what differs: a different kind of reply first (a CLARIFY
for a user without the shop next to the query for one with it), then a different reply (another gender's form),
then another gender; a hash of the line picks among the rest, so the pick does not depend on the order of the rows.
Answer examples (the answer step) are left as they are: their prompt holds the query's rows.
"""

import hashlib
import re
import unicodedata
from collections import defaultdict

MOST = 2


def _plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return " ".join(text.lower().split()).rstrip("?.! ")


def _kind(reply: str) -> str:
    if reply.startswith(("CLARIFY:", "REPLY:")):
        return reply.split(":", 1)[0]
    return "UNSUPPORTED" if reply.strip() == "UNSUPPORTED" else "SQL"


def copy_key(row: dict) -> tuple | None:
    """What makes two rows copies, or None for a row the cap leaves alone (an answer, an unreadable prompt)."""
    from research.dataset.rerender import UnreadablePrompt, read_prompt

    if row["labels"]["kind"] == "answer":
        return None
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return None
    return _plain(parts.question), tuple((_plain(e.question), e.reply) for e in parts.history)


def _hash(row: dict) -> int:
    labels = row["labels"]
    key = f"copies/{labels.get('spec')}/{labels.get('user')}/{row['messages'][0]['content'][-300:]}"
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16)


def _kept(rows: list[dict], most: int) -> list[int]:
    """The positions (in `rows`) of the `most` rows to keep."""
    order = sorted(range(len(rows)), key=lambda i: _hash(rows[i]))
    kept: list[int] = []
    for new in (lambda r: _kind(r["messages"][1]["content"]), lambda r: r["messages"][1]["content"],
                lambda r: r["labels"].get("gender")):  # fmt: skip
        for i in order:
            if len(kept) == most:
                return kept
            if i not in kept and new(rows[i]) not in {new(rows[k]) for k in kept}:
                kept.append(i)
    for i in order:
        if len(kept) == most:
            break
        if i not in kept:
            kept.append(i)
    return kept


def capped(rows: list[dict], most: int = MOST) -> list[dict]:
    """The rows (same order) with each copied question kept at most `most` times."""
    groups: dict[tuple, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        key = copy_key(row)
        if key is not None:
            groups[key].append(index)
    dropped = set()
    for indexes in groups.values():
        if len(indexes) > most:
            kept = {indexes[i] for i in _kept([rows[i] for i in indexes], most)}
            dropped |= set(indexes) - kept
    return [row for index, row in enumerate(rows) if index not in dropped]


def copy_report(rows: list[dict], most: int = MOST) -> dict[str, int]:
    """How many questions are in the rows more than `most` times, and the rows over the cap."""
    counts: dict[tuple, int] = defaultdict(int)
    for row in rows:
        key = copy_key(row)
        if key is not None:
            counts[key] += 1
    over = [n for n in counts.values() if n > most]
    return {"questions": len(over), "extra_rows": sum(n - most for n in over)}
