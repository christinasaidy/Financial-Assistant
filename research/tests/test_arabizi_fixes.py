"""The full audit's language fixes (research/dataset/arabizi_fixes.py; section B of
reports/full_audit/PROPOSED_CORRECTIONS.md). Do not change an expected value to make a test pass."""

import re

import pytest

from research.dataset import arabizi_fixes as a

# The gendered pairs of her rulings (2026-11-14 / 16 / 19 / 22, rulings_source.md): (a woman's word, a man's word)
GENDERED = {("def3a", "defe3"), ("sarfe", "saref"), ("mahwouse", "mahwous"), ("m2ademne", "m2admin"), ("zbounet", "zboun")}
B7_SQL = "SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'heated tobacco device'"


def _row(gender: str, final: str, earlier=(), gold="SELECT 1", answer_list=()) -> dict:
    lines = ["You answer questions", f"The user is a {gender}."]
    if earlier:
        lines.append("Earlier in this chat:")
        for question, reply in earlier:
            lines += [f"Question: {question}", f"Reply: {reply}"]
    lines += [f"- {q}" for q in answer_list]
    lines += [f"Question: {final}", "Reply:"]
    return {"messages": [{"role": "user", "content": "\n".join(lines)}, {"role": "assistant", "content": gold}],
            "labels": {"kind": "sql", "spec": "x"}}


def _question(row: dict) -> str:
    return row["messages"][0]["content"].rsplit("\nQuestion: ", 1)[1].removesuffix("\nReply:")


def test_a_mans_feminine_word_becomes_masculine_and_a_womans_line_is_left():
    rows, used, counts = a.fixed([_row("man", "w aday def3a aalaya?"), _row("woman", "w aday def3a aalaya?")])
    assert _question(rows[0]) == "w aday defe3 aalaya?"
    assert _question(rows[1]) == "w aday def3a aalaya?"  # right for a woman: no entry for her
    assert counts == {"B1": 1} and used == {("man", "w aday def3a aalaya?")}


def test_cutting_down_spending_is_a_noun_and_never_rewritten():
    assert not [k for k in a.FIXES if re.search(r"khaf[ie]f saref", k[1])]
    rows, _, counts = a.fixed([_row("woman", "3am jareb khafif saref, kam tablettes lave-vaisselle shtrit hal jem3a?")])
    assert counts == {} and "khafif saref" in _question(rows[0])


def test_every_b1_rewrite_gives_the_gendered_word_the_users_gender():
    for family, gender, old, new in a.PAIRS:
        if "B1" not in family.split("+"):
            continue
        assert gender in ("man", "woman"), old
        changed = [(x, y) for x, y in zip(old.split(), new.split(), strict=True) if x != y]
        gendered = [(x, y) for x, y in changed if {x.strip("?,!"), y.strip("?,!")} & {w for pair in GENDERED for w in pair}]
        assert gendered, old
        for x, y in gendered:
            woman, man = next(p for p in GENDERED if x.strip("?,!") in p)
            assert y.strip("?,!") == (man if gender == "man" else woman), (old, new)


def test_iqos_in_the_final_question_moves_its_sql_to_the_brand():
    rows, _, counts = a.fixed([_row("man", "Kam mara shtarayt heated tobacco device hal shaher?", gold=B7_SQL)])
    assert _question(rows[0]) == "Kam mara shtarayt iqos hal shaher?"
    assert rows[0]["messages"][-1]["content"] == B7_SQL.replace("item_name = 'heated tobacco device'", "brand = 'iqos'")
    assert counts == {"B7": 1} and rows[0]["labels"]["arabizi_fix"] == ["B7"]


def test_iqos_in_an_earlier_question_moves_that_reply_and_leaves_the_final_target():
    earlier = [("Bel 3ade adesh dafa3et 7a2 el heated tobacco device?", B7_SQL)]
    other = "SELECT 2 FROM purchases WHERE item_name = 'heated tobacco device'"  # a later reply of its own: kept
    rows, _, _ = a.fixed([_row("woman", "w hal shaher?", earlier, gold=other)])
    prompt = rows[0]["messages"][0]["content"]
    assert "Question: Bel 3ade adesh dafa3et 7a2 el iqos?\nReply: " + B7_SQL.replace(
        "item_name = 'heated tobacco device'", "brand = 'iqos'") in prompt
    assert rows[0]["messages"][-1]["content"] == other


def test_an_iqos_question_whose_sql_has_no_item_filter_is_refused():
    with pytest.raises(a.FixError):
        a.fixed([_row("man", "Kam mara shtarayt heated tobacco device hal shaher?", gold="SELECT 1")])


def test_an_answers_earlier_questions_are_fixed_too():
    rows, _, counts = a.fixed([_row("woman", "w hal shaher?", answer_list=["shu el rateb taba3e?"], gold="ANSWER: x")])
    assert "- shu el retib taba3e?" in rows[0]["messages"][0]["content"] and counts == {"B8": 1}


def test_a_line_with_nothing_to_fix_is_returned_unchanged():
    row = _row("man", "adesh sarafet hal shaher?")
    rows, used, counts = a.fixed([row])
    assert rows[0] is row and not used and not counts


