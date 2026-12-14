"""Her warning of 2026-12-13, as a gate: when the user types a shop's exact listed name and another listed shop
contains it (Spinneys + Spinneys Express), the answer must query that exact name, never ask "X aw Y?" or pick the
longer one. ft16 broke this (exam S09 375 -> 178 of 380): 80 rows asked. The mix build stops on any violation.

Written apart from branch_names.py on purpose (its own name comparison), so a bug there cannot hide here.
Also counts every "X aw Y?" between two listed shops, so both sides of the rule are visible, not just the bad one.
Not seen by this check: a shop named only in an earlier turn (counted as "no shop word"), and misspellings of a name."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter

_VENDORS = re.compile(r"^The user's vendors: (.*)$", re.M)
_QUESTION = re.compile(r"^Question: (.*)$", re.M)


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[-–]", " ", text.lower().replace("'", "").replace("’", "")).split())


def _has(name: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_norm(name))}(?![a-z0-9])", _norm(text)) is not None


def audit(path: str) -> dict:
    c, bad, ex = Counter(), [], {}
    for line in open(path, encoding="utf-8"):
        row = json.loads(line)
        prompt, gold = row["messages"][-2]["content"], row["messages"][-1]["content"]
        m, qs = _VENDORS.search(prompt), _QUESTION.findall(prompt)
        if not (m and qs):
            continue
        shops, q = re.findall(r'"([^"]+)"', m.group(1)), qs[-1]
        # 1. the gate: an exact listed name typed, a longer listed name contains it
        for a in sorted(shops, key=len):
            longer = [b for b in shops if b != a and _has(a, b)]
            if not longer or not _has(a, q) or any(_has(b, q) for b in longer):
                continue
            c["exact name typed, longer one listed"] += 1
            asks = gold.startswith("CLARIFY") and any(_has(b, gold) for b in longer)
            picks = gold.startswith(("SELECT", "WITH")) and not re.search(rf"'{re.escape(a.replace(chr(39), chr(39) * 2))}'", gold) \
                and any(f"'{b}'" in gold for b in longer)
            if asks or picks:
                bad.append(f"{q[:60]} | {a} vs {longer[0]} -> {gold[:80]}")
            break
        # 2. the census of every ask-back between two listed shops
        if gold.startswith("CLARIFY"):
            named = [s for s in shops if _has(s, gold)]
            if len(named) >= 2:
                if any(_has(s, q) for s in named):
                    k = "ask-back, one of the names typed exactly (wrong)"
                elif any(_has(w, q) for s in named for w in re.findall(r"[a-z0-9]{3,}", _norm(s))):
                    k = "ask-back, a word part of both, neither typed (right)"
                else:
                    k = "ask-back, no shop word in the question (follow-up, category word)"
                c[k] += 1
                ex.setdefault(k, []).append(f"{q[:55]} -> {gold[:70]}")
    return {"counts": dict(c), "violations": bad, "examples": ex}


def main(paths: list[str]) -> int:
    failed = False
    for path in paths:
        r = audit(path)
        n = len(r["violations"])
        print(f"{path}: {r['counts']} | VIOLATIONS {n}")
        for b in r["violations"][:8]:
            print("    ", b)
        failed |= n > 0 or r["counts"].get("ask-back, one of the names typed exactly (wrong)", 0) > 0
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
