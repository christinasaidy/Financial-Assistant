"""Fine-tune 7, single questions (research/dataset/ft7_words.py): the brand in item lists and "why so much on X".

The draft checks read raw/ft7/words (drafts.txt, and jobs.jsonl from --prepare); they are skipped when the raw folder
is not there (it is git-ignored).
"""

import json
from collections import Counter

import pytest

from research.dataset import ft6_words as w
from research.dataset import ft7_words as f7

HAVE_DRAFTS = f7.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft7/words/drafts.txt here")
DRAFTS = f7.read_drafts() if HAVE_DRAFTS else []


def test_an_item_list_has_the_brand_right_after_the_item():
    data = w.user_data(1)
    sql = f7.b_listbrand("dishwasher tablets", "", "", data)
    assert sql.startswith("SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases")
    assert "item_name = 'dishwasher tablets'" in sql and sql.endswith("ORDER BY receipt_date")


def test_why_so_much_lists_the_biggest_lines_of_a_category_a_shop_or_an_item():
    data = w.user_data(1)
    for arg, condition in (("cat:Groceries", "category = 'Groceries'"), ("dishwasher tablets",
                                                                       "item_name = 'dishwasher tablets'")):
        sql = f7.b_whyspent(arg, w.PERIODS["lm"], "", data)
        assert condition in sql and sql.endswith(f"ORDER BY line_total_usd DESC LIMIT {f7.BIGGEST}")
    shop = min(data.shops)
    assert f"vendor = '{shop}'" in f7.b_whyspent(f"shop:{shop}", "", "", data)


def test_the_builders_are_registered_with_ft6_words():
    assert {"listbrand", "boughtatbrand", "whyspent"} <= set(w.BUILDERS)


@needs_drafts
def test_every_draft_builds_and_the_new_kinds_have_enough_lines():
    kinds = Counter(w.gold_parts(d.gold)[0] for d in DRAFTS)
    assert kinds["listbrand"] >= 12 and kinds["whyspent"] >= 12, kinds
    for draft in DRAFTS:
        w.build_gold(draft)  # raises DraftError for a name the user does not have


@needs_drafts
def test_no_draft_copies_a_test_question_or_another_draft():
    assert w.test_copies([d.question for d in DRAFTS]) == {}
    assert w.copies([d.question for d in DRAFTS]) == {}


@needs_drafts
@pytest.mark.skipif(not f7.JOBS_FILE.exists(), reason="no jobs.jsonl: run --prepare")
def test_every_prepared_draft_passed_the_app_on_the_first_try():
    jobs = [json.loads(line) for line in f7.JOBS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert {job["id"] for job in jobs} == {d.id for d in DRAFTS}
    assert [job["id"] for job in jobs if not job["outcome"]["passed"]] == []
