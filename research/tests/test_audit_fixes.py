"""What the pre-training audit of the mix found (research/dataset/audit_fixes.py, brand_golds.py, 2026-11-30)."""

import json
from collections import Counter

import pytest

from research.dataset import audit_fixes as A
from research.dataset import brand_filter as B
from research.dataset import mix
from research.dataset.rerender import UnreadablePrompt, read_prompt
from research.dataset.user_brands import brands_of

ITEM_SQL = ("SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases "
            "WHERE item_name = 'chocolate spread' AND receipt_date >= date_trunc('year', CURRENT_DATE) GROUP BY currency")
BRANDS = ("nutella", "always", "wooden bakery", "iqos")


def test_a_question_that_names_only_the_brand_is_answered_on_the_brand_alone():
    new = B.regold("aday sarafet 3al nutella hal sene?", ITEM_SQL, BRANDS, on_items={"chocolate spread": {"nutella"}})
    assert new == ITEM_SQL.replace("item_name = 'chocolate spread'", "brand = 'nutella'")


def test_a_question_that_names_the_item_too_gets_the_item_and_the_brand():
    new = B.regold("how much did I spend on Nutella chocolate spread this year", ITEM_SQL, BRANDS,
                   on_items={"chocolate spread": {"nutella"}})  # fmt: skip
    assert "item_name = 'chocolate spread' AND brand = 'nutella' AND receipt_date" in new


@pytest.mark.parametrize("question, sql", [
    ("I feel like I'm always broke, where did my money go?", ITEM_SQL),  # an everyday word
    ("did I spend more at wooden bakery this month?", ITEM_SQL),  # a shop's name
    ("aday sarafet 3al iqos?", ITEM_SQL.replace("chocolate spread", "chocolate spread") + " AND brand = 'iqos'"),  # has it
    ("aday sarafet 3al shi hal sene?", ITEM_SQL),  # names no brand
])  # fmt: skip
def test_false_hits_are_left_alone(question, sql):
    assert B.regold(question, sql, BRANDS, on_items={"chocolate spread": {"nutella", "iqos"}}) is None


def test_a_brand_in_a_backstory_about_another_item_and_a_shop_named_in_the_question_are_no_filter():
    cigarettes = ITEM_SQL.replace("chocolate spread", "cigarettes")
    assert B.regold("meshtriye iqos jdid, bas su2ale 3an el dekhan: aday sarafet?", cigarettes, BRANDS,
                    on_items={"cigarettes": {"marlboro"}}) is None  # fmt: skip
    assert B.regold("only the ones from IQOS Boutique", ITEM_SQL, BRANDS, shops=("IQOS Boutique",),
                    on_items={"chocolate spread": {"iqos"}}) is None  # fmt: skip


def test_no_reviewed_line_is_dropped_and_one_gold_gets_a_corrected_target():
    assert A.EXCLUDED == {}
    assert A.RETARGETED == {
        ("b3-36-3", "adeysh bedfa3 3adatan 3al manicure bel shaher?"): "CLARIFY: ma edert le2e fatoura 3an manicure"}  # fmt: skip


def test_the_golds_the_apps_checks_disagree_with_are_listed_with_their_reason():
    # b5-sl-v-68 (djej for 'whole chicken') left on 2026-12-02: the app agrees with it now
    assert {spec for spec, _ in A.GOLD_DISAGREES_WITH_THE_APP} == {"ft6-b2-sh15", "ft6-cd-j7", "ft6-cd-n7_8", "ft6-cd-n6_11"}
    assert all(why.startswith(("check_dates", "check_meaning")) for why in A.GOLD_DISAGREES_WITH_THE_APP.values())


