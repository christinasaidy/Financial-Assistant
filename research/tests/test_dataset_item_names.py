"""Fine-tune 6's new items in the mix and long item lists (her review of 2026-11-29: reports/ft6_new_items_review.md;
research/dataset/item_names.py). Do not change an expected value to make a test pass. The tests marked "the built
mix" read data/mix and are meant for after the final build."""

import json
import random
import re
from datetime import date
from pathlib import Path

import pytest

from app.domain.assistant.mentions import Typed
from app.domain.assistant.prompt import UserNames, build_prompt
from research.dataset import item_names as I
from research.dataset import mix
from research.dataset import templates as t
from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, BATCH5_EXTENSION, load_catalogue
from research.dataset.rerender import read_prompt
from research.dataset.users import gender_of, make_user

REVIEW = Path(__file__).resolve().parents[2] / "reports" / "ft6_new_items_review.md"
USER = 45
ITEMS = ["bread", "tomatoes", "milk", "chicken", "shampoo", "taxi ride", "croissant", "fuel", "cheese"]
NAMES = UserNames(items=ITEMS, vendors=["Spinneys", "Pharmacie Mazloum", "Total"], categories=["Groceries", "Dining"])
NEVER = lambda question: False  # noqa: E731  (no test question)


def _row(question: str, reply: str, items=None, language="arabizi", history=()) -> dict:
    names = UserNames(items=NAMES.items if items is None else items, vendors=NAMES.vendors, categories=NAMES.categories)
    prompt = build_prompt(question, names, date(2026, 5, 3), history, gender=gender_of(USER))
    kind = "clarify" if reply.startswith("CLARIFY") else "sql"
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}],
            "labels": {"kind": kind, "user": USER, "template": "T1", "language": language}}


def _review() -> dict[str, tuple[list[str], bool]]:
    found = {}
    for line in REVIEW.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| (\d+) \| ([^|]+) \| ([^|]*) \|", line)
        if m and 1 <= int(m.group(1)) <= 100:
            name = re.sub(r"\s*\(.*\)$", "", m.group(2).strip())
            cell = m.group(3).strip()
            found[name] = ([] if cell in ("none", "**?**") else [w.strip() for w in cell.split(",")],
                           line.rstrip().endswith("| H |"))
    return found


# --- the items, as data ---


def test_the_100_items_are_her_reviewed_list_with_only_her_words():
    review = _review()
    catalogue = I.catalogue()
    assert len(review) == 100 and set(I.new_item_names()) == set(review)
    for name, (words, _) in review.items():
        assert list(catalogue.item(name).words) == words, name
        assert catalogue.item(name).suggested == (), name  # no spelling of the assistant's


def test_the_held_out_items_are_her_h_column_and_the_seeded_draw():
    review = _review()
    assert I.HELD_OUT_ITEMS == {name for name, (_, held) in review.items() if held}
    assert len(I.HELD_OUT_ITEMS) == 40 and set(I.held_out_draw()) == I.HELD_OUT_ITEMS
    assert len(I.training_new_items()) == 60 and not set(I.training_new_items()) & I.HELD_OUT_ITEMS
    assert not set(I.padding_pool()) & I.HELD_OUT_ITEMS


def test_no_user_is_made_from_the_new_items():
    """Every user is made from the batch 1-4 catalogue: its 207 items are the ones before, with none of the new."""
    older = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    assert len(older.items) == 207 and not {i.name for i in older.items} & set(I.new_item_names())
    assert len(load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION, BATCH5_EXTENSION)).items) == 307
    for path in Path(__file__).resolve().parents[1].joinpath("dataset").glob("*.py"):
        if path.name not in ("catalogue.py", "word_table.py", "item_names.py"):
            assert "BATCH5_EXTENSION" not in path.read_text(encoding="utf-8") and "ALL_EXTENSIONS" not in path.read_text(
                encoding="utf-8"), path.name


