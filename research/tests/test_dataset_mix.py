"""The training mix and its coverage check (approved by the user on 2026-11-15, after the research critique showed the
batch-2 mix had dropped batch 1's Arabizi). Do not change a threshold or an expected value to make a test pass."""

import json
from datetime import date

import pytest

from research.dataset.fixes import spelled

from app.domain.assistant.prompt import Gender, UserNames, build_prompt
from research.dataset import history, mix
from research.dataset.genders import PERIOD_QUESTIONS, UnformedReply
from research.dataset.rerender import rerender, without_batch5_lines


def example(question, template="T9", kind="sql", language="arabizi", period="none", answer="SELECT 1", **labels):
    return {"messages": [{"role": "user", "content": f"rules...\nQuestion: {question}"},
                         {"role": "assistant", "content": answer}],
            "labels": {"template": template, "kind": kind, "language": language, "period": period, **labels}}


def balanced():
    """A small set that meets every threshold."""
    rows = []
    for words in ("el shaher li ata3", "sarle", "la halla2", "bel miyye", "bala ma t2elle", "men nhar el tanayn",
                  "mbere7", "3adatan"):
        rows += [example(f"adde sarafet {words} {i}") for i in range(20)]
    for template in ("T1", "T6", "T7", "T16"):
        for period in ("this_month", "last_month", "yesterday"):
            rows += [example(f"{template} {period} {i}", template=template, period=period) for i in range(5)]
    per_100 = "SELECT vendor, ROUND(AVG(x / size_amount * 100), 2) FROM purchases WHERE size_unit IN ('g', 'ml') GROUP BY vendor"
    rows += [example(f"wen arkhas {i}", template="T13", answer=per_100) for i in range(6)]
    rows += [example(f"wen arkhas la kel 100 gram {i}", template="T13", answer=per_100) for i in range(4)]
    rows += [example(f"x {i}", template="C3", kind="clarify", answer="CLARIFY: shu?") for i in range(60)]
    rows += [example(f"y {i}", template="U2", kind="unsupported", answer="UNSUPPORTED") for i in range(40)]
    rows += [example(f"How much {i}", language="english", template="C3", kind="sql") for i in range(50)]
    return rows


def test_a_balanced_set_passes():
    assert mix.failures(mix.coverage(balanced())) == []


def test_too_few_clarifying_and_unsupported_questions_fail():
    rows = [r for r in balanced() if r["labels"]["kind"] != "clarify"]
    assert any(f.startswith("CLARIFY + UNSUPPORTED") for f in mix.failures(mix.coverage(rows)))


def test_an_expression_used_fewer_than_20_times_fails():  # the batch-2 mix had none of these
    rows = [r for r in balanced() if "sarle" not in r["messages"][0]["content"]]
    assert "sarle (so far): 0 < 20" in mix.failures(mix.coverage(rows))


def test_english_questions_do_not_count_for_an_expression():
    rows = [r for r in balanced() if "sarle" not in r["messages"][0]["content"]]
    rows += [example(f"sarle {i}", language="english") for i in range(25)]
    assert "sarle (so far): 0 < 20" in mix.failures(mix.coverage(rows))


def test_a_common_question_missing_a_common_period_fails():  # batch 2 had no Arabizi totals for this month
    rows = [r for r in balanced() if not (r["labels"]["template"] == "T1" and r["labels"]["period"] == "this_month")]
    assert "T1 (total) for this_month: 0 < 5" in mix.failures(mix.coverage(rows))


def test_per_100_comparisons_that_all_say_100_fail():  # batch 2: 75 of 75 said "100"
    rows = [r for r in balanced() if not r["messages"][0]["content"].split("Question: ")[1].startswith("wen arkhas ")
            or "100" in r["messages"][0]["content"]]
    assert any(f.startswith("per-100 comparisons that do not say 100") for f in mix.failures(mix.coverage(rows)))


