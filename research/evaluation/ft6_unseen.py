"""The unseen-item test (2026-11-30): fine-tune 6 keeps 40 of her 100 new items out of training (item_names.HELD_OUT_ITEMS)
and asks the model about them as it did for held-out shop names (ft5_names): the same question once about an item it
saw (control, user T3) and once about a held-out item (T3I: T3's receipts with 36 items renamed, their brands dropped).

The app's own word table leaves the 100 new items out (word_table.APP_EXTENSIONS: their words collide with everyday
words), so the app's checks cannot read a held-out item's word and would send a right answer back. Scoring therefore
runs the app's rules with the table that has them, `item_names._table()` (the 307 items): `rules()` here, and
`build_evaluation(..., table=item_names._table())` for a run through the app's service.

    PYTHONPATH="backend;." backend/.venv/Scripts/python.exe -m research.evaluation.ft6_unseen   # golds through the checks

Data: data/ft6_unseen_items.json (61 pairs: control, held_out, accept) and data/ft6_unseen_users.json (T3I).
"""

import json
from dataclasses import replace
from pathlib import Path

from app.domain.assistant.errors import QueryRejected
from app.domain.assistant.mentions import Mentions, Typed
from app.domain.assistant.prompt import UserNames
from app.infrastructure.sql.query_rules import SqlGlotQueryRules

from research.dataset import catalogue as c
from research.dataset import item_names as I
from research.dataset.user_brands import ordered_brands
from research.evaluation import ft5_sets

DATA = Path(__file__).parent / "data"
ITEMS_FILE, USERS_FILE = DATA / "ft6_unseen_items.json", DATA / "ft6_unseen_users.json"


def rules() -> SqlGlotQueryRules:
    """The answering rules with the 307-item table (the app's own has 207)."""
    return SqlGlotQueryRules(I._table())


def pairs() -> list[dict]:
    return json.loads(ITEMS_FILE.read_text(encoding="utf-8"))["pairs"]


def rename() -> dict[str, str]:
    return json.loads(USERS_FILE.read_text(encoding="utf-8"))["users"]["T3I"]["item_rename"]


def users():
    """(T3, T3I): T3 as ft5's test users have it, and T3 with the items renamed and their brands dropped."""
    catalogue = c.load_catalogue(extension=(c.BATCH3_EXTENSION, c.BATCH4_EXTENSION))
    control = ft5_sets.make_test_user(ft5_sets.load_users()["T3"], catalogue)
    mapping = rename()
    receipts = tuple(replace(r, lines=tuple(replace(line, item=mapping[line.item], brand=None) if line.item in mapping
                                            else line for line in r.lines)) for r in control.receipts)
    held = replace(control, receipts=receipts, items=tuple(sorted({line.item for r in receipts for line in r.lines})))
    assert not set(mapping) & set(held.items) and set(mapping.values()) <= set(held.items)
    return control, held


def names(user) -> UserNames:
    categories = sorted({r.category for r in user.receipts} | {line.category for r in user.receipts
                                                               for line in r.lines if line.category})  # fmt: skip
    return UserNames(items=list(user.items), vendors=list(user.shops), categories=categories,
                     brands=ordered_brands(user.receipts))  # fmt: skip


def renamed_sql(sql: str) -> str:
    mapping = rename()
    for old in sorted(mapping, key=len, reverse=True):
        sql = sql.replace("'" + old.replace("'", "''") + "'", "'" + mapping[old].replace("'", "''") + "'")
    return sql


def check(checker: SqlGlotQueryRules | None = None) -> dict:
    """Every pair's gold through the app's prepare and check_meaning, on its side (control on T3, held-out on T3I), and
    every held-out question against the other held-out items (none may be named by it, as the app reads it)."""
    checker = checker or rules()
    control, held = users()
    mentions = Mentions(I._table())
    found = {"control pass": 0, "held-out pass": 0, "control reject": [], "held-out reject": [], "other held-out named": []}
    for pair in pairs():
        accept = pair["accept"][0]
        others = [n for n in I.HELD_OUT_ITEMS
                  if n != pair["held_out_item"] and mentions.item(n, Typed.of([pair["held_out"]])) is not None]
        if others:
            found["other held-out named"].append((pair["id"], pair["held_out"], others))
        if "sql" not in accept:
            continue
        for side, user, question, sql in (("control", control, pair["control"], accept["sql"]),
                                          ("held-out", held, pair["held_out"], renamed_sql(accept["sql"]))):
            sql = ft5_sets.expand_sql(sql)
            try:
                checker.prepare(sql, names(user), user.today)
                checker.check_meaning(sql, question, (), names(user), user.today)
                found[f"{side} pass"] += 1
            except QueryRejected as exc:
                found[f"{side} reject"].append((pair["id"], question, str(exc)[:200]))
    return found


if __name__ == "__main__":
    print(json.dumps(check(), ensure_ascii=False, indent=1))