@pytest.mark.parametrize("number, extension, today, digest", [
    (1, (), None, "b6900503ecb2178e442b92ab155b9d6ca2b7821704b6fab9e81b841af4cd9f47"),
    (2, (), None, "947e7d5af8332979580ee403f6bd4d1c553690d125b7d55dc308a1129c619ba6"),
])  # fmt: skip
def test_an_existing_users_receipts_are_as_before(number, extension, today, digest):
    """Hashes taken before the new items were added (2026-11-29, items_builder/user_hashes.py)."""
    import hashlib

    user = make_user(load_catalogue(extension=extension or None), number, today)
    parts = [str(user.number), user.today.isoformat(), repr(user.private_categories), repr(user.shops), repr(user.items)]
    for r in user.receipts:
        parts.append(repr((r.day.isoformat(), r.shop, r.currency, str(r.total), r.category,
                           tuple((l.item, l.brand, str(l.size_amount), l.size_unit, str(l.quantity), str(l.unit_price),
                                  str(l.line_total), l.category) for l in r.lines))))  # noqa: E741
    assert hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest() == digest


def test_the_apps_word_table_leaves_the_100_new_items_out_and_this_modules_table_has_them():
    """2026-11-30: their words collide with everyday words in the matcher (date/dates, hala2, mahal~ma3assal,
    fatura~fotor), so the app's table (assistant_assets/names/word_table.json) is the one of batches 1-4: 207 items.
    item_names builds its own table with them, in memory, for the swap, the padding and the unseen-item test."""
    from app.infrastructure.sql.word_table import load_word_table

    app = load_word_table()
    assert len(app.items) == 207 and not set(app.items) & set(I.new_item_names())
    table = I._table()
    assert len(table.items) == 307
    for name in I.new_item_names():
        assert name in table.items, name
        assert set(I.catalogue().item(name).words) <= set(table.items[name].words), name


# --- the swap ---


def test_a_swapped_item_changes_in_the_list_the_question_and_the_sql_together():
    sql = f"SELECT SUM(line_total) FROM purchases WHERE item_name = {t.quoted('tomatoes')}"
    row = _row("aday dafa3et 3al banadoura hal shaher?", sql)
    new = I.swapped(row, "cabbage", random.Random(0), NEVER)
    parts = read_prompt(new["messages"][0]["content"])
    assert parts.question == "aday dafa3et 3al malfouf hal shaher?"  # her word for it
    assert new["messages"][1]["content"] == sql.replace("'tomatoes'", "'cabbage'")
    assert parts.names.items == [("cabbage" if n == "tomatoes" else n) for n in ITEMS]  # the same place
    assert new["labels"]["item_swap"] == {"tomatoes": "cabbage"} and new["labels"]["item_swap_word"] == ["malfouf"]


def test_the_english_name_becomes_the_english_name_and_an_item_with_no_word_keeps_its_name():
    sql = "SELECT MAX(receipt_date) FROM purchases WHERE item_name = 'tomatoes'"
    new = I.swapped(_row("When did I last buy tomatoes?", sql, language="english"), "cabbage", random.Random(0), NEVER)
    assert read_prompt(new["messages"][0]["content"]).question == "When did I last buy cabbage?"
    new = I.swapped(_row("aymta ekher marra jebet banadoura?", sql), "mortadella", random.Random(0), NEVER)
    assert read_prompt(new["messages"][0]["content"]).question == "aymta ekher marra jebet mortadella?"


def test_earlier_turns_and_their_queries_are_swapped_too():
    from app.domain.assistant.prompt import Exchange

    first = "SELECT SUM(line_total) FROM purchases WHERE item_name = 'tomatoes'"
    row = _row("w el shaher li ata3?", first + " AND receipt_date >= '2026-04-01'",
               history=(Exchange("aday dafa3et 3al banadoura?", first),))
    new = I.swapped(row, "cabbage", random.Random(0), NEVER)
    parts = read_prompt(new["messages"][0]["content"])
    assert parts.history[0].question == "aday dafa3et 3al malfouf?" and "'cabbage'" in parts.history[0].reply
    assert "tomatoes" not in new["messages"][0]["content"].split("Today:")[-1] + new["messages"][1]["content"]


