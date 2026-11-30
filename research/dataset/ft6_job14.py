"""Fine-tune 6, job 14 (2026-11-30): the last four sources, normalised into ft6_judgement's lines.json, one section each.

    python -m research.dataset.ft6_job14 --parked SRC    # the writer's parked_lines.json: pk-tekle, pk-tekol, pk-eendi-spinneys, pk-summary, xy7
    python -m research.dataset.ft6_job14 --her SRC       # her_lines.json: her answered holes (H4, H12, H7, H13, H17, truhi)
    python -m research.dataset.ft6_job14 --p SRC         # p_lines.json: p01-p39
    python -m research.dataset.ft6_job14 --gap SRC       # gap_lines.json: g-1..g-213 (one word swapped in an approved line)
    python -m research.dataset.ft6_judgement --check | --prepare-offline | --replay      (or --prepare, with the database)

Nothing here writes or changes a question or a sentence: every `question`, CLARIFY and REPLY text is the source's. The
SQL of a line is a builder's (her H13 / H17 lines, the p-lines: the sources only describe it) or the source's own text
(parked, gap words: `rawsql`). To drop or fix a line, edit it in lines.json (or send its id: the sections are rebuilt
from the sources by these functions) and run --prepare-offline and --replay again.

Take / leave rules (the lead's, job 14): parked = pk-tekle, pk-tekol, pk-eendi-spinneys, pk-summary, xy7 only (not xy9 to
xy11, not pk-truhi); her lines without h13a-1 (h13a-2 is an answer-writing row: it needs the executed result, so it
waits for the database in `pending_answer_rows.json`); p07 is pinned to a user the app's full check accepts (no shop or
item read from the English "than"), or left out; p16, p18, p20, p32, p35, p36 and p37 move to a user with receipts in
the earlier turn's period when the pinned one has none.
"""

import argparse
import json
import re
from pathlib import Path

from research.dataset import ft6_judgement as j
from research.dataset import ft6_offline as off
from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w
from research.dataset.users import gender_of

PARKED_TAKE = ("pk-tekle", "pk-tekol", "pk-eendi-spinneys", "pk-summary", "xy7")
HER_LEAVE = ("h13a-1",)
HER_PENDING = "h13a-2"
PENDING_FILE = j.RAW_DIR / "pending_answer_rows.json"
LANGUAGE = {"arabizi": "ar", "mixed": "mix", "english": "en", "emoji": "ar"}  # an emoji alone: the reply is Arabizi
PERIOD = {"this month": "tm", "last month": "lm", "this week": "tw", "last week": "lw", "this year": "yr"}
TRAIN = list(range(1, 28)) + list(range(32, 40)) + list(range(42, 50))
# She rejected these two words in the gap lines (2026-11-30): no line with either is ever imported.
GAP_REJECTED = ("3awad", "a3tine", "takhfid")  # takhfid: her review of the retry sample (2026-12-01)
# Her "khasem/khasm" (2026-12-01): two of the four khasem lines of the retry say khasm; the word is all that changes.
RETRY_SPELLING = {"r-28": ("khasem", "khasm"), "r-30": ("khasem", "khasm")}
REPIN = ("p16", "p18", "p20", "p32", "p35", "p36", "p37")  # the lead's list: a user with receipts in the earlier period