def empty_batch5(data):
    """Batch 5's files, empty: its chats, part 5's words, the answers, part 2's small talk, part 3 (2026-11-20) and
    the corrections and part 4's new query kinds (2026-11-22)."""
    for split in ("train", "validation"):
        for name in (f"{split}.jsonl", f"words_{split}.jsonl", f"answers_{split}.jsonl", f"smalltalk_{split}.jsonl",
                     f"deciding_{split}.jsonl", f"corrections_{split}.jsonl", f"kinds_{split}.jsonl",
                     f"kinds_chats_{split}.jsonl", f"kinds_more_{split}.jsonl", f"months_{split}.jsonl",
                     f"shortcuts_{split}.jsonl", f"until_now_{split}.jsonl",
                     f"pharmacies_{split}.jsonl", f"chat_turns_{split}.jsonl",
                     f"lira_{split}.jsonl", f"reask_{split}.jsonl", f"how_often_{split}.jsonl", f"texting_{split}.jsonl", f"new_kinds_{split}.jsonl", f"new_kinds_unknown_{split}.jsonl",
                     f"chat_gaps_{split}.jsonl", f"named_years_{split}.jsonl", f"new_kinds_answers_{split}.jsonl",
                     f"chat_answers_{split}.jsonl", f"talk_{split}.jsonl", f"acks_{split}.jsonl",
                     f"no_period_{split}.jsonl", f"short_lists_{split}.jsonl",
                     f"rare_{split}.jsonl", f"chat_answers2_{split}.jsonl",
                     f"followups_{split}.jsonl", f"app_questions_{split}.jsonl"):
            (data / "batch5" / name).write_text("", encoding="utf-8")
        (data / "ft6").mkdir(parents=True, exist_ok=True)  # fine-tune 6's batches (2026-11-26)
        (data / "ft6" / f"words_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"chats_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"requests_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"visits_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"answers_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"talk_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"ra2em_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"repairs_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"chats2_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"kinds_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"cards_{split}.jsonl").write_text("", encoding="utf-8")
        (data / "ft6" / f"judgement_{split}.jsonl").write_text("", encoding="utf-8")  # the judgement lines (2026-11-30)
        (data / "ft6" / f"followups_{split}.jsonl").write_text("", encoding="utf-8")  # the follow-ups (2026-11-30)
        (data / "ft6" / f"cards_answers_{split}.jsonl").write_text("", encoding="utf-8")  # the cards' answers (2026-11-29)


_specs = iter(range(10**6))


def stored(row, user=1):
    """The row as batches 1-4 stored it, with a real prompt (no gender line, no batch-5 rule), its user and its own
    spec: what build_mix rebuilds since batch 5."""
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1]
    prompt = without_batch5_lines(build_prompt(question, UserNames(["x"], ["y"], ["Groceries"]), date(2026, 11, 3),
                                               gender=Gender.MAN))  # fmt: skip
    return {"messages": [{"role": "user", "content": prompt}, row["messages"][1]],
            "labels": {"spec": f"b4-{user}-{next(_specs)}", **row["labels"], "user": user}}


