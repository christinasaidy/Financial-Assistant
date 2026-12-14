"""Fine-tune 6: the answer step's examples (research/dataset/ft6_answers.py).

The rules come from her rulings and the plan (PLAN_2026-11-25.md A1): a list of 6-29 rows names every row with its
amount, never a summary; two questions in one message get both parts, in order, each with its own total; a follow-up
says the query's shop and period, never an earlier turn's; "mn shahrein" alone names the month; a count of 0 says so;
3and before a shop; the speaker's gender. The good answers here are the drafts written for her review (they pass
the app's own checks); a test is never changed to make it pass. The job checks read raw/ft6/answers (jobs.jsonl from
--prepare, which ran every gold through the app, and answers.json); they are skipped when it is not there.
"""

import copy
import json

import pytest

from research.dataset import ft6_answers as fa
from research.dataset import ft6_words as w
from research.dataset.users import gender_of

HAVE_JOBS = fa.JOBS_FILE.exists() and fa.ANSWERS_FILE.exists()
needs_jobs = pytest.mark.skipif(not HAVE_JOBS, reason="no raw/ft6/answers/jobs.jsonl here")
JOBS = {j["job_id"]: j for j in fa.read_jobs()} if HAVE_JOBS else {}
WRITTEN = fa.read_written() if HAVE_JOBS else {}


def _job(job_id: str) -> dict:
    return copy.deepcopy(JOBS[job_id])


def _answer(job_id: str) -> str:
    return WRITTEN[job_id]["answer"]


# --- the plan ---


def test_the_plan_takes_every_kind_from_approved_lines_of_batch_1_4_users():
    jobs = fa.plan()
    counts = {kind: sum(1 for j in jobs if j["kind"] == kind) for kind in fa.KINDS}
    assert counts["list"] >= 35 and counts["two"] >= 25 and counts["followup"] >= 30 and counts["thin"] >= 30
    assert counts["empty"] >= 10 and counts["price"] >= 15 and 150 <= len(jobs) <= 180
    for job in jobs:
        assert 1 <= job["user"] <= 51 and job["user"] != 31
        assert job["split"] == fa.split_of(job["user"])  # train and validation users never mix
        if job["file"] != "stored":
            assert fa.locked_lines()[job["spec"]]["labels"]["kind"] == "sql"
    assert not any(w.test_copies([j["question"] for j in jobs]).values())  # no test-set question


def test_a_borrowed_user_has_the_gold_users_gender_and_split():
    borrowed = [j for j in fa.plan() if j["user"] != j["source_user"]]
    assert borrowed
    for job in borrowed:
        assert gender_of(job["user"]) == gender_of(job["source_user"])
        assert fa.split_of(job["user"]) == fa.split_of(job["source_user"])
    with pytest.raises(fa.AnswersError):  # 22 is a man, 3 a woman
        fa.source_job("list", "ft6-j14@3", 1)
    with pytest.raises(fa.AnswersError):  # 40 is a validation user
        fa.source_job("list", "ft6-j14@40", 1)
    with pytest.raises(fa.AnswersError):  # a gold with a shop runs only on its own user
        fa.source_job("list", "ft6-j13@4", 1)


def test_follow_ups_are_chat_lines_and_empty_ones_are_stored_counts():
    for job in fa.plan():
        if job["kind"] == "followup":
            assert job["earlier"] and job["file"] == "chats"
        if job["kind"] == "empty":
            assert job["file"] == "stored" and not job["earlier"]


# --- the saved jobs: the app's own answer prompt for the real rows ---


@needs_jobs
def test_the_saved_jobs_are_the_plan_with_the_apps_answer_prompt():
    planned = {j["job_id"]: j for j in fa.plan()}
    assert set(JOBS) == set(planned)
    for job_id, job in JOBS.items():
        assert all(job[k] == v for k, v in planned[job_id].items())
        prompt = job["prompt"]
        assert f"Question: {job['question']}\n" in prompt and f"Today: {job['today']}" in prompt
        assert {"woman": "The user is a woman.", "man": "The user is a man.",
                "not given": "The user's gender is not given."}[job["gender"]] in prompt  # fmt: skip
        assert all(f"- {earlier}" in prompt for earlier in job["earlier"])
        assert prompt.count("\nRow: ") == len(job["rows"]) and prompt.rstrip().endswith("Answer:")
    two = _job("fa-two-064")  # the app totals each part's USD column on its own
    assert "amount_usd (Spinneys) = 55.80" in two["prompt"] and "amount_usd (taxi ride) = 64.17" in two["prompt"]