@pytest.mark.parametrize("question, sql, new", [
    ("aday dafa3et 3al khodra w banadoura?", "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'", "cabbage"),  # a kind word
    ("aday dafa3et 3al tomatos?", "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'", "cabbage"),  # a typo, no listed spelling
    ("aday dafa3et 3al Kiri?", "SELECT 1 FROM purchases WHERE item_name = 'cheese' AND brand = 'kiri'", "akkawi"),  # a brand
    ("adesh kilo banadoura jebet?", "SELECT SUM(size_amount) FROM purchases WHERE item_name = 'tomatoes'", "coriander"),  # per kilo, sold by the bunch
    ("aday dafa3et 3al banadoura bi Spinneys?",
     "SELECT 1 FROM purchases WHERE item_name = 'tomatoes' AND vendor = 'Spinneys'", "makanek"),  # held out
    ("aday dafa3et 3al shampoo?", "SELECT 1 FROM purchases WHERE item_name = 'shampoo'", "cabbage"),  # another category
    ("kam marra akalt croissant?", "SELECT 1 FROM purchases WHERE item_name = 'croissant'", "baby formula"),  # eaten
    ("kam marra rkebet taxi?", "SELECT 1 FROM purchases WHERE item_name = 'taxi ride'", "car insurance"),  # a tied verb
    ("How much did I spend on a croissant?", "SELECT 1 FROM purchases WHERE item_name = 'croissant'", "sandwich"),  # a / an
    ("aday dafa3et 3al banadoura?", "CLARIFY: aya banadoura?", "cabbage"),  # no query
])  # fmt: skip
def test_a_row_the_swap_cannot_do_cleanly_is_left_alone(question, sql, new):
    language = "english" if question[0].isupper() else "arabizi"
    assert I.swapped(_row(question, sql, language=language), new, random.Random(0), NEVER) is None


def test_a_swap_that_would_copy_a_test_question_is_not_made():
    sql = "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'"
    copied = mix.test_copy_check(["aday dafa3et 3al malfouf hal shaher yalla"])
    assert I.swapped(_row("aday dafa3et 3al banadoura hal shaher yalla", sql), "cabbage", random.Random(0), copied) is None


def test_the_swaps_are_the_same_every_time_and_never_bring_a_held_out_item():
    rows = [_row(f"aday dafa3et 3al banadoura {i} hal shaher?",
                 "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'") for i in range(300)]
    one, got = I.swaps(rows, "train", NEVER)
    two, _ = I.swaps(rows, "train", NEVER)
    assert one == two and sum(got.values()) > 0
    assert not set(got) & I.HELD_OUT_ITEMS
    assert all(set(r["labels"].get("item_swap", {}).values()) <= set(I.training_new_items()) for r in one)


def test_an_existing_item_keeps_at_least_its_floor():
    rows = [_row(f"aday dafa3et 3al banadoura {i} hal shaher?",
                 "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'") for i in range(100)]
    out, got = I.swaps(rows, "train", NEVER)
    kept = sum("'tomatoes'" in r["messages"][1]["content"] for r in out)
    assert kept >= max(I.KEEP_LEAST, I.KEEP_SHARE * 100) and sum(got.values()) == 100 - kept


def test_answers_are_left_as_they_are():
    answer = {"messages": [{"role": "user", "content": "You write the answer..."}, {"role": "assistant", "content": "x"}],
              "labels": {"kind": "answer", "user": USER}}
    assert I.padded(answer, "train", 0) is answer
    assert I.swaps([answer], "train", NEVER)[0] == [answer]


# --- long lists ---


def _padded_rows(question="aday dafa3et 3al banadoura hal shaher?",
                 sql="SELECT 1 FROM purchases WHERE item_name = 'tomatoes'", n=400):
    row = _row(question, sql)
    return [I.padded(row, "train", index) for index in range(n)]


def test_a_quarter_keep_their_list_and_the_others_are_padded_to_100_200():
    rows = _padded_rows()
    lengths = [len(read_prompt(r["messages"][0]["content"]).names.items) for r in rows]
    kept = sum(n == len(ITEMS) for n in lengths)
    middle = sum(100 <= n <= 180 for n in lengths)
    long = sum(185 <= n <= 200 for n in lengths)
    assert kept + middle + long == len(rows)
    assert 0.20 < kept / len(rows) < 0.30 and 0.38 < middle / len(rows) < 0.52 and 0.23 < long / len(rows) < 0.37


