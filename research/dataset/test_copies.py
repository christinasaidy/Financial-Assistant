"""Which training lines copy a test question (the agreed rule, 2026-11-24: research/evaluation/ft5_leak's).

A line copies a test question when it is the same question or shares 8 words in a row with it (`leaks`), or is the
same once spelling is taken out (`near_copies` / `skeleton`). A different period, item or shop is NOT a copy: those
share a template, and dropping them loses good lines (the older difflib "near duplicate" test did). The test
questions: fine-tune 4's test set (build.test_questions) and fine-tune 5's sets (ft5_sets.question_texts).
"""

from research.dataset import build

__test__ = False  # a dataset module whose name starts with "test_": pytest must not collect test_texts() from it


def test_texts() -> tuple[str, ...]:
    from research.evaluation.ft5_sets import question_texts  # noqa: PLC0415

    return tuple(build.test_questions(None)) + tuple(question_texts())


def copies(question: str, tests: tuple[str, ...]) -> list[str]:
    """The test questions this line copies (empty: it may be trained on)."""
    from research.evaluation.ft5_leak import leaks, near_copies  # noqa: PLC0415

    return leaks(tests, [question]) + near_copies(tests, [question]) if tests else []
