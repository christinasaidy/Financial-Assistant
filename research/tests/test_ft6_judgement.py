"""Fine-tune 6's judgement lines (research/dataset/ft6_judgement.py, 2026-11-30): her 135 reviewed lines, text final.
The lines are checked against the stored lines and jobs (the app's own run of each, made by --prepare); a line that
differs from a test question in one word only is left out and listed, never changed."""

import json
from collections import Counter

import pytest

from research.dataset import ft6_judgement as j
from research.dataset import ft6_words as w
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of

SECTIONS = {"A not in the list": 51, "B brand alone": 12, "B brand plus item": 8, "B brand not in the list": 4,
            "C too generic": 19, "X own Arabizi word": 18, "X typo or plural": 9, "X beside a near-twin": 8,
            "H her hal2ad sentence": 6, "T tkun / ykun": 10, "R5 brand never bought": 24}  # fmt: skip
# Her ruling of 2026-11-30: no reviewed line is dropped. The 19 lines that only differ from a fine-tune 5 test question in
# one word are in (the prespend still counts the leaks), and the 10 lines in a man's form with no approved woman's or
# neutral form are in too, since each is pinned to a man (rerender.reviewed_form never re-genders a reviewed line).
NEAR_DUPLICATES = {"a01_3", "a02", "a04_1", "a05_1", "a05_3", "a11", "a12_1", "c10_2", "x01_3", "x06_2", "x06_3", "x12",
                   "x13", "x18", "x19", "x24", "r5_04", "r5_05", "r5_19"}  # fmt: skip
NO_FORMS = {"a25", "c01", "c03_2", "c03_3", "c03_4", "c10_1", "c10_3", "c10_4", "c11_1", "c11_2"}


def test_the_lines_are_her_135_10_tkun_and_24_r5_and_c13_c14_are_absent():
    lines = j.read_lines()
    assert len(lines) == 169 and len({line["id"] for line in lines}) == 169
    assert not [line["id"] for line in lines if line["id"].startswith(("c13", "c14"))]
    assert Counter(line["kind"] for line in lines) == SECTIONS
    assert Counter(line["expected"] for line in lines) == {"CLARIFY": 98, "SQL": 71}


def test_each_line_has_its_users_gender_and_a_training_or_validation_user():
    for line in j.read_lines():
        assert line["gender"] == gender_of(line["user"]).value, line["id"]
        assert 1 <= line["user"] <= 51, line["id"]


def test_every_gold_is_what_the_builders_and_the_gender_forms_give_and_no_text_is_changed():
    report = j.check()
    assert report["lines"] == 169 and report["differ"] == []


def test_the_brand_builders_write_the_brand_after_the_item():
    from research.dataset import ft6_requests as r

    sql = r.BUILDERS["itembrand"]("milk|almarai", w.PERIODS["yr"], "", w.user_data(18))
    assert "item_name = 'milk' AND brand = 'almarai' AND receipt_date >= date_trunc('year', CURRENT_DATE)" in sql


def test_the_earlier_turns_are_drafts_of_their_own_except_h02_1_which_is_a_line():
    found, reviewed = j.drafts()
    ids = {d.id for d in found}
    assert set(reviewed) == {j._ident(line["id"]) for line in j.read_lines()}
    assert {d.id for d in found if d.id not in reviewed} <= ids and len(found) - len(reviewed) == 5
    assert next(d for d in found if d.id == "h03").after == "h02_1"


@pytest.fixture(scope="module")
def replayed(tmp_path_factory):
    folder = tmp_path_factory.mktemp("judgement")
    if not j.JOBS_FILE.exists():
        pytest.skip("run --prepare first (it seeds users and removes them)")
    report = j.replay(folder)
    rows = [json.loads(line) for split in ("train", "validation")
            for line in (folder / f"judgement_{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    return report, rows


def test_every_line_is_an_example_and_none_is_changed(replayed):
    report, rows = replayed
    assert report["left out"] == [] and len(rows) == 169 and report["train"] == 169 and report["validation"] == 0


def test_a_reviewed_line_always_carries_its_own_users_gender_and_is_never_regendered():
    from research.dataset.genders import UnformedReply, reviewed_form
    from research.dataset.users import Gender

    for line in j.read_lines():
        assert gender_of(line["user"]).value == line["gender"], line["id"]
        for sentence in [line.get("clarify") and f"CLARIFY: {line['clarify']}", *(t["reply"] for t in line["earlier"])]:
            if sentence:
                assert reviewed_form(sentence, gender_of(line["user"])) == sentence, line["id"]  # its own gender: untouched
    man = "CLARIFY: ma edert le2e fatoura fiya 7aloum, 2asdak jebne?"
    assert reviewed_form(man, Gender.MAN) == man
    for other in (Gender.WOMAN, Gender.NOT_GIVEN):
        with pytest.raises(UnformedReply):
            reviewed_form(man, other)
    with pytest.raises(UnformedReply):
        reviewed_form("CLARIFY: ma edert le2e fatoura fiya 7aloum, 2asdik jebne?", Gender.MAN)
    assert reviewed_form("ma la2et fawatir bhal esem.", Gender.NOT_GIVEN) == "ma la2et fawatir bhal esem."


def test_an_example_has_the_lines_question_and_gold_to_the_character(replayed):
    _, rows = replayed
    lines = {j.SPEC_PREFIX + j._ident(x["id"]): x for x in j.read_lines()}
    lines |= {j.CHAT_SPEC_PREFIX + j._ident(x["id"]): x for x in j.read_lines()}
    for row in rows:
        line = lines[row["labels"]["spec"]]
        parts = read_prompt(row["messages"][0]["content"])
        assert parts.question == line["question"]
        assert row["messages"][1]["content"] == (line["gold_sql"] if line["expected"] == "SQL"
                                                  else f"CLARIFY: {line['clarify']}")
        assert row["labels"]["user"] == line["user"] and row["labels"]["part"] == "ft6_judgement"
        assert [(e.question, e.reply) for e in parts.history] == [(t["question"], t["reply"]) for t in line["earlier"]]


def test_the_chat_h03_has_h02_1_as_its_earlier_turn_with_the_sql_as_the_reply(replayed):
    _, rows = replayed
    row = next(r for r in rows if r["labels"]["spec"].endswith("h03"))
    parts = read_prompt(row["messages"][0]["content"])
    assert [e.question for e in parts.history] == ["maaoul halaed saraft heda shaher?"]
    assert parts.history[0].reply.startswith("SELECT currency, SUM(total)")
    assert row["messages"][1]["content"].startswith("SELECT currency, SUM(total)")
