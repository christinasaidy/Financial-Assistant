"""Fine-tune 6, batch 2 (research/dataset/ft6_requests.py): receipt requests, two questions in one message, and the
priciest item / one item's price at one shop.

The draft checks read raw/ft6/batch2 (drafts.txt, and jobs.jsonl from --prepare, which ran every gold through the
app); they are skipped when the raw folder is not there (it is git-ignored).
"""

import re
from collections import Counter

import pytest

from research.dataset import ft6_requests as r
from research.dataset import ft6_words as w

HAVE_DRAFTS = r.DRAFTS.exists()
LOCKED_PARTS = ("receipts", "two", "price", "price2")  # approved by her in rounds 1-3 (2026-11-26)
# Part 5 lines not locked after her top-N round (2026-11-27): three in my wording, and tn69 (hers, "3and min 2akalt
# mberha"), which the app's names check sends back (no restaurant word): for her and the lead.
TOPN_WAITING: set[str] = set()  # all four approved and locked by her answers (2026-11-28)
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch2/drafts.txt here")
DRAFTS = r.read_drafts() if HAVE_DRAFTS else []
TEST_USERS = range(900, 1000)


def mine(part: str, shape: str | None = None) -> list[r.Draft]:
    return [d for d in DRAFTS if d.part == part and (shape is None or d.shape == shape)]


def gold_of(draft: r.Draft) -> str:
    return r.build_gold(draft)


# --- the drafts ---


@needs_drafts
def test_every_draft_is_a_batch_1_to_4_user_and_its_split_follows_the_user():
    assert not [d.id for d in DRAFTS if d.user in TEST_USERS or d.user == 31]  # 31 is the old test user
    assert {d.split for d in DRAFTS if d.user in w.VALIDATION} == {"validation"}
    assert {d.split for d in DRAFTS if d.user not in w.VALIDATION} == {"train"}
    assert 0.05 <= sum(d.split == "validation" for d in DRAFTS) / len(DRAFTS) <= 0.2
    for draft in DRAFTS:
        w.user_data(draft.user)  # a batch 1-4 user, or it raises


@needs_drafts
@pytest.mark.parametrize("part, least", [("receipts", 55), ("two", 55), ("price", 35), ("price2", 100), ("topn", 30)])
def test_each_part_has_its_lines_mostly_in_arabizi_with_some_mixed_and_english(part, least):
    lines = mine(part)
    assert len(lines) >= least
    languages = Counter(d.language for d in lines)
    assert languages["ar"] > len(lines) / 2 and languages["mix"] >= 5 and languages["en"] >= 4, languages


@needs_drafts
def test_no_sentence_twice_no_test_copy_no_rejected_or_wrong_gender_word():
    assert w.copies([d.question for d in DRAFTS]) == {}
    assert len({d.question.lower() for d in DRAFTS}) == len(DRAFTS)
    assert w.test_copies([d.question for d in DRAFTS]) == {}
    assert not [d.id for d in DRAFTS if w.rejected(d.question)]
    assert not [d.id for d in DRAFTS if w.speaker_problems(d)]
    assert not [d.id for d in DRAFTS if "/" in d.question or "estanna" in d.question.lower()]
    # her rulings: "tyeb" is only clothes; a noun is counted with kam, never aday ("kam fatoura", "kam mara")
    assert not [d.id for d in DRAFTS if re.search(r"\btyeb\b", d.question.lower())]
    assert not [d.id for d in DRAFTS if re.search(r"\b(aday|adday|adde|adesh) (fatoura|fetoura|mara|marra)\b",
                                                  d.question.lower())]  # fmt: skip


# --- part 1: receipt requests ---

HER_FORMS = ("kif fie zid fwetir", "zedle eendak hal fatoura", "7otele hay el fatoura", "badi 7ot fatoura",
             "badi zid fatoura", "bade fawit fatoura", "i wanna scan a receipt", "sajelle", "shil hal fatoura",
             "ghayyer hal fatoura", "ballashet sajel")  # fmt: skip
# Natural forms the app's line misses (app_messages.receipt_screen, not changed here): listed for the lead.
# The lead widened its patterns on 2026-11-26 for the 14 forms batch 2 found it missed (r05 r17 r19 r20 r21 r22 r30
# r32 r34 r37 r39 r43 r44 r45). Her round-1 forms it does not know yet: sajele, tzedle, 3adele, m7i, 7otoli, hoteli,
# sahih, lghi, ghayerle (r09 r17 r34 r41 q12 r49 r50 r56 r57 q21): the lead added them the same day, none is missed now.
APP_MISSES: set[str] = set()

# Her round-1 edits of reports/ft6_batch2_review.md (2026-11-26): her wording, as she left it (the first of each
# slash), and the other alternatives of her slashes, each on its own line.
HER_ROUND1 = {
    "r05": "baddi zid fatourit Spinneys taba3 mbere7", "r48": "badi zid fatourit Spinneys taba3 lyom",
    "r09": "sajele 25$ benzine mbere7",
    "r11": "7otele fatourit el sushi li akalto mbere7", "r49": "7otoli fatourit el sushi li akalto mbere7",
    "r50": "hoteli fatourit el sushi li akalto lyom", "r51": "zedle fatourit el sushi li akalto mbere7",
    "r17": "fik tzedle hal fatoura?", "r52": "fik tzidle hal fatoura?",
    "r19": "zedle fatourit Uber taba3 lyom", "r53": "zidli fatourit Uber taba3 lyom",
    "r33": "ghayyer hal fatoura please, el mablagh ghalat", "r54": "ghayyer hal fatoura please, el total ghalat",
    "r34": "3adele el fatoura li zedta mbere7", "r55": "3adelle el fatoura li zedta mbere7",
    "r35": "sa7e7 el fatoura taba3 O&C, ken fiya 3 kyes msh 2", "r56": "sahih el fatoura taba3 O&C, ken fiya 3 kyes msh 2",
    "r41": "m7i ekher fatoura sajalta", "r57": "lghi ekher fatoura sajalta",
    "q10": "ghayer el fatoura taba3 Toters, w adesh sarafet 3and Toters hal shaher?",
    "q21": "ghayerle el fatoura taba3 Toters, w adesh sarafet 3and Toters hal shaher?",
    "q12": "m7i el fatoura li 7atayta mbere7, w aday sarafet 3and Zaatar w Zeit hal sene?",
    "c02": "men awal ma balashet sajel masroufe, adesh sarafet bel majmou3?",
    "c11": "men awal ma ballashet sajel masroufe, adesh sert sarfe?",
    "c04": "kam fatoura zedet hal jem3a?", "c12": "kam fatoura sajalet el jem3a li mar2it?",
    "c13": "kam fatoura hatayt hal jem3a?", "c14": "kam fatoura dakhalet hal jem3a?", "c15": "kam fatoura fawatet hal jem3a?",
    "k13": "adeysh kalafne kilo el tefe7 3and Hibou?",
    "v01": "kam marra rehet 3a Stories hal shaher w adesh sarafet honik?",
    "v07": "kam marra rehet 3a Cafe Younes hal shaher w adesh sarafet hawnik?",
}  # fmt: skip


@needs_drafts
def test_her_round_1_wording_is_kept_and_her_replaced_forms_never_come_back():
    by_id = {d.id: d for d in DRAFTS}
    for ident, question in HER_ROUND1.items():
        assert by_id[ident].question == question, ident
    assert r.WRONG == ("em7e", "tfe7", "7otle", "ghili")  # 7otle and ghili: her rulings, 2026-11-26
    assert not [d.id for d in DRAFTS if [word for word in r.WRONG if w._has(d.question, word)]]
    assert not [d.id for d in DRAFTS if d.flag and d.part in LOCKED_PARTS]  # every line she saw is approved
    from research.dataset.users import gender_of

    assert gender_of(by_id["c11"].user).value == "woman"  # "sert sarfe" is the woman's form
    # never a line that takes the refusal for granted (her batch-1 ruling, 2026-11-26)
    assert not [d.id for d in DRAFTS if re.search(r"\bma fik\b|\bat least\b", d.question.lower())]


