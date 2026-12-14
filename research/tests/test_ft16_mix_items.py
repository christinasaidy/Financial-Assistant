"""ft16_mix's item steps: her contained-items rule (widened) and its contrast rows (contrasted)."""

import re

from research.dataset import ft16_mix as m


def _row(question, items, gold, kind="query"):
    prompt = "The user's items: " + ", ".join(f'"{i}"' for i in items) + f"\nQuestion: {question}"
    return {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": prompt},
                         {"role": "assistant", "content": gold}], "labels": {"kind": kind}}


def _items(row):
    return re.findall(r'"([^"]+)"', m._ITEMS.search(row["messages"][-2]["content"]).group(1))


def test_widened_takes_the_same_thing_but_not_a_thing_the_user_set_apart():
    gold = "SELECT COUNT(*) FROM purchases WHERE item_name = 'biscuits'"
    rows = [_row("kam mara jebt biscuits", ["biscuits", "digestive biscuits"], gold),
            _row("biscuit 3adi mish digestive", ["biscuits", "digestive biscuits"], gold),
            _row("kam mara jebt biscuits", ["biscuits", "digestive biscuits"], "Jebt 3 marat.", kind="answer")]
    out, report = m.widened(rows, "train")
    assert "IN ('biscuits', 'digestive biscuits')" in out[0]["messages"][-1]["content"]
    assert out[1]["messages"][-1]["content"] == gold  # her own words keep it apart
    assert out[2] is rows[2]  # answers keep their query, result and numbers matched
    assert report["train contained-items rows"] == 1


def test_contrasted_lists_a_different_thing_and_keeps_the_query():
    gold = "SELECT SUM(line_total) FROM purchases WHERE item_name = 'water'"
    rows = [_row(f"adesh sarafet 3al may {n}", ["water", "bread"], gold) for n in range(200)]
    out, report = m.contrasted(rows, "train")
    changed = [r for r in out if "contrast_item" in r["labels"]]
    assert 20 < len(changed) < 90  # about a quarter
    for r in changed:
        assert r["messages"][-1]["content"] == gold
        extra = set(_items(r)) - {"water", "bread"}
        assert len(extra) == 1 and extra <= {"water bill", "water tanker"}