@needs_jobs
def test_list_jobs_have_6_to_29_rows_spread_and_long_ones_30_or_more():
    sizes = [len(j["rows"]) for j in JOBS.values() if j["kind"] == "list"]
    assert all(6 <= n <= 29 for n in sizes)
    assert sum(6 <= n <= 10 for n in sizes) >= 10 and sum(11 <= n <= 20 for n in sizes) >= 10
    assert sum(21 <= n <= 29 for n in sizes) >= 5
    assert all(len(j["rows"]) >= 30 for j in JOBS.values() if j["kind"] == "long")


@needs_jobs
def test_every_written_answer_passes_the_checks():
    assert set(JOBS) <= set(WRITTEN)
    written = {k: v for k, v in WRITTEN.items() if k in JOBS}  # a pick whose line its batch dropped has no job
    assert fa.check_all(list(JOBS.values()), written) == {}  # her "frarij" too, now in the app's word table


@needs_jobs
def test_her_round_1_is_applied_and_each_question_is_its_source_line():
    from research.dataset.rerender import read_prompt

    for job in JOBS.values():  # batch 1 took her round-1 wording: the answer prompt asks its line's question
        if job["file"] != "stored":
            line = fa.locked_lines()[job["spec"]]
            assert job["question"] == read_prompt(line["messages"][0]["content"]).question  # word for word
            assert job["language"] == line["labels"]["language"]
    for job_id, spec in (("fa-list-025", "ft6-t02f"), ("fa-list-037", "ft6-t02c"), ("fa-list-036", "ft6-t03d"),
                         ("fa-list-146", "ft6-t11b"), ("fa-list-147", "ft6-t06c"), ("fa-list-148", "ft6-t06b"),
                         ("fa-list-149", "ft6-x06b")):  # fmt: skip
        assert JOBS[job_id]["spec"] == spec
    assert JOBS["fa-thin-127"]["question"] == "kam farouj jebet el shaher li ata3?"
    assert _answer("fa-thin-127") == "El shaher li ata3 jebte 3 frarij."  # her answer
    assert not fa.answer_problems(_job("fa-thin-127"), "El shaher li ata3 jebte 3 farrouj.")  # both right (her)
    reviewed = json.loads(fa.REVIEWED.read_text(encoding="utf-8")) if fa.REVIEWED.exists() else {}
    assert reviewed["fa-thin-127"] == "El shaher li ata3 jebte 3 frarij."
    assert all(reviewed[k] == v["answer"] for k, v in WRITTEN.items() if k in reviewed)


def _answer_row(columns: str, rows: list[str], text: str, cut: bool = False) -> dict:
    prompt = "\n".join(["Write the answer ...", *(["- The result was cut off: only the first 6 rows are shown. Say so."]
                         if cut else []), "Question: x", f"Result columns: {columns}",
                         *(f"Row: {r}" for r in rows), "", "Answer:"])  # fmt: skip
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": text}]}


def test_older_answers_that_name_only_some_of_6_to_29_rows_are_left_out():
    items = [f"2026-0{i}-01 | item{i}" for i in range(1, 8)]
    among = "Jebet marra wa7de bas 7 shaghle, men benon: item1, item2 w item3."
    assert fa.contradicts_every_row(_answer_row("item_name | first_date", items, among))
    assert not fa.contradicts_every_row(_answer_row("item_name | first_date", items[:3], among))  # 3 rows: kept
    assert not fa.contradicts_every_row(_answer_row("item_name | first_date", items, among, cut=True))
    cats = [f"{c} | USD | {n}.00 | {n}.00" for c, n in (("Utilities", 90), ("Groceries", 50), ("Dining", 40),
                                                          ("Shopping", 30), ("Household", 20), ("Health", 10))]  # fmt: skip
    columns = "category | currency | total_spent | total_spent_usd"
    rest = "Aktar shi ra7o 3al Utilities ($90.00), ba3da Groceries ($50.00); el ba2e 3al Dining, Shopping, Household w Health."
    assert fa.contradicts_every_row(_answer_row(columns, cats, rest))
    every = ("Aktar shi ra7o 3al Utilities ($90.00), ba3da Groceries ($50.00), Dining ($40.00), Shopping ($30.00), "
             "Household ($20.00) w Health ($10.00), ya3ne ta2riban $240.00 bel majmou3.")  # fmt: skip
    assert not fa.contradicts_every_row(_answer_row(columns, cats, every))
    shares = [f"{c} | {n}" for c, n in (("Utilities", 40), ("Groceries", 20), ("Dining", 10), ("Shopping", 10),
                                        ("Household", 10), ("Health", 10))]  # fmt: skip
    top3 = "The biggest shares: Utilities (40%), then Groceries (20%) and Dining (10%)."  # her Q3 for shares stays
    assert not fa.contradicts_every_row(_answer_row("category | share_percent", shares, top3))