def test_a_padded_name_is_never_the_users_held_out_named_or_of_a_named_kind():
    table = I._table()  # the table with the new items: the pool holds them
    rows = _padded_rows("aday dafa3et 3al khodra w 7alib hal shaher?",
                        "SELECT 1 FROM purchases WHERE item_name IN ('tomatoes', 'milk')", 120)
    for row in rows:
        parts = read_prompt(row["messages"][0]["content"])
        added = row["labels"]["item_pad_names"]
        assert len(added) == row["labels"]["item_padded"] and len(parts.names.items) <= 200
        assert not set(added) & set(ITEMS) and not set(added) & I.HELD_OUT_ITEMS
        typed = Typed.of([parts.question])
        for name in added:
            assert I._mentions().item(name, typed) is None, name  # not named, not of the kind named (khodra)
            assert not table.items[name].of_kind("vegetables"), name
        assert [n for n in parts.names.items if n not in added] == ITEMS  # the user's own, in their order


@pytest.mark.parametrize("question", [
    "show me my expenses for the past 10 days broken down by category",  # "my": water's "mai", as the app reads it
    "Does Zara currently have this jacket in stock?",  # "stock": the tobacco sticks
    "kam fetura sayavet mbere7?",  # "fetura": the mushrooms' "fotor"
])  # fmt: skip
def test_a_padded_name_is_never_one_the_app_reads_in_the_chat(question):
    """Found in the temporary build of 2026-11-30: 238 padded rows had a name the app reads where the loose reading
    of three letters or more saw none."""
    for row in _padded_rows(question, "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'", 40):
        typed = Typed.of([read_prompt(row["messages"][0]["content"]).question])
        assert not [n for n in row["labels"]["item_pad_names"] if I._mentions().item(n, typed) is not None]


def test_a_category_the_gold_filters_takes_no_padding_of_that_category():
    rows = _padded_rows("aday sarafet 3al akel barra?", "SELECT 1 FROM category_spending WHERE category = 'Dining'", 80)
    for row in rows:
        assert not any(I.catalogue().item(n).category == "Dining" for n in row["labels"]["item_pad_names"])


def test_padded_names_go_to_random_places_and_padding_is_the_same_every_time():
    rows = _padded_rows(n=60)
    assert rows == _padded_rows(n=60)
    ends = [read_prompt(r["messages"][0]["content"]).names.items[-1] in r["labels"]["item_pad_names"]
            for r in rows if r["labels"]["item_padded"]]
    starts = [read_prompt(r["messages"][0]["content"]).names.items[0] in r["labels"]["item_pad_names"]
              for r in rows if r["labels"]["item_padded"]]
    assert any(ends) and any(starts)


def test_padding_stops_before_24000_characters(monkeypatch):
    monkeypatch.setattr(I, "MAX_CHARACTERS", 5000)
    for row in _padded_rows(n=40):
        assert len(row["messages"][0]["content"]) + len(row["messages"][1]["content"]) <= 5000 or not row["labels"]["item_padded"]
        if row["labels"]["item_padded"]:
            assert row["labels"].get("item_pad_skipped") == "character limit"


def test_a_row_with_no_item_list_is_left_with_a_label():
    row = _row("aday sarafet?", "SELECT 1", items=[])
    assert I.padded(row, "train", 1)["labels"]["item_pad_skipped"] == "no item list"


def test_the_prompt_is_the_apps_prompt_byte_for_byte():
    for row in _padded_rows(n=30) + [I.swapped(_row("aday dafa3et 3al banadoura?",
                                                    "SELECT 1 FROM purchases WHERE item_name = 'tomatoes'"),
                                               "cabbage", random.Random(0), NEVER)]:
        parts = read_prompt(row["messages"][0]["content"])
        rebuilt = build_prompt(parts.question, parts.names, parts.today, parts.history, gender=gender_of(USER))
        assert rebuilt == row["messages"][0]["content"]


# --- the built mix ---


