"""The fine-tune 8 mix (research/dataset/ft8_mix.py): extra CLARIFY lines from every template, ft7's lines sampled,
every ft8 line kept, and the leak check over her ft7 chat test (held_out_d.json)."""

import json

import pytest

from research.dataset import ft8_mix as m


def row(spec, kind="sql", template="T1", answer="SELECT 1", question="q", source=None):
    labels = {"spec": spec, "kind": kind, "template": template, "language": "arabizi"}
    if source:
        labels["source"] = source
    return {"messages": [{"role": "user", "content": f"Question: {question}\nReply:"},
                         {"role": "assistant", "content": answer}], "labels": labels}


def clarify(spec, template):
    return row(spec, "clarify", template, f"CLARIFY: which one? {spec}", f"which {spec}")


def test_clarify_sample_takes_every_template_first_and_only_clarify_lines():
    rows = [clarify(f"a{i}", "C1") for i in range(20)] + [clarify("b0", "C2"), clarify("c0", "C3")]
    rows += [row(f"s{i}") for i in range(30)]
    picked = m.clarify_sample(rows, 5, "seed")
    assert len(picked) == 5 and all(m.is_clarify(r) for r in picked)
    assert {r["labels"]["template"] for r in picked} == {"C1", "C2", "C3"}
    assert [r["labels"]["spec"] for r in picked] == [r["labels"]["spec"] for r in m.clarify_sample(rows, 5, "seed")]


def write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr("research.dataset.ft6_words.test_questions", lambda: ["a test question copied"])
    old, ft7, new, out, blind = (tmp_path / n for n in ("old", "ft7", "new", "out", "blind"))
    for d in (old, ft7, new, blind):
        d.mkdir()
    for split in ("train", "validation"):
        write(old / f"{split}.jsonl", [row(f"o{split}{i}", question=f"old {i}") for i in range(40)]
              + [clarify(f"c{split}{i}", f"C{i % 4}") for i in range(10)])
        for name in m.FT7_SOURCES:
            write(ft7 / f"{name}_{split}.jsonl", [row(f"7{name}{split}{i}", question=f"ft7 {name} {i}") for i in range(10)])
        write(new / f"chats_{split}.jsonl", [row(f"8{split}{i}", question=f"new ft8 question number {i}") for i in range(6)])
    return old, ft7, new, out, blind


def test_build_keeps_every_ft8_line_and_adds_clarify(dirs):
    old, ft7, new, out, blind = dirs
    sizes, forced, ft7_sizes = {"train": 20, "validation": 20}, {"train": 8, "validation": 8}, {"train": 5, "validation": 5}
    report = m.build(old, ft7, new, out, sizes, forced, ft7_sizes, blind)
    lines = [json.loads(x) for x in (out / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    assert report["train"]["ft8"] == 6 and report["train"]["ft7"] == 5 and report["train"]["ft6"] == 20
    assert report["train"]["ft6 CLARIFY"] >= 8  # forced, on top of their share (10 of 50 old lines)
    assert sum(r["labels"].get("source", "").startswith("ft8/") for r in lines) == 6


def test_build_refuses_a_line_copying_her_chat_test(dirs):
    old, ft7, new, out, blind = dirs
    (blind / "held_out_d.json").write_text(json.dumps({"chats": [{"turns": [{"question": "new ft8 question number 3"}]}]}), encoding="utf-8")
    with pytest.raises(m.LeakError, match="new ft8 question number 3"):
        m.build(old, ft7, new, out, {"train": 20, "validation": 20}, {"train": 8, "validation": 8},
                {"train": 5, "validation": 5}, blind)
    assert not out.exists()


def test_old_ask_backs_take_her_forms_in_the_reply_and_the_history():
    old = {"messages": [{"role": "user", "content": "Earlier in this chat:\nQuestion: w el ajar?\n"
                                                    "Reply: CLARIFY: ma edert le2e fatoura 3an el ajar\n\nQuestion: q\nReply:"},
                        {"role": "assistant", "content": "CLARIFY: ma edert le2e fatoura 3an gifts, 2asdak toys?"}],
           "labels": {"spec": "s1", "kind": "clarify"}}
    fixed = m.fix_ask_back(old)
    text = "\n".join(msg["content"] for msg in fixed["messages"])
    assert "3an" not in text and fixed["labels"]["ask_back_wording"]
    assert "fatoura fiha el ajar" in text or "fatoura fiya el ajar" in text  # an article: fiha / fiya only
    assert ", 2asdak toys?" in fixed["messages"][1]["content"]
    assert m.fix_ask_back(fixed) == fixed and m.fix_ask_back(row("x")) == row("x")


def test_old_gendered_replies_and_every_warning_are_kept(dirs):
    old, ft7, new, out, blind = dirs
    for split in ("train", "validation"):
        rows = [json.loads(x) for x in (old / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
        rows += [row(f"w{split}{i}", "reply", "TALK", f"REPLY: Ouf! Yala maaley, ntebhe tene mara. {i}", f"ndemet {i}")
                 for i in range(6)] + [row(f"m{split}", "reply", "TALK", "REPLY: Ouf! Yala maaley, ntebeh tene mara.", "ndemt")]
        write(old / f"{split}.jsonl", rows)
    report = m.build(old, ft7, new, out, {"train": 20, "validation": 20}, {"train": 8, "validation": 8},
                     {"train": 5, "validation": 5}, blind)
    assert report["train"]["ft6 replies in a woman's form or ntebeh"] == 7
    assert m.gender_form(row("x", answer="REPLY: hahaha, fie se3dik b shi tene?")) == "woman"
    assert m.gender_form(row("x", answer="REPLY: hahaha, fie se3dak b shi tene?")) == "man"
    assert m.gender_form(row("x", answer="REPLY: Walaw")) is None


def test_gendered_sample_keeps_every_warning_and_balances_the_forms():
    rows = [row(f"w{i}", "reply", "T", f"REPLY: hahaha, fie se3dik b shi tene? {i}") for i in range(10)]
    rows += [row(f"m{i}", "reply", "T", f"REPLY: hahaha, fie se3dak b shi tene? {i}") for i in range(10)]
    rows += [row("n", "reply", "T", "REPLY: Ouf! Yala maaley, ntebeh tene mara.")]
    picked = m.gendered_sample(rows, 4, "seed")
    assert rows[-1] in picked
    assert sum(m.gender_form(r) == "woman" for r in picked) == 4 and sum(m.gender_form(r) == "man" for r in picked) == 4
