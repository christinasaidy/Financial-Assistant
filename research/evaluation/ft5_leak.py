"""Does any fine-tune 5 test question appear in the training data? (the leak check, ft5_design.md section 7)

A test question leaks when, lower-cased with spaces squeezed and end punctuation dropped, it is a question of a
training or validation example (questions of 4 words or more; short follow-ups such as "w el tene?" or "w marti?"
are approved training lines too and cannot be kept out), or shares a run of 8 words with one.
The test set's author never opens the training data: the lead runs research/tests/test_ft5_leak.py.
"""

import json
import re
from collections.abc import Iterable
from pathlib import Path

DATASET_DATA = Path(__file__).resolve().parents[1] / "dataset" / "data"
SHORTEST = 4  # words: shorter questions are not checked
RUN = 8  # words in a shared run that counts as a leak
_QUESTION = re.compile(r"^Question: (.*)$", re.MULTILINE)


def normal(text: str) -> str:
    return " ".join(text.lower().split()).rstrip("?.! ")


def runs(text: str, size: int = RUN) -> set[tuple[str, ...]]:
    words = normal(text).split()
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def training_questions(root: Path = DATASET_DATA) -> list[str]:
    """Every question in every example's prompts, earlier chat turns included, in every .jsonl under root."""
    found = []
    for path in sorted(root.rglob("*.jsonl")):
        with path.open(encoding="utf-8") as lines:
            for line in lines:
                if not line.strip():
                    continue
                row = json.loads(line)
                for message in row.get("messages", ()):
                    if message.get("role") in ("user", "system"):
                        found += _QUESTION.findall(message.get("content", ""))
    return found


def leaks(test_questions: Iterable[str], training: Iterable[str]) -> list[str]:
    """The test questions that appear in training, each with why."""
    seen = set()
    seen_runs: set[tuple[str, ...]] = set()
    for question in training:
        seen.add(normal(question))
        seen_runs |= runs(question)
    found = []
    for question in dict.fromkeys(test_questions):
        text = normal(question)
        if len(text.split()) < SHORTEST:
            continue
        if text in seen:
            found.append(f"in training: {question}")
        elif runs(question) & seen_runs:
            found.append(f"shares {RUN} words with a training question: {question}")
    return found