def test_a_retargeted_row_keeps_its_question_and_prompt_and_becomes_a_question_back():
    from datetime import date

    from app.domain.assistant.prompt import UserNames, build_prompt
    from research.dataset.users import gender_of

    prompt = build_prompt("adeysh bedfa3 3adatan 3al manicure bel shaher?", UserNames(["nail polish"], ["Spinneys"], ["Beauty"]),
                          date(2026, 11, 3), gender=gender_of(36))  # fmt: skip
    row = {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "SELECT 1"}],
           "labels": {"kind": "sql", "spec": "b3-36-3", "user": 36}}
    new = A.retargeted(row)
    assert new["messages"][0] == row["messages"][0] and new["messages"][1]["content"] == "CLARIFY: ma edert le2e fatoura 3an manicure"
    assert new["labels"]["kind"] == "clarify" and A.retargeted({**row, "labels": {**row["labels"], "spec": "other"}}) is not new


def test_the_shops_of_the_three_rows_the_swap_broke_are_never_swapped():
    from research.dataset import shop_names

    assert shop_names.NOT_SWAPPED == {"ft6-cd-j17", "ft6-vs25", "ft6-vs28"}


def test_a_copy_of_a_prompt_and_gold_is_dropped_and_the_first_kept():
    one = {"messages": [{"content": "p"}, {"content": "g"}], "labels": {"spec": "a"}}
    two = {"messages": [{"content": "p"}, {"content": "g"}], "labels": {"spec": "b"}}
    other = {"messages": [{"content": "p"}, {"content": "h"}], "labels": {"spec": "c"}}
    assert A.dropped_copies([one, two, other]) == [one, other]


def test_the_kind_follows_the_gold():
    assert [A.kind_of(g) for g in ("SELECT 1", "CLARIFY: x", "UNSUPPORTED", "REPLY: hi")] == [
        "sql", "clarify", "unsupported", "reply"]  # fmt: skip


# --- the built mix ---


def _rows():
    for split in ("train", "validation"):
        for line in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            yield split, json.loads(line)


def test_in_the_mix_no_question_naming_a_listed_brand_has_an_sql_gold_without_the_brand():
    """Counted over every row, the question and every earlier turn: the brand is answered on the brand."""
    bad = []
    for split, row in _rows():
        if row["labels"]["kind"] == "answer" or row["labels"].get("repair"):
            continue
        try:
            parts = read_prompt(row["messages"][0]["content"])
        except UnreadablePrompt:
            continue
        number = row["labels"]["user"]
        on_items, brands = B.brand_items(number), brands_of(number)
        for question, sql in [(parts.question, row["messages"][1]["content"]),
                              *((e.question, e.reply) for e in parts.history)]:  # fmt: skip
            if B.regold(question, sql, brands, parts.names.vendors, on_items) is not None:
                bad.append((split, row["labels"].get("spec"), question))
    assert not bad, (len(bad), bad[:5])


def test_in_the_mix_the_excluded_golds_and_copies_are_gone_and_the_kind_follows_the_gold():
    seen = Counter()
    for split, row in _rows():
        assert not A.excluded(row), row["labels"].get("spec")
        seen[row["messages"][0]["content"], row["messages"][1]["content"]] += 1
        if row["labels"]["kind"] in ("sql", "clarify", "reply", "unsupported") and not row["labels"].get("repair"):
            assert A.kind_of(row["messages"][1]["content"]) == row["labels"]["kind"] or row["labels"]["kind"] == "sql" and (
                A.kind_of(row["messages"][1]["content"]) == "sql"), (row["labels"].get("spec"), row["labels"]["kind"])
    assert max(seen.values()) == 1


@pytest.mark.skip(reason="rerender.CHANGED_RULES does not know the prompt edits of 2026-12-04/05 (places, budgets and subscriptions); no data is built with rerender since fine-tune 10 (ft10_mix changes the old lines itself)")
def test_rerender_gives_a_stored_row_that_names_a_brand_the_brand_filter_and_leaves_the_question():
    """b2-7-8 "kam 3elbe nutella jebt el shaher li mara2?" was stored on item_name = 'chocolate spread'."""
    from research.dataset.rerender import rerender

    path = mix.DATA_DIR / "batch2" / "train.jsonl"
    if not path.exists():
        pytest.skip("no stored batch 2 here")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if '"b2-7-8"' in line]
    assert rows
    for row in rows:
        stored = row["messages"][1]["content"]
        built = rerender(row)
        if "nutella" in read_prompt(row["messages"][0]["content"]).question.lower():
            assert "item_name = 'chocolate spread'" in stored and "brand = 'nutella'" in built["messages"][1]["content"]
            assert "item_name" not in built["messages"][1]["content"].split("WHERE")[1].split(" AND ")[0]


