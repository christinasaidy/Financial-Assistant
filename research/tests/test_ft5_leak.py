"""The leak check: no fine-tune 5 test question is in the training or validation data (ft5_design.md, section 7).

Run by the lead only: it reads research/dataset/data, which the test sets' author must never open. It prints only
test-set questions (never a training line). Skipped when the dataset's data folder is not there.
"""

import pytest

from research.evaluation.ft5_leak import DATASET_DATA, leaks, training_questions
from research.evaluation.ft5_sets import question_texts


def test_no_test_question_is_in_the_training_data():
    if not DATASET_DATA.exists() or not any(DATASET_DATA.rglob("*.jsonl")):
        pytest.skip("No training data here (research/dataset/data)")
    training = training_questions()
    assert training, "No questions were found in the training files: the reader is out of date"
    found = leaks(question_texts(), training)
    assert not found, "Test questions found in training (rewrite them in the test set):\n" + "\n".join(found)
