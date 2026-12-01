"""Fine-tune 6 (research/dataset/ft6_kinds.py): kinds of product that are not one of the user's categories.

The draft checks read raw/ft6/kinds (drafts.txt, and jobs.jsonl from --prepare); skipped when it is not there.
"""

import json
import re
from collections import Counter

import pytest

from research.dataset import ft6_kinds as k
from research.dataset import ft6_words as w

HAVE_DRAFTS = k.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/kinds/drafts.txt here")
DRAFTS = k.read_drafts() if HAVE_DRAFTS else []
NOT_QUERIES = {"user has none of the kind": "CLARIFY", "which is better": "CLARIFY", "someone else's": "UNSUPPORTED",
               "prediction": "UNSUPPORTED", "prices in general": "UNSUPPORTED", "pure advice": "UNSUPPORTED",
               "no period": "CLARIFY"}  # fmt: skip
# Her not-found forms (her approved question backs), with the user's own word in them.
NOT_FOUND = (r"^ma la2ayt (.+) bel fwatir, msajal(in)? bi esem tene\?$", r"^ma edert le2e fatoura 3an (.+)$",
             r"^I can't find any (.+) on your receipts\. Which items do you mean\?$")


@needs_drafts
def test_every_kind_has_each_shape_and_enough_lines():
    shapes = {kind: Counter() for kind in k.KINDS}
    for draft in DRAFTS:
        arg = w.gold_parts(draft.gold)[1]
        if draft.form == "SQL" and arg.startswith("@"):
            shapes[arg[1:]][draft.reading] += 1
    for kind, found in shapes.items():
        least = 3 if kind == "cleaning" else 5  # cleaning has batch 1's tandif lines already
        assert sum(found.values()) >= least, (kind, found)
        assert {"kind count", "kind where", "kind latest"} <= set(found), (kind, found)
    assert len(DRAFTS) >= 60


@needs_drafts
def test_each_reading_has_its_one_shape():
    for draft in DRAFTS:
        kind, arg, period, _ = w.gold_parts(draft.gold)
        if draft.reading in NOT_QUERIES:
            assert draft.form == NOT_QUERIES[draft.reading], draft.id
            continue
        assert kind == k.SHAPES[draft.reading], draft.id
        if draft.reading == "a category word":
            assert arg in w.user_data(draft.user).categories, draft.id
            assert arg.lower() in draft.question.lower(), draft.id  # the category's own word, not a kind word
        else:
            assert arg.startswith("@") and arg[1:] in k.KINDS, draft.id
        if kind in ("where", "lastof"):
            assert period == "none", draft.id


@needs_drafts
def test_a_user_with_none_of_the_kind_is_asked_back_in_her_form():
    for draft in (d for d in DRAFTS if d.reading == "user has none of the kind"):
        text = w.build_gold(draft).removeprefix("CLARIFY: ")
        hit = next((re.match(p, text) for p in NOT_FOUND if re.match(p, text)), None)
        assert hit and (hit.group(1) in draft.question or hit.group(1) == "clothes"), draft.id  # "clothing" in English
        words = {"tyeb": "clothes", "malebis": "clothes", "clothes": "clothes", "dawa": "medicine", "makeup": "makeup",
                 "skincare": "skincare", "tondif": "cleaning", "electronics": "electronics", "kartasiye": "stationery",
                 "stationery": "stationery"}  # fmt: skip
        with pytest.raises(w.DraftError):
            w._items("@" + words[hit.group(1)], w.user_data(draft.user))


@needs_drafts
def test_mostly_arabizi_some_mixed_and_english_train_and_validation_apart():
    languages = Counter(d.language for d in DRAFTS)
    assert languages["ar"] > len(DRAFTS) / 2 and languages["mix"] >= 4 and languages["en"] >= 8, languages
    assert not [d.id for d in DRAFTS if d.user >= 900]
    assert 0.05 <= sum(d.split == "validation" for d in DRAFTS) / len(DRAFTS) <= 0.2


@needs_drafts
def test_her_rules_for_the_wording():
    for draft in DRAFTS:
        assert not w.rejected(draft.question) and not w.speaker_problems(draft), draft.id
        assert not [word for word in w.NEVER if w._has(draft.question, word)], draft.id  # defe3t, zawrate, ...
        assert not re.search(r"ma fik|at least|you can't", draft.question.lower()), draft.id
        assert "/" not in draft.question, draft.id
    assert w.copies([d.question for d in DRAFTS]) == {}


@needs_drafts
def test_no_kind_word_is_mostly_queries_with_the_mix():
    mine = [(d.question, d.form) for d in DRAFTS]
    assert w.skewed(w.skew(mine, k.AUDIT_WORDS)) == {}
    # "edewye" (2026-12-01): 6 rows, 83% queries: six gap-word copies of approved rows; no question-back source exists for it
    assert set(w.skewed(w.skew(w.mix_questions() + mine, k.AUDIT_WORDS))) <= {"edewye"}


@needs_drafts
def test_no_draft_copies_a_test_question():
    assert w.test_copies([d.question for d in DRAFTS]) == {}


