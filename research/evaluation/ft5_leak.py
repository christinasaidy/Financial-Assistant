"""Does any fine-tune 5 test question appear in the training data? (the leak check, ft5_design.md section 7)

A test question leaks when, lower-cased with spaces squeezed and end punctuation dropped, it is a question of a
training or validation example (questions of 4 words or more; short follow-ups such as "w el tene?" or "w marti?"
are approved training lines too and cannot be kept out), or shares a run of 8 words with one. `near_copies` finds
the ones that differ only in spelling ("mesh" / "msh", "aday" / "adde", "3adatan" / "aadatan"), which the exact check
missed (pre-flight check, 2026-11-24); the mix drops those training lines (mix.without_test_copies).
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


_LETTER_DIGITS = re.compile(r"(?<=[a-z])[2357]|[2357](?=[a-z])")
_DIGIT_LETTERS = {"2": "", "3": "a", "5": "kh", "7": "h"}


def skeleton(text: str) -> str:
    """A question with its spelling taken out: Arabizi digits inside words read as letters (so "3adatan" =
    "aadatan"), doubled letters made single, then the vowels dropped except a word's first letter ("sushi" stays
    apart from "shay"); numbers on their own ("23 february") are kept."""
    text = re.sub(r"[^\w\s]", " ", normal(text))
    text = _LETTER_DIGITS.sub(lambda m: _DIGIT_LETTERS[m.group()], text)
    text = re.sub(r"(.)\1+", r"\1", text)
    return " ".join(word[0] + re.sub(r"[aeiouy]", "", word[1:]) for word in text.split())


def near_copies(test_questions: Iterable[str], training: Iterable[str]) -> list[str]:
    """The test questions (of 4 words or more) that a training question matches once spelling is taken out."""
    seen = {skeleton(q) for q in training}
    return [q for q in dict.fromkeys(test_questions) if len(normal(q).split()) >= SHORTEST and skeleton(q) in seen]


def short_copies(test_questions: Iterable[str], training: Iterable[str]) -> list[str]:
    """The test questions too short for the leak check (under 4 words) that are word for word in training ("w
    ekhte?", "w khayye?"). They are approved training lines and stay, so the tests that ask them prove little: a run
    scores them apart (found by fine-tune 5's failure analysis; scored apart since 2026-11-28)."""
    seen = {normal(q) for q in training}
    return [q for q in dict.fromkeys(test_questions) if len(normal(q).split()) < SHORTEST and normal(q) in seen]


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
