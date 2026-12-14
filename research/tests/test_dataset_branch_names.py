"""Branch names in the mix: the question keeps the user's word, the list / SQL / replies get the branch name."""

import random

from research.dataset import branch_names as bn


def _row(question="adesh sarafet 3and foodies?", vendors=('"Spinneys"', '"Foodies"'), reply=None, history=""):
    prompt = ("Rules...\n- Filter vendors with vendor = '<name>'\n"
              f"The user's vendors: {', '.join(vendors)}\n" + history + f"\nQuestion: {question}")
    reply = reply or "SELECT currency, SUM(total) AS total_spent FROM receipts WHERE vendor = 'Foodies' GROUP BY currency"
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}],
            "labels": {"kind": "sql", "user": 3, "spec": "x"}}


def _forced(row):
    """Try indexes until the share draw renames the row (the draw is seeded per index)."""
    for i in range(200):
        out = bn.renamed(row, i, "train")
        if out is not row:
            return out
    raise AssertionError("never renamed")


def test_question_keeps_the_word_list_and_sql_get_the_branch():
    out = _forced(_row())
    new = out["labels"]["branch_names"]["Foodies"]
    prompt, reply = out["messages"][0]["content"], out["messages"][1]["content"]
    assert "Question: adesh sarafet 3and foodies?" in prompt
    assert f'"{new}"' in prompt and '"Foodies"' not in prompt
    assert f"vendor = '{new}'" in reply and "'Foodies'" not in reply
    assert out["labels"]["shop_swap"] == {"Foodies": new}


def test_a_shop_the_question_does_not_name_is_left():
    row = _row(question="adesh sarafet hal shaher?", reply="SELECT 1 FROM receipts WHERE vendor = 'Foodies'")
    assert all(bn.renamed(row, i, "train") is row for i in range(200))


def test_a_shop_the_list_lacks_is_left():
    row = _row(vendors=('"Spinneys"',), reply="CLARIFY: ma la2ayt fatoura bi Foodies")
    assert all(bn.renamed(row, i, "train") is row for i in range(200))


def test_earlier_turns_rename_replies_not_questions():
    history = ("\nEarlier in this chat:\nQuestion: w foodies?\n"
               "Reply: SELECT COUNT(*) FROM receipts WHERE vendor = 'Foodies'\n")
    out = _forced(_row(history=history))
    new = out["labels"]["branch_names"]["Foodies"]
    prompt = out["messages"][0]["content"]
    assert "Question: w foodies?" in prompt and f"vendor = '{new}'" in prompt


def test_rules_lines_are_untouched_and_answer_rows_skipped():
    out = _forced(_row())
    assert "- Filter vendors with vendor = '<name>'" in out["messages"][0]["content"]
    row = _row()
    row["labels"]["kind"] = "answer"
    assert bn.renamed(row, 0, "train") is row


def test_pharmacies_never_and_jnah_never():
    assert not any(s.startswith("Pharmacie") for s in bn.CHAINS)
    names = {bn.branch_name("Dunkin", random.Random(i)) for i in range(300)}
    assert not any("Jnah" in n for n in names)
    assert {"New Dunkin"} & names and any(n.endswith(" - Dunkin") for n in names) and any(n.startswith("Dunkin ") for n in names)


def test_word_names_need_their_capital_but_foodies_does_not():
    assert not bn._said("im so happy today", "Happy") and bn._said("aday bi Happy?", "Happy")
    assert bn._said("adesh sarafet 3and foodies?", "Foodies")


def _copies(row, n=400):
    return [out for i in range(n) if (out := bn.both_listed(row, i, "train")) is not None]


def _vendors(prompt):
    import re
    return re.findall(r'"([^"]+)"', re.search(r"^The user's vendors: (.*)$", prompt, re.M).group(1))


def test_the_exact_name_typed_wins_over_a_longer_listed_name():
    """Her warning of 2026-12-13 (ft16 broke it: exam S09 375 -> 178): "foodies" typed, the list has Foodies AND a
    branch of it -> query Foodies, the original query unchanged. Never "Foodies aw New Foodies?"."""
    row = _row()
    row["labels"]["language"] = "arabizi"
    exact = [c for c in _copies(row) if c["labels"].get("branch_exact")]
    assert exact, "no exact-name copies made"
    for c in exact:
        listed = _vendors(c["messages"][0]["content"])
        shop, branch = c["labels"]["branch_exact"]
        assert shop == "Foodies" and "Foodies" in listed and branch in listed and branch != "Foodies"
        assert c["messages"][1]["content"] == row["messages"][1]["content"]  # the query on 'Foodies', untouched
        assert c["labels"]["kind"] == "sql"


def test_a_word_that_is_neither_listed_name_asks_which():
    """The list has two branches of Foodies and no plain Foodies: "foodies" equals neither -> ask which."""
    row = _row()
    row["labels"]["language"] = "arabizi"
    asks = [c for c in _copies(row) if c["labels"].get("branch_both")]
    assert asks, "no ask-back copies made"
    for c in asks:
        listed = _vendors(c["messages"][0]["content"])
        a, b = c["labels"]["branch_both"]
        reply = c["messages"][1]["content"]
        assert "Foodies" not in listed and a in listed and b in listed and a != b
        assert reply.startswith("CLARIFY: ") and a in reply and b in reply and " aw " in reply
        assert "Question: adesh sarafet 3and foodies?" in c["messages"][0]["content"]


def test_both_sides_are_made_and_the_exact_side_is_the_larger():
    row = _row()
    row["labels"]["language"] = "arabizi"
    cs = _copies(row, 2000)
    exact = sum(1 for c in cs if c["labels"].get("branch_exact"))
    asks = sum(1 for c in cs if c["labels"].get("branch_both"))
    assert exact > asks > 0


def test_a_nickname_is_never_treated_as_the_exact_name():
    """"kassab" for Boucherie Kassab equals neither Boucherie Kassab nor a branch of it, so no exact-wins copy."""
    row = _row(question="adesh sarafet 3and kassab?", vendors=('"Spinneys"', '"Boucherie Kassab"'),
               reply="SELECT currency, SUM(total) AS total_spent FROM receipts WHERE vendor = 'Boucherie Kassab' GROUP BY currency")
    row["labels"]["language"] = "arabizi"
    if "Boucherie Kassab" in bn.CHAINS:
        assert not any(c["labels"].get("branch_exact") for c in _copies(row, 2000))


def test_both_names_english_and_never_with_history():
    row = _row(question="how much did i spend at foodies")
    row["labels"]["language"] = "en"
    asks = [c for c in _copies(row, 2000) if c["labels"].get("branch_both")]
    assert asks and all(c["messages"][1]["content"].startswith("CLARIFY: Do you mean ") for c in asks)
    hist = _row(history="\nQuestion: hi\nReply: REPLY: Hello!\n")
    assert all(bn.both_listed(hist, i, "train") is None for i in range(400))
