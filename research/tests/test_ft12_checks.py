"""The ft12 test set (research/evaluation/ft12_checks.py): its golds are what the builders give today, in the shapes
the two behaviours need."""

import json

from research.evaluation import ft12_checks as f


def test_the_stored_golds_are_what_the_builders_give_now(tmp_path, ft6_restored):  # its builders rebind ft6_chats
    f.build_set(tmp_path / "set.json")
    assert json.loads((tmp_path / "set.json").read_text(encoding="utf-8")) == json.loads(
        f.SET_FILE.read_text(encoding="utf-8"))


def test_brand_golds_show_each_item_and_comparison_golds_are_in_dollars():
    entries = json.loads(f.SET_FILE.read_text(encoding="utf-8"))["questions"]
    assert len(entries) == 15 and len({e["id"] for e in entries}) == 15
    for entry in entries:
        sql = entry["accept"][0]["sql"]
        assert "currency" not in sql and "line_total_usd / quantity" in sql, entry["id"]
        if entry["id"].startswith("B"):
            assert "item_name" in sql.split(" FROM ")[0] and "brand = " in sql and "item_name =" not in sql, entry["id"]
        else:
            assert "item_name = " in sql and "brand" not in sql, entry["id"]