def test_the_mix_takes_every_batch_and_refuses_a_failing_one(tmp_path):
    """Changed with batch 5 (2026-11-18): the mix holds every line rebuilt with today's prompt (it used to hold the
    lines exactly as stored)."""
    data = tmp_path / "data"
    for folder in (data, data / "batch2", data / "batch3", data / "batch4", data / "batch5"):  # batch 5: 2026-11-19
        folder.mkdir(parents=True, exist_ok=True)
    empty_batch5(data)  # batch 5 empty here: these tests are about batches 1-4
    rows = [stored(r) for r in balanced() + batch4_balanced() + part5_balanced()]
    boundary = [r for r in rows if r["labels"]["kind"] in ("clarify", "unsupported")]  # batch 3 holds these
    rest = [r for r in rows if r not in boundary]
    sources = {data / "train.jsonl": rest[:100], data / "batch2" / "train.jsonl": rest[100:200],
               data / "batch2" / "extras_train.jsonl": rest[200:300], data / "batch3" / "train.jsonl": boundary,
               data / "batch4" / "train.jsonl": rest[300:]}
    for path, part in sources.items():
        path.write_text("".join(json.dumps(r) + "\n" for r in part), encoding="utf-8")
    for path in (data / "validation.jsonl", data / "batch2" / "validation.jsonl", data / "batch2" / "extras_validation.jsonl",
                 data / "batch3" / "validation.jsonl", data / "batch4" / "validation.jsonl"):
        path.write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    counts = mix.build_mix(data, data / "mix", swap_shops=False)  # the shop swap has its own tests (2026-11-22)
    # the same row five times is one row (audit_fixes.dropped_copies: an exact copy of a prompt and its gold goes once)
    assert counts["train"] == len(rows) and counts["validation"] == 1
    # Changed requirement (2026-11-28): the mix also writes the older batches' questions with the chats' spellings,
    # short forms and months (fixes.spelled -> chat_forms), so a line is its rebuilt form with that spread.
    assert sorted((data / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines()) == sorted(
        json.dumps(spelled(rerender(r)), ensure_ascii=False) for r in rows)
    (data / "batch3" / "train.jsonl").write_text("", encoding="utf-8")  # lose batch 3's clarify questions
    with pytest.raises(mix.CoverageError):
        mix.build_mix(data, data / "mix")


# --- batch 4's minimums (approved 2026-11-16): the user's spellings and the new kinds ---


def batch4_balanced():
    rows = []
    for words, n in (("jebet", 40), ("shtrit", 40), ("aal", 60), ("aa", 40), ("shefle", 30)):
        rows += [example(f"kam mara {words} x {i}") for i in range(n)]
    rows += [example(f"aday jebet x {i}", template="T15", answer="SELECT SUM(quantity)") for i in range(30)]
    rows += [example(f"bi aday jebet el x {i}", template="T12") for i in range(15)]
    rows += [example(f"aymta ekher mara {i}", template="B11", answer="SELECT MAX(receipt_date)") for i in range(30)]
    return rows


def test_batch4_minimums_pass_when_met():
    assert mix.batch4_failures(mix.coverage(batch4_balanced())) == []


@pytest.mark.parametrize(("dropped", "message"), [
    ("jebet", "jebet"), ("shtrit", "shtrit"), ("aal", "aal"), ("shefle", "shefle")])  # fmt: skip
def test_a_missing_spelling_fails(dropped, message):
    rows = [r for r in batch4_balanced() if f" {dropped} " not in mix._question(r)]
    assert any(message in f for f in mix.batch4_failures(mix.coverage(rows)))


def test_aday_as_a_count_needs_a_count_answer():  # "aday jebet X" answered with money does not count
    rows = [r for r in batch4_balanced() if r["labels"]["template"] != "T15"]
    rows += [example(f"aday jebet x {i}", template="T9", answer="SELECT SUM(line_total)") for i in range(30)]
    assert any("aday as a count" in f for f in mix.batch4_failures(mix.coverage(rows)))


def test_english_does_not_count_for_batch4_minimums():
    rows = [dict(r, labels={**r["labels"], "language": "english"}) for r in batch4_balanced()]
    assert len(mix.batch4_failures(mix.coverage(rows))) == 8


def test_each_batch4_minimum_is_exactly_its_approved_number():
    for name, (_, least, _, _) in mix.BATCH4_MINIMUMS.items():
        report = mix.coverage(batch4_balanced())
        report["batch4"][name] = least
        assert name not in " ".join(mix.batch4_failures(report)), name
        report["batch4"][name] = least - 1
        assert any(f.startswith(f"{name}:") for f in mix.batch4_failures(report)), name
    assert {n: m[1] for n, m in mix.BATCH4_MINIMUMS.items()} == {
        "jebet": 40, "shtrit": 40, "aal": 60, "aa": 40, "shefle": 30, "aday as a count": 30,
        "bi aday (the price)": 15, "the last time": 30}  # fmt: skip


def test_a_count_needs_both_the_count_template_and_a_count_answer():
    rows = [r for r in batch4_balanced() if r["labels"]["template"] not in ("T15", "B11")]
    wrong_answer = [example(f"aday jebet x {i}", template="T15", answer="SELECT SUM(line_total)") for i in range(30)]
    wrong_template = [example(f"aymta ekher mara {i}", template="T8", answer="SELECT MAX(receipt_date)")
                      for i in range(30)]  # fmt: skip
    found = mix.batch4_failures(mix.coverage(rows + wrong_answer + wrong_template))
    assert any("aday as a count" in f for f in found) and any("the last time" in f for f in found)


def test_the_mix_refuses_when_batch4_misses_a_minimum(tmp_path):
    data = tmp_path / "data"
    for folder in (data, data / "batch2", data / "batch3", data / "batch4", data / "batch5"):
        folder.mkdir(parents=True, exist_ok=True)
    empty_batch5(data)
    rows = [stored(r) for r in balanced()]
    for name in ("train.jsonl", "batch2/train.jsonl", "batch2/extras_train.jsonl", "batch4/train.jsonl",
                 "validation.jsonl", "batch2/validation.jsonl", "batch2/extras_validation.jsonl",
                 "batch3/validation.jsonl", "batch4/validation.jsonl"):
        (data / name).write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    (data / "batch3" / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    with pytest.raises(mix.CoverageError, match="jebet"):  # batch 3's thresholds pass, batch 4's do not
        mix.build_mix(data, data / "mix")


# --- batch 5 (2026-11-18): every line rebuilt with today's prompt ---


def write_batches(data, train_rows, validation_row):
    for folder in (data, data / "batch2", data / "batch3", data / "batch4", data / "batch5"):
        folder.mkdir(parents=True, exist_ok=True)
    empty_batch5(data)
    for source in mix.SOURCES:
        (data / source.format(split="train")).write_text("", encoding="utf-8")
        (data / source.format(split="validation")).write_text(json.dumps(validation_row) + "\n", encoding="utf-8")
    (data / "batch3" / "train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in train_rows), encoding="utf-8")


def test_the_mix_states_each_users_gender_and_gives_a_woman_her_form(tmp_path):
    data = tmp_path / "data"
    rows = [stored(r, user=3) for r in balanced() + batch4_balanced() + part5_balanced()]  # user 3 is a woman
    rows.append(stored(example("aday sarafet hal fatra?", template="C4", kind="clarify",
                               answer="CLARIFY: azdak mn emta la emta?"), user=3))  # fmt: skip
    write_batches(data, rows, rows[0])
    mix.build_mix(data, data / "mix")
    built = [json.loads(line) for line in (data / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all("\nThe user is a woman.\n" in r["messages"][0]["content"] for r in built)
    assert all(r["labels"]["gender"] == "woman" for r in built)
    answers = [r["messages"][1]["content"] for r in built]
    # Changed 2026-11-19: the period question rotates among her forms; a woman gets a woman's form, never a man's.
    assert any(a in {f.woman for f in PERIOD_QUESTIONS} for a in answers)
    assert not any(a in {f.man for f in PERIOD_QUESTIONS} for a in answers)


def test_the_mix_refuses_a_masculine_reply_with_no_approved_forms_and_writes_nothing(tmp_path):
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced()]
    rows.append(stored(example("shu?", template="C6", kind="clarify", answer="CLARIFY: shu baddak?")))
    write_batches(data, rows, rows[0])
    with pytest.raises(UnformedReply):
        mix.build_mix(data, data / "mix")
    assert not (data / "mix").exists()


def test_the_mix_puts_earlier_exchanges_in_front_so_that_70_percent_of_chats_ignore_them(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "INDEPENDENT_SHARE", 0.70)  # worked out at 70%; the builder aims at 68% since 2026-11-23
    data = tmp_path / "data"
    rows = [stored(r, user=46) for r in balanced() + batch4_balanced() + part5_balanced()]
    for n, r in enumerate(rows):
        r["labels"]["spec"] = f"b4-46-{n // 3}"  # three versions per question, as the batches write them
    follow_ups = [stored(example(f"w ekher shaher {n}?", kind="follow_up", language="english"), user=46)
                  for n in range(20)]  # fmt: skip
    for n, r in enumerate(follow_ups):
        r["labels"]["spec"] = f"b4-46-f{n}"
    write_batches(data, rows + follow_ups, rows[0])
    mix.build_mix(data, data / "mix")
    built = [json.loads(line) for line in (data / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    independent = [r for r in built if r["labels"].get("history_role") == "independent"]
    assert len(independent) == 47  # 20 follow-ups x 0.7 / 0.3
    assert all("Earlier in this chat:" in r["messages"][0]["content"] for r in independent)


# --- batch 5 part 1's minimums (decision 11, approved 2026-11-17, plus follow-up-looking topic changes) ---


def test_each_part1_minimum_is_exactly_its_approved_number():
    assert mix.PART1_MINIMUMS == {"topic changes": 300, "after a CLARIFY, UNSUPPORTED or REPLY": 150,
                                  "3 or more earlier exchanges": 150, "follow-ups after older turns": 150,
                                  "answered CLARIFYs": 100, "thanks or ma fhemet with history": 60,
                                  "follow-up-looking topic changes": 60}  # fmt: skip
    for name, least in mix.PART1_MINIMUMS.items():
        report = {n: 10**6 for n in mix.PART1_MINIMUMS}
        report[name] = least
        assert mix.part1_failures(report) == []
        report[name] = least - 1
        assert mix.part1_failures(report) == [f"{name}: {least - 1} < {least}"]


def test_the_part1_counts_read_the_chats():
    from app.domain.assistant.prompt import Exchange

    def chat(history, template="P1A", role="independent", kind="sql", **labels):
        prompt = build_prompt("q?", UserNames(["x"], ["y"], ["Groceries"]), date(2026, 11, 3), history,
                              gender=Gender.MAN)  # fmt: skip
        return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "SELECT 1"}],
                "labels": {"template": template, "kind": kind, "history": len(history), "history_role": role, **labels}}

    rows = [chat((Exchange("a?", "SELECT 1"),)),
            chat((Exchange("a?", "CLARIFY: shu?"), Exchange("b?", "SELECT 1"), Exchange("c?", "SELECT 2")),
                 template="P1B", role="dependent"),
            chat((Exchange("a?", "SELECT 1"), Exchange("b?", "SELECT 2")), template="P1D", role="dependent",
                 kind="reply", carried="accepted")]  # fmt: skip
    assert mix.part1_report(rows) == {"topic changes": 1, "after a CLARIFY, UNSUPPORTED or REPLY": 1,
                                      "3 or more earlier exchanges": 1, "follow-ups after older turns": 2,
                                      "answered CLARIFYs": 1, "thanks or ma fhemet with history": 1,
                                      "follow-up-looking topic changes": 1}  # fmt: skip


def test_the_mix_refuses_a_batch5_build_missing_a_part1_minimum(tmp_path, monkeypatch):
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced()]
    chat = stored(example("w kam mara?", template="P1A"))
    chat["labels"].update({"history": 1, "history_role": "independent", "spec": "b5-1-0"})
    write_batches(data, rows, rows[0])
    (data / "batch5" / "train.jsonl").write_text(json.dumps(chat) + "\n", encoding="utf-8")
    monkeypatch.setattr(mix, "add_history", lambda rows, split: (rows, {}))  # only the part-1 check is tested here
    with pytest.raises(mix.CoverageError, match="topic changes: 1 < 300"):
        mix.build_mix(data, data / "mix")
    assert not (data / "mix").exists()


# --- batch 5 part 5's words and the answers (approved 2026-11-20) ---


def part5_balanced():
    rows = [example(f"aday sarafet {w} mbereh x {i}") for i, w in enumerate(["abel", "abl", "2abel", "awalt"] * 5)]
    rows += [example(f"aya {w} sarafet fi aktar shi x {i}") for i, w in enumerate(["matra7", "matrah", "amekin"] * 5)]
    return rows


def test_each_part5_minimum_is_exactly_its_approved_number():
    assert {name: least for name, (_, least) in mix.PART5_MINIMUMS.items()} == {
        "the day before yesterday (abel, abl, 2abel, awalt mbereh)": 20, "place (matra7, matrah, amekin, matare7)": 15}
    assert mix.part5_failures(mix.coverage(part5_balanced())) == []
    for name, (pattern, least) in mix.PART5_MINIMUMS.items():
        report = mix.coverage(part5_balanced())
        report["part5"][name] = least - 1
        assert mix.part5_failures(report) == [f"{name}: {least - 1} < {least}"]


def test_a_part5_word_in_english_or_without_its_period_does_not_count():
    rows = [dict(r, labels={**r["labels"], "language": "english"}) for r in part5_balanced()]
    assert len(mix.part5_failures(mix.coverage(rows))) == 2
    assert mix.coverage([example("aday sarafet mbereh?")])["part5"] == dict.fromkeys(mix.PART5_MINIMUMS, 0)


def test_adey_and_adeysh_count_as_aday():
    rows = [example(f"{w} jebet x {i}", template="T15", answer="SELECT SUM(quantity)")
            for i, w in enumerate(["adey", "adeysh"] * 15)]  # fmt: skip
    assert mix.coverage(rows)["batch4"]["aday as a count"] == 30


def test_the_answers_join_the_mix_as_written_and_are_not_counted_as_questions(tmp_path):
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced() + part5_balanced()]
    write_batches(data, rows, rows[0])

    def answer(n: int) -> dict:  # each its own (an exact copy goes once: audit_fixes.dropped_copies)
        return {"messages": [{"role": "user", "content": f"You write the answer...\nQuestion: aday sarafet {n}?"},
                             {"role": "assistant", "content": "Sarafet $12.50 hal shaher."}],
                "labels": {"template": "ANSWER", "kind": "answer", "language": "arabizi", "user": 1, "split": "train"}}

    many = [answer(n) for n in range(2000)]  # would push CLARIFY + UNSUPPORTED far under 15% if counted among the questions
    (data / "batch5" / "answers_train.jsonl").write_text("".join(json.dumps(a) + "\n" for a in many), encoding="utf-8")
    counts = mix.build_mix(data, data / "mix")
    assert counts["train"] == len(rows) + 2000
    built = [json.loads(line) for line in (data / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sum(r in many for r in built) == 2000  # not rebuilt, no earlier exchanges


def test_part5_words_go_through_the_mix_like_any_question(tmp_path):
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced()]
    write_batches(data, rows, rows[0])
    with pytest.raises(mix.CoverageError, match="the day before yesterday"):
        mix.build_mix(data, data / "mix")
    words = [stored(r) for r in part5_balanced()]
    (data / "batch5" / "words_train.jsonl").write_text("".join(json.dumps(r) + "\n" for r in words), encoding="utf-8")
    mix.build_mix(data, data / "mix", swap_shops=False)  # the shop swap has its own tests (2026-11-22)
    built = (data / "mix" / "train.jsonl").read_text(encoding="utf-8")
    assert all(json.dumps(spelled(rerender(r)), ensure_ascii=False) in built for r in words)  # with the spread (2026-11-28)


def test_part2_small_talk_replaces_the_stored_small_talk(tmp_path):  # approved 2026-11-20
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced() + part5_balanced()]
    old = stored(example("kifak", template="R4", kind="reply", answer="REPLY: hahaha, fie se3dak b shi tene?"))
    write_batches(data, rows + [old], rows[0])
    new = stored(example("kifak", template="R4", kind="reply", answer="REPLY: Mnih, merci! bi shu se3dak?"))
    (data / "batch5" / "smalltalk_train.jsonl").write_text(json.dumps(new) + "\n", encoding="utf-8")
    counts = mix.build_mix(data, data / "mix")
    assert counts["train"] == len(rows) + 1
    built = (data / "mix" / "train.jsonl").read_text(encoding="utf-8")
    assert "Mnih, merci! bi shu se3dak?" in built and "hahaha" not in built


def _row(prompt: str) -> dict:
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "SELECT 1"}]}