@needs_jobs
def test_none_of_the_new_answers_is_left_out_by_the_mix_filter():
    for job in JOBS.values():
        row = {"messages": [{"content": job["prompt"]}, {"content": _answer(job["job_id"])}]}
        assert not fa.contradicts_every_row(row)


# --- her rules, on the real jobs ---


@needs_jobs
def test_a_list_names_every_row_with_its_amount_never_a_summary():
    job, good = _job("fa-list-001"), _answer("fa-list-001")
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, good.replace("cheese ($6.25), ", ""))  # a row left out
    assert fa.answer_problems(job, good.replace(" ($2.05)", ""))  # an amount left out
    summary = "Ekher jem3ten jebte 6 shaghle mn Le Charcutier; aktar shi kenet cheese ($6.25)."
    assert fa.answer_problems(job, summary)
    shops, listed = _job("fa-list-018"), _answer("fa-list-018")  # shops: the app's item check does not see them
    assert not fa.answer_problems(shops, listed)
    assert fa.answer_problems(shops, listed.replace("Sushi Co ($18.45)", "mat3am ($18.45)"))  # its amount, no name
    assert fa.answer_problems(job, good + " Aktar shi kenet cheese.")  # every row, but her 30+ summary form


@needs_jobs
def test_a_category_list_leaves_the_tax_line_out_and_puts_the_largest_first():
    job, good = _job("fa-list-003"), _answer("fa-list-003")
    assert "Tax" not in good and not fa.answer_problems(job, good)
    swapped = good.replace("3al Shopping ($65.40), ba3da Transport (5,053,000 LBP)",
                           "3al Transport (5,053,000 LBP), ba3da Shopping ($65.40)")  # fmt: skip
    assert swapped != good and fa.answer_problems(job, swapped)


@needs_jobs
def test_two_parts_are_both_answered_in_order_with_their_own_totals():
    job, good = _job("fa-two-064"), _answer("fa-two-064")
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, good.replace(", $55.80 bel majmou3", ""))  # the second part's own total
    first, second = good.split(" W mn Spinneys ")
    assert fa.answer_problems(job, f"Mn Spinneys {second.rstrip('.')}. {first}")  # the second part first
    one = _job("fa-two-042")  # one shop's total and items: the receipts' total ($56.20), not the lines' sum ($41.10)
    assert fa.part_labels(one) == ["total", "items"]
    assert not fa.answer_problems(one, _answer("fa-two-042"))
    assert fa.answer_problems(one, _answer("fa-two-042").replace("$56.20 ", ""))
    assert fa.answer_problems(one, _answer("fa-two-042").replace("$56.20", "$41.10"))
    same = _job("fa-two-049")  # the receipts' total is the lines' sum here: saying it is right
    assert not fa.answer_problems(same, _answer("fa-two-049"))
    count = _job("fa-two-057")
    assert fa.answer_problems(count, _answer("fa-two-057").replace("3 marat ", ""))  # the visits part


@needs_jobs
def test_a_follow_up_never_copies_an_earlier_turns_shop_or_period():
    job, good = _job("fa-followup-077"), _answer("fa-followup-077")  # after Rizk Market, then Bou Khalil (honik)
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, good.replace("mn Bou Khalil", "mn Rizk Market"))
    assert fa.answer_problems(job, good.replace("mn Bou Khalil", "mn Bou Khalil, msh Rizk Market,"))  # both named
    alias = _job("fa-followup-097")  # Charcutier Aoun is not Le Charcutier's copy
    assert not fa.answer_problems(alias, _answer("fa-followup-097"))
    period = _job("fa-followup-082")  # "w 3and Carrefour?" after last month's Stories: last month
    assert fa.answer_problems(period, "Hal shaher sarafet 3and Carrefour $67.45 bel dollar.")
    week = _job("fa-followup-091")
    assert fa.answer_problems(week, _answer("fa-followup-091").replace("El jem3a li mar2it", "Hal shaher"))


