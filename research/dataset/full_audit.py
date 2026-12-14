"""The full audit of the training mix (her request, 2026-12-09): every record checked automatically, then reviewed
semantically in batches, with a persistent ledger. The dataset is never modified here.

    python -m research.dataset.full_audit --prepare   # inventory, hashes, automated checks, batch files, ledger
    python -m research.dataset.full_audit --collect   # read the reviewers' batch outputs into the ledger
    python -m research.dataset.full_audit --status    # what is done and what is next

Outputs (local, never committed): reports/full_audit/
  inventory.json        files, counts, md5s, splits, conversations, test sets
  auto_findings.jsonl   automated findings over all records
  batches/b###.md       review units: one per record, with its whole visible context (the name lists are replaced
                        by a check of the names the record uses; nothing else is cut)
  reviews/b###.txt      one line per record from the reviewer: "<rid> OK" or "<rid> FINDING"
  reviews/b###.jsonl    the reviewer's findings
  ledger.json           dataset md5s, every record's status, batches done / pending, the next batch
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MIX = ROOT / "research/dataset/data/mix11"
OUT = ROOT / "reports/full_audit"
BATCH_CHARS = 150_000  # about 40k tokens of records per reviewer
RENDER_FROM = "b019"  # 2026-12-09: the name check grew; b001-b018 were already handed to reviewers
SPLITS = ("train", "validation")
NAME_LINE = re.compile(r"^The user's (items|brands|vendors|categories): (.*)$", re.M)


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_records() -> list[dict]:
    records = []
    for split in SPLITS:
        with (MIX / f"{split}.jsonl").open(encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                row = json.loads(line)
                records.append({"rid": f"{split[0]}{number:05d}", "split": split, "line": number, "row": row})
    return records


def names_of(prompt: str) -> dict[str, list[str]]:
    return {kind: re.findall(r'"((?:[^"\\]|\\.)*)"', text) for kind, text in NAME_LINE.findall(prompt)}


def visible(prompt: str) -> str:
    """The record's prompt after its rules, without the name lists."""
    if prompt.startswith("You answer"):
        prompt = prompt[prompt.index("\nToday: ") + 1:]
    elif "\nToday: " in prompt:
        prompt = prompt[prompt.index("\nToday: ") + 1:]
    return NAME_LINE.sub(lambda m: f"(the user's {m.group(1)}: {len(names_of(m.group(0)).get(m.group(1), []))} names)",
                         prompt).rstrip()


_COMPARED = re.compile(r"\b(item_name|vendor|category|brand)\s*(?:=|<>|!=|(?:NOT\s+)?I?LIKE)\s*'((?:[^']|'')*)'", re.I)
_IN_LIST = re.compile(r"\b(item_name|vendor|category|brand)\s+(?:NOT\s+)?IN\s*\(([^()]*)\)", re.I)


def literals(sql: str) -> list[str]:
    """The values the query compares a name column with (not intervals, units or labels)."""
    found = [value for _, value in _COMPARED.findall(sql)]
    for _, inside in _IN_LIST.findall(sql):
        found += re.findall(r"'((?:[^']|'')*)'", inside)
    return found