@needs_drafts
def test_her_own_request_forms_are_there():
    text = " ".join(d.question.lower() for d in mine("receipts"))
    assert not [form for form in HER_FORMS if form not in text]


@needs_drafts
def test_a_request_is_refused_and_a_request_with_a_question_answers_the_question():
    requests = [d for d in mine("receipts") if d.shape != "contrast"]
    for draft in requests:
        if draft.shape == "request + question":
            assert draft.form == "SQL", draft.id
        else:
            assert draft.shape in ("request alone", "request + honik, no shop") and draft.form == "UNSUPPORTED", draft.id
        assert draft.screen in ("scan", "receipts"), draft.id
    asked = sum(d.shape == "request + question" for d in requests) / len(requests)
    assert 0.25 <= asked <= 0.45, asked  # about a third carry a spending question
    assert {d.screen for d in requests} == {"scan", "receipts"}
    assert sum(d.screen == "receipts" for d in requests) >= 15  # edit, change an amount, delete
    for draft in mine("receipts", "request + honik, no shop"):
        assert "honik" in draft.question.lower() or "there" in draft.question.lower(), draft.id
        assert not [s for s in w.user_data(draft.user).shops if w._has(draft.question, s.lower())], draft.id


@needs_drafts
def test_the_contrast_lines_use_the_verbs_in_a_question_and_get_no_line():
    from app.domain.assistant.app_messages import receipt_screen

    contrast = mine("receipts", "contrast")
    assert len(contrast) >= 5
    for draft in contrast:
        assert draft.form == "SQL" and draft.screen == "-" and receipt_screen(draft.question) is None, draft.id


@needs_drafts
def test_the_apps_line_fires_on_every_request_but_the_listed_natural_forms():
    missed = {d.id for d in DRAFTS if r.screen_of(d.question) != d.screen}
    assert missed == APP_MISSES  # a change in app_messages shows here; the list goes to the lead
    for ident in ("r05", "r21", "r30", "r39", "r43", "r45"):  # a few of the forms the lead's change took in
        draft = next(d for d in DRAFTS if d.id == ident)
        assert r.screen_of(draft.question) == draft.screen != "-", ident


# --- part 2: two questions in one message ---

PERIOD_CUES = {
    "tm": r"hal shaher|he el shaher|hayda el shaher|heda el shaher|this month",
    "lm": r"el shaher el madi|el shaher li mara2|el shaher li ata3|ekher shaher|last month",
    "tw": r"hal jem3a|hal jemaa|hay el jem3a|this week",
    "lw": r"el jem3a li mar2it|el jemaa li mar2it|el jemaa el madye|el jem3a el madye|ekher jemaa|last week",
    "yr": r"hal sene|me?n awal el sene|this year|hay el sene|haydi seni|hayde l sene",
    "l3m": r"ekher tlet (shhour|eshor|eshhor|oshhor|oshor)|ekher 3 shhour|last (3|three) months",
    "l2w": r"(ekher|el) jem?e?3t(ein|ain|en)|jem?e?3t(ein|ain|en) el ekhrin",
    "ly": r"el sene el madye|el sene li mar2it|last year|haydik el sene",
    "m2": r"mn shah?r(ein|ain|en|eyn)",
    "w2": r"mn jem?e?3t(ein|ain|en)|the week before last",
    "yd": r"mberha|fi mbereh|mbereh\?",
    "yago": r"lyom men sene|el yom mn sene|a year ago today",
    "none": r"",
}  # fmt: skip
ANY = "|".join(cue for cue in PERIOD_CUES.values() if cue)


def periods_of(draft: r.Draft) -> list[str]:
    kind, arg, period, _ = w.gold_parts(draft.gold)
    if kind == "two":
        return [part.period for part in r.read_parts(arg, period)]
    return [period]


@needs_drafts
def test_every_query_has_the_periods_its_question_names():
    for draft in (d for d in DRAFTS if d.form == "SQL" and not d.after):  # a follow-up keeps its turn's period
        text = draft.question.lower()
        named = {p for p, cue in PERIOD_CUES.items() if cue and re.search(cue, text)}
        wanted = set(periods_of(draft)) - {"none"}
        assert named == wanted, (draft.id, named, wanted)


@needs_drafts
def test_a_total_and_the_items_of_one_shop_are_a_union_of_the_receipts_total_and_the_lines():
    # An outside review (2026-11-28): purchase lines leave out 'Tax, discounts & rounding' and receipts with no lines,
    # so the items' column total is not what was spent (t01: lines $41.10, receipts $56.20). The total is the receipts'.
    lines = mine("two", "total + items, one shop")
    assert len(lines) >= 12
    for draft in lines:
        kind, arg, period, _ = w.gold_parts(draft.gold)
        parts = r.read_parts(arg, period)
        assert kind == "two" and [p.kind for p in parts] == ["total", "bought"] and parts[0].name == parts[1].name
        sql = gold_of(draft)
        assert sql.startswith("SELECT 'total' AS part, NULL AS receipt_date, NULL AS item_name, currency AS currency, "
                              "SUM(total) AS amount, SUM(total_usd) AS amount_usd FROM receipts WHERE vendor = "), draft.id
        assert " UNION ALL SELECT 'items' AS part, receipt_date AS receipt_date, " in sql, draft.id


@needs_drafts
def test_two_questions_on_different_rows_are_one_union_with_a_part_column():
    lines = [d for d in mine("two") if w.gold_parts(d.gold)[0] == "two"]
    assert len(lines) >= 30
    kinds = Counter(frozenset(p.kind for p in r.read_parts(*w.gold_parts(d.gold)[1:3])) for d in lines)
    assert kinds[frozenset({"total", "bought"})] >= 4 and kinds[frozenset({"visits", "bought"})] >= 4
    assert kinds[frozenset({"total", "item"})] >= 4 and kinds[frozenset({"item", "bought"})] >= 4
    for draft in lines:
        sql = gold_of(draft)
        branches = sql.split(" ORDER BY ")[0].split(" UNION ALL ")
        assert len(branches) == 2, draft.id
        columns = [re.findall(r" AS (\w+)", b.split(" FROM ")[0]) for b in branches]
        assert columns[0] == columns[1] and columns[0][0] == "part", (draft.id, columns)
        names = [re.match(r"SELECT '([^']+)' AS part", b).group(1) for b in branches]
        assert names[0] != names[1], draft.id
        assert sql.endswith(" ORDER BY part, receipt_date") == ("receipt_date" in columns[0]), draft.id


@needs_drafts
def test_a_count_and_a_total_of_the_same_rows_are_one_select():
    for draft in mine("two"):
        if draft.shape.startswith("count + total"):
            sql = gold_of(draft)
            assert "UNION" not in sql and "COUNT(DISTINCT receipt_id)" in sql and "GROUP BY currency" in sql, draft.id


# --- part 3: the priciest / cheapest item at one shop, and one item's price at one shop ---

PLURAL = r"\b(osas|ghrad|ota3|eta3|things|items)\b"


@needs_drafts
def test_the_priciest_or_cheapest_at_a_shop_is_per_unit_with_the_number_asked():
    lines = [d for d in DRAFTS if w.gold_parts(d.gold)[0] in ("priciestat", "cheapestat")]
    assert len(lines) >= 20
    assert {w.gold_parts(d.gold)[0] for d in lines} == {"priciestat", "cheapestat"}
    for draft in lines:
        kind, arg, _, shop = w.gold_parts(draft.gold)
        sql = gold_of(draft)
        assert f"vendor = '{shop}'" in sql and shop.lower() in draft.question.lower(), draft.id
        assert ("MAX(line_total_usd / quantity)" if kind == "priciestat" else "MIN(line_total_usd / quantity)") in sql
        number = re.search(r"\b(\d)\b", draft.question)
        wanted = int(number.group(1)) if number else (3 if re.search(PLURAL, draft.question.lower()) else 1)
        assert sql.endswith(f"LIMIT {wanted}"), (draft.id, wanted)
        assert (kind == "priciestat") == bool(re.search(r"aghla|expensive|priciest|the most", draft.question.lower()))