def test_a_line_copying_a_test_question_but_for_spelling_is_dropped_even_in_an_earlier_turn():
    tests = ["ma fhemet, azdi el masrouf mesh el fwatir", "w el tene?"]
    kept = _row("Earlier in this chat:\nQuestion: aday sarafet hal shaher?\nReply: SELECT 1\nQuestion: w el tene?")
    first = _row("Question: Ma fhemet, azdi el masrouf msh el fwatir")
    earlier = _row("Earlier in this chat:\nQuestion: ma fhemet azdi el masrouf msh el fwatir\nReply: SELECT 1\n"
                   "Question: w hal shaher?")
    worded = _row("Question: Aya nhar sarafet fi aktar shi heda el shaher?")  # in PARAPHRASED_TEST_COPIES
    assert mix.without_test_copies([kept, first, earlier, worded], tests) == [kept]  # short follow-ups are kept


def _asked(question: str) -> dict:
    names = UserNames(["croissant"], ["Supermarché Rahme", "Spinneys"], ["Groceries"])
    prompt = build_prompt(question, names, date(2026, 11, 24), (), gender=Gender.NOT_GIVEN)
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "SELECT 1"}],
            "labels": {"kind": "sql", "user": 1}}


def test_most_accented_questions_lose_their_accents_and_the_lists_keep_the_printed_names():
    questions = [f"aday sarafet bi Supermarché Rahme {n}?" for n in range(200)]
    rows = [mix.without_accents(_asked(q)) for q in questions]
    dropped = [r for r in rows if r["labels"].get("unaccented")]
    assert 120 <= len(dropped) <= 160  # about 7 in 10
    for row in dropped:
        prompt = row["messages"][0]["content"]
        assert "Question: aday sarafet bi Supermarche Rahme" in prompt and '"Supermarché Rahme"' in prompt
    assert [mix.without_accents(_asked(q)) for q in questions] == rows  # the same pick every time
    plain = _asked("aday sarafet bi Spinneys?")
    assert mix.without_accents(plain) == plain


def test_a_t19_comparison_with_no_so_far_cue_is_dropped_and_a_cued_one_kept():
    uncued = mix.uncued_t19()
    assert len(uncued) == 20 and "how much did i spend this month compared to last month?" in uncued  # 21 lines, one asked twice
    row = _asked("How much did I spend this month compared to last month?")
    assert mix.is_uncued_t19({**row, "labels": {**row["labels"], "template": "T19"}}, uncued)
    assert not mix.is_uncued_t19({**row, "labels": {**row["labels"], "template": "T17"}}, uncued)
    cued = _asked("adde sarafet hal shaher la halla2 w nafs el ayyem mn el shaher li mara2?")
    assert not mix.is_uncued_t19({**cued, "labels": {**cued["labels"], "template": "T19"}}, uncued)