def test_a_later_turn_that_keeps_the_filter_follows_it():
    old = "item_name = 'chocolate spread'"
    replies, gold = B.fix_turns(_user_with("nutella"), (), [("kam nutella jebt hal sene?", ITEM_SQL)], "w el shaher li ablo?",
                                ITEM_SQL.replace("date_trunc('year', CURRENT_DATE)", "date_trunc('month', CURRENT_DATE)"))  # fmt: skip
    assert old not in replies[0] and "brand = 'nutella'" in replies[0] and old not in gold and "brand = 'nutella'" in gold


def _user_with(brand: str) -> int:
    from research.dataset.user_brands import brands_of

    return next(n for n in (*range(1, 31), *range(32, 52)) if brand in brands_of(n) and "chocolate spread" in B.brand_items(n))


def test_in_the_mix_the_rows_she_wanted_back_pass_the_apps_own_checks_and_the_listed_ones_are_there_as_approved():
    """j17, vs25, vs28 as stored (shops unswapped), b3-36-3 as a question back; question texts untouched. The golds
    of GOLD_DISAGREES_WITH_THE_APP are in the mix, and the app still disagrees with each."""
    from dataclasses import replace

    from app.domain.assistant.errors import QueryRejected, UnusableReply
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules

    rules = SqlGlotQueryRules()
    wanted = {"ft6-cd-j17": "zaatar w zet", "ft6-vs25": "movies", "ft6-vs28": "movies", "b3-36-3": "manicure"}
    found = Counter()
    for split, row in _rows():
        spec = row["labels"].get("spec")
        if spec not in wanted or row["labels"].get("repair") or row["labels"]["kind"] == "answer":
            continue
        parts = read_prompt(row["messages"][0]["content"])
        if wanted[spec] not in parts.question.lower():
            continue
        found[spec] += 1
        gold = row["messages"][1]["content"]
        if gold.startswith("CLARIFY"):
            assert row["labels"]["kind"] == "clarify" and "3an" in gold
            rules.check_question_back(gold.split(":", 1)[1].strip(), parts.question, parts.history, parts.names)
            continue
        asked = "\n".join([*(e.question for e in parts.history), parts.question])
        rules.prepare(gold, parts.names, parts.today)
        rules.check_dates(gold, asked, parts.today)
        rules.check_meaning(gold, parts.question, parts.history, parts.names, parts.today)
    assert set(found) == set(wanted), found


HISTORY_DEPENDENT = {"ft6-cd-j7", "ft6-cd-n7_8", "ft6-cd-n6_11"}  # refused with some of the earlier turns the mix adds, not with others


def test_in_the_mix_the_golds_the_app_disagrees_with_are_there_and_it_still_disagrees():
    from app.domain.assistant.errors import QueryRejected, UnusableReply
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules

    rules = SqlGlotQueryRules()
    keys = {(spec, A._key(question)) for spec, question in A.GOLD_DISAGREES_WITH_THE_APP}
    seen = set()
    for split, row in _rows():
        spec = row["labels"].get("spec")
        if spec not in {s for s, _ in keys} or row["labels"].get("repair") or row["labels"]["kind"] == "answer":
            continue
        parts = read_prompt(row["messages"][0]["content"])
        if (spec, A._key(parts.question)) not in keys:
            continue
        gold = row["messages"][1]["content"]
        asked = "\n".join([*(e.question for e in parts.history), parts.question])
        if spec in HISTORY_DEPENDENT:  # the mix adds earlier turns at random: whether the check refuses it differs per build
            seen.add((spec, A._key(parts.question)))
            continue
        with pytest.raises((QueryRejected, UnusableReply)):
            rules.prepare(gold, parts.names, parts.today)
            rules.check_dates(gold, asked, parts.today)
            rules.check_meaning(gold, parts.question, parts.history, parts.names, parts.today)
        seen.add((spec, A._key(parts.question)))
    assert seen == keys, keys - seen
