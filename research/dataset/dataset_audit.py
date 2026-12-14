"""The full automated audit of a training mix (build-arabizi-dataset skill, §2), 2026-12-08.

    python -m research.dataset.dataset_audit [mix_dir] > report.json   # default: data/mix10_plain

Runs on every line (no sampling). These are automated checks only. Its "candidates" are leads for review, not proof
of an error: a similar pair is not a duplicate until read, and two targets for one question are a contradiction only
when the contexts are equivalent.

Checks:
- parse, the two roles, the labels every line has, and the output protocol of each step;
- exact duplicates (prompt and target);
- one input with different targets (the same prompt), and one final question with different actions;
- the split: questions and seed families in both train and validation;
- frequency by action, kind, template family, language, gender and history length;
- spellings almost always paired with one action or kind, while the action's overall share is much lower;
- answer sentences with numbers that are not in their prompt (the result rows, totals, question or dates);
- REPLY / CLARIFY targets with masculine forms for a woman, using the app's own word check.
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from research.dataset import build

ACTIONS = ("SQL", "CLARIFY", "REPLY", "UNSUPPORTED", "ANSWER")
_NUMBER = re.compile(r"(?<![A-Za-z0-9.,])\d[\d,]*(?:\.\d+)?(?![A-Za-z0-9])")  # standalone: not the 7 of "wa7de"
_WORD = re.compile(r"[a-z0-9']+")


def action_of(target: str, answer_step: bool) -> str:
    if answer_step:
        return "ANSWER"
    head = target.lstrip()
    if head.upper().startswith(("SELECT", "WITH")):
        return "SQL"
    for form in ("CLARIFY", "REPLY", "UNSUPPORTED"):
        if head.startswith(form):
            return form
    return "UNKNOWN"


def read(path: Path, split: str) -> list[dict]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        record = {"split": split, "line": number, "problems": []}
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            record["problems"].append(f"not JSON: {exc}")
            rows.append(record)
            continue
        messages, labels = data.get("messages") or [], data.get("labels") or {}
        roles = [m.get("role") for m in messages]
        if roles != ["user", "assistant"]:
            record["problems"].append(f"roles {roles}")
        prompt = messages[0]["content"] if messages else ""
        target = messages[-1]["content"].strip() if messages else ""
        questions = re.findall(r"^Question: (.*)$", prompt, re.M)
        answer_step = not prompt.startswith("You answer questions")
        record |= {"labels": labels, "prompt": prompt, "target": target, "answer_step": answer_step,
                   "question": questions[-1].strip() if questions else "", "history": len(questions) - 1,
                   "action": action_of(target, answer_step)}  # fmt: skip
        for field in ("template", "kind", "language", "spec"):
            if field not in labels:
                record["problems"].append(f"no label {field}")
        if not target:
            record["problems"].append("empty target")
        if record["action"] == "UNKNOWN":
            record["problems"].append("target is not SELECT/WITH, CLARIFY:, REPLY: or UNSUPPORTED")
        if record["action"] == "ANSWER" and target.upper().startswith(("SELECT", "CLARIFY:", "REPLY:")):
            record["problems"].append("answer step target is not an answer sentence")
        rows.append(record)
    return rows


def _norm(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(text)}


def _number_in(number: str, prompt_numbers: set[str]) -> bool:
    if number in prompt_numbers:
        return True
    try:
        value = float(number)
    except ValueError:
        return True
    for other in prompt_numbers:
        try:
            if abs(float(other) - value) < 0.006 or round(float(other), 2) == value or round(float(other)) == value:
                return True
        except ValueError:
            continue
    return False


def audit(rows: list[dict]) -> dict:
    report: dict = {"lines": len(rows), "by_split": Counter(r["split"] for r in rows)}
    report["parse_problems"] = [{"split": r["split"], "line": r["line"], "problems": r["problems"]}
                                for r in rows if r["problems"]][:200]  # fmt: skip
    ok = [r for r in rows if "prompt" in r]
    report["by_action"] = Counter(r["action"] for r in ok)
    report["by_language"] = Counter(r["labels"].get("language") for r in ok)
    report["by_gender"] = Counter(r["labels"].get("gender") for r in ok)
    report["by_history_length"] = Counter(min(r["history"], 6) for r in ok if not r["answer_step"])
    report["by_template"] = Counter(r["labels"].get("template") for r in ok).most_common(60)
    report["by_kind"] = Counter(r["labels"].get("kind") for r in ok).most_common(60)

    pairs = Counter((r["prompt"], r["target"]) for r in ok)
    report["exact_duplicates"] = sum(n - 1 for n in pairs.values() if n > 1)
    by_prompt = defaultdict(set)
    for r in ok:
        by_prompt[r["prompt"]].add(r["target"])
    report["same_prompt_different_target"] = [{"question": p.rsplit("Question: ", 1)[-1][:120], "targets": sorted(t)[:3]}
                                              for p, t in by_prompt.items() if len(t) > 1][:40]  # fmt: skip
    # one final question, no history, SQL step: which actions is it taught?
    actions = defaultdict(Counter)
    for r in ok:
        if not r["answer_step"] and r["history"] == 0 and r["question"]:
            actions[_norm(r["question"])][r["action"]] += 1
    report["question_with_several_actions"] = [{"question": q, "actions": dict(c)} for q, c in actions.items()
                                               if len(c) > 1][:80]  # fmt: skip

    train_q = {_norm(r["question"]) for r in ok if r["split"] == "train" and r["question"]}
    val_q = [r for r in ok if r["split"] == "validation" and r["question"]]
    leaked = [r["question"] for r in val_q if _norm(r["question"]) in train_q]
    report["validation_questions_also_in_train"] = {"count": len(leaked), "of": len(val_q), "examples": leaked[:30]}
    families = defaultdict(set)
    for r in ok:
        for key in ("first_spec", "spec", "job_id"):
            family = r["labels"].get(key)
            if family:
                families[(key, str(family).split("-")[0] if key == "spec" else family)].add(r["split"])
    report["seed_families_in_both_splits"] = Counter(key for (key, _), splits in families.items() if len(splits) > 1)

    # spellings paired almost only with one action or kind
    overall = Counter(r["action"] for r in ok if not r["answer_step"])
    total = sum(overall.values())
    word_action = defaultdict(Counter)
    for r in ok:
        if r["answer_step"]:
            continue
        for word in set(_WORD.findall(r["question"].lower())):
            word_action[word][r["action"]] += 1
    skewed = []
    for word, counts in word_action.items():
        n = sum(counts.values())
        if n < 15 or len(word) < 3:
            continue
        action, top = counts.most_common(1)[0]
        if action != "SQL" and top / n >= 0.9 and overall[action] / total < 0.2:
            skewed.append({"word": word, "lines": n, "action": action, "share": round(top / n, 2)})
    report["spellings_skewed_to_one_action"] = sorted(skewed, key=lambda s: -s["lines"])[:60]

    # answers stating numbers absent from their prompt
    invented = []
    for r in ok:
        if r["action"] != "ANSWER":
            continue
        prompt_numbers = _numbers(r["prompt"])
        missing = [n for n in _numbers(r["target"]) if not _number_in(n, prompt_numbers)]
        if missing:
            invented.append({"spec": r["labels"].get("spec"), "question": r["question"][:90], "numbers": missing[:5],
                             "answer": r["target"][:160]})  # fmt: skip
    report["answers_with_numbers_not_in_prompt"] = {"count": len(invented), "examples": invented[:40]}

    from app.domain.assistant import reply_checks
    from app.infrastructure.sql.query_rules import load_reply_forms

    forms = load_reply_forms()
    masc = []
    for r in ok:
        if r["action"] in ("REPLY", "CLARIFY") and r["labels"].get("gender") == "woman":
            words = reply_checks.masculine_words(r["target"].split(":", 1)[-1], forms)
            if words:
                masc.append({"spec": r["labels"].get("spec"), "target": r["target"][:120], "words": words})
    report["masculine_forms_to_a_woman"] = {"count": len(masc), "examples": masc[:20]}
    return report


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    mix = Path(args[0]) if args else build.DATA_DIR / "mix10_plain"
    rows = [*read(mix / "train.jsonl", "train"), *read(mix / "validation.jsonl", "validation")]
    print(json.dumps(audit(rows), ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
