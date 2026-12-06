"""The leak check: no fine-tune 5 test question is in the training or validation data (ft5_design.md, section 7).

Run by the lead only: it reads research/dataset/data, which the test sets' author must never open. It prints only
test-set questions (never a training line). Skipped when the dataset's data folder is not there.
"""

import pytest

from research.evaluation.ft5_leak import DATASET_DATA, leaks, training_questions
from research.evaluation.ft5_sets import question_texts


@pytest.mark.skip(reason="her decision (2026-12-05, again 2026-12-06): test sentences are training lines too; only the tweets stay out")
def test_no_test_question_is_in_the_training_data():
    if not DATASET_DATA.exists() or not any(DATASET_DATA.rglob("*.jsonl")):
        pytest.skip("No training data here (research/dataset/data)")
    training = training_questions()
    assert training, "No questions were found in the training files: the reader is out of date"
    found = leaks(question_texts(), training)
    assert not found, "Test questions found in training (rewrite them in the test set):\n" + "\n".join(found)


def test_spelling_alone_does_not_hide_a_copy_but_other_words_do():
    from research.evaluation.ft5_leak import skeleton

    assert skeleton("ma fhemet, azdi el masrouf mesh el fwatir") == skeleton("Ma fhemet, azdi el masrouf msh el fwatir")
    assert skeleton("shu 3am jib 3adatan mn 3and X") == skeleton("shu aam jib aadatan mn 3and X")
    assert skeleton("kam mara rehet 3al saydaliye") == skeleton("kam marra rehet 3al saydaliye")
    assert skeleton("how much did i spend on 23 february") != skeleton("how much did i spend on 12 february")
    assert skeleton("how much did i spend at hibou last month") != skeleton("how much did i spend at o&c last month")
    assert skeleton("aday sarafet 3al sushi") != skeleton("adde sraft 3al shay")  # another item (builder, 2026-11-24)
    assert skeleton("aday sarafet hal shaher") == skeleton("adde sarafet hal shaher")


def test_the_training_mix_holds_no_test_question_but_for_spelling():
    from research.dataset.mix import PARAPHRASED_TEST_COPIES
    from research.evaluation.ft5_leak import near_copies, normal

    mix = DATASET_DATA / "mix"
    if not mix.exists() or not any(mix.glob("*.jsonl")):
        pytest.skip("No training mix here (research/dataset/data/mix)")
    training = training_questions(mix)
    found = near_copies(question_texts(), training)
    assert not found, "Test questions with a spelling-only copy in the mix:\n" + "\n".join(found)
    assert not PARAPHRASED_TEST_COPIES & {normal(q) for q in training}


def test_short_test_lines_that_are_in_training_word_for_word_are_listed():
    from research.evaluation.ft5_leak import short_copies

    training = ["w ekhte?", "W Khayye", "aday sarafet hal shaher 3al akel?"]
    tests = ["w ekhte?", "w khayye?", "w jarna?", "aday sarafet hal shaher 3al akel?", "w ekhte?"]
    # Under 4 words and the same but for case and end punctuation; the long one is the leak check's own job.
    assert short_copies(tests, training) == ["w ekhte?", "w khayye?"]


def test_a_run_reports_its_short_copied_turns_apart():
    from types import SimpleNamespace

    from research.evaluation.ft5_run import short_copy_line

    def report(identity, question, correct):
        return SimpleNamespace(question=SimpleNamespace(id=identity, question=question),
                               score=SimpleNamespace(correct=correct))  # fmt: skip

    found = {"chats": [report("C33.4", "w khayye?", True), report("C01.1", "how much did I spend this month?", True)],
             "names": [], "behaviours": [report("B09", "w ekhte?", False)]}  # fmt: skip
    line = short_copy_line(found, ["w khayye?", "w ekhte?"])
    assert line.endswith("1/2 right (C33.4, B09)")
    assert short_copy_line(found, ["something else entirely"]) is None
