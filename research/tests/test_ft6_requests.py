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
@pytest.mark.parametrize("part, least", [("receipts", 55), ("two", 55), ("price", 35)])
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
    assert r.WRONG == ("em7e", "tfe7")
    assert not [d.id for d in DRAFTS if [word for word in r.WRONG if w._has(d.question, word)]]
    assert not [d.id for d in DRAFTS if d.flag]  # every line she saw is approved; her alternatives are her own forms
    from research.dataset.users import gender_of

    assert gender_of(by_id["c11"].user).value == "woman"  # "sert sarfe" is the woman's form
    # never a line that takes the refusal for granted (her batch-1 ruling, 2026-11-26)
    assert not [d.id for d in DRAFTS if re.search(r"ma fik|at least", d.question.lower())]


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
    "yr": r"hal sene|me?n awal el sene|this year",
    "l3m": r"ekher tlet shhour|ekher 3 shhour|last (3|three) months",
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
    for draft in (d for d in DRAFTS if d.form == "SQL"):
        text = draft.question.lower()
        named = {p for p, cue in PERIOD_CUES.items() if cue and re.search(cue, text)}
        wanted = set(periods_of(draft)) - {"none"}
        assert named == wanted, (draft.id, named, wanted)


@needs_drafts
def test_a_total_and_the_items_of_one_shop_are_the_items_with_their_usd_values():
    lines = mine("two", "total + items, one shop")
    assert len(lines) >= 12
    for draft in lines:
        sql = gold_of(draft)
        assert w.gold_parts(draft.gold)[0] == "boughtspent", draft.id
        assert sql.startswith("SELECT receipt_date, item_name, currency, line_total, line_total_usd FROM purchases")
        assert " AS part" not in sql and "vendor = " in sql, draft.id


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
            item = re.search(r"(?:3an|la2ayt) (\w+)", reply).group(1)
            assert item not in data.items and item in draft.question.lower(), draft.id


# --- every gold through the app ---


@needs_drafts
def test_every_gold_went_through_the_app_and_was_taken_as_it_is():
    if not r.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    jobs = {j["id"]: j for j in r.read_jobs()}
    assert set(jobs) == {d.id for d in DRAFTS}, "the jobs are not the drafts: prepare again"
    for draft in DRAFTS:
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
def test_the_review_file_puts_the_flagged_lines_first_and_shows_no_sql(tmp_path):
    if not r.JOBS_FILE.exists():
        pytest.skip("run --prepare first")
    text = r.review(path=tmp_path / "review.md")
    flagged, rest = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)
    changed, closing = rest.split("\n## Approved in round 1, unchanged", 1)
    kept = set(closing.split("\n\n", 2)[1].split(", "))
    lead = closing.split("## For the lead, not for you", 1)[1]
    before = r.her_round()
    assert before, "her round-1 review file is missing"
    for draft in DRAFTS:
        if f"`{draft.id}`" in flagged:
            continue
        if r.unchanged(draft, before):
            assert draft.id in kept and f"`{draft.id}`" not in changed, draft.id
        else:
            assert f"`{draft.id}` {draft.question} ->" in changed and draft.id not in kept, draft.id
    for ident, question in HER_ROUND1.items():  # her slash lines and their alternatives are shown again
        if question not in before.get(ident, {"questions": []})["questions"]:
            assert ident not in kept, ident
    assert {"r09", "q12", "k13"} <= kept  # her one-line rewrites, as she wrote them: approved
    assert all(ident in lead for ident in APP_MISSES)
    assert "SELECT" not in text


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
    with pytest.raises(r.DraftError):
        r.labels(r.read_parts("total:Hibou/item:Hibou", "tm"))  # both "spent": not told apart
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
    text = r.review([job], path=tmp_path / "review.md", before={})
    flagged = text.split("## ⚠ Flagged", 1)[1].split("\n## New or changed", 1)[0]
    assert "`x1`" in flagged and "her round 1: em7e is wrong" in flagged
