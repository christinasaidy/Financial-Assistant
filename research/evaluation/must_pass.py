"""The ft14 must-pass list (plan step 4, "predictions"; her yes 2026-12-13): which test lines ft14 must get right,
written before training, and the verdict on a model's saved test results.

The list (data/ft14_must_pass.json) names each line by its set and id, in one of three parts:
- keep: ft13 got it right (ft12 wrong and ft13 fixed it, or one of her 12-10 points ft13 passed). A miss means ft14
  broke something; any miss fails the verdict.
- fix: ft13 got it wrong and an ft14 batch was built for it (the group in reports/ft14_checklist.md). These say
  whether the ft14 data worked.
- report: ft13 got it wrong and nothing in ft14 is aimed at it (G3, G6, APP, no group) or its expected answer is out
  of date (STALE, waits for her). Shown, never counted as a failure.

The parts come from the checklist's groups, not from ft13's results. `--check-ft13` scores ft13's saved runs with
today's keys: every keep line must pass and every fix line must fail, or the list is wrong.

Saved runs are scored again with the keys as they are now: her chat sets by replaying each saved reply through the app
on her account (read-only), the ft5 sets with her key fixes (ft5_rescore). Answer sentences are checked again from
the saved text: her answer set with the set file's checks as they are now, the ft5 answer set with her answer key
fixes (extra spellings of a fact). An answer the run could not get (a failed query, the model unreachable) stays
wrong.

    PYTHONPATH="backend;." backend/.venv/Scripts/python.exe -X utf8 -m research.evaluation.must_pass --check-ft13
    ... -m research.evaluation.must_pass --her-chats F --her-untested F --her-answers F --ft5 F [--model ft14]
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from research.evaluation.ft5_run import RESULTS_DIR, ExpectedFt5Model

LIST_FILE = Path(__file__).resolve().parent / "data" / "ft14_must_pass.json"
BLIND = Path(__file__).resolve().parents[3] / "fyp_blind"
SET_FILES = {"her_chats": BLIND / "her_chats_2026-12-07.json", "her_untested": BLIND / "her_untested_2026-12-11.json"}
ANSWER_SET_FILE = BLIND / "her_answers_2026-12-11.json"
PARTS = ("keep", "fix", "report")
LOST = "could not be reached"  # the app's message when the model server did not answer: no verdict, not a wrong reply
FT5_SETS = ("chats", "free", "names", "behaviours", "answers")
# ft13's runs of 12-12 (short prompt, after the column-scoring fix; PROGRESS 12-12)
FT13 = {"her_chats": RESULTS_DIR / "her-chats-20261212-092031-ft13-short.json",
        "her_untested": RESULTS_DIR / "her-chats-20261212-092310-ft13-short.json",
        "her_answers": RESULTS_DIR / "her-answers-her_answers_2026-12-11-ft13-short.json",
        "ft5": RESULTS_DIR / "ft5-20261212-093447-ft13.json"}  # fmt: skip


def load_list(path: Path = LIST_FILE) -> list[dict]:
    lines = json.loads(path.read_text(encoding="utf-8"))["lines"]
    keys = [(x["set"], x["id"]) for x in lines]
    if len(keys) != len(set(keys)):
        raise ValueError("a line is listed twice")
    if bad := [x for x in lines if x["part"] not in PARTS]:
        raise ValueError(f"unknown part: {bad[0]}")
    return lines


class ReplayModel(ExpectedFt5Model):
    """Gives each question the reply a model saved for it, so a saved run can be scored with today's keys."""

    sql_model = answer_model = "replay"

    def __init__(self, saved: dict[str, str | None]) -> None:
        super().__init__()
        self._saved = saved

    def add(self, key, question) -> None:
        self._answers[key] = self._saved.get(question.id) or "UNSUPPORTED"


def her_chat_verdicts(result_file: Path, set_file: Path) -> dict[str, bool | None]:
    """id -> right, the saved replies scored again on her account with the set's keys as they are now. A turn with no
    usable saved reply stays wrong; a turn the run lost because the model could not be reached has no verdict (None)."""
    from research.evaluation import her_chat_run  # noqa: PLC0415
    from research.evaluation.short_prompt import short_instructions  # noqa: PLC0415
    from research.evaluation.wiring import load_settings  # noqa: PLC0415

    lines = json.loads(result_file.read_text(encoding="utf-8"))["lines"]
    saved = {x["id"]: x["reply"] for x in lines}
    lost = {x["id"] for x in lines if LOST in (x.get("why") or "")}
    with short_instructions():
        found = her_chat_run.run(load_settings(), ReplayModel(saved), set_file)
    return {r["id"]: None if r["id"] in lost else (r["right"] and saved.get(r["id"]) is not None) for r in found}


def her_answer_verdicts(result_file: Path, set_file: Path = ANSWER_SET_FILE) -> dict[str, bool]:
    """id -> right: each saved answer checked again with the set's answer block as it is now."""
    from research.evaluation.her_answer_run import check  # noqa: PLC0415

    blocks = {f"H{t['n']:03d}": t.get("answer") or {} for t in json.loads(set_file.read_text(encoding="utf-8"))["turns"]}
    return {x["id"]: bool(x["answer"]) and not (x.get("why") or "").startswith("failed")
            and not check(blocks[x["id"]], x["answer"]) for x in json.loads(result_file.read_text(encoding="utf-8"))}