def test_a_result_over_this_month_and_the_one_before_may_name_both_months():
    """Her rise answers (2026-11-29): "$33.41 hal shaher w $10.84 el shaher el madi" on a query over both months."""
    both = {"period": ["2027-09-01", "2027-11-01"], "today": "2027-10-15"}
    assert not fa.period_problems(both, "Aktar shi zed 3al Transport: $33.41 hal shaher w $10.84 el shaher el madi.")
    assert not fa.period_problems(both, "Shopping went up the most: $208.30 this month against $16.15 last month.")
    assert fa.period_problems(both, "Hal sene zed masroufak 3al Transport.")  # another period is still refused
    last = {"period": ["2027-09-01", "2027-10-01"], "today": "2027-10-15"}  # last month only
    assert not fa.period_problems(last, "El shaher el madi sarafet $10.84.")
    assert fa.period_problems(last, "Hal shaher sarafet $10.84.")
    this = {"period": ["2027-10-01", "2027-11-01"], "today": "2027-10-15"}  # this month only
    assert fa.period_problems(this, "El shaher el madi sarafet $10.84.")


@needs_jobs
def test_mn_shahrein_alone_names_the_month():
    job = _job("fa-thin-117")  # today 21 March 2025: January
    assert not fa.answer_problems(job, "Bi January jebet cake 4 marrat.")
    assert not fa.answer_problems(job, "Bi kanoun el tene jebet cake 4 marrat.")
    assert fa.answer_problems(job, "Mn shahrein jebet cake 4 marrat.")


@needs_jobs
def test_a_count_of_0_says_so_and_pieces_give_the_number():
    job = _job("fa-empty-135")
    assert not fa.answer_problems(job, "La2, ma jebte 2amis hal shaher.")
    assert fa.answer_problems(job, "Hal shaher, 2amis.")
    pieces = _job("fa-thin-126")
    assert fa.answer_problems(pieces, "Mn awal el sene jebte 3elab kleenex.")


@needs_jobs
def test_the_apps_checks_the_speakers_gender_and_her_forms():
    job, good = _job("fa-list-004"), _answer("fa-list-004")  # a woman
    assert fa.answer_problems(job, good.replace("sarafte", "sarafet"))
    neutral = _job("fa-list-018")
    assert fa.answer_problems(neutral, "Sarafet " + _answer("fa-list-018"))
    shop = _job("fa-followup-082")
    assert fa.answer_problems(shop, "El shaher li mara2 sarafet 3al Carrefour $67.45 bel dollar.")  # 3and
    assert fa.answer_problems(shop, "El shaher li mara2 sarafet 3and Carrefour $67.50 bel dollar.")  # a number
    assert not fa.answer_problems(shop, "El shaher li mara2 sarafet $67.45 bel dollar.")  # D090: naming it is not required
    assert fa.answer_problems(shop, "El shaher li mara2 sraft 3and Carrefour $67.45 bel dollar.")  # ruled out
    assert fa.answer_problems(shop, "El shaher li mara2 sarafet 3and Carrefour $67.45\nbel dollar.")


@needs_jobs
def test_no_answer_copies_a_test_set_answer():
    assert fa.TEST_REFERENCES
    reference = fa.TEST_REFERENCES[0]
    assert fa.copies_test(reference) == reference
    assert all(fa.copies_test(v["answer"]) is None for v in WRITTEN.values())


@needs_jobs
def test_no_sentence_form_in_more_than_two_answers():
    jobs = [_job("fa-two-050"), _job("fa-two-050"), _job("fa-two-050")]
    for index, job in enumerate(jobs):
        job["job_id"] = f"x{index}"
    same = {f"x{i}": {"answer": _answer("fa-two-050"), "flag": ""} for i in range(3)}
    bad = fa.check_all(jobs, same)
    assert set(bad) == {"x0", "x1", "x2"} and all("sentence form" in " ".join(v) for v in bad.values())
    assert not fa.check_all(jobs[:2], {k: same[k] for k in ("x0", "x1")})
    assert fa.sentence_form(_job("fa-list-022"), _answer("fa-list-022")) == "el shaher li ata3 dafa3et: list."


@needs_jobs
def test_the_review_lists_my_flags_first_and_the_week_spellings():
    text = fa.review(list(JOBS.values()), WRITTEN)
    flagged = text.split("## Flagged", 1)[1].split("\n## ", 1)[0]
    assert all(f"`{k}`" in flagged for k, v in WRITTEN.items() if v.get("flag"))
    assert "jemaa:" in text and "jem3a:" in text