@needs_drafts
def test_an_items_price_at_a_shop_is_the_latest_and_usually_is_the_average_and_range():
    lines = [d for d in mine("price") if w.gold_parts(d.gold)[0] in ("latestat", "kiloat", "usualat")]
    assert len(lines) >= 14
    for draft in lines:
        kind, item, _, shop = w.gold_parts(draft.gold)
        text, sql = draft.question.lower(), gold_of(draft)
        assert f"vendor = '{shop}'" in sql and f"item_name = '{item}'" in sql, draft.id
        assert (kind == "usualat") == bool(re.search(r"3adatan|aadatan|bel 3ade|usually", text)), draft.id
        assert (kind == "kiloat") == ("kilo" in text), draft.id
        if kind != "usualat":
            assert sql.endswith("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"), draft.id
    assert sum("bi aday" in d.question.lower() for d in lines) >= 3  # her ruling: bi aday jebet = the price


@needs_drafts
def test_the_contrast_lines_spend_on_the_item_or_ask_it_everywhere():
    contrast = [d for d in mine("price") if d.shape.startswith("contrast")]
    assert len(contrast) >= 5
    for draft in contrast:
        kind = w.gold_parts(draft.gold)[0]
        assert kind in ("item", "latest", "cheapshop", "boughtat"), draft.id
        if kind == "item":
            assert re.search(r"\b(3al|aal)\b", draft.question.lower()), draft.id  # spent ON it, not its price


@needs_drafts
def test_a_question_back_only_when_the_user_never_went_there_or_never_bought_it():
    asked = [d for d in DRAFTS if d.form == "CLARIFY"]
    assert len(asked) >= 6
    for draft in asked:
        data, reply = w.user_data(draft.user), gold_of(draft)
        if draft.shape == "shop the user never went to":
            shop = re.search(r"(?:3end|bi|mn(?! 3end)|from) (.+?)(?:\.| Which|$)", reply).group(1).strip()
            assert shop not in data.shops and shop.lower() in draft.question.lower(), draft.id
        else:
            assert draft.shape == "item the user never bought", draft.id
            item = re.search(r"(?:3an|la2ayt|find any) (\w+)", reply).group(1)
            if item == "cinema":  # her films part: a user with no cinema ticket
                assert "cinema ticket" not in data.items and re.search(r"cine|movie|film", draft.question.lower())
            else:
                assert item not in data.items and item in draft.question.lower(), draft.id


# --- every gold through the app ---


@needs_drafts
def test_every_gold_went_through_the_app_and_was_taken_as_it_is():
    if not r.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in r.read_jobs()}
    assert set(jobs) == {d.id for d in DRAFTS}, "the jobs are not the drafts: prepare again"
    gaps = {d.id for d in DRAFTS if not jobs[d.id]["outcome"]["passed"]}
    assert gaps == APP_WORD_GAPS  # the word table's missing film words: for the lead
    for ident in gaps:
        assert {"is not something the user mentioned" in problem
                for problem in jobs[ident]["outcome"]["problems"]} == {True}, ident
    for draft in (d for d in DRAFTS if d.id not in gaps):
        job = jobs[draft.id]
        assert (job["question"], job["gold"], job["user"]) == (draft.question, draft.gold, draft.user), draft.id
        assert job["gold_reply"] == gold_of(draft), draft.id
        assert job["outcome"]["passed"], (draft.id, job["outcome"])
        assert job["outcome"]["attempts"] == 1 and not job["outcome"]["problems"], draft.id
        assert w.answer_form(job["gold_reply"]) == draft.form, draft.id
        if draft.form == "SQL":
            assert job["outcome"]["rows"] > 0, draft.id
        assert job["screen_found"] == r.screen_of(draft.question), draft.id
        if draft.form == "UNSUPPORTED" and draft.id not in APP_MISSES:
            from app.domain.assistant.app_messages import for_question

            messages = for_question(draft.question)
            assert job["shown"].endswith(messages.scan if draft.screen == "scan" else messages.receipts), draft.id


@needs_drafts
def test_the_review_file_shows_only_the_lines_she_has_not_approved(tmp_path):
    if not r.JOBS_FILE.exists() or not r.REVIEWED.exists():
        pytest.skip("run --prepare and lock reviewed.json first")
    text = r.review(path=tmp_path / "review.md")
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## New", 1)
    new, closing = rest.split("\n## Approved and locked in reviewed.json", 1)
    kept = set(closing.split("\n\n", 2)[1].split(", "))
    approved = r.locked(DRAFTS)
    # parts 1-4 (her three rounds) and part 5 (her top-N round), but the lines still waiting for her
    assert approved == {d.id for d in DRAFTS if d.part in LOCKED_PARTS or d.part in ("topn", "topn2")} - TOPN_WAITING
    assert {d.id for d in mine("topn2")} <= approved  # part 6: her round 1 (2026-11-28)
    for draft in DRAFTS:
        if draft.id in approved:
            assert draft.id in kept and f"`{draft.id}`" not in flagged + new, draft.id
        else:
            assert f"`{draft.id}` {draft.question} ->" in flagged + new and draft.id not in kept, draft.id
    assert all(f"`{d.id}`" in flagged for d in DRAFTS if d.flag)
    assert "SELECT" not in text


def test_a_line_is_locked_only_with_the_question_and_gold_she_approved(tmp_path):
    drafts = tmp_path / "drafts.txt"
    drafts.write_text("r1 | receipts | request alone | receipts | 2 | ar | unsupported | shil hal fatoura\n"
                      "r2 | receipts | contrast | - | 2 | ar | receipts;;tm | kam fatoura sajalet hal shaher?\n",
                      encoding="utf-8")  # fmt: skip
    reviewed = tmp_path / "reviewed.json"
    reviewed.write_text('{"r1": "shil hal fatoura", "r2": "kam fatoura sajalet hal shaher?"}', encoding="utf-8")
    same = r.read_drafts(drafts)
    assert r.locked(same, reviewed, drafts) == {"r1", "r2"}
    reworded = [same[0], r.Draft("r2", "receipts", "contrast", "-", 2, "ar", "receipts;;tm", "kam fatoura hatayt?")]
    assert r.locked(reworded, reviewed, drafts) == {"r1"}
    regolded = [same[0], r.Draft("r2", "receipts", "contrast", "-", 2, "ar", "receipts;;lm", same[1].question)]
    assert r.locked(regolded, reviewed, drafts) == {"r1"}
    assert r.locked(same, tmp_path / "none.json", drafts) == set()


def test_a_line_is_unchanged_only_with_her_wording_and_the_answer_she_saw(tmp_path):
    path = tmp_path / "round1.md"
    path.write_text("- ⚠ `x1` shil hal fatoura -> UNSUPPORTED + the Receipts line  \n  why: x\n"
                    "- `x2` zedle hal fatoura/w ghayra -> UNSUPPORTED + the Scan line\n", encoding="utf-8")  # fmt: skip
    before = r.her_round(path)
    same = r.Draft("x1", "receipts", "request alone", "receipts", 2, "ar", "unsupported", "shil hal fatoura")
    assert r.unchanged(same, before)
    assert not r.unchanged(r.Draft("x1", "receipts", "s", "scan", 2, "ar", "unsupported", "shil hal fatoura"), before)
    assert not r.unchanged(r.Draft("x1", "receipts", "s", "receipts", 2, "ar", "unsupported", "shil el fatoura"), before)
    assert not r.unchanged(r.Draft("x2", "receipts", "s", "scan", 2, "ar", "unsupported", "zedle hal fatoura"), before)
    assert not r.unchanged(r.Draft("x3", "receipts", "s", "scan", 2, "ar", "unsupported", "shil hal fatoura"), before)


# --- the code ---