def _replace(kind: str, new: list[dict], add: bool = False) -> int:
    """The section `kind` becomes `new`; with `add`, `new` is put in the section (a line with its id is replaced)."""
    ids = {line["id"] for line in new}
    kept = [line for line in j.read_lines() if (line["id"] not in ids if add else line["kind"] != kind)]
    j.LINES_FILE.write_text(json.dumps(kept + new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(new)


def _load(source: Path) -> list[dict]:
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    return data["lines"] if isinstance(data, dict) else data


def _sections(reply: str) -> dict:
    """The line's own target fields for a reply text."""
    if reply.startswith("CLARIFY: "):
        return {"expected": "CLARIFY", "clarify": reply[len("CLARIFY: "):]}
    if reply.startswith("REPLY: "):
        return {"expected": "REPLY", "reply": reply[len("REPLY: "):]}
    if reply == "UNSUPPORTED":
        return {"expected": "UNSUPPORTED"}
    return {"expected": "SQL", "gold_sql": reply}


# --- parked ---


def import_parked(source: Path) -> int:
    found = [line for line in _load(source) if line["id"] in PARKED_TAKE]
    new = []
    for line in found:
        new.append({"id": line["id"], "base_id": line["id"], "kind": "P parked", "language": "ar", "user": line["user"],
                    "gender": line["gender"], "question": line["question"], "earlier": line["earlier"],
                    **_sections(line["gold"])})  # fmt: skip
    return _replace("P parked", new)


# --- the descriptions of her lines and the p-lines -> builders ---


def _period(text: str) -> str:
    found = re.search(r"(this|last) (month|week|year)", text)
    return PERIOD[found.group(0)] if found else "none"


def _name(c: dict, *keys: str) -> str:
    for key in keys:
        if c.get(key):
            return c[key][0][0]
    raise r.DraftError(f"no name in {c}")


def _earlier_builder(text: str, c: dict) -> tuple[str, str, str]:
    """(builder, argument, period) for an earlier turn the source describes ("SQL: T9 item total coffee, this month")."""
    period = _period(text)
    if text.startswith("SQL: clothes total"):
        return "item", "@clothes", period
    if text.startswith("SQL: T1 total"):
        return "total", "", period
    if "T3 category total" in text:
        return "cat", _name(c, "cat"), period
    if "T6 vendor total" in text:
        return "shop", _name(c, "shops"), period
    if "T8 visits" in text:
        return "visits", _name(c, "shops"), period
    if "T9 item total" in text:
        return "item", _name(c, "items"), period
    if "T14 times" in text:
        return "times", _name(c, "items", "rows0"), period
    raise r.DraftError(f"cannot read the earlier turn: {text}")


ASKED = {"tm": ("hal shaher", "this month", "heda shaher", "hal chaher"), "yr": ("hal sene", "this year", "hal sana"),
         "lm": ("last month", "el shaher el madi"), "tw": ("hal osbou3", "this week")}  # the periods an earlier question names


def _asked_period(earlier: list[dict]) -> str:
    """The period the question before the question back named (her h17 note, 2026-11-30: don't silently switch periods;
    the app's check_dates asks for it), or none when it named none."""
    asked = earlier[-1]["question"].lower() if earlier else ""
    return next((key for key, words in ASKED.items() if any(word in asked for word in words)), "none")


def _target_builder(line: dict, earlier: list[dict]) -> tuple[str, str, str]:
    text, how, c = line["target"], line["builder"] or "", line["assumes"]
    period = _period(text)
    if how.startswith("NEW usual-so-far"):
        hist = c["hist"]
        arg = "" if hist[0] == "total" else f"cat:{hist[1]}" if hist[0] == "cat" else hist[1]
        return "usualsofar", arg, "tm"
    if how == "ft6_ra2em receipts behind":
        return "receiptsbehind", "shop:" + _name(c, "shops"), earlier[-1]["args"]["period"]
    if how == "ft6_ra2em lines behind":
        arg = "cat:" + _name(c, "cat") if c.get("cat") else "item:" + _name(c, "items")
        return "receiptsbehind", arg, earlier[-1]["args"]["period"]
    if how == "same query":
        last = earlier[-1]
        return last["builder"], last["args"].get("arg", ""), last["args"]["period"]
    if how.startswith("ft6_words b_shops"):
        return "shops", "", _asked_period(earlier)
    if how.startswith("ft6_words b_itemsby"):
        return "itemsby", "", _asked_period(earlier)
    if how.startswith("ft6_words b_shop"):
        return "shop", _name(c, "shops"), period
    if how.startswith("ft6_words b_visits"):
        return "visits", _name(c, "shops"), period
    if how.startswith("ft6_words b_times"):
        return "times", _name(c, "items"), period
    if how.startswith("ft6_words b_item"):
        return "item", _name(c, "items"), period
    if how.startswith("ft6_words b_usual"):
        return "usual", _name(c, "items"), "none"
    if how.startswith("ft6_words b_bycat"):
        return "bycat", "", period
    if how.startswith("M2 usual a month"):
        return "usualcat", _name(c, "cat"), "none"
    if how.startswith("R6-c09"):
        return "eachitem", ",".join(name for name, _ in c["items"]), period
    raise r.DraftError(f"{line['id']}: cannot read the builder {how!r}")


def _turn(question: str, reply: str, c: dict) -> dict:
    if reply.startswith("SQL"):
        builder, arg, period = _earlier_builder(reply, c)
        return {"question": question, "reply": None, "builder": builder, "args": {"arg": arg, "period": period}}
    return {"question": question, "reply": reply, "builder": None, "args": {}}


def _built(user: int, turn: dict) -> str:
    if turn["builder"]:
        return r.build_gold(r.Draft("x", j.PART, "-", "-", user, "ar", j._gold(turn["builder"], turn["args"],
                                                                                 turn["args"]["period"]), turn["question"]))
    return turn["reply"]


def _fill(user: int, turns: list[dict]) -> list[dict]:
    for turn in turns:
        turn["reply"] = _built(user, turn)
    return turns


def _line(source: dict, ident: str, kind: str, user: int, part: str) -> dict:
    """One normalised line from a her_lines / p_lines entry for the user `user`."""
    c = source["assumes"]
    earlier = [_turn(q, rep, c) for q, rep in source["earlier"]]
    base = {"id": ident, "base_id": source["id"], "kind": kind, "language": LANGUAGE[source["language"]], "user": user,
            "gender": gender_of(user).value, "question": source["user"]}  # fmt: skip
    if source["target_kind"] == "sql":
        builder, arg, period = _target_builder(source, earlier)
        line = {**base, "earlier": _fill(user, earlier), "builder": builder, "args": {"arg": arg}, "period": period}
        draft = r.Draft("x", j.PART, "-", "-", user, base["language"], j._gold(builder, line["args"], period), "")
        line |= {"expected": "SQL", "gold_sql": r.build_gold(draft)}
        return line
    return {**base, "earlier": _fill(user, earlier), **_sections(source["target"])}


# --- her lines ---


def import_her(source: Path) -> int:
    found = _load(source)
    new, pending = [], []
    for line in found:
        if line["id"] in HER_LEAVE:
            continue
        if line["id"] == HER_PENDING:
            pending.append(line)
            continue
        new.append(_line(line, "her-" + line["id"], "H her sentence", line["test_user"], "her"))
    PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return _replace("H her sentence", new)


# --- the p-lines ---


def _rows(user: int, name: str, period: str, kind: str) -> int:
    """How many receipts (a shop), lines (an item) or lines of a kind the user has in the period (as her_build counted)."""
    import datetime as dt  # noqa: PLC0415

    data = w.user_data(user)
    today = data.today
    first = today.replace(day=1)
    week = today - dt.timedelta(days=today.weekday())

    def back(months: int) -> dt.date:
        year, month = first.year, first.month - months
        while month <= 0:
            month, year = month + 12, year - 1
        return dt.date(year, month, 1)

    inside = {"none": lambda d: True, "tm": lambda d: first <= d <= today, "lm": lambda d: back(1) <= d < first,
              "tw": lambda d: week <= d <= today, "lw": lambda d: week - dt.timedelta(days=7) <= d < week,
              "yr": lambda d: dt.date(today.year, 1, 1) <= d <= today}[period]  # fmt: skip
    count = 0
    for receipt in data.user.receipts:
        if not inside(receipt.day):
            continue
        if kind == "shop":
            count += receipt.shop == name
        elif kind == "item":
            count += sum(line.item == name for line in receipt.lines)
        elif kind == "cat":
            count += sum(line.category == name for line in receipt.lines)
        else:  # a kind of items ("clothes")
            kinds = w.word_table_kinds()
            count += sum(name in kinds.get(line.item, ()) for line in receipt.lines)
    return count


def _needs(source: dict) -> list[tuple[str, str, str]]:
    c = source["assumes"]
    found = [(name, per, "item") for name, per in c.get("items", []) + c.get("rows0", [])]
    found += [(name, per, "shop") for name, per in c.get("shops", [])]
    found += [(name, per, "cat") for name, per in c.get("cat", [])]
    found += [(name, per, "kind") for name, per in c.get("kind", [])]
    return found


def _fits(user: int, source: dict) -> bool:
    data = w.user_data(user)
    for name, period, kind in _needs(source):
        if kind == "item" and name not in data.items:
            return False
        if kind == "shop" and name not in data.shops:
            return False
        if (kind == "item" and source["assumes"].get("rows0")
                and any(name == x for x, _ in source["assumes"]["rows0"])):  # an empty answer: no rows wanted
            if _rows(user, name, period, kind):
                return False
            continue
        if period != "none" and not _rows(user, name, period, kind):
            return False
    return True


def _accepted(source: dict, ident: str, user: int) -> tuple[dict | None, list[str]]:
    try:
        line = _line(source, ident, "Q p-line", user, "p")
    except (r.DraftError, w.DraftError, KeyError, ValueError) as exc:
        return None, [f"cannot build: {exc}"]
    history = [(t["question"], t["reply"]) for t in line["earlier"]]
    return line, off.problems(user, line["question"], history, j.target_text(line))


def import_p(source: Path) -> dict:
    found = _load(source)
    new, moved, out = [], {}, {}
    used: dict[int, int] = {}
    for src in found:
        ident = "pl-" + src["id"]
        user = src["test_user"]
        candidates = [user]
        if src["id"] in REPIN and not _fits(user, src):
            others = [u for u in TRAIN if u != user and gender_of(u) == gender_of(user) and _fits(u, src)]
            candidates = sorted(others, key=lambda u: used.get(u, 0)) + [user]  # else the pinned one stays
        elif src["id"] == "p07":
            candidates += [u for u in TRAIN if u != user and gender_of(u) == gender_of(user) and "Carrefour" in w.user_data(u).shops]
        chosen, why = None, []
        for candidate in candidates:
            line, problems = _accepted(src, ident, candidate)
            if line is not None and not problems:
                chosen = line
                break
            why = problems
        if chosen is None:
            out[src["id"]] = why
            continue
        if chosen["user"] != user:
            moved[src["id"]] = (user, chosen["user"])
        used[chosen["user"]] = used.get(chosen["user"], 0) + 1
        new.append(chosen)
    _replace("Q p-line", new)
    return {"lines": len(new), "moved": moved, "out": out}


# --- gap words ---


def _stored_rows(specs: set[str]) -> dict[str, list[dict]]:
    """The stored (pre-swap) rows of these specs: the batches stay as reviewed, the mix swaps shop names."""
    from research.dataset import brand_golds  # noqa: PLC0415

    found: dict[str, list[dict]] = {}
    for path in brand_golds.stored_files():
        with Path(path).open(encoding="utf-8") as handle:
            for text in handle:
                if not any(f'"{spec}"' in text for spec in specs):
                    continue
                row = json.loads(text)
                if row["labels"].get("spec") in specs:
                    found.setdefault(row["labels"]["spec"], []).append(row)
    return found


def _swap_word(question: str, old: str, new: str) -> str | None:
    """The question with its one `old` word or phrase written `new` (the source's capital kept); None if it is not
    found exactly once."""
    found = list(re.finditer(rf"(?<!\w){re.escape(old)}(?!\w)", question, re.IGNORECASE))
    if len(found) != 1:
        return None
    first = found[0]
    word = new[:1].upper() + new[1:] if first.group(0)[:1].isupper() and new[:1].isalpha() else new
    return question[:first.start()] + word + question[first.end():]


def _gap_problems(line: dict) -> list[str]:
    history: list[tuple[str, str]] = []
    for turn in line["earlier"]:
        problem = off.problems(line["user"], turn["question"], history, turn["reply"])
        if problem:
            return problem
        history.append((turn["question"], turn["reply"]))
    return off.problems(line["user"], line["question"], history, j.target_text(line))


def _likeness(source_question: str, row: dict) -> float:
    import difflib  # noqa: PLC0415

    from research.dataset.rerender import read_prompt  # noqa: PLC0415

    return difflib.SequenceMatcher(None, source_question.lower(), read_prompt(row["messages"][0]["content"]).question.lower()).ratio()


def _from_stored(source: dict, row: dict) -> dict | None:
    """The gap line made from its source's stored row (the shop names as stored), the same one-word substitution."""
    from research.dataset.rerender import read_prompt  # noqa: PLC0415

    parts = read_prompt(row["messages"][0]["content"])
    question = _swap_word(parts.question, source["word_replaced"], source["word_added"])
    if question is None or question == parts.question:
        return None
    return {"question": question, "earlier": [{"question": e.question, "reply": e.reply, "builder": None, "args": {}}
                                              for e in parts.history], **_sections(row["messages"][1]["content"])}


def import_gap(source: Path, add: bool = False) -> int:
    """The gap words (kind "G gap word"); `add`: the retry file after the matcher fix goes into the section as it is."""
    found, left, rebuilt = [], [], []
    for line in _load(source):
        text = " ".join([line["question"], line["target"], *(x for turn in line["earlier_turn"] for x in turn)])
        if any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) for word in GAP_REJECTED):
            left.append(line["id"])
            continue
        try:
            w.user_data(line["user"])
        except w.DraftError:  # a batch-5 user: this pipeline has no data to seed or name-check it with
            left.append(line["id"])
            continue
        if line["id"] in RETRY_SPELLING:
            old_word, new_word = RETRY_SPELLING[line["id"]]
            line = {**line, "question": _swap_word(line["question"], old_word, new_word) or line["question"],
                    "word_added": new_word}  # fmt: skip
        found.append(line)
    new = []
    for line in found:
        made = {"id": "gap-" + line["id"], "base_id": line["id"], "kind": "G gap word", "word_added": line.get("word_added"),
                "language": LANGUAGE[line["language"]], "user": line["user"], "gender": gender_of(line["user"]).value,
                "question": line["question"],
                "earlier": [{"question": q, "reply": reply, "builder": None, "args": {}} for q, reply in line["earlier_turn"]],
                **_sections(line["target"])}  # fmt: skip
        if _gap_problems(made):  # a made-up shop name the mix's swap gave its source: use the stored, unswapped row
            stored = [row for row in _stored_rows({line["source_spec"]}).get(line["source_spec"], [])
                      if row["labels"].get("user") == line["user"] and row["labels"].get("kind") != "answer"]
            again = None
            for row in sorted(stored, key=lambda row: -_likeness(line["source_question"], row)):  # its own row of the spec
                again = _from_stored(line, row)
                if again is not None:
                    break
            if again is not None:
                candidate = {**made, **again}
                if not _gap_problems(candidate):
                    made = candidate
                    rebuilt.append(line["id"])
        new.append(made)
    if left:
        print("left out (a rejected word, or the user is not a batch 1-4 user):", left)
    if rebuilt:
        print("rebuilt from the stored source row:", rebuilt)
    return _replace("G gap word", new, add)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--parked", "--her", "--p", "--gap", "--gap-retry"):
        mode.add_argument(flag, type=Path)
    args = parser.parse_args(argv)
    if args.parked:
        print(import_parked(args.parked), "parked lines")
    elif args.her:
        print(import_her(args.her), "her lines (h13a-2 waits in", PENDING_FILE, ")")
    elif args.p:
        print(json.dumps(import_p(args.p), ensure_ascii=False))
    elif args.gap_retry:
        print(import_gap(args.gap_retry, add=True), "gap words added (the retry after the matcher fix)")
    else:
        print(import_gap(args.gap), "gap words")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