@needs_drafts
def test_every_gold_went_through_the_app_and_was_taken_as_it_is():
    if not k.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in w.read_jobs(k.JOBS_FILE)}
    assert set(jobs) == {d.id for d in DRAFTS}, "the jobs are not the drafts: prepare again"
    for draft in DRAFTS:
        job = jobs[draft.id]
        assert (job["question"], job["gold"], job["user"]) == (draft.question, draft.gold, draft.user), draft.id
        assert job["outcome"]["passed"] and job["outcome"]["attempts"] == 1, (draft.id, job["outcome"])


@needs_drafts
def test_the_review_lists_every_line_flagged_ones_first(tmp_path):
    if not k.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = k.review(path=tmp_path / "review.md")
    assert text.startswith(k.TITLE) and "Every line is new." in text
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)
    assert all(f"`{d.id}`" in flagged for d in DRAFTS if d.flag)
    assert all(f"`{d.id}` {d.question} ->" in flagged + rest for d in DRAFTS)
    assert "SELECT" not in text


# --- the code ---


def _draft(gold: str, user: int = 15) -> w.Draft:
    return w.Draft("x1", ("fweke",), "r", user, "ar", gold, "q")


def test_a_kind_is_the_users_items_of_it_as_the_word_table_has_them():
    table = w.word_table_kinds()
    assert "fruits" in table["apples"] and "clothes" in table["t-shirt"] and "medicine" in table["painkillers"]
    data = w.user_data(15)
    fruits = w._items("@fruits", data)
    assert fruits and all("fruits" in table[item] for item in fruits)
    assert set(fruits) == {i for i in data.items if "fruits" in table.get(i, frozenset())}
    with pytest.raises(w.DraftError):
        w._items("@medicine", data)  # user 15 bought none
    assert w._items("@cleaning", w.user_data(1)) == sorted(  # the catalogue's groups are the same as before
        i for i in w.user_data(1).items if w.user_data(1).catalogue.item(i).group == "cleaning")


def test_the_latest_purchase_of_a_kind():
    sql = w.build_gold(_draft("lastof;@fruits"))
    assert sql.startswith("SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE item_name IN (")
    assert sql.endswith(" ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    with pytest.raises(w.DraftError):
        w.build_gold(_draft("lastof;@fruits;tm"))
    assert w.describe(_draft("lastof;@fruits")) == "SQL: the latest purchase of fruits items"


def test_the_audit_counts_the_kind_words():
    assert {"dawa", "fweke", "khodra", "makeup", "skincare", "snacks", "kartasiye", "tyeb"} <= set(k.AUDIT_WORDS)
    assert json.dumps(k.SHAPES)  # one builder per question kind


@needs_drafts
def test_her_top_shop_forms_plural_and_singular_on_different_users_and_asked_back_for_every_shape():
    plural = [d for d in DRAFTS if re.search(r"mn aya (ma7alet|pharmacie) 3am j(i|ee)b aktar shi", d.question) and d.form == "SQL"]
    singular = [d for d in DRAFTS if re.search(r"mn aya (ma7al|pharmacie) aam j(i|ee)b .+ aktar shi$", d.question) and d.form == "SQL"]
    assert len(plural) >= 4 and len(singular) >= 4
    assert {w.gold_parts(d.gold)[0] for d in plural} == {"where"}  # every shop, most first, no LIMIT
    assert {w.gold_parts(d.gold)[0] for d in singular} == {"wheretop"}  # the one shop
    assert not {d.user for d in plural} & {d.user for d in singular}
    none = [d for d in DRAFTS if d.reading == "user has none of the kind"]
    shapes = Counter()
    for draft in none:
        text = draft.question.lower()
        shapes["top"] += bool(re.search(r"aktar shi", text))
        shapes["latest"] += bool(re.search(r"ekher|last", text))
        shapes["count"] += bool(re.search(r"kam mar", text))
        shapes["where"] += bool(re.search(r"mn wen", text))
        shapes["total"] += bool(re.search(r"aday|adesh", text))
        shapes["list"] += bool(re.search(r"^shu jebet|^3edele", text))
    assert all(shapes[s] >= 1 for s in ("top", "latest", "count", "where", "total", "list")), shapes
    assert shapes["top"] >= 4 and len({d.user for d in none}) >= 8


def test_lately_with_no_period_is_asked_back_and_never_given_earlier_turns():
    job = {"words": ["tyeb"], "reading": "no period", "gold": "clarify;x", "gold_reply": "CLARIFY: 3an aya fatra bel zabt?"}
    assert w.history_labels(job, "mn aya ma7alet 3am jeeb aktar shi tyeb ekher fatra") == ("C4", "hal fatra")


@needs_drafts
def test_reviewed_holds_every_line_and_the_replay_only_her_reviewed_lines():
    if not k.REVIEWED.exists():
        pytest.skip("no reviewed.json yet")
    reviewed = json.loads(k.REVIEWED.read_text(encoding="utf-8"))
    assert reviewed == {d.id: d.question for d in DRAFTS}  # nothing was dropped
    files = [w.DATA_DIR / f"kinds_{split}.jsonl" for split in ("train", "validation")]
    if not all(f.exists() for f in files):
        pytest.skip("run --replay first")
    rows = [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]
    assert sorted(r["labels"]["spec"] for r in rows) == sorted(k.SPEC_PREFIX + i for i in reviewed)
    for row in rows:
        ident = row["labels"]["spec"].removeprefix(k.SPEC_PREFIX)
        assert f"Question: {reviewed[ident]}" in row["messages"][0]["content"], ident