@needs_jobs
def test_replay_keeps_only_her_reviewed_answers(tmp_path):
    reviewed = tmp_path / "reviewed.json"
    reviewed.write_text(json.dumps({"fa-list-001": _answer("fa-list-001"), "fa-list-002": None}), encoding="utf-8")
    counts = fa.replay(reviewed, fa.JOBS_FILE, tmp_path)
    assert counts["train"] == 1 and counts["left out"]["dropped"] == 1
    row = json.loads((tmp_path / "answers_train.jsonl").read_text(encoding="utf-8"))
    assert row["messages"][0]["content"] == JOBS["fa-list-001"]["prompt"]
    assert row["messages"][1]["content"] == _answer("fa-list-001")
    assert row["labels"]["part"] == "ft6_answers" and row["labels"]["spec"].startswith("ft6-")
    reviewed.write_text(json.dumps({"fa-list-001": "Jebte cheese."}), encoding="utf-8")
    with pytest.raises(fa.AnswersError):
        fa.replay(reviewed, fa.JOBS_FILE, tmp_path)
    reviewed.write_text(json.dumps({"fa-none-999": "x"}), encoding="utf-8")
    with pytest.raises(fa.AnswersError):
        fa.replay(reviewed, fa.JOBS_FILE, tmp_path)


# --- batch 2 part B: the first price against the latest, the cinema line as printed (locked 2026-11-26) ---


@needs_jobs
def test_the_first_price_against_the_latest_gives_both_dates_and_prices():
    job, good = _job("fa-price-153"), _answer("fa-price-153")
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, good.replace("Awal mara", "Mara").replace("ekher mara", "mara tenye"))
    assert fa.answer_problems(job, good.replace(" (21 September 2025)", ""))  # the first date
    assert fa.answer_problems(job, good.replace("$2.95", "ghele"))  # the latest price
    one = _job("fa-price-161")  # one purchase in the two weeks: said as one
    assert not fa.answer_problems(one, _answer("fa-price-161"))
    assert fa.answer_problems(one, "Awal marra (16 March 2025) $7.90 w ekher marra (16 March 2025) $7.90.")


@needs_jobs
def test_the_cinema_line_is_shown_as_printed_never_a_film_title():
    job, good = _job("fa-price-162"), _answer("fa-price-162")
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, 'Ekher mara rehte 3al cinema: 13 May 2025, Vox Cinemas, w hderte "Dune".')
    assert fa.answer_problems(job, good.replace("CINEMA TICKET", "cinema ticket"))  # as printed
    assert fa.answer_problems(job, good.replace("ma fi esm el film", 'el film "Dune"'))  # every row, but a title
    assert fa.answer_problems(job, good.replace("13 May 2025, ", ""))
    every = _job("fa-price-168")
    assert fa.answer_problems(every, _answer("fa-price-168").replace(", 1 June 2025", ""))  # every ticket


@needs_jobs
def test_single_letters_at_least_as_often_as_doubled_ones():
    jobs = [_job("fa-thin-117"), _job("fa-thin-130")]
    doubled = {"fa-thin-117": {"answer": "Bi January jebet cake 4 marrat."},
               "fa-thin-130": {"answer": "Jebte Persil, 4 marrat."}}
    assert fa.doubled_by_default(jobs, doubled) == ["marrat"]
    mixed = {"fa-thin-117": {"answer": "Bi January jebet cake 4 marrat."},
             "fa-thin-130": {"answer": "Jebte Persil, 4 marat."}}
    assert fa.doubled_by_default(jobs, mixed) == []
    assert fa.doubled_by_default(list(JOBS.values()), WRITTEN) == []
    assert not fa.answer_problems(_job("fa-thin-127"), "El shaher li ata3 jebte 3 frarij.")


@needs_jobs
def test_a_tax_or_discount_answer_says_the_number_holds_all_three():
    job, good = _job("fa-tax-175"), _answer("fa-tax-175")
    assert not fa.answer_problems(job, good)
    assert fa.answer_problems(job, "Last month discounts took 15,000 LBP (about $0.17) off your receipts.")
    assert fa.answer_problems(job, good.replace(" and rounding", ""))


@needs_jobs
def test_a_number_the_prompt_never_shows_is_refused_and_defe3t_is_ruled_out():
    job, good = _job("fa-two-048"), _answer("fa-two-048")
    assert not fa.answer_problems(job, good)
    computed = good.replace("about $9.83", "about $9.83 (872,000 LBP for the items)")  # the items' LBP total: never shown
    assert any("not in the prompt" in p for p in fa.answer_problems(job, computed))
    assert "defe3 3a kel category" in JOBS["fa-list-003"]["question"]
    assert fa.answer_problems(_job("fa-list-003"), "Defe3t " + _answer("fa-list-003"))