def answer_right_now(entry: dict, fixes: dict[str, dict[str, tuple[str, ...]]]) -> bool:
    """A saved ft5 answer with her answer key fixes: right if the only thing wrong was a fact whose added spelling
    the answer uses. With the numbers right first time the app made no second try, so the one answer is the final."""
    from research.evaluation.ft5_scoring import _fold  # noqa: PLC0415

    if entry["correct"]:
        return True
    extra = fixes.get(entry["id"], {})
    if not (extra and entry["numbers_first_try"] and entry["language_ok"] and not entry["wrong_gender"]):
        return False
    folded = _fold(entry["answers"][0])
    return all(any(_fold(o) in folded for o in extra.get(fact, ())) for fact in entry["missing"])


def ft5_verdicts(result_file: Path) -> dict[tuple[str, str], bool]:
    """(set, id) -> right with her key fixes, the answer set with her answer key fixes."""
    from research.evaluation.ft5_rescore import rescore  # noqa: PLC0415
    from research.evaluation.ft5_sets import load_answer_key_fixes, load_key_fixes  # noqa: PLC0415

    saved = json.loads(result_file.read_text(encoding="utf-8"))
    found = {(kind, entry["id"]): now for kind, rows in rescore(saved, load_key_fixes()).items()
             for _, entry, _, now in rows}  # fmt: skip
    answer_fixes = load_answer_key_fixes()
    found |= {("answers", x["id"]): answer_right_now(x, answer_fixes) for x in saved.get("answers", [])}
    return found


def verdicts(files: dict[str, Path]) -> dict[tuple[str, str], bool]:
    out: dict[tuple[str, str], bool] = {}
    for name in ("her_chats", "her_untested"):
        if name in files:
            out |= {(name, i): ok for i, ok in her_chat_verdicts(files[name], SET_FILES[name]).items()}
    if "her_answers" in files:
        out |= {("her_answers", i): ok for i, ok in her_answer_verdicts(files["her_answers"]).items()}
    if "ft5" in files:
        out |= ft5_verdicts(files["ft5"])
    return out


def judge(lines: list[dict], found: dict[tuple[str, str], bool]) -> dict[str, list[tuple[dict, bool | None]]]:
    """part -> [(line, right)]; None when the run has no verdict for the line."""
    out: dict[str, list] = {part: [] for part in PARTS}
    for line in lines:
        out[line["part"]].append((line, found.get((line["set"], line["id"]))))
    return out


def report(judged: dict, model: str) -> tuple[str, bool]:
    """The text, and the verdict: every keep line right (a missing verdict counts as a miss)."""
    text = [f"# ft14 must-pass list on {model}", ""]
    for part in PARTS:
        rows = judged[part]
        right = sum(ok is True for _, ok in rows)
        text += [f"## {part}: {right}/{len(rows)} right", ""]
        for line, ok in rows:
            mark = "✓" if ok else ("?" if ok is None else "✗")
            text.append(f"- {mark} {line['set']}:{line['id']} {line['question']!r} ({line['why']})")
        text.append("")
    missed = [line for line, ok in judged["keep"] if ok is not True]
    return "\n".join(text), not missed


def check_list_on_ft13(judged: dict) -> list[str]:
    """The list is right about ft13 only if ft13 passes every keep line and fails every fix and report line."""
    problems = [f"keep line wrong on ft13: {x['set']}:{x['id']}" for x, ok in judged["keep"] if ok is False]
    problems += [f"{part} line right on ft13: {x['set']}:{x['id']}" for part in ("fix", "report")
                 for x, ok in judged[part] if ok is True]  # fmt: skip
    problems += [f"no verdict on ft13 ({part}): {x['set']}:{x['id']}" for part in ("fix", "report")
                 for x, ok in judged[part] if ok is None]  # fmt: skip
    return problems


def unscored(judged: dict) -> list[str]:
    return [f"{x['set']}:{x['id']}" for part in PARTS for x, ok in judged[part] if ok is None]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check-ft13", action="store_true", help="score ft13's saved runs; the list must agree")
    for name in ("her-chats", "her-untested", "her-answers", "ft5"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument("--model", default="the run")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    lines = load_list()
    if args.check_ft13:
        files, model = FT13, "ft13 (12-12 runs, today's keys)"
    else:
        files = {k.replace("-", "_"): v for k, v in vars(args).items() if k.replace("_", "-") in
                 ("her-chats", "her-untested", "her-answers", "ft5") and v is not None}  # fmt: skip
        model = args.model
    judged = judge(lines, verdicts(files))
    text, passed = report(judged, model)
    print(text)
    print(dict(Counter(x["part"] for x in lines)))
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    if args.check_ft13:
        problems = check_list_on_ft13(judged)
        if lost := unscored(judged):
            print("\nNo verdict on ft13 (turn lost in the run, not counted either way):", ", ".join(lost))
        print("\nThe list agrees with ft13." if not problems else "\nThe list disagrees with ft13:\n" + "\n".join(problems))
        return 1 if problems else 0
    print("\nPASSED: every keep line right" if passed else "\nNOT PASSED: a keep line is wrong")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