def test_a_two_part_query_is_a_union_with_a_part_label_and_the_columns_either_part_needs():
    data = w.user_data(2)  # Spinneys and Carrefour
    sql = r.two_part_sql(r.read_parts("total:Spinneys/bought:Carrefour", "yr"), data)
    year = "receipt_date >= date_trunc('year', CURRENT_DATE)"
    assert sql == (
        "SELECT 'Spinneys' AS part, NULL AS receipt_date, NULL AS item_name, currency AS currency, SUM(total) AS amount, "
        f"SUM(total_usd) AS amount_usd FROM receipts WHERE vendor = 'Spinneys' AND {year} GROUP BY currency "
        "UNION ALL SELECT 'Carrefour' AS part, receipt_date AS receipt_date, item_name AS item_name, currency AS "
        "currency, line_total AS amount, line_total_usd AS amount_usd FROM purchases WHERE vendor = 'Carrefour' AND "
        f"{year} ORDER BY part, receipt_date")
    counted = r.two_part_sql(r.read_parts("visits:Carrefour/item:fuel@lm", "tm"), data)
    assert counted.startswith("SELECT 'Carrefour' AS part, NULL AS currency, COUNT(DISTINCT receipt_id) AS times, NULL "
                              "AS amount, NULL AS amount_usd FROM receipts WHERE vendor = 'Carrefour' AND receipt_date "
                              ">= date_trunc('month', CURRENT_DATE) AND")
    assert "item_name = 'fuel' AND receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'" in counted
    assert counted.endswith("GROUP BY currency") and "ORDER BY" not in counted


def test_two_parts_about_the_same_name_are_told_apart_by_what_they_give():
    parts = r.read_parts("visits:Spinneys/bought:Spinneys", "tm")
    assert r.labels(parts) == ["visits", "items"]
    assert r.labels(r.read_parts("total:/bought:Hibou", "tm")) == ["all spending", "Hibou"]
    assert r.labels(r.read_parts("count:/bought:Hibou", "tm")) == ["receipts", "Hibou"]
    assert r.labels(r.read_parts("total:Hibou/bought:Hibou", "tm")) == ["total", "items"]  # the review's labels
    with pytest.raises(r.DraftError):
        r.labels(r.read_parts("item:Hibou/cat:Hibou", "tm"))  # both "spent": not told apart
    with pytest.raises(r.DraftError):
        r.read_parts("total:Hibou", "tm")  # one part only
    assert [p.period for p in r.read_parts("total:A@lm/bought:B", "tm")] == ["lm", "tm"]  # the period carries over


def test_the_shop_builders_filter_the_shop_and_rank_per_unit():
    data = w.user_data(2)
    assert r.b_priciestat("3", "", "Carrefour", data) == (
        "SELECT item_name, MAX(line_total_usd / quantity) AS price_usd FROM purchases WHERE vendor = 'Carrefour' "
        "GROUP BY item_name ORDER BY price_usd DESC LIMIT 3")
    assert r.b_cheapestat("", "", "Carrefour", data).endswith("ORDER BY price_usd ASC LIMIT 1")
    assert "MIN(line_total_usd / quantity)" in r.b_cheapestat("1", "", "Carrefour", data)
    latest = r.b_latestat("labneh", "", "Spinneys", data)
    assert "WHERE item_name = 'labneh' AND vendor = 'Spinneys' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1" in latest
    assert r.b_boughtspent("Spinneys", "", "", data) == (
        "SELECT receipt_date, item_name, currency, line_total, line_total_usd FROM purchases WHERE vendor = "
        "'Spinneys' ORDER BY receipt_date")
    assert r.b_visitsspent("Spinneys", "", "", data).endswith("WHERE vendor = 'Spinneys' GROUP BY currency")
    assert "size_unit = 'ml'" in r.b_kiloat("fuel", "", "IPT", data)
    with pytest.raises(w.DraftError):
        r.b_latestat("labneh", "", "Nowhere", data)
    with pytest.raises(w.DraftError):
        r.b_kiloat("diapers", "", "Carrefour", data)  # pieces, not g or ml


def test_the_review_line_describes_the_query_in_words():
    two = r.Draft("x", "two", "s", "-", 2, "ar", "two;total:Spinneys/bought:Carrefour@lm;tm", "q")
    assert r.describe(two) == ("SQL, two parts: total spent at Spinneys, this month + what was bought at Carrefour, "
                               "last month")  # fmt: skip
    top = r.Draft("x", "price", "s", "-", 2, "ar", "priciestat;3;none;Carrefour", "q")
    assert r.describe(top) == "SQL: the 3 priciest items (per unit) at Carrefour"
    one = r.Draft("x", "price", "s", "-", 2, "ar", "cheapestat;1;lm;Carrefour", "q")
    assert r.describe(one) == "SQL: the cheapest item (per unit) at Carrefour, last month"
    assert r.describe(r.Draft("x", "receipts", "s", "scan", 2, "ar", "unsupported", "q")) == "UNSUPPORTED"


def test_the_line_under_the_reply_is_read_from_the_app():
    assert r.screen_of("zedle hal fatoura w adesh sarafet 3and Spinneys?") == "scan"
    assert r.screen_of("shil hal fatoura please") == "receipts"
    assert r.screen_of("How many receipts did I add last month?") == "-"
    assert r.screen_of("Can you add this receipt for me?") == "scan"


def test_a_draft_line_is_read_and_bad_lines_are_refused(tmp_path):
    path = tmp_path / "d.txt"
    path.write_text("# c\nq1 | receipts | request alone | scan | 3 | ar | unsupported | zidle hal fatoura | ⚠ why\n",
                    encoding="utf-8")  # fmt: skip
    (draft,) = r.read_drafts(path)
    assert (draft.part, draft.screen, draft.flag, draft.form, draft.split) == ("receipts", "scan", "why", "UNSUPPORTED",
                                                                                "train")  # fmt: skip
    for bad in ("q1 | receipts | s | scan | 950 | ar | unsupported | a?", "q1 | other | s | scan | 3 | ar | unsupported | a?",
                "q1 | receipts | s | maybe | 3 | ar | unsupported | a?", "q1 | receipts | s | scan | 3 | fr | unsupported | a?",
                "q1 | receipts | s | scan | 3 | ar | unsupported | a?\nq1 | receipts | s | scan | 3 | ar | unsupported | b?"):  # fmt: skip
        path.write_text(bad + "\n", encoding="utf-8")
        with pytest.raises(r.DraftError):
            r.read_drafts(path)


def test_replay_takes_only_her_reviewed_lines_and_refuses_a_changed_or_failed_one():
    job = {"id": "x1", "part": "two", "shape": "s", "screen": "-", "screen_found": "-", "user": 2, "language": "ar",
           "gold": "total;;tm", "question": "aday sarafet hal shaher?", "gold_reply": "SELECT 1", "today": "2025-04-29",
           "names": {"items": ["fuel"], "vendors": ["Total"], "categories": ["Transport"]},
           "outcome": {"passed": True, "rows": 1}}  # fmt: skip
    found = r.examples([job], {"x1": "aday sarafet hal shaher?"})
    assert len(found) == 1 and found[0]["messages"][1]["content"] == "SELECT 1"
    assert found[0]["labels"]["part"] == "ft6_requests" and found[0]["labels"]["split"] == "train"
    assert "Question: aday sarafet hal shaher?" in found[0]["messages"][0]["content"]
    assert r.examples([job], {"x1": None}) == []
    assert r.examples([{**job, "user": 28}], {"x1": "aday sarafet hal shaher?"})[0]["labels"]["split"] == "validation"
    em7e = {**job, "question": "em7e hal fatoura"}  # a form she replaced in round 1 is never replayed
    with pytest.raises(r.DraftError):
        r.examples([em7e], {"x1": "em7e hal fatoura"})
    for bad, reviewed in (({}, {"x1": "aday dafa3et hal shaher?"}), ({"outcome": {"passed": False, "rows": 0}},
                                                                    {"x1": "aday sarafet hal shaher?"}),
                          ({}, {"x9": "?"})):  # fmt: skip
        with pytest.raises(r.DraftError):
            r.examples([{**job, **bad}], reviewed)