def name_check(prompt: str, target: str) -> list[str]:
    """Which of the user's names the record uses: the target's quoted values, and names found in the questions."""
    names = names_of(prompt)
    if not names:
        return []
    every = defaultdict(list)  # a name can be in several lists ("wooden bakery" a brand and a vendor)
    for kind, ns in names.items():
        for n in ns:
            every[n.lower()].append(kind)
    every = {n: " and ".join(kinds) for n, kinds in every.items()}
    notes = []
    if target.startswith(("SELECT", "WITH")):
        for value in dict.fromkeys(literals(target)):
            v = value.replace("''", "'").lower()
            bare = v.strip("%")
            if v in every:
                notes.append(f"'{value}' is one of the user's {every[v]}")
            elif "%" in v and any(bare in n for n in every):
                hits = [n for n in every if bare in n][:4]
                notes.append(f"'{value}' matches the user's {', '.join(hits)}")
            else:
                notes.append(f"'{value}' is NOT in the user's lists")
    asked = " ".join(re.findall(r"^Question: (.*)$", prompt, re.M)).lower()
    found = [n for n in every if len(n) >= 4 and re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", asked)]
    if found:
        notes.append("names in the questions: " + ", ".join(sorted(found)[:12]))
    # a short form of a name ("malak" for "Malak el Tawouk", "wooden" for "Wooden Bakery"): the reviewer cannot see
    # the lists, so say which names a question word starts
    starts = sorted({n for word in set(re.findall(r"[a-z0-9&'é]{4,}", asked)) for n in every
                     if n != word and n.startswith(word + " ")})
    if starts:
        notes.append("question words that begin a name: " + ", ".join(starts[:10]))
    if not target.startswith(("SELECT", "WITH")):  # the names an ask-back, answer or reply mentions
        said = target.lower()
        named = sorted(n for n in every if len(n) >= 3 and re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", said))
        if named:
            notes.append("names in the target: " + ", ".join(f"{n} ({every[n]})" for n in named[:12]))
    return notes


def action(target: str) -> str:
    if target.startswith(("SELECT", "WITH")):
        return "SQL"
    head = target.split(":", 1)[0]
    return head if head in ("CLARIFY", "UNSUPPORTED", "REPLY") else "ANSWER"


def step(row: dict) -> str:
    return "query" if row["messages"][0]["content"].startswith("You answer") else "answer"


def unit(record: dict) -> str:
    row = record["row"]
    prompt, target = row["messages"][0]["content"], row["messages"][-1]["content"]
    labels = row["labels"]
    head = (f"### {record['rid']} | {step(row)} step | spec {labels.get('spec')} | user {labels.get('user')} | "
            f"{labels.get('language')} | kind {labels.get('kind')}")
    parts = [head, visible(prompt)]
    notes = name_check(prompt, target)
    if notes:
        parts.append("[name check] " + "; ".join(notes))
    parts.append("TARGET:\n" + target)
    return "\n".join(parts)


def family(record: dict) -> tuple:
    labels = record["row"]["labels"]
    return (step(record["row"]), str(labels.get("kind")), str(labels.get("template")), str(labels.get("spec")))


def normal(text: str) -> str:
    return re.sub(r"[^\w\s']", "", text.lower()).split().__str__()


def last_question(prompt: str) -> str:
    found = re.findall(r"^Question: (.*)$", prompt, re.M)
    return found[-1] if found else ""


def history_key(prompt: str) -> str:
    """Every earlier question, reply and result: the lines before the last question."""
    lines = re.findall(r"^(?:Question|Reply|Result): .*$", prompt, re.M)
    return "\n".join(lines[:-1])


def conversations(records: list[dict]) -> int:
    """Chats counted once: a record whose question and history are the history of another record is an earlier turn."""
    turns = {}
    for r in records:
        p = r["row"]["messages"][0]["content"]
        if step(r["row"]) != "query":
            continue
        qs = tuple(re.findall(r"^Question: (.*)$", p, re.M))
        turns.setdefault(r["split"], set()).add((r["row"]["labels"].get("user"), qs))
    total = 0
    for split, chats in turns.items():
        prefixes = {(u, qs[:i]) for u, qs in chats for i in range(1, len(qs))}
        total += sum(1 for c in chats if c not in prefixes)
    return total


def automated(records: list[dict]) -> list[dict]:
    """Checks over every record. Each finding names the record and the evidence."""
    from app.infrastructure.sql.sql_guard import SqlGlotGuard  # noqa: PLC0415

    guard = SqlGlotGuard()
    findings = []
    by_context = defaultdict(list)
    for r in records:
        row = r["row"]
        prompt, target = row["messages"][0]["content"], row["messages"][-1]["content"]
        if step(row) == "query":
            act = action(target)
            if act == "SQL":
                try:
                    guard.check(target)  # returns the accepted SQL, raises on a refusal
                except Exception as exc:  # noqa: BLE001 - every refusal is a finding
                    findings.append({"rid": r["rid"], "check": "sql guard", "detail": str(exc)[:300]})
                for note in name_check(prompt, target):
                    if "NOT in the user's lists" in note:
                        findings.append({"rid": r["rid"], "check": "name not in lists", "detail": note})
            elif act == "ANSWER":
                findings.append({"rid": r["rid"], "check": "query step with an answer-shaped target",
                                 "detail": target[:200]})
            key = (normal(last_question(prompt)), history_key(prompt), json.dumps(names_of(prompt), sort_keys=True),
                   prompt[prompt.index("\nToday: "):prompt.index("\n", prompt.index("\nToday: ") + 1)])
            by_context[key].append((r["rid"], act, target))
    for key, group in by_context.items():
        acts = {a for _, a, _ in group}
        targets = {t for _, _, t in group}
        if len(targets) > 1:
            findings.append({"rid": group[0][0], "check": "same question, history, names and date: different targets",
                             "detail": "; ".join(f"{rid}={a}" for rid, a, _ in group[:6]), "actions": sorted(acts)})
    return findings


def test_sets() -> dict:
    found = {}
    for path in sorted((ROOT / "research/evaluation").glob("**/*.json")):
        if "results" in path.parts:
            continue
        found[str(path.relative_to(ROOT))] = path.stat().st_size
    return found


def leakage(records: list[dict]) -> dict:
    """Training questions that are also questions of a test file (counted, never printed: B is tweets)."""
    train_questions = {normal(last_question(r["row"]["messages"][0]["content"])) for r in records if step(r["row"]) == "query"}
    out = {}
    for name in ("held_out.json", "held_out_b.json", "held_out_c.json", "held_out_d.json"):
        path = ROOT.parent / "fyp_blind" / name
        if not path.exists():
            out[name] = "not found"
            continue
        text = path.read_text(encoding="utf-8")
        qs = set(re.findall(r'"question"\s*:\s*"((?:[^"\\]|\\.)*)"', text))
        shared = sum(1 for q in qs if normal(json.loads(f'"{q}"')) in train_questions)
        out[name] = {"questions": len(qs), "also in training": shared}
    return out


def prepare() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "batches").mkdir(exist_ok=True)
    (OUT / "reviews").mkdir(exist_ok=True)
    records = read_records()
    hashes = {s: md5(MIX / f"{s}.jsonl") for s in SPLITS}
    inventory = {
        "dataset": str(MIX.relative_to(ROOT)), "md5": hashes,
        "records": Counter(r["split"] for r in records),
        "by_step": Counter(f"{r['split']} {step(r['row'])}" for r in records),
        "by_action": Counter(action(r["row"]["messages"][-1]["content"]) for r in records),
        "conversations (query step, earlier turns folded in)": conversations(records),
        "records with earlier turns": sum("Earlier in this chat" in r["row"]["messages"][0]["content"] for r in records),
        "test files (sizes)": test_sets(),
        "test questions also in training": leakage(records),
    }
    (OUT / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=1), encoding="utf-8")
    findings = automated(records)
    with (OUT / "auto_findings.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in findings)
    ordered = sorted(records, key=family)
    old_path = OUT / "ledger.json"
    old = json.loads(old_path.read_text(encoding="utf-8")) if old_path.exists() else None
    if old and old["dataset_md5"] == hashes:  # same dataset: keep each record's batch and review status
        by_batch = defaultdict(list)
        for r in ordered:
            by_batch[old["records"][r["rid"]]["batch"]].append((r, unit(r)))
        batches = [by_batch[name] for name in sorted(by_batch)]
    else:
        batches, current, size = [], [], 0
        for r in ordered:
            text = unit(r)
            if current and size + len(text) > BATCH_CHARS:
                batches.append(current)
                current, size = [], 0
            current.append((r, text))
            size += len(text) + 2
        batches.append(current)
        old = None
    ledger = {"dataset_md5": hashes, "batches": {}, "records": {}}
    for number, batch in enumerate(batches, 1):
        name = f"b{number:03d}"
        if old and name < RENDER_FROM:  # batches already handed to a reviewer keep the text they were given
            pass
        else:
            (OUT / "batches" / f"{name}.md").write_text(
            f"# {name}: {len(batch)} records\n\n" + "\n\n".join(t for _, t in batch) + "\n", encoding="utf-8")
        ledger["batches"][name] = old["batches"][name] if old else {"records": len(batch), "status": "pending"}
        for r, _ in batch:
            ledger["records"][r["rid"]] = {"spec": r["row"]["labels"].get("spec"), "batch": name, "auto": "done",
                                           "semantic": old["records"][r["rid"]]["semantic"] if old else "pending"}
    for x in findings:
        ledger["records"][x["rid"]].setdefault("auto_findings", []).append(x["check"])
    save(ledger)
    print(json.dumps({**inventory, "automated findings": Counter(x["check"] for x in findings),
                      "batches": len(batches)}, ensure_ascii=False, indent=1, default=str))


def save(ledger: dict) -> None:
    done = [b for b, v in ledger["batches"].items() if v["status"] == "done"]
    pending = [b for b, v in ledger["batches"].items() if v["status"] != "done"]
    ledger["summary"] = {"batches done": len(done), "batches pending": len(pending),
                         "records reviewed": sum(v["semantic"] != "pending" for v in ledger["records"].values()),
                         "records pending": sum(v["semantic"] == "pending" for v in ledger["records"].values()),
                         "next batch": pending[0] if pending else None}
    (OUT / "ledger.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=0), encoding="utf-8")


def collect() -> None:
    ledger = json.loads((OUT / "ledger.json").read_text(encoding="utf-8"))
    for name, batch in ledger["batches"].items():
        lines_path, findings_path = OUT / "reviews" / f"{name}.txt", OUT / "reviews" / f"{name}.jsonl"
        if not lines_path.exists():
            continue
        expected = {rid for rid, v in ledger["records"].items() if v["batch"] == name}
        seen = {}
        for line in lines_path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^([tv]\d{5})\s+(OK|FINDING)\b", line.strip())
            if m:
                seen[m.group(1)] = m.group(2)
        found = defaultdict(list)
        if findings_path.exists():
            for line in findings_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    x = json.loads(line)
                    found[x.get("rid")].append(x)
        missing = expected - set(seen)
        for rid in expected & set(seen):
            ledger["records"][rid]["semantic"] = "finding" if (seen[rid] == "FINDING" or found.get(rid)) else "ok"
        batch["status"] = "done" if not missing else f"incomplete: {len(missing)} records without a line"
        batch["findings"] = sum(len(v) for v in found.values())
    save(ledger)
    print(json.dumps(ledger["summary"], indent=1))
    bad = {b: v["status"] for b, v in ledger["batches"].items() if v["status"].startswith("incomplete")}
    if bad:
        print("incomplete:", bad)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--collect", "--status"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        prepare()
    elif args.collect:
        collect()
    else:
        print(json.dumps(json.loads((OUT / "ledger.json").read_text(encoding="utf-8"))["summary"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