def test_no_rewrite_keeps_a_ruled_out_form():
    for family, _, old, new in a.PAIRS:
        assert old != new
        assert not re.search(r"\b(adwiye|rateb|heated tobacco)\b", new), new
        assert not re.search(r"\b(3al|aal) Uber\b", new) and not re.search(r"\bcan you (t|7)\w*le\b", new), new


def _reply_row(question, gold, gender=None, history=""):
    who = {"man": "The user is a man.\n", "woman": "The user is a woman.\n"}.get(gender, "")
    prompt = f"You answer questions...\n{who}\n{history}Question: {question}\nReply:"
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"spec": "x", "kind": "unsupported" if gold == "UNSUPPORTED" else "reply"}}


def test_a_general_price_question_about_a_kind_gets_her_ask_back_in_the_users_gender():
    rows, used, counts = a.fixed([_reply_row("wen el dawa arkhas bi lebnen?", "UNSUPPORTED", "man"),
                                  _reply_row("wen el khodra arkhas bi beirut?", "UNSUPPORTED")])
    assert rows[0]["messages"][-1]["content"] == ("CLARIFY: ma fiye 2elak 3an kel lebnen, bas fiye shuf wen jebto arkhas "
                                                  "hasab fwatirak. 3an aya dawa badak ta3ref?")
    assert rows[1]["messages"][-1]["content"] == ("CLARIFY: ma fiye 2oul 3an kel beirut, bas fiye shuf wen kenet arkhas "
                                                  "hasab el fwatir. 3an aya khodra?")
    assert rows[0]["labels"]["kind"] == "clarify" and counts["C-target"] == 2
    assert used == {("wen el dawa arkhas bi lebnen?", "man"), ("wen el khodra arkhas bi beirut?", "not given")}
    other = _reply_row("wen el dawa arkhas bi lebnen?", "UNSUPPORTED", "woman")  # no entry for a woman: unchanged
    assert a.fixed([other])[0] == [other]


def test_ouf_is_dropped_from_her_sympathy_line_in_the_target_and_in_earlier_replies():
    history = "Question: shtrit osas ma ele 3aze\nReply: REPLY: Ouf! Yala maaley, ntebeh tene mara.\n"
    row = _reply_row("ndemet kif shtrit hal jacket", "REPLY: Ouf! Yala maaley, ntebeh tene mara.", "man", history)
    (new,), _, counts = a.fixed([row])
    assert new["messages"][-1]["content"] == "REPLY: Yala maaley, ntebeh tene mara."
    assert "Reply: REPLY: Yala maaley, ntebeh tene mara.\n" in new["messages"][0]["content"]
    assert "Ouf" not in new["messages"][0]["content"] and counts == {"C-reply": 1}
    alone = _reply_row("ouf", "REPLY: Ouf say2a!")  # her own "Ouf say2a!" stays
    assert a.fixed([alone])[0] == [alone]


def test_a_count_of_eleven_or_more_receipts_takes_the_singular_and_ten_keeps_the_plural():
    # her rulings of 2026-12-10: "17 fatoura", "62 fatourit mat3am"; 3 to 10 stay "N fwatir"
    old = "Ekher shaher ken 3endik 10 fwatir bel lira, m3adal 1,932,300 LBP (ya3ne ta2riban $21.59) w 17 fwatir bel dollar, m3adal $21.80."
    rows, used, counts = a.fixed([_row("woman", "kam fatoura?", gold=old),
                                  _row("woman", "kam fatourit mat3am?", gold="ANSWER: 3endik 62 fwatir mata3em.")])
    assert rows[0]["messages"][-1]["content"] == old.replace("17 fwatir", "17 fatoura")
    assert "10 fwatir bel lira" in rows[0]["messages"][-1]["content"]
    assert rows[1]["messages"][-1]["content"] == "ANSWER: 3endik 62 fatourit mat3am."
    assert counts == {"D-count": 2} and used == {("answer", old), ("answer", "3endik 62 fwatir mata3em.")}


def test_no_rewritten_answer_keeps_a_count_of_eleven_or_more_in_the_plural():
    for new in a.ANSWERS.values():
        assert not re.search(r"\b(1[1-9]|[2-9]\d|\d{3,}) fwatir\b", new), new


def test_an_answer_quoted_to_be_explained_again_takes_the_same_fix():
    old = "Dafa3te 870,000 LBP w $264.05, ya3ne ta2riban $273.77 bel majmou3, 3ala 12 fwatir."
    row = _row("woman", "ma fhemet wade7le", gold="ANSWER: Dafa3te $264.05 w 870,000 LBP.")
    row["messages"][0]["content"] = row["messages"][0]["content"].replace(
        "Question: ma fhemet", f"Earlier answer: {old}\nQuestion: ma fhemet")
    rows, used, counts = a.fixed([row])
    assert f"Earlier answer: {old.replace('12 fwatir', '12 fatoura')}" in rows[0]["messages"][0]["content"]
    assert "12 fwatir" not in rows[0]["messages"][0]["content"]
    assert used == {("answer", old)} and counts == {"D-count": 1}
