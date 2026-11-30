"""Fine-tune 6's follow-ups after a "not found" question (research/dataset/ft6_followups.py, 2026-11-30): her 51 lines,
text final, letter for letter. The mix refuses a masculine reply with no approved woman's or neutral form; those lines,
the ones the app's reply check refuses and the ones with no user are left out and listed, never changed."""

import json
from collections import Counter

import pytest

from research.dataset import ft6_followups as f
from research.dataset import item_names as I
from research.dataset.rerender import read_prompt
from research.dataset.users import GENDER_USERS, gender_of

K3_04 = {"k3-04-1", "k3-04-2", "k3-04-3"}  # pinned to user 27 (a man with one extra mouthwash receipt); prepared when the database is back
APP_REFUSED_BEFORE_THE_CLAIMS_CHECK_WAS_NARROWED = {"k1_04", "k1_08", "k1_09", "k1_10", "k3_09"}  # "sajalto" / "scanned" / "saved": the app's no-receipt-actions check
NO_FORMS = {"k1_07", "k2_04", "k2_07", "k2_08", "k3_01", "k4_01", "k4_04", "k4_06_1", "k4_06_2", "k4_06_3"}


def test_the_lines_are_her_51_with_their_kinds_and_genders():
    lines = f.read_lines()
    assert len(lines) == 51 and len({line["id"] for line in lines}) == 51
    assert Counter(line["kind"] for line in lines) == {"K1": 10, "K2": 15, "K3": 14, "K4": 12}
    for line in lines:
        assert line["target"].startswith(("REPLY: ", "CLARIFY: ")) and line["earlier_reply"].startswith("CLARIFY: ")
        if line["user"] is not None:
            assert gender_of(line["user"]).value == line["gender"], line["id"]
    assert not [line["id"] for line in lines if line["user"] is None]  # k3-04 is pinned to user 27 now
    assert K3_04 <= {line["id"] for line in lines if line["user"] == 27}


def test_k4_08_has_a_training_user_with_no_gender_and_no_baby_formula_which_is_not_held_out():
    line = next(x for x in f.read_lines() if x["id"] == "k4-08")
    assert "baby formula" not in I.HELD_OUT_ITEMS
    assert line["user"] in GENDER_USERS["train"] and gender_of(line["user"]).value == "not given"
    from research.dataset import ft6_words as w

    assert "baby formula" not in w.user_data(line["user"]).items


def test_the_deliberate_accent_form_is_kept_in_the_stored_line():
    line = next(x for x in f.read_lines() if x["id"] == "k3-04-1")
    assert line["earlier_reply"] == "CLARIFY: Ma la2aytesh listerine bi fawatirak, sajalto bi esem tene?"


@pytest.fixture(scope="module")
def replayed(tmp_path_factory):
    if not f.JOBS_FILE.exists():
        pytest.skip("run --prepare first (it seeds users and removes them)")
    folder = tmp_path_factory.mktemp("followups")
    report = f.replay(folder)
    rows = [json.loads(line) for split in ("train", "validation")
            for line in (folder / f"followups_{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    return report, rows


def test_every_line_is_an_example_or_listed_with_its_reason(replayed):
    report, rows = replayed
    left = {ident.replace("-", "_"): why for ident, _, why in report["left out"]}
    # her ruling of 2026-11-30: no reviewed line is dropped. The five the claims check refused are in since the check was
    # narrowed (rechecked offline: the full run through the app needs the database); the ten in a man's form are in since
    # each is pinned to a man; k3-04 waits for --prepare (user 27's mouthwash receipt makes its sentence true).
    # 2026-12-01: --prepare ran on the database; k3-04 is in with her own text ("kept: her text; the app's own wording
    # differs": the app writes "talaat ..."), so no line is left out
    assert not left, left
    assert len(rows) == 51 and report["train"] == 51 and report["validation"] == 0


def test_an_example_is_the_earlier_question_and_stored_reply_then_the_users_reply_and_the_target_to_the_character(replayed):
    _, rows = replayed
    lines = {f.CHAT_SPEC_PREFIX + f._ident(x["id"]): x for x in f.read_lines()}
    for row in rows:
        line = lines[row["labels"]["spec"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == line["user_reply"]
        assert [(e.question, e.reply) for e in parts.history] == [(line["earlier_question"], line["earlier_reply"])]
        assert row["messages"][1]["content"] == line["target"]
        assert row["labels"]["history_role"] == "dependent" and row["labels"]["part"] == "ft6_followups"


def test_no_stage_of_the_mix_rewrites_a_letter_for_letter_line():
    """The capital, the dropped accents, the double-letter spread and the fwatirak spread leave these lines alone
    (fixes.LETTER_FOR_LETTER), while the same row under another spec is rewritten by at least one of them."""
    from datetime import date

    from app.domain.assistant.prompt import UserNames, build_prompt
    from research.dataset import mix
    from research.dataset.fixes import LETTER_FOR_LETTER, spelled

    names = UserNames(["cinema ticket"], ["Cafe Younes"], ["Dining"])

    def row(spec: str, question: str) -> dict:
        prompt = build_prompt(question, names, date(2026, 11, 3), (), gender=gender_of(1))
        return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "CLARIFY: ok"}],
                "labels": {"kind": "clarify", "user": 1, "spec": spec, "template": "T1", "language": "arabizi"}}

    questions = [f"kam marra jebt cafe {n} el shaher?" for n in range(60)]
    for spec in ("ft6-jd-a02", "ft6-ch-jd-h03", "ft6-fu-k1_01", "ft6-ch-fu-k2_02"):
        assert spec.startswith(LETTER_FOR_LETTER)
        for q in questions:
            same = row(spec, q)
            assert spelled(mix.without_accents(mix.with_capital(same))) is same
    changed = [q for q in questions if spelled(mix.without_accents(mix.with_capital(row("ft6-b2-x", q)))) != row("ft6-b2-x", q)]
    assert changed  # the other lines are rewritten by one of the stages
