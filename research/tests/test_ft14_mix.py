import pytest

from research.dataset import ft14_mix as m

OFFER = "REPLY: Badak nshuf el tafasil sawa?"
HEK = "REPLY: Hek tole3 bel fwatir! Fiye se3dak b shi tene?"
HEK_2 = "REPLY: Hek tole3 bel fawatir! Fiye se3dak b shi tene?"


def _row(prompt: str, gold: str) -> dict:
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"kind": "reply"}}


@pytest.fixture
def two_edits(monkeypatch):
    first = "Result: total 120\nQuestion: ya allah\nReply:"
    second = "Result: total 45\nQuestion: ya allah\nReply:"
    table = {m.prompt_sha(p): {"split": "train", "question": "ya allah", "prompt_sha1": m.prompt_sha(p),
                               "before": OFFER, "after": after}
             for p, after in ((first, HEK), (second, HEK_2))}
    monkeypatch.setattr(m, "edits", lambda: table)
    m.EDITS_USED.clear()
    m.OLD_LINES_LEFT.clear()
    return first, second


def test_each_named_row_gets_its_own_line(two_edits):  # her before -> after of 2026-12-12
    first, second = two_edits
    other = _row("Question: kifak?\nReply:", "REPLY: Mnih, w enta?")
    rows, report = m.hek_tole3([_row(first, OFFER), _row(second, OFFER), other], "train")
    assert [r["messages"][-1]["content"] for r in rows] == [HEK, HEK_2, "REPLY: Mnih, w enta?"]
    assert rows[0]["messages"][0]["content"] == first
    assert rows[0]["labels"] == {"kind": "reply", "her_edit": "ft14_hek_tole3"}
    assert rows[2] is other
    assert report == {"her hek tole3 edits": 2}
    assert m.EDITS_USED == {m.prompt_sha(first), m.prompt_sha(second)}
    assert m.OLD_LINES_LEFT == []


def test_an_old_line_on_a_row_no_edit_names_is_caught(two_edits):
    stray = _row("Result: total 9\nQuestion: 3anjad?\nReply:", OFFER)
    rows, _ = m.hek_tole3([stray], "train")
    assert rows[0] is stray
    assert m.OLD_LINES_LEFT == ["train: " + OFFER]


def test_an_edit_does_not_cross_splits(two_edits):
    first, _ = two_edits
    rows, report = m.hek_tole3([_row(first, OFFER)], "validation")
    assert rows[0]["messages"][-1]["content"] == OFFER
    assert report == {"her hek tole3 edits": 0}
    assert m.OLD_LINES_LEFT == ["validation: " + OFFER]


def test_her_edits_file_holds_only_her_lines():
    m.edits.cache_clear()
    edits = m.edits()
    table = {k: e for k, e in edits.items() if e.get("scope") != "question"}
    assert len(table) == 34
    assert {e["split"] for e in table.values()} == {"train", "validation"}
    # her "shu el akhbar" ruling of 12-13: the line alone gets her "Akhbare kela fwetir!", in the user's form
    akhbar = [e for e in edits.values() if e.get("scope") == "question" and "akhbar" in e["question"].lower()]
    assert len(akhbar) == 7 and len(edits) == 42
    # her lira ruling of 12-13: "dafa3et ... bl lira" = only the receipts paid in lira
    lira = [e for e in edits.values() if e.get("scope") == "question" and "lira" in e["question"]]
    assert len(lira) == 1 and "total_lbp" in lira[0]["before"] and "currency = 'LBP'" in lira[0]["after"]
    for e in akhbar:
        assert "akhbar" in e["question"].lower() and "kifak" not in e["question"].lower()
        assert e["after"].startswith("REPLY: Akhbare kela fwetir! ") and "Akhbare" not in e["before"]
        assert not ("Badak" in e["after"] and "w ente" in e["before"].lower())
    for e in table.values():
        assert "tafasil sawa" in e["before"]
        assert e["after"].startswith("REPLY: Hek tole3 bel ")
        assert e["after"].endswith(("Fiye se3dak b shi tene?", "Fiye se3dik b shi tene?", "Fi shi tene fiye se3ed fi?"))
        gender = "dak" if "Badak" in e["before"] else "dik" if "Badik" in e["before"] else None
        assert (f"se3{gender} " in e["after"]) if gender else "Fi shi tene" in e["after"]


def test_the_mix_takes_ft13s_sources_and_the_ft14_batch_and_answers():
    from research.dataset import ft13_mix as m13

    assert m.SOURCES == {**m13.SOURCES, "ft14": ("batch", "answers")}
    assert all((m.DATA_DIR / "ft14" / f"{kind}_{split}.jsonl").exists()
               for kind in ("batch", "answers") for split in ("train", "validation"))  # fmt: skip