def test_a_part_counts_only_rows_with_a_value_and_every_part_is_expected():
    columns = ["part", "times", "currency", "amount", "amount_usd"]
    rows = [("Spinneys", 4, None, None, None), ("fuel", None, None, None, None)]  # SUM over nothing: NULLs
    assert r.part_rows(columns, rows) == {"Spinneys": 1, "fuel": 0}
    two = r.Draft("x", "two", "s", "-", 2, "ar", "two;visits:Spinneys/item:fuel;tm", "q")
    assert r.expected_labels(two) == ["Spinneys", "fuel"]
    assert r.expected_labels(r.Draft("x", "two", "s", "-", 2, "ar", "boughtspent;Spinneys;tm", "q")) == []


def test_a_form_she_replaced_in_round_1_is_flagged_in_the_review(tmp_path, monkeypatch):
    draft = r.Draft("x1", "receipts", "request alone", "receipts", 2, "ar", "unsupported", "em7e hal fatoura")
    job = {"id": "x1", "outcome": {"passed": True, "problems": []}}
    monkeypatch.setattr(r, "read_drafts", lambda path=r.DRAFTS: [draft])
    monkeypatch.setattr(r.w, "test_copies", lambda questions: {})
    text = r.review([job], path=tmp_path / "review.md", approved=set())
    flagged = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)[0]
    assert "`x1`" in flagged and "her round 1: em7e is wrong" in flagged


# --- part 4: prices at shops 2, and films (her new questions, 2026-11-26: taught by examples only) ---

