"""Fine-tune 6: the judgement lines (her review of 2026-11-30; the writer's file drafts_reviewed.json, 135 lines).

What the model has to judge, not look up:
  A  an item the user never bought, asked as the user's own word (candles, jam, couscous...): ask back, never a query;
  B  a brand alone ("aday sarafet aal nutella"), a brand with an item, a misspelled brand (it filters on the listed
     one), and a brand the user does not have (ask back);
  C  a word too generic for the user's items ("orange juice" when they bought "juice"): ask back with the item offered;
  X  the contrast: queries the user's own word, a typo or a plural, or a near-twin of another item must still answer;
  H  her "hal2ad" sentences (one summary by category, one total, and the chat "tab el ablo?" after the total).
Every line's text is final: nothing here writes or changes a question or a sentence. A line the app refuses is left
out and listed (`--replay` prints them), never altered.

    python -m research.dataset.ft6_judgement --import SRC   # copy the final lines of SRC (drafts_reviewed.json) here
    python -m research.dataset.ft6_judgement --check        # every gold equals the builder's, no database
    python -m research.dataset.ft6_judgement --prepare      # every line through the app (seeds and removes users)
    python -m research.dataset.ft6_judgement --replay       # -> data/ft6/judgement_{train,validation}.jsonl

It uses ft6_requests' drafts, app run (`prepare`, one real run_question per line with the user's names, brands and the
app's checks) and examples, as the cards do. The earlier turn of a chat (a15, a16, a17, a22, h03) is a draft of its own
that is only prepared (never an example of its own, unless it is itself a line, as h02-1 is for h03); its reply is the
SQL, like every other chat.
"""

import argparse
import json
import re
import tempfile
from dataclasses import asdict
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_requests as r
from research.dataset import ft6_cards  # noqa: F401  (registers its builders: months2, totalusd)
from research.dataset import ft6_words as w
from research.dataset.ft6_offline import OFFLINE, offline_job
from research.dataset import templates as t
from research.dataset.genders import UnformedReply
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender

RAW_DIR = build.RAW_DIR / "ft6" / "judgement"
LINES_FILE = RAW_DIR / "lines.json"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
SPEC_PREFIX, CHAT_SPEC_PREFIX = "ft6-jd-", "ft6-ch-jd-"
PART = "jd"
KEEP = ("id", "base_id", "kind", "language", "user", "gender", "question", "expected", "earlier", "gold_sql", "clarify",
        "builder", "args", "period", "target", "offered", "brand")  # fmt: skip
# the writer's builder names (with the brand added to an item's) -> builders here
BUILDER_NAMES = {"b_item with brand added (b_brandtotal's brand condition)": "itembrand",
                 "b_times with brand added (b_brandtotal's brand condition)": "timesitembrand",
                 "b_last with brand added (b_brandtotal's brand condition)": "lastitembrand"}  # fmt: skip
r.PARTS = tuple(dict.fromkeys(r.PARTS + (PART,)))
r.PART_TITLES[PART] = "Judgement lines: not in the list, brands, too generic, contrasts, hal2ad"


# --- the builders the brand lines need (an item and its brand) ---


def _split(arg: str) -> tuple[str, str]:
    item, brand = arg.split("|", 1)
    return item, brand


def b_itembrand(a, p, s, d):
    item, brand = _split(a)
    return t.money("purchases", "line_total", w._item_filter(item, d), w._brand(brand), p)


def b_timesitembrand(a, p, s, d):
    item, brand = _split(a)
    return f"SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases{w._w(w._item_filter(item, d), w._brand(brand), p)}"


def b_lastitembrand(a, p, s, d):
    item, brand = _split(a)
    return f"SELECT MAX(receipt_date) AS last_time FROM purchases{w._w(w._item_filter(item, d), w._brand(brand))}"


def b_rawsql(a, p, s, d):
    """A gold written out in full by its writer (the parked lines, the gap words): the argument is the SQL itself."""
    return a


def b_receiptsbehind(a, p, s, d):
    """ "where did that number come from?": the receipts (or the lines of an item, or of a category) behind an earlier
    total, the same filter and period (talk_build's "receipts behind"); `a` is "shop:X", "item:X" or "cat:X"."""
    kind, name = a.split(":", 1)
    if kind == "item":
        return f"SELECT receipt_date, vendor, currency, line_total FROM purchases{w._w(w._item_filter(name, d), p)} ORDER BY receipt_date"
    if kind == "cat":
        return (f"SELECT receipt_date, vendor, currency, amount FROM category_spending"
                f"{w._w(f'category = {t.quoted(name)}', p)} ORDER BY receipt_date")  # fmt: skip
    return f"SELECT receipt_date, vendor, currency, total FROM receipts{w._w(w._shop(name, d), p)} ORDER BY receipt_date"