def _mix_rows(split="train"):
    rows = [json.loads(line) for line in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    return [row for row in rows if row["labels"]["kind"] != "answer" and not row["labels"].get("repair")]


_ITEM = re.compile(r"item_name\s*(?:=|<>|!=|NOT IN|IN)\s*(\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')")


def test_in_the_mix_every_item_a_gold_filters_is_in_its_list_and_no_list_passes_200():
    for split in ("train", "validation"):
        for row in _mix_rows(split):
            parts = read_prompt(row["messages"][0]["content"])
            assert len(parts.names.items) <= 200
            for m in _ITEM.finditer(row["messages"][1]["content"]):
                for name in re.findall(r"'((?:[^']|'')*)'", m.group(1)):
                    assert name.replace("''", "'") in parts.names.items, (name, row["labels"].get("spec"))


# The only held-out names and words the stored, reviewed questions already write, each in its everyday sense, not
# the item (counted on the built mix of 2026-11-29): "dates" (the days of a period, 42 rows), "watch" (the verb,
# 10 rows), "hala2" (now, 283 rows) and "sa3a" (the hour, "el sa3a 8", 2 rows). Any other is a leak.
EVERYDAY_HELD_OUT = {"dates", "watch", "hala2", "sa3a"}


def test_in_the_mix_no_held_out_item_is_in_a_list_a_gold_or_a_question():
    spellings = {s: name for name in I.HELD_OUT_ITEMS for s in (name, *I.catalogue().item(name).words)}
    patterns = {s: re.compile(rf"(?<![\w']){re.escape(s)}(?![\w'])", re.I) for s in spellings}
    for split in ("train", "validation"):
        for row in _mix_rows(split):
            parts = read_prompt(row["messages"][0]["content"])
            assert not set(parts.names.items) & I.HELD_OUT_ITEMS, row["labels"].get("spec")
            assert not set(row["labels"].get("item_pad_names") or ()) & I.HELD_OUT_ITEMS
            assert not set((row["labels"].get("item_swap") or {}).values()) & I.HELD_OUT_ITEMS
            replies = [row["messages"][1]["content"], *(e.reply for e in parts.history)]
            assert not any(t.quoted(name) in reply for reply in replies for name in I.HELD_OUT_ITEMS)
            written = {s for s, p in patterns.items() if any(p.search(x) for x in I._texts(parts))}
            assert written <= EVERYDAY_HELD_OUT, (written, parts.question)
            if row["labels"].get("item_swap"):  # a swapped question writes none of them, not even the everyday ones
                assert not set(row["labels"]["item_swap_word"]) & EVERYDAY_HELD_OUT


def test_in_the_mix_no_new_item_is_asked_about_and_no_row_was_swapped_or_padded():
    """Decided 2026-11-30: the swap and the padding are not part of the fine-tune 6 mix (exam: 97% on unseen names and
    200-name lists), so none of the 100 new items is in a gold and no row carries a swap or padding label."""
    for split in ("train", "validation"):
        for row in _mix_rows(split):
            assert not set(I.gold_items(row)) & set(I.new_item_names()), row["labels"].get("spec")
            assert not {"item_swap", "item_padded", "item_pad_names", "item_list_before"} & set(row["labels"])


def test_the_mix_does_not_call_the_item_swap_or_the_padding(tmp_path, monkeypatch):
    from research.tests.test_dataset_mix import balanced, batch4_balanced, part5_balanced, stored, write_batches

    def refuse(*args, **kwargs):
        raise AssertionError("the mix called the item swap or the padding")

    monkeypatch.setattr(I, "swaps", refuse)
    monkeypatch.setattr(I, "padded", refuse)
    data = tmp_path / "data"
    rows = [stored(r) for r in balanced() + batch4_balanced() + part5_balanced()]
    write_batches(data, rows, rows[0])
    counts = mix.build_mix(data, data / "real")  # swap_shops on, as in the real mix
    assert counts["train"] > 0
    built = [json.loads(line) for line in (data / "real" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    assert not [r for r in built if {"item_swap", "item_padded", "item_pad_names"} & set(r["labels"])]
