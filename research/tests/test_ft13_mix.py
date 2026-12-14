from research.dataset import ft13_mix as m


def _row(prompt: str, gold: str) -> dict:
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"kind": "answer"}}


def test_her_edits_change_the_line_its_chat_and_nothing_else(monkeypatch):  # her before -> after of 2026-12-11
    m.edits.cache_clear()
    monkeypatch.setattr(m, "edits", lambda: {
        "answer": {"REPLY: Hamdella! Shu fiye shouf bel masruf?": "REPLY: Hamdela! Shu fiye shouf bel masruf?",
                   "Jebto mara wa7de.": "Jebto mara we7de."},
        "question": {"aya item kallafne aktar hal sene": "aya item kalafne aktar hal sene"}})
    m.EDITS_USED.clear()
    reply = _row("Question: kifak?\nReply:", "REPLY: Hamdella! Shu fiye shouf bel masruf?")
    chat = _row("Question: kifak?\nReply: REPLY: Hamdella! Shu fiye shouf bel masruf?\n"
                "Question: aya item kallafne aktar hal sene\nReply:", "SELECT 1")
    answer = _row("Earlier questions:\n- aya item kallafne aktar hal sene\nQuestion: w kam mara jebto?",
                  "Jebto mara wa7de.")
    untouched = _row("Question: kam fatoura 3endi?\nReply:", "Jebto mara wa7de bas.")  # not her line: stays
    rows, report = m.her_edits([reply, chat, answer, untouched], "train")
    assert rows[0]["messages"][-1]["content"] == "REPLY: Hamdela! Shu fiye shouf bel masruf?"
    assert rows[1]["messages"][0]["content"] == ("Question: kifak?\nReply: REPLY: Hamdela! Shu fiye shouf bel masruf?\n"
                                                 "Question: aya item kalafne aktar hal sene\nReply:")
    assert rows[1]["messages"][-1]["content"] == "SELECT 1"
    assert rows[2]["messages"][0]["content"].startswith("Earlier questions:\n- aya item kalafne aktar hal sene\n")
    assert rows[2]["messages"][-1]["content"] == "Jebto mara we7de."
    assert rows[3] is untouched
    assert report == {"her before -> after edits": 3}
    assert m.EDITS_USED == {("answer", "REPLY: Hamdella! Shu fiye shouf bel masruf?"), ("answer", "Jebto mara wa7de."),
                            ("question", "aya item kallafne aktar hal sene")}
