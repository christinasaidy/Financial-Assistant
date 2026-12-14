"""How many training rows share each test turn's situation (2026-12-11, the gate before the ft14 mix).

A count of lines per behaviour said nothing about where they sit: ft13 had 16 birthday lines, all as the first message
or after one exchange, and her test put one after five small-talk replies (1 such row in 22,702). This script places
every test turn in a situation and counts the training rows in the same one:

- the answer kind expected: SQL, REPLY, CLARIFY or UNSUPPORTED;
- for REPLY, the topic of the message (birthday, tired, insult, ...), from the families below;
- how many earlier exchanges the history holds (0, 1, 2-3, 4+);
- the kind of the reply just before (none, SQL, REPLY, CLARIFY, UNSUPPORTED);
- how many earlier replies already have the expected kind (0, 1, 2-3, 4+): the copying risk.

The topic families are labels for measuring, not rules the app follows: a message outside them is "other".

    backend/.venv/Scripts/python.exe -X utf8 -m research.evaluation.situation_coverage --train MIX.jsonl \
        --tests her_chats.json [more test files] [--min 20] [--out report.md]

The exit code is 1 when a test turn's situation has fewer than --min training rows (the gate).
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

TOPICS = {  # first match wins; lowercase Arabizi + English as she writes them
    "birthday": r"milad|milede|miled|birthday|bday",
    "tired": r"t3eb|ta3ban|tired|exhausted",
    "sad": r"\bcry\b|crying|z3lan|z3lane|ze3l|za3l|7azin|sad\b|depress|ma3sab",  # ze3l / za3l / 7azin: her spellings (12-13)
    "insult": r"ks ?emak|kos|fuck|stupid|7mar|7mara|ghabi|idiot|shut up|ekhres",
    "love": r"bhebak|bhebik|love you|hebak|i love",
    "thanks": r"merci|thank|thx|shukran|chokran|tislam|yislamo",
    "bye": r"\bbye\b|yalla bye|ciao|bshufak|good ?night|tisbah",
    "greeting": r"^(hi+|hello|hey|marhaba|kifak|kifik|kif l ?7al|sabe7|bonjour|ahla)\b",
    "identity": r"enta meen|inta meen|who are you|claude|chatgpt|gpt|shu ismak|are you (a )?bot",
    "abilities": r"shu fik|what can you|shu bta3mel|shu btaaref|help me",
    "joke": r"(ha){2,}|\blol\b|joke|nekte",
    "money_mood": r"ghala|ghale|ma3ash|broke|ma ma3e|faleset|masari kholset",
}
KINDS = ("SQL", "REPLY", "CLARIFY", "UNSUPPORTED")


def kind_of(text: str | None) -> str:
    t = (text or "").strip()
    if t.startswith("REPLY"):
        return "REPLY"
    if t.startswith("CLARIFY"):
        return "CLARIFY"
    if t.startswith("UNSUPPORTED"):
        return "UNSUPPORTED"
    return "SQL" if re.match(r"(?is)\s*(select|with)\b", t) else "OTHER"


def topic_of(question: str) -> str:
    q = question.lower().strip()
    for name, pattern in TOPICS.items():
        if re.search(pattern, q):
            return name
    return "other"


def bucket(n: int) -> str:
    return "0" if n == 0 else "1" if n == 1 else "2-3" if n <= 3 else "4+"


def situation(kind: str, question: str, earlier: list[str]) -> tuple[str, str, str, str, str]:
    """(kind, topic, history length, previous kind, earlier replies of the same kind)."""
    kinds = [kind_of(e) for e in earlier]
    topic = topic_of(question) if kind == "REPLY" else "-"
    return (kind, topic, bucket(len(earlier)), kinds[-1] if kinds else "none", bucket(sum(k == kind for k in kinds)))


def training_situations(path: Path) -> collections.Counter:
    """Every query/reply row of a training mix (answer-sentence rows are another task and are skipped)."""
    counts = collections.Counter()
    for line in path.open(encoding="utf-8"):
        row = json.loads(line)
        prompt, target = row["messages"][-2]["content"], row["messages"][-1]["content"]
        kind = kind_of(target)
        if kind == "OTHER":
            continue
        lines = prompt.split("\n")
        questions = [ln[len("Question: "):] for ln in lines if ln.startswith("Question: ")]
        earlier = [ln[len("Reply: "):].strip() for ln in lines if ln.startswith("Reply: ") and ln.strip() != "Reply:"]
        if not questions:
            continue
        counts[situation(kind, questions[-1], earlier)] += 1
    return counts


def accept_kind(accept: list[dict]) -> str:
    first = accept[0]
    if "sql" in first:
        return "SQL"
    for key, kind in (("reply", "REPLY"), ("clarify", "CLARIFY"), ("unsupported", "UNSUPPORTED")):
        if key in first:
            return kind
    return "OTHER"


def test_turns(path: Path):
    """(file, id, question, situation) for each turn of a her_chats-format file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    earlier: dict[object, list[str]] = {}
    for turn in data["turns"]:
        before = earlier.setdefault(turn["chat"], [])
        kind = accept_kind(turn["accept"])
        yield path.name, f"H{turn['n']:03d}", turn["question"], situation(kind, turn["question"], before[-6:])
        first = turn["accept"][0]
        before.append(turn.get("history_reply") or first.get("sql") or first.get("clarify") or "UNSUPPORTED")


def report(train: collections.Counter, tests: list[tuple], minimum: int) -> tuple[str, int]:
    thin = [(f, i, q, s, train[s]) for f, i, q, s in tests if train[s] < minimum]
    out = [f"# Situation coverage: {len(tests)} test turns, {len(thin)} with fewer than {minimum} training rows\n",
           "Situation = (expected kind, topic, earlier exchanges, previous reply kind, earlier replies of that kind)\n",
           "| File | Turn | Message | Situation | Training rows |", "|---|---|---|---|---|"]
    for f, i, q, s, n in sorted(thin, key=lambda x: x[4]):
        out.append(f"| {f} | {i} | {q[:60]} | {' / '.join(s)} | {n} |")
    out += ["", "## REPLY rows in training by topic and earlier small-talk replies", "",
            "| Topic | 0 | 1 | 2-3 | 4+ |", "|---|---|---|---|---|"]
    by = collections.defaultdict(collections.Counter)
    for s, n in train.items():
        if s[0] == "REPLY":
            by[s[1]][s[4]] += n
    for topic in sorted(by):
        out.append(f"| {topic} | " + " | ".join(str(by[topic][b]) for b in ("0", "1", "2-3", "4+")) + " |")
    return "\n".join(out) + "\n", len(thin)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--tests", type=Path, nargs="+", required=True)
    parser.add_argument("--min", type=int, default=20)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    train = training_situations(args.train)
    tests = [t for path in args.tests for t in test_turns(path)]
    text, thin = report(train, tests, args.min)
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    print(text if not args.out else f"{len(tests)} test turns, {thin} below {args.min} rows -> {args.out}")
    return 1 if thin else 0


if __name__ == "__main__":
    sys.exit(main())