for _name, _builder in (("itembrand", b_itembrand), ("timesitembrand", b_timesitembrand),
                        ("lastitembrand", b_lastitembrand), ("rawsql", b_rawsql),
                        ("receiptsbehind", b_receiptsbehind)):  # fmt: skip
    r.BUILDERS[_name] = _builder
    w.BUILDERS[_name] = _builder
    r.WHAT[_name] = "the item {a} with its brand" if "brand" in _name else "{a}"


# --- the lines ---


def import_lines(source: Path) -> int:
    lines = json.loads(Path(source).read_text(encoding="utf-8"))["lines"]
    kept = [{k: line[k] for k in KEEP if k in line} for line in lines]
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    LINES_FILE.write_text(json.dumps(kept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(kept)


# her tkun / ykun lines (job 9, 2026-11-30: the writer's tkun_lines.json): the writer's builder -> the builder here
TKUN_BUILDERS = {"ft6_cards.b_months2": "months2", "shops": "shops", "bycat": "bycat", "receiptsby": "receiptsby"}
TKUN_USD = "(existing 'w bl dollar?' shape: SUM(total_usd), same filter as the earlier total)"
TKUN_KIND = "T tkun / ykun"


def import_tkun(source: Path) -> int:
    """Append her tkun / ykun lines (the built ones; the two the writer left unbuilt are not in `lines`)."""
    found = json.loads(Path(source).read_text(encoding="utf-8"))["lines"]
    kept = read_lines()
    kept = [line for line in kept if line["kind"] != TKUN_KIND]
    for line in found:
        builder = "totalusd" if line["builder"] == TKUN_USD else TKUN_BUILDERS[line["builder"]]
        kept.append({"id": line["id"], "base_id": line["line"], "kind": TKUN_KIND, "language": "ar", "user": line["user"],
                     "gender": line["gender"], "question": line["question"], "expected": line["expected"],
                     "earlier": line["earlier"], "gold_sql": line["gold_sql"], "builder": builder, "args": {},
                     "period": "tm" if builder == "totalusd" else "none"})  # fmt: skip
    LINES_FILE.write_text(json.dumps(kept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(found)


R5_KIND = "R5 brand never bought"
R5_KEEP = ("id", "base_id", "kind", "language", "user", "gender", "question", "expected", "earlier", "clarify")


def import_r5(source: Path) -> int:
    """Append (or replace) the R5 section (job 11, 2026-11-30: a brand the user never bought, asked back; three are chats
    that follow an approved brand line). To patch a line, edit it in lines.json and run --prepare and --replay again."""
    found = json.loads(Path(source).read_text(encoding="utf-8"))["lines"]
    kept = [line for line in read_lines() if line["kind"] != R5_KIND]
    kept += [{k: line[k] for k in R5_KEEP if k in line} for line in found]
    LINES_FILE.write_text(json.dumps(kept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(found)


def read_lines() -> list[dict]:
    return json.loads(LINES_FILE.read_text(encoding="utf-8"))


def _ident(text: str) -> str:
    return re.sub(r"\W", "_", text)


def _gold(builder: str, args: dict, period: str) -> str:
    """The draft's gold ("<builder>;<arg>;<period>") for a writer's builder and arguments."""
    name = BUILDER_NAMES.get(builder, builder)
    if "arg" in args:  # a section added with job 14: the argument is stored as it is
        if name not in r.BUILDERS:
            raise r.DraftError(f"unknown builder {builder!r}")
        if ";" in args["arg"]:
            raise r.DraftError(f"{builder}: ';' in the argument")
        arg = args["arg"]
    elif name in ("item", "times", "last", "pieces"):
        arg = args["item"]
    elif name in ("brandtotal", "brandtimes", "brandlast", "brandpieces", "brandtimesspent"):
        arg = args["brand"]
    elif name in ("itembrand", "timesitembrand", "lastitembrand"):
        arg = f"{args['item']}|{args['brand']}"
    elif name in ("bycat", "total", "totalusd", "months2", "shops", "receiptsby"):
        arg = ""
    else:
        raise r.DraftError(f"unknown builder {builder!r}")
    return f"{name};{arg};{period or 'none'}"


NEW_KINDS = ("P parked", "H her sentence", "Q p-line", "G gap word")  # the sections job 14 adds


def _label(line: dict) -> str:
    if line["kind"] in NEW_KINDS:
        return line["kind"]
    if line["expected"] == "CLARIFY":
        return "item the user never bought"  # r.history_labels: C1, as an item the user does not have
    return line["kind"]


def target_text(line: dict) -> str:
    """The reply the line teaches, as the training row holds it."""
    if line["expected"] == "SQL":
        return line["gold_sql"]
    if line["expected"] == "CLARIFY":
        return f"CLARIFY: {line['clarify']}"
    if line["expected"] == "REPLY":
        return f"REPLY: {line['reply']}"
    return "UNSUPPORTED"


def infer_period(sql: str) -> str:
    """The period key whose condition the SQL holds ("none" when it holds none): the label history.py reads."""
    for key, condition in w.PERIODS.items():
        if condition and condition in sql:
            return key
    return "none"


def _text_gold(reply: str) -> str:
    """A gold written out in full: "<form>;<text>" for a question back or a reply, rawsql for a query."""
    if reply.startswith("CLARIFY: "):
        return "clarify;" + reply[len("CLARIFY: "):]
    if reply.startswith("REPLY: "):
        return "reply;" + reply[len("REPLY: "):]
    if reply == "UNSUPPORTED":
        return "unsupported;"
    if ";" in reply:
        raise r.DraftError(f"';' in a query: {reply[:60]}")
    return f"rawsql;{reply};{infer_period(reply)}"


def _turn_gold(turn: dict) -> str:
    if turn.get("builder"):
        return _gold(turn["builder"], turn["args"], turn["args"].get("period", "none"))
    return _text_gold(turn["reply"])


def drafts(lines: list[dict] | None = None) -> tuple[list[r.Draft], dict[str, str]]:
    """Every draft (the lines, and the earlier turns of the chats) and the reviewed ids with their questions."""
    lines = read_lines() if lines is None else lines
    found: dict[str, r.Draft] = {}
    reviewed: dict[str, str] = {}
    by_ident = {_ident(line["id"]): line for line in lines}
    earlier_id: dict[tuple, str] = {}
    for line in lines:
        ident = _ident(line["id"])
        after = ""
        turns = line["earlier"]
        for number, turn in enumerate(turns):
            key = (line["user"], tuple((x["question"], x["reply"]) for x in turns[:number + 1]))
            if key in earlier_id:
                after = earlier_id[key]
                continue
            own = next((x for x in lines if x["user"] == line["user"] and x["question"] == turn["question"]
                        and x["earlier"] == turns[:number] and x is not line and target_text(x) == turn["reply"]), None)
            if own is not None:
                after = earlier_id[key] = _ident(own["id"])  # the earlier turn is itself one of the lines (h02-1 before h03)
                continue
            eid = _ident(line["base_id"]) + "e"
            while eid in found or eid in by_ident or eid in earlier_id.values():
                eid += "e"
            earlier_id[key] = eid
            found[eid] = r.Draft(eid, PART, "an earlier turn" + (f", after {after}" if after else ""), "-", line["user"],
                                 line["language"], _turn_gold(turn), turn["question"])  # fmt: skip
            after = eid
        shape = _label(line) + (f", after {after}" if after else "")
        if line["expected"] == "CLARIFY":
            gold = f"clarify;{line['clarify']}"
        elif line["expected"] == "REPLY":
            gold = f"reply;{line['reply']}"
        elif line["expected"] == "UNSUPPORTED":
            gold = "unsupported;"
        elif line.get("builder"):
            gold = _gold(line["builder"], line["args"], line["period"])
        else:
            gold = _text_gold(line["gold_sql"])
        found[ident] = r.Draft(ident, PART, shape, "-", line["user"], line["language"], gold, line["question"])
        reviewed[ident] = line["question"]
    order = {_ident(line["id"]): n for n, line in enumerate(lines)}
    ordered = sorted(found.values(), key=lambda d: (order.get(d.id, -1), d.id))  # earlier turns first in the file
    placed: list[r.Draft] = []
    done: set[str] = set()

    def place(draft: r.Draft) -> None:  # a follow-up after another draft must come after it, all the way back
        if draft.id in done:
            return
        if draft.after and draft.after in found:
            place(found[draft.after])
        done.add(draft.id)
        placed.append(draft)

    for draft in ordered:
        place(draft)
    return placed, reviewed


def check() -> dict:
    """Every gold the builders give equals the writer's text (no database): SQL by the user's own data, the question
    back by the user's gender form."""
    lines = read_lines()
    found, _ = drafts(lines)
    by_id = {d.id: d for d in found}
    differ = []
    for line in lines:
        draft = by_id[_ident(line["id"])]
        expected = target_text(line)
        try:
            built = r.build_gold(draft)
        except w.DraftError as exc:
            differ.append((line["id"], f"cannot build: {exc}"))
            continue
        if built != expected:
            differ.append((line["id"], built, expected))
        after, chain = draft.after, []
        while after:
            chain.append(by_id[after])
            after = by_id[after].after
        for earlier, turn in zip(reversed(chain), line["earlier"]):
            try:
                same = r.build_gold(earlier) == turn["reply"] and earlier.question == turn["question"]
            except w.DraftError as exc:
                same = False
            if not same:
                differ.append((line["id"], "earlier turn differs", turn["reply"]))
        if len(chain) != len(line["earlier"]):
            differ.append((line["id"], "earlier turns not all drafts", len(chain)))
    return {"lines": len(lines), "drafts": len(found), "differ": differ}


def _write_jobs(found: list[r.Draft], jobs: dict[str, dict], reviewed: dict[str, str]) -> list[dict]:
    ordered = [jobs[d.id] for d in found]
    JOBS_FILE.parent.mkdir(parents=True, exist_ok=True)
    JOBS_FILE.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in ordered), encoding="utf-8")
    REVIEWED.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return ordered


def _chain(found: list[r.Draft], draft: r.Draft) -> list[r.Draft]:
    """The turns this draft comes after, oldest first."""
    by_id = {d.id: d for d in found}
    chain, after = [], draft.after
    while after and after in by_id:
        chain.insert(0, by_id[after])
        after = by_id[after].after
    return chain


def _lenient(found: list[r.Draft], reviewed: dict[str, str]) -> dict[str, str]:
    """The drafts a run of the app may keep though the SQL returns no rows today (an empty answer is a real answer: her
    ruling of 2026-12-01 for the sections added in job 14 and their earlier turns): the checks must all pass."""
    new = {j_ident for j_ident, line in ((_ident(x["id"]), x) for x in read_lines()) if line["kind"] in NEW_KINDS}
    return {d.id: "no rows today" for d in found if d.id in new or d.id not in reviewed}


def prepare(upgrade: bool = False) -> list[dict]:
    """Every line through the app and the database. `upgrade`: only the drafts with no job yet or whose job was checked
    offline (and the turns they come after); every other job is kept as it is."""
    found, reviewed = drafts()
    lenient = _lenient(found, reviewed)
    if not upgrade:
        jobs = r.prepare(found, JOBS_FILE, chains=True, gendered=True, lenient=lenient)
        REVIEWED.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return jobs
    have = {j["id"]: j for j in r.read_jobs(JOBS_FILE)} if JOBS_FILE.exists() else {}
    need = {d.id for d in found if d.id not in have or have[d.id]["outcome"].get("checked") == OFFLINE}
    need |= {x.id for d in found if d.id in need for x in _chain(found, d)}
    with tempfile.TemporaryDirectory() as folder:
        new = {j["id"]: j for j in r.prepare([d for d in found if d.id in need], Path(folder) / "jobs.jsonl",
                                             chains=True, gendered=True, lenient=lenient)}  # fmt: skip
    return _write_jobs(found, {d.id: new.get(d.id) or have[d.id] for d in found}, reviewed)


def prepare_offline() -> list[dict]:
    """The drafts with no job yet, checked with the app's checks and no database (ft6_offline); jobs already there (from
    the database) are kept. Each new job says `"checked": "offline"`, and `prepare(upgrade=True)` replaces it."""
    found, reviewed = drafts()
    have = {j["id"]: j for j in r.read_jobs(JOBS_FILE)} if JOBS_FILE.exists() else {}
    jobs: dict[str, dict] = {}
    for draft in found:
        kept = have.get(draft.id)
        if kept is not None and kept["outcome"].get("checked") != OFFLINE and kept["question"] == draft.question:
            jobs[draft.id] = kept  # from the database: kept; an offline job is always checked again
            continue
        try:
            gold = r.build_gold(draft)
        except w.DraftError as exc:
            jobs[draft.id] = {**asdict(draft), "gold_reply": None, "names": None,
                              "today": w.user_data(draft.user).today.isoformat(),
                              "screen_found": r.screen_of(draft.question),
                              "outcome": {"passed": False, "problems": [str(exc)], "checked": OFFLINE}}  # fmt: skip
            continue
        chain = _chain(found, draft)
        bad = [x.id for x in chain if not jobs[x.id]["outcome"]["passed"]]
        history = [(x.question, jobs[x.id]["gold_reply"]) for x in chain if jobs[x.id]["gold_reply"]]
        job = offline_job(draft, gold, history)
        if bad:
            job["outcome"]["problems"].append(f"the earlier turn {bad[0]} did not pass")
            job["outcome"]["passed"] = False
        jobs[draft.id] = job
    return _write_jobs(found, jobs, reviewed)


def replay(out_dir: Path | None = None, keep_near_duplicates: bool = True) -> dict:
    """The lines the app accepted as examples. A line that did not pass, or breaks a check, is left out and listed. A
    line that only differs from a test question in one word ("near-duplicate", the rule every batch's replay has) is
    left out too unless `keep_near_duplicates`; a leak or a spelling copy of a test question never goes in."""
    jobs = {j["id"]: j for j in r.read_jobs(JOBS_FILE)}
    reviewed = json.loads(REVIEWED.read_text(encoding="utf-8"))
    by_id = {_ident(line["id"]): line for line in read_lines()}
    out, left = {"train": [], "validation": []}, []
    copied = w.test_copies(list(reviewed.values()))
    for ident, question in reviewed.items():
        job = jobs.get(ident)
        if job is None:
            left.append((ident, question, "not prepared"))
        elif not job["outcome"]["passed"]:
            left.append((ident, question, "the app refused it: " + "; ".join(job["outcome"]["problems"] or
                                                                              [str(job["outcome"])])))  # fmt: skip
        elif question in copied and not (keep_near_duplicates and all(
                why.startswith("near-duplicate") for why in copied[question])):
            left.append((ident, question, "a copy of a test question: " + "; ".join(copied[question])))
        else:
            try:
                (example,) = r.examples([job], {ident: question})
            except r.DraftError as exc:
                left.append((ident, question, str(exc)))
                continue
            labels = example["labels"]
            labels["part"] = "ft6_judgement"
            labels["spec"] = (labels["spec"].replace(r.CHAT_SPEC_PREFIX, CHAT_SPEC_PREFIX, 1)
                              .replace(r.SPEC_PREFIX, SPEC_PREFIX, 1))  # fmt: skip
            try:
                built = rerender(example)  # what the mix does to every row: a masculine reply with no approved woman's or neutral form is refused
            except (UnformedReply, UnreadablePrompt) as exc:
                left.append((ident, question, f"the mix would refuse it: {exc}"))
                continue
            line = by_id[ident]
            parts = read_prompt(built["messages"][0]["content"])
            want_gold = target_text(line)
            if (parts.question != line["question"] or built["messages"][1]["content"] != want_gold
                    or [(e.question, e.reply) for e in parts.history] != [(x["question"], x["reply"]) for x in line["earlier"]]):
                left.append((ident, question, "rerender would change it"))  # a normaliser must never touch her text
                continue
            out[labels["split"]].append(example)
    out_dir = out_dir or w.DATA_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"judgement_{split}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return {split: len(rows) for split, rows in out.items()} | {"left out": left}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--import", dest="source", type=Path)
    mode.add_argument("--import-tkun", dest="tkun", type=Path)
    mode.add_argument("--import-r5", dest="r5", type=Path)
    for flag in ("--check", "--prepare", "--prepare-offline", "--prepare-upgrade", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--drop-near-duplicates", action="store_true", help="with --replay (the default keeps them: her ruling of 2026-11-30)")
    args = parser.parse_args(argv)
    if args.source:
        print(import_lines(args.source), "lines ->", LINES_FILE)
    elif args.r5:
        print(import_r5(args.r5), "R5 lines added to", LINES_FILE)
    elif args.tkun:
        print(import_tkun(args.tkun), "tkun / ykun lines added to", LINES_FILE)
    elif args.check:
        report = check()
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 1 if report["differ"] else 0
    elif args.prepare or args.prepare_offline or args.prepare_upgrade:
        jobs = prepare_offline() if args.prepare_offline else prepare(upgrade=args.prepare_upgrade)
        failed = [j["id"] for j in jobs if not j["outcome"]["passed"]]
        print(len(jobs), "drafts;", len(failed), "not passed", failed)
    else:
        print(json.dumps(replay(keep_near_duplicates=not args.drop_near_duplicates), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
