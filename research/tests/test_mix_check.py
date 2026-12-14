"""The check before a training mix: shares of each kind after each kind of reply, and the laugh default."""

import json

from research.dataset import mix_check as m


def _messages(question, reply, earlier=()):
    history = ""
    if earlier:
        history = "\nEarlier in this chat:\n" + "".join(f"Question: {q}\nReply: {r}\n\n" for q, r in earlier)
    return [{"role": "user", "content": f"The user's categories: x\n{history}\nQuestion: {question}\nReply:"},
            {"role": "assistant", "content": reply}]  # fmt: skip


def _row(previous, now, question="q"):
    reply = {"QUERY": "SELECT 1", "TALK": "REPLY: ok", "ASK": "CLARIFY: which?", "REFUSE": "UNSUPPORTED"}[now]
    return m.Row(question, reply, previous)


def test_a_reply_is_read_as_its_kind():
    assert [m.kind_of(r) for r in ("SELECT 1", "REPLY: hi", "CLARIFY: aya?", "UNSUPPORTED")] == list(m.KINDS)


def test_a_row_knows_the_kind_of_the_reply_just_before_it():
    row = m.row_of_messages(_messages("w zawje?", "UNSUPPORTED", [("hi", "REPLY: hello"), ("kam?", "SELECT 1")]))
    assert (row.question, row.reply, row.previous) == ("w zawje?", "UNSUPPORTED", "QUERY")
    assert m.row_of_messages(_messages("hi", "REPLY: hello")).previous == m.FIRST


def test_rows_that_only_add_talk_after_talk_thin_the_refusals_after_talk():
    # base: after a talk reply, 9 talk and 1 refusal (10%); 10 more talk-after-talk rows make it 1 in 20 (5%)
    base = [_row("TALK", "TALK")] * 9 + [_row("TALK", "REFUSE")]
    added = [_row("TALK", "TALK")] * 10
    assert m.thinned(base, added) == [("TALK", "REFUSE", 0.1, 0.05)]


def test_rows_in_the_same_proportions_thin_nothing():
    base = [_row("TALK", "TALK")] * 9 + [_row("TALK", "REFUSE")]
    assert m.thinned(base, base) == []


def test_a_share_may_lose_a_tenth_of_itself_but_not_more():
    base = [_row("QUERY", "QUERY")] * 90 + [_row("QUERY", "ASK")] * 10  # ask-backs after a query: 10%
    assert m.thinned(base, [_row("QUERY", "QUERY")] * 10) == []  # 10 of 110 = 9.1%: within a tenth of 10%
    assert m.thinned(base, [_row("QUERY", "QUERY")] * 15) == [("QUERY", "ASK", 0.1, 10 / 115)]  # 8.7%: more


def test_a_laugh_to_a_line_without_one_is_found_and_a_laugh_back_is_not():
    rows = [m.Row("ana zeh2an ktir", "REPLY: Hahaha, ana hon!", "TALK"),
            m.Row("hahaha 3am bemzah", "REPLY: Hahahaha, Deal!", "TALK"),
            m.Row("t3ebet", "REPLY: Ya3tik el 3afye!", "TALK")]  # fmt: skip
    assert m.laugh_without_a_laugh(rows) == [rows[0]]


def test_the_report_fails_on_a_thinned_share_and_passes_without_one():
    base = [_row("TALK", "TALK")] * 9 + [_row("TALK", "REFUSE")]
    assert m.report(base, [_row("TALK", "TALK")] * 10)[1] is False
    assert m.report(base, base)[1] is True


def test_answer_step_rows_are_left_out_of_a_mix_file(tmp_path):
    answer = [{"role": "user", "content": "Write the answer to the user's question about their own receipts, using only "
               "the query result below.\nQuestion: kam?\nResult columns: total\nRow: 5\nAnswer:"},
              {"role": "assistant", "content": "5 marrat."}]  # fmt: skip
    path = tmp_path / "mix.jsonl"
    lines = [_messages("hi", "REPLY: hello"), answer, _messages("kam?", "SELECT 1", [("hi", "REPLY: hello")])]
    path.write_text("".join(json.dumps({"messages": x}) + "\n" for x in lines), encoding="utf-8")
    rows = m.rows_of_jsonl(path)
    assert [(r.question, r.previous) for r in rows] == [("hi", m.FIRST), ("kam?", "TALK")]