# One SQL shape per kind: what every gold of the kind starts with (and contains).
KIND_SHAPES = {
    "compare": ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(", "GROUP BY vendor, currency ORDER BY"),
    "firstlatest": ("SELECT first_buy.receipt_date AS first_date, ", "CROSS JOIN (SELECT receipt_date, currency, "),
    "firstbought": ("SELECT receipt_date, vendor FROM purchases WHERE item_name = ", "ORDER BY receipt_date, receipt_id LIMIT 1"),
    "firstvisit": ("SELECT MIN(receipt_date) AS first_visit, COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = ",
                   ""),
    "priciestlast": ("SELECT receipt_date, item_name, line_total_usd / quantity AS price_usd FROM purchases WHERE receipt_id = "
                     "(SELECT receipt_id FROM receipts WHERE vendor = ", "ORDER BY price_usd DESC LIMIT 1"),
    "pricierat": ("SELECT item_name, currency, size_unit, ROUND(AVG(CASE WHEN size_unit IN ('g', 'ml') THEN ", " HAVING AVG("),
    "movielast": ("SELECT receipt_date, vendor, item FROM purchases WHERE item_name = 'cinema ticket'",
                  "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"),
    "movies": ("SELECT receipt_date, vendor, item FROM purchases WHERE item_name = 'cinema ticket'", "ORDER BY receipt_date"),
    "ghele": ("SELECT latest.currency, latest.receipt_date AS latest_date, ROUND(latest.price, 2) AS latest_price, "
              "previous.receipt_date AS previous_date", " OFFSET 1) AS previous"),
    "history": ("SELECT receipt_date, vendor, currency, ", " ORDER BY receipt_date"),
}  # fmt: skip
LEAST = {"compare": 30, "firstlatest": 15, "firstbought": 15, "firstvisit": 8, "priciestlast": 15, "pricierat": 15,
         "movielast": 15, "movies": 12, "ghele": 3, "history": 8}  # fmt: skip
# The 17 film lines of hers ("cine", "movie(s)", "film(s)") the names check sent back until the lead added the film
# words to the word table (2026-11-26): none now.
APP_WORD_GAPS: set[str] = set()  # tn69 is now her "3and aya mat3am akalt mberha?" (2026-11-28), which passes
HER_PART4 = {  # her own questions, as she wrote them
    "f01": "shu el fare2 bi se3er el tawouk bayn awal w ekher meshwar reht fi 3a Malak el Tawouk",
    "g01": "aymata awal mara reht aal cine",
    "j01": "shu aghla gharad jebta mn Spinneys bi ekher meshwar rehto",
    "u01": "aya gharad aam jibo aghla aand Spinneys men Coop",
    "m01": "aya movie hderet bl cine ekher mara?",
    "m17": "aymata reht 3al movies w shu hdoret?",
    "pc01": "aday tghayar se3er el chips",
    "ch07": "w ghayr marat aday dafa3et ha2a?",
}


@needs_drafts
def test_each_new_kind_has_its_lines_in_one_sql_shape():
    lines = mine("price2")
    by_kind = Counter(w.gold_parts(d.gold)[0] for d in lines if d.form == "SQL")
    for kind, least in LEAST.items():
        assert by_kind[kind] >= least, (kind, by_kind[kind])
    for draft in (d for d in lines if d.form == "SQL"):
        kind = w.gold_parts(draft.gold)[0]
        start, inside = KIND_SHAPES[kind]
        sql = gold_of(draft)
        assert sql.startswith(start) and inside in sql, (draft.id, sql)
    by_id = {d.id: d for d in DRAFTS}
    for ident, question in HER_PART4.items():
        assert by_id[ident].question == question, ident
    assert sum("aday ha2" in d.question.lower() for d in lines) >= 3  # her "aday ha2 X" for a price


@needs_drafts
def test_a_comparison_names_the_shops_and_keeps_one_size_unit():
    for draft in (d for d in mine("price2") if w.gold_parts(d.gold)[0] == "compare"):
        _, item, _, shops = w.gold_parts(draft.gold)
        sql, names = gold_of(draft), [s for s in shops.split(",") if s]
        assert names and all(name.lower() in draft.question.lower() for name in names), draft.id
        assert ("vendor IN (" in sql) == (len(names) == 2), draft.id  # one shop: against every other shop
        assert re.search(r"size_unit = '(g|ml|pcs)'|size_amount IS NULL", sql), draft.id


@needs_drafts
def test_a_film_is_the_ticket_line_as_printed_never_a_title():
    for draft in (d for d in mine("price2") if w.gold_parts(d.gold)[0] in ("movielast", "movies")):
        assert re.search(r"movie|film|filem|aflem|cine|watch|see|shefet|shefto|hderet", draft.question.lower()), draft.id
        assert ", item FROM purchases WHERE item_name = 'cinema ticket'" in gold_of(draft), draft.id
    contrast = Counter(d.shape for d in mine("price2") if d.form == "CLARIFY" or "only one" in d.shape)
    assert contrast["item the user never bought"] >= 3 and contrast["shop the user never went to"] >= 3
    assert contrast["item at only one of the two shops"] >= 2


def test_the_new_kinds_are_built_in_one_shape():
    data = w.user_data(37)  # Spinneys and Coop
    first = r.b_firstlatest("fish", "", "Coop", data)
    assert first.startswith("SELECT first_buy.receipt_date AS first_date, ROUND(first_buy.price, 2) AS first_price_per_kilo")
    assert "ORDER BY receipt_date, receipt_id LIMIT 1) AS first_buy CROSS JOIN" in first
    assert "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1) AS latest_buy" in first
    assert first.count("currency = (SELECT currency FROM purchases WHERE item_name = 'fish' AND vendor = 'Coop'") == 2
    pricier = r.b_pricierat("Spinneys,Coop", "", "", data)
    assert "AS price_at_spinneys" in pricier and "AS price_at_coop" in pricier
    assert "HAVING AVG(" in pricier and pricier.split("HAVING", 1)[1].count(" > ") == 1
    assert pricier.endswith("ORDER BY currency, AVG(CASE WHEN size_unit IN ('g', 'ml') THEN COALESCE(unit_price, "
                            "line_total / quantity) / size_amount * 100 WHEN size_unit = 'pcs' THEN COALESCE(unit_price, "
                            "line_total / quantity) / size_amount ELSE COALESCE(unit_price, line_total / quantity) END) "
                            "FILTER (WHERE vendor = 'Spinneys') - AVG(CASE WHEN size_unit IN ('g', 'ml') THEN "
                            "COALESCE(unit_price, line_total / quantity) / size_amount * 100 WHEN size_unit = 'pcs' THEN "
                            "COALESCE(unit_price, line_total / quantity) / size_amount ELSE COALESCE(unit_price, line_total / "
                            "quantity) END) FILTER (WHERE vendor = 'Coop') DESC")
    compared = r.b_compare("fish", "", "Spinneys,Coop", data)
    assert "WHERE item_name = 'fish' AND size_unit = 'g' AND vendor IN ('Spinneys', 'Coop')" in compared
    assert "AS average_price_per_100" in compared
    assert "vendor" not in r.b_compare("fish", "", "Coop", data).split("WHERE", 1)[1].split("GROUP BY")[0]  # every shop
    with pytest.raises(w.DraftError):
        r.b_compare("cable", "", "Foodies", data)  # never bought there
    last = r.b_priciestlast("1", "", "Coop", data)
    assert "WHERE receipt_id = (SELECT receipt_id FROM receipts WHERE vendor = 'Coop' ORDER BY receipt_date DESC" in last
    assert r.b_movielast("", "", "", w.user_data(3)).endswith("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def test_replayed_lines_carry_the_labels_mix_and_history_read():
    job = {"id": "c01", "part": "receipts", "shape": "contrast", "screen": "-", "screen_found": "-", "user": 2,
           "language": "ar", "gold": "receipts;;tm", "question": "kam fetoura sajalet he el shaher?",
           "gold_reply": "SELECT 1", "today": "2025-04-29", "names": {"items": [], "vendors": [], "categories": []},
           "outcome": {"passed": True, "rows": 1}}  # fmt: skip
    (row,) = r.examples([job], {"c01": job["question"]})
    labels = row["labels"]
    assert (labels["spec"], labels["template"], labels["kind"], labels["period"]) == ("ft6-b2-c01", "R6-receipts", "sql",
                                                                                     "this_month")  # fmt: skip
    asked = {**job, "shape": "shop the user never went to", "gold": "clarify;x", "gold_reply": "CLARIFY: x"}
    assert r.history_labels(asked) == ("C2", "none")
    assert r.history_labels({**asked, "shape": "item the user never bought"}) == ("C1", "none")
    two = {**job, "part": "two", "gold": "two;total:Spinneys@none/bought:Carrefour@lm;tm"}
    assert r.history_labels(two) == ("R6-two", "last_month")  # the first part with a period
    assert r.history_labels({**job, "gold": "unsupported", "gold_reply": "UNSUPPORTED"}) == ("R6-receipts", "none")


@needs_drafts
def test_aday_tghayar_is_first_against_latest_and_ghele_is_latest_against_the_one_before():
    lines = mine("price2")
    change = [d for d in lines if d.shape == "price change, first against latest"]
    assert len(change) >= 15
    for draft in change:
        assert w.gold_parts(draft.gold)[0] == "firstlatest" and re.search(r"tghayar|ghele|changed?", draft.question.lower())
    ghele = [d for d in lines if d.shape == "contrast: did it get more expensive"]
    assert len(ghele) >= 3
    for draft in ghele:
        assert w.gold_parts(draft.gold)[0] == "ghele" and "ghele" in draft.question.lower(), draft.id
        assert "awal" not in draft.question.lower(), draft.id  # "mn awal marra" makes it first against latest
    assert not [d.id for d in DRAFTS if w._has(d.question, "ghili")]  # her correction: it is "ghele"


@needs_drafts
def test_the_other_times_follow_their_first_against_latest_turn_and_keep_its_item_and_period():
    by_id = {d.id: d for d in DRAFTS}
    order = [d.id for d in DRAFTS]
    chats = [d for d in mine("price2") if d.after]
    assert len(chats) >= 8
    assert len({d.question.lower() for d in chats}) >= 7  # varied follow-ups
    for draft in chats:
        first = by_id[draft.after]
        assert first.user == draft.user and order.index(first.id) < order.index(draft.id), draft.id
        kind, item, period, _ = w.gold_parts(first.gold)
        assert kind == "firstlatest" and w.gold_parts(draft.gold)[:3] == ("history", item, period), draft.id
    if r.JOBS_FILE.exists():
        jobs = {j["id"]: j for j in r.read_jobs()}
        for draft in chats:
            history = jobs[draft.id]["history"]
            assert [turn[0] for turn in history] == [by_id[draft.after].question], draft.id
            assert history[0][2].startswith(("Here are the results:", "Hayde el natije:")), draft.id  # its shown answer
        assert jobs["ch06"]["outcome"]["rows"] == 2  # an item bought only twice: still both purchases


def test_a_follow_up_is_replayed_with_its_earlier_turn_as_a_written_chat():
    job = {"id": "ch1", "part": "price2", "shape": "the other times, after pc1", "screen": "-", "screen_found": "-",
           "user": 2, "language": "ar", "gold": "history;fuel", "question": "w ghayr marat?", "gold_reply": "SELECT 2",
           "today": "2025-04-29", "names": {"items": ["fuel"], "vendors": ["IPT"], "categories": ["Transport"]},
           "outcome": {"passed": True, "rows": 3},
           "history": [["aday tghayar se3er el benzine?", "SELECT 1", "Hayde el natije: first_date:; 2025-01-02;"]]}
    (row,) = r.examples([job], {"ch1": "w ghayr marat?"})
    labels, prompt = row["labels"], row["messages"][0]["content"]
    assert labels["spec"] == "ft6-ch-b2-ch1" and labels["history_role"] == "dependent" and labels["history"] == 1
    assert "Earlier in this chat:" in prompt and "Question: aday tghayar se3er el benzine?" in prompt
    assert prompt.rstrip().endswith("Question: w ghayr marat?\nReply:")
    alone = {**job, "id": "pc1", "history": []}
    assert r.examples([alone], {"pc1": "w ghayr marat?"})[0]["labels"]["spec"] == "ft6-b2-pc1"


@needs_drafts
def test_her_week_spellings_are_in_part_4_and_not_all_one_answer_type():
    lines = mine("price2")
    for spelling in ("jemaa", "jem3a", "jem3ten", "jeme3tein", "jme3", "jema3"):
        assert [d for d in lines if w._has(d.question, spelling)], spelling
    forms = Counter(d.form for d in lines if re.search(r"\bje?m(e?3|ea|aa)", d.question.lower()))
    assert forms["SQL"] >= 3 and forms["CLARIFY"] >= 3, forms


# Her round-3 edits of part 4 (2026-11-26): her wording, and each alternative of her slashes on its own line.
HER_ROUND3 = {
    "e04": "2arenle se3r el espresso bi Stories ma3 be2i el ma7alet",
    "e32": "2arenle se3r el espresso bi Stories ma3 ghair ma7alet", "e33": "2arenle se3r el latte bi Stories ma3 ghayr ma7alet",
    "e12": "2arenle se3er el loz bi Carrefour", "e34": "2arenle se3er el lawz bi Al Rifai",
    "e35": "shu el difference bi se3er el cappuccino 3and Cafe Younes w starbucks",  # her new line
    "f03": "shu el fare2 bayn awal w ekher se3er dafa3to 7a2 el crepe 3and Stories?",
    "f17": "shu fi fare2 bayn awal w ekher se3er dafa3to 7a2 el crepe 3and Cafe Younes?",
    "f04": "kif ken se3er el croissant 3and Starbucks awal marra w ekher marra rehet?",
    "f07": "aday zed aw na2as se3er el espresso 3and Stories mn awal marra la ekher marra re7t fiya?",
    "f18": "aday zed aw no2is se3er el espresso 3and Stories mn awal marra la ekher marra re7t fiya?",
    "f08": "shu el fare2 bi se3er el croissant 3and Maison M bayn awal w ekher marra?",
    "f19": "shu el fare2 bayn se3er el croissant 3and Maison M bayn awal w ekher marra?",
    "j16": "bi ekher meshwar 3a Charcutier Aoun, shu aghla shaghle jebta?",
    "u05": "aya gharad byetla3 aghla 3and Bou Khalil mn Happy?",
    "u06": "aya osas aam jiba aghla bi O&C mn Fahed Supermarket?",
    "u18": "aya ghrad aam jiba aghla bi Carrefour men Al Rifai?", "u19": "aya items aam jiba aghla bi Bou Khalil mn Kadri?",
    "m18": "aya aflem hderet bl cinema la hadit hala2?", "m29": "aya aflem hderet bel cinema la hadit hala2?",
    "m15": "aya film shefet ekher marra bel cinema?",  # watched AT the cinema: bel (her m18 fix), not 3al
    "pc07": "how much tghayar se3er el espresso this year?", "pc19": "aday tghayar se3er el espresso this year?",
    "pc09": "adaysh tghayar ha2 el sunscreen mn awal mara jebto la hala2?",
}  # fmt: skip


@needs_drafts
def test_her_round_3_wording_is_kept_and_watching_is_bel_cinema():
    by_id = {d.id: d for d in DRAFTS}
    for ident, question in HER_ROUND3.items():
        assert by_id[ident].question == question, ident
    assert (by_id["f08"].language, by_id["u06"].language) == ("ar", "ar")  # her Arabizi rewrites of two mixed lines
    for draft in DRAFTS:  # "hderet / shefet / hdoret ... 3al cinema" (watched at) is bel / bl; "rehet 3al cinema" stays
        assert not re.search(r"(hderet|hdoret|7doret|shefet|shefto|hderto)( ekher marra)? 3al cinema", draft.question), draft.id


# --- part 5: top N (her ask, 2026-11-27) ---

TOPN_SHAPES = {
    "toprest": "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category = 'Dining'",
    "placescat": "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category = 'Dining'",
    "topshops": "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN ('Utilities', "
                "'Tax, discounts & rounding')",
    "places": "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN ('Utilities', "
              "'Tax, discounts & rounding')",
    "topreceipts": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts",
    "receiptlist": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts",
    "lastrest": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE receipt_id IN (SELECT receipt_id "
                "FROM category_spending WHERE category = 'Dining')",
    "lastreceipt": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts",
    "topcats": "SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending",
}  # fmt: skip
NUMBER_WORDS = {"tnen": 2, "tneyn": 2, "mat3amein": 2, "tlet": 3, "khames": 5, "single": 1}


@needs_drafts
def test_each_top_n_kind_has_one_shape_and_the_number_asked():
    lines = mine("topn")
    kinds = Counter(w.gold_parts(d.gold)[0] for d in lines)
    for kind, least in {"toprest": 8, "topshops": 5, "topreceipts": 6, "lastrest": 5, "topcats": 4, "placescat": 2,
                        "places": 2, "receiptlist": 2, "lastreceipt": 2}.items():
        assert kinds[kind] >= least, (kind, kinds[kind])
    for draft in lines:
        kind = w.gold_parts(draft.gold)[0]
        sql, text = gold_of(draft), draft.question.lower()
        assert sql.startswith(TOPN_SHAPES[kind]), draft.id
        text = re.sub(r"(ekher|in the last|last) (tlet|3|three) (shhour|eshor|eshhor|oshhor|oshor|months)", "", text)
        limit = re.search(r"LIMIT (\d+)$", sql)
        if kind in ("placescat", "places", "receiptlist"):  # the list side: every row, no LIMIT
            assert limit is None, draft.id
            continue
        if kind in ("lastrest", "lastreceipt"):
            assert sql.endswith("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"), draft.id
            continue
        digits = re.search(r"\b(\d)\b", text)
        words = [n for word, n in NUMBER_WORDS.items() if word in text]
        if kind == "topcats":
            wanted = 3  # no number: the top 3 ("Top categories this month?" in training)
            assert not digits or digits.group(1) == "3", draft.id
        elif digits:
            wanted = int(digits.group(1))
        elif words:
            wanted = words[0]
        else:
            wanted = 1  # "aktar shi" / "the most": the top one
        assert limit and int(limit.group(1)) == wanted, (draft.id, wanted, sql[-12:])
    assert not [d.id for d in lines if "defe3t" in d.question.lower()]


@needs_drafts
def test_every_top_n_gold_was_checked_for_ties():
    if not r.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in r.read_jobs()}
    for draft in (d for d in mine("topn") if d.id not in APP_WORD_GAPS):
        assert jobs[draft.id]["outcome"].get("tie_checked"), draft.id  # c3_check.tie_problem ran on this user
        assert jobs[draft.id]["outcome"]["passed"], (draft.id, jobs[draft.id]["outcome"]["problems"])


def test_a_limit_that_cuts_a_tie_is_found():
    from types import SimpleNamespace

    from app.domain.assistant.prompt import UserNames

    def services(rows):
        return SimpleNamespace(assistant=SimpleNamespace(run_query=lambda user_id, sql: SimpleNamespace(
            columns=["vendor", "visits"], rows=rows)))

    names = UserNames(items=[], vendors=["A", "B", "C"], categories=["Dining"])
    sql = "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM receipts GROUP BY vendor ORDER BY visits DESC LIMIT 2"
    today = __import__("datetime").date(2026, 11, 27)
    assert r.tie_problem(services([("A", 5), ("B", 4), ("C", 3)]), 1, names, today, sql) is None
    assert "cuts a tie" in r.tie_problem(services([("A", 5), ("B", 3), ("C", 3)]), 1, names, today, sql)
    assert "has one inside" in r.tie_problem(services([("A", 5), ("B", 5), ("C", 3)]), 1, names, today, sql)
    assert "changes nothing" in r.tie_problem(services([("A", 5), ("B", 3)]), 1, names, today, sql)


@needs_drafts
def test_the_top_n_review_shows_only_its_own_new_lines(tmp_path):
    if not r.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = r.review(path=tmp_path / "topn.md", parts=("topn",))
    approved = r.locked(DRAFTS)
    assert all(f"`{d.id}`" in text for d in mine("topn") if d.id not in approved)
    assert all(d.id in text.split("## Approved and locked", 1)[1] for d in mine("topn") if d.id in approved)
    assert not [d.id for d in DRAFTS if d.part != "topn" and re.search(rf"\b{d.id}\b", text)]
    assert text.startswith("# Fine-tune 6, batch 2: Top N") and "SELECT" not in text


def test_only_a_top_n_line_is_checked_for_ties_and_a_tie_fails_it():
    top = r.Draft("x", "topn", "top N restaurants", "-", 5, "ar", "toprest;2", "q")
    found = {"passed": True, "problems": []}
    r.check_ties(found, top, lambda sql: "LIMIT 2 cuts a tie or has one inside: ranks [(3,), (3,), (1,)]", "SELECT 1")
    assert found == {"passed": False, "problems": ["LIMIT 2 cuts a tie or has one inside: ranks [(3,), (3,), (1,)]"],
                     "tie_checked": True}  # fmt: skip
    fine = {"passed": True, "problems": []}
    r.check_ties(fine, top, lambda sql: None, "SELECT 1")
    assert fine == {"passed": True, "problems": [], "tie_checked": True}
    other = {"passed": True, "problems": []}
    r.check_ties(other, r.Draft("y", "price", "s", "-", 5, "ar", "item;x", "q"), lambda sql: "tie", "SELECT 1")
    assert other == {"passed": True, "problems": []}


# Her top-N round 1 (2026-11-27): her wording, her slashes spread, her notes' new lines.
HER_TOPN = {
    "tn16": "sho el ma7alet li rehet 3alayon hal sene, mn el aktar la el a2al",
    "tn19": "shu kenu akbar 4 fwatir 3endi el sene el madye?", "tn43": "shu keno akbar 3 fwatir 3endi yeha el sene el madye?",
    "tn44": "shu kenu aghla 5 fwatir 3endi el sene el madye?", "tn18": "3edele top 5 fwatir eendi yeha hal sene",
    "tn50": "shu el top 5 fwatir men hal sene", "tn51": "shu el top 5 receipts men hal sene",
    "tn52": "3edele top 5 fwetir mbayni eendi hal sene", "tn53": "sho el top 5 receipts yali 3endi yeha haydi seni",
    "tn54": "top 5 fatoura men hay el sene", "tn55": "top 5 fatouras men hay el sene",
    "tn63": "aya mat3am akalet fi lyom men sene", "tn64": "aya mat3am akalet fi metel el yom mn sene",
    "tn65": "aya mataam akalet fi aktar shi haydik el sene", "tn66": "aya mat3am akalet 3endo mn shahrein",
    "tn67": "aya mat3am akalet 3endo mn jeme3tain", "tn68": "shu el mat3am yali 2akalet eendo ekher mara",
    "tn69": "3and aya mat3am akalt mberha?", "tn70": "mataam akalet eendo last month?",
    "tn45": "2ekher mat3am akalt fi w adesh dafa3et?", "tn46": "last mat3am akalt fi w adesh dafa3et?",
    "tn61": "3and aya mat3am akalet ekher mara daharet fiya?", "tn62": "aya categories def3a aalayon aktar shi hal sene?",
}  # fmt: skip


@needs_drafts
def test_her_top_n_round_is_kept_with_single_month_spellings_as_often_as_double():
    by_id = {d.id: d for d in DRAFTS}
    for ident, question in HER_TOPN.items():
        assert by_id[ident].question == question, ident
    months = [d.question for d in mine("topn") if d.language != "en"]
    single = sum(bool(re.search(rf"\b{s}\b", q)) for q in months for s in ("eshor", "oshor"))
    double = sum(bool(re.search(rf"\b{s}\b", q)) for q in months for s in ("shhour", "eshhor", "oshhor"))
    assert single >= double, (single, double)
    from research.dataset.users import gender_of

    assert gender_of(by_id["tn62"].user).value == "woman"  # "def3a" is the woman's form
    assert r.period_sql("yago", __import__("datetime").date(2028, 2, 29)) == "receipt_date = '2027-02-28'"
    assert r.period_sql("yd", __import__("datetime").date(2026, 1, 1)) == "receipt_date = CURRENT_DATE - 1"


# --- part 6: her top-N shapes for shops and things (2026-11-28) ---

TOPN2_SHAPES = {
    "places": "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN ('Utilities', "
              "'Tax, discounts & rounding')",
    "list": "SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE ",
    "shops": "SELECT vendor, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE ",
    "lastshop": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE receipt_id IN (SELECT receipt_id "
                "FROM category_spending WHERE category NOT IN ('Utilities', 'Tax, discounts & rounding')",
    "topitems": "SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE ",
    "topreceipts": "SELECT receipt_date, vendor, currency, total, total_usd FROM receipts WHERE ",  # her "top 5 daf3at"
}  # fmt: skip


@needs_drafts
def test_her_shop_and_item_shapes_have_one_query_each():
    lines = mine("topn2")
    assert len(lines) >= 18
    languages = Counter(d.language for d in lines)
    assert languages["ar"] > len(lines) / 2 and languages["mix"] >= 2 and languages["en"] >= 2, languages
    kinds = Counter(w.gold_parts(d.gold)[0] for d in lines)
    assert all(kinds[k] >= 3 for k in TOPN2_SHAPES if k != "topreceipts"), kinds
    for draft in lines:
        kind = w.gold_parts(draft.gold)[0]
        sql = gold_of(draft)
        assert sql.startswith(TOPN2_SHAPES[kind]), draft.id
        assert (kind in ("topitems", "topreceipts")) == sql.endswith("LIMIT 5"), draft.id
        if kind == "lastshop":
            assert sql.endswith("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1"), draft.id
    her = {"sh01": "aya ma7al rehet 3alay lyom men sene", "sh05": "shu jebet metel el yom mn sene",
           "sh08": "3and min dafa3et mberha", "sh11": "aya ma7al rehet 3alay mn jeme3tain",
           "sh14": "2ekher ma7al rehet 3alay w shu dafa3et", "sh17": "top 5 ghrad men hay el sene",
           "sh18": "top 5 items men hay el sene", "sh03": "aya ma7alet rehet 3alayon metl lyom men sene?",
           "sh21": "top 5 purchases men hay el sene", "sh22": "top 5 daf3at hayde l sene"}  # fmt: skip
    by_id = {d.id: d for d in DRAFTS}
    assert all(by_id[i].question == q for i, q in her.items())


FULL_ON_IT = r"\b(3alay|aalay|3alaya|aalaya|3alayha|aalayha|3alayon|aalayon)\b"
SHORT_ON_IT = r"\b(3leh|3leha|3layon)\b"


@needs_drafts
def test_on_it_is_mostly_the_full_form_her_hard_rule():
    full = sum(len(re.findall(FULL_ON_IT, d.question.lower())) for d in DRAFTS)
    short = sum(len(re.findall(SHORT_ON_IT, d.question.lower())) for d in DRAFTS)
    assert short * 5 <= full + short, (short, full)  # the short forms at most 1 in 5 (2026-11-28)
    assert not [d.id for d in mine("topn2") if re.search(SHORT_ON_IT, d.question.lower())]


def test_the_part_6_builders_and_its_tie_check():
    data = w.user_data(37)
    year = "receipt_date >= date_trunc('year', CURRENT_DATE)"
    assert r.b_topitems("5", year, "", data) == (
        "SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE "
        f"{year} GROUP BY item_name ORDER BY total_spent_usd DESC LIMIT 5")
    assert r.b_topitems("2", "", "", data).endswith("ORDER BY total_spent_usd DESC LIMIT 2")
    last = r.b_lastshop("", "", "", data)
    assert f"WHERE {w._not_bills(data)})" in last and last.endswith("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    assert f"{w._not_bills(data)}) AND {year} ORDER BY" in r.b_lastshop("", year, "", data)  # a period is kept
    found = {"passed": True, "problems": []}
    shops = r.Draft("x", "topn2", "top N items", "-", 37, "ar", "topitems;5;yr", "q")
    r.check_ties(found, shops, lambda sql: "LIMIT 5 cuts a tie or has one inside: ranks []", "SELECT 1")
    assert found["tie_checked"] and not found["passed"]  # part 6 is checked for ties too



@needs_drafts
def test_only_her_first_and_last_wordings_are_first_against_latest():
    allowed = re.compile(r"tghayar|awal (mara|marra)|awal w ekher|bayn awal|first", re.I)
    for draft in DRAFTS:
        kind = w.gold_parts(draft.gold)[0]
        if kind == "firstlatest":
            assert allowed.search(draft.question), draft.id
        if re.search(r"\bghele\b|go up|went up", draft.question, re.I) and not re.search(r"awal|first", draft.question):
            assert kind == "ghele", draft.id  # her ruling of 2026-11-19: the latest against the one before
    assert w.gold_parts({d.id: d for d in DRAFTS}["pc12"].gold)[:3] == ("ghele", "salad", "yr")


def test_ghele_keeps_a_period_when_one_is_named():
    data = w.user_data(27)
    year = "receipt_date >= date_trunc('year', CURRENT_DATE)"
    sql = r.b_ghele("salad", year, "", data)
    assert sql.count(year) == 4  # both purchases and both currency look-ups stay inside the year (pc12)
    assert year not in r.b_ghele("salad", "", "", data)


def test_ghele_keeps_a_period_for_an_item_with_a_size_too():
    year = "receipt_date >= date_trunc('year', CURRENT_DATE)"
    sql = r.b_ghele("walnuts", year, "", w.user_data(3))  # walnuts are in g: per kilo
    assert "size_unit = 'g'" in sql and sql.count(year) == 4
