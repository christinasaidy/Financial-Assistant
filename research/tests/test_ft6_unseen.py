"""The unseen-item test is scored with the 307-item word table (research/evaluation/ft6_unseen.py, 2026-11-30)."""

from app.infrastructure.sql.query_rules import SqlGlotQueryRules

from research.dataset import item_names as I
from research.evaluation import ft6_unseen as U


def test_control_and_held_out_golds_both_pass_the_apps_checks_with_the_full_table():
    found = U.check()
    assert (found["control pass"], found["held-out pass"]) == (51, 51)
    assert found["control reject"] == [] and found["held-out reject"] == []


def test_the_apps_own_table_reads_the_held_out_items_too_since_batch_5_joined_it():
    app = U.check(SqlGlotQueryRules())  # the app's table: 307 items since 2026-12-02 (207 before, which could not)
    assert (app["control pass"], app["held-out pass"]) == (51, 51)
    assert app["control reject"] == [] and app["held-out reject"] == []


def test_the_held_out_user_has_the_renamed_items_without_brands_and_only_held_out_names_replace_items():
    control, held = U.users()
    assert set(U.rename().values()) <= set(held.items) and not set(U.rename()) & set(held.items)
    assert set(U.rename().values()) <= I.HELD_OUT_ITEMS
    assert not any(line.brand for r in held.receipts for line in r.lines if line.item in set(U.rename().values()))
    assert len(U.pairs()) == 61
