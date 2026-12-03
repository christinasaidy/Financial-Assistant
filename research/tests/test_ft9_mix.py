"""The fine-tune 9 mix (research/dataset/ft9_mix.py): the three old "ley hal2ad defe3" reactions answered with the why
query, brand-filter lines forced back, every ft9 line kept."""

import json

import pytest

from research.dataset import ft9_mix as m


def row(spec, kind="sql", template="T1", answer="SELECT 1", question="q", user=37):
    return {"messages": [{"role": "user", "content": f"Question: {question}\nReply:"},
                         {"role": "assistant", "content": answer}],
            "labels": {"spec": spec, "kind": kind, "template": template, "language": "arabizi", "user": user}}


def test_the_old_reaction_after_a_shop_total_becomes_its_why_query():
    old = row("b5-talk-t-131", "reply", "TK-12-react", "REPLY: Eh, ktir!", "aanjad, ley hal2ad defe3")
    new = m.relabelled(old)
    sql = new["messages"][-1]["content"]
    assert new["labels"]["kind"] == "sql" and new["labels"]["why_relabelled"]
    assert "vendor = 'Medco'" in sql and "date_trunc('week'" in sql and sql.endswith("ORDER BY line_total_usd DESC LIMIT 10")
    assert new["messages"][0] == old["messages"][0]  # the question and its history stay as they were
    assert m.relabelled(row("b5-talk-t-999", "reply", answer="REPLY: Eh, ktir!")) is None


def test_brand_filters_are_found():
    assert m.is_brand_filter(row("a", answer="SELECT SUM(line_total) FROM purchases WHERE brand = 'cortas'"))
    assert not m.is_brand_filter(row("a", answer="SELECT brand, COUNT(*) FROM purchases GROUP BY brand"))


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_build_keeps_every_ft9_line_and_forces_the_brand_lines(tmp_path, monkeypatch):
    monkeypatch.setattr("research.dataset.ft6_words.test_questions", lambda: ["a test question copied here"])
    monkeypatch.setattr(m, "CLARIFY_FORCED", {"train": 0, "validation": 0})
    monkeypatch.setattr(m, "GENDERED_EACH", {"train": 0, "validation": 0})
    monkeypatch.setattr(m, "BRAND_FORCED", {"train": 6, "validation": 6})
    old, data, out, blind = tmp_path / "old", tmp_path / "data", tmp_path / "out", tmp_path / "blind"
    blind.mkdir()
    for split in ("train", "validation"):
        write(old / f"{split}.jsonl", [row(f"o{split}{i}", question=f"old question number {i}") for i in range(60)]
              + [row(f"b{split}{i}", "sql", "B", f"SELECT 1 FROM purchases WHERE brand = 'b{i}'", f"brand question {i}")
                 for i in range(6)])
        for source, names in m.SOURCES.items():
            for name in names:
                write(data / source / f"{name}_{split}.jsonl",
                      [row(f"{source}{name}{split}{i}", question=f"{source} {name} question {i}") for i in range(10)])
    report = m.build(old, data, out, {"train": 12, "validation": 12},
                     {"ft8": {"train": 3, "validation": 3}, "ft7": {"train": 2, "validation": 2}}, blind)
    assert report["train"]["ft9"] == 10 and report["train"]["ft8"] == 3 and report["train"]["ft7"] == 2
    assert report["train"]["ft6"] == 12
    lines = [json.loads(x) for x in (out / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sum(m.is_brand_filter(r) for r in lines) == 6  # all six forced in, though 6 of 66 old lines is their share


def test_build_refuses_a_copy_of_her_chat_test(tmp_path, monkeypatch):
    test_build_keeps_every_ft9_line_and_forces_the_brand_lines(tmp_path, monkeypatch)
    (tmp_path / "blind" / "held_out_d.json").write_text(
        json.dumps({"chats": [{"turns": [{"question": "ft9 chats question 3"}]}]}), encoding="utf-8")
    with pytest.raises(m.LeakError, match="ft9 chats question 3"):
        m.build(tmp_path / "old", tmp_path / "data", tmp_path / "out2", {"train": 12, "validation": 12},
                {"ft8": {"train": 3, "validation": 3}, "ft7": {"train": 2, "validation": 2}}, tmp_path / "blind")
