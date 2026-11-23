"""Batch 5: the chat gaps G1-G4 (chat_gaps.py; her answers of 2026-11-23 in raw/batch5/OPEN_QUESTIONS.md). The
rules: her approved first turns with their own gold; after a comparison a new subject keeps both sides and a new
side is added (Q1); "honik" is the one shop named earlier, also two turns back (Q4), and asks which after two (Q3);
"3and el tene" is the other of two shops, "kanoun el tene" stays a month (Q5); going back takes the old turn (Q6,
Q7); "hedek el mat3am" is the restaurant named earlier, else ask back (Q8); no topic fronting in any new line.
Do not change an expected value to make a test pass. These tests read the saved plan, jobs and versions."""

import json
import re
from collections import Counter
from datetime import date

import pytest

from app.domain.assistant.prompt import Gender

from research.dataset import batch5, chat_gaps, periods
from research.dataset.fixes import history_problem
from research.dataset.genders import PHARMACIES
from research.dataset.rerender import read_prompt, rerender
from research.dataset.users import gender_of

JOBS = chat_gaps.load_jobs()
BY_ID = {j["job_id"]: j for j in JOBS}
VERSIONS = json.loads(chat_gaps.VERSIONS_FILE.read_text(encoding="utf-8"))
STORED = {s.spec: s for ss in batch5.load_stored().values() for s in ss}
N7 = {spec: chat_gaps._first_from_n7(rows) for spec, rows in chat_gaps._n7_rows().items()}
VENDOR = re.compile(r"vendor = '((?:[^']|'')*)'")
VENDORS_IN = re.compile(r"vendor IN \(([^)]*)\)")
BERJA3 = ("berja3 la awal su2al", "khalina nerja3 la awal su2al sa2altak ye", "tayeb nerja3 la su2ale el awal",
          "badi erja3 la awal su2al sa2altak ye", "rja3 ma3e la su2ale el awal")  # her forms (Q7)
LAST = ("ok, back to ekher su2al sa2alto", "mnerja3 la ekher su2al sa2altek ye")  # hers: back to the LAST question


def _new(job):
    return [t for t in job["turns"] if t["who"] == "new"]


def _of(kind):
    return [j for j in JOBS if j["kind"] == kind]


def test_the_saved_jobs_are_the_plan_63_chats_and_no_empty_answer():
    assert [(j["job_id"], [(t["reply"], t.get("versions")) for t in j["turns"]]) for j in JOBS] == [
        (j["job_id"], [(t["reply"], t.get("versions")) for t in j["turns"]]) for j in chat_gaps.plan()]  # SQL and wording
    assert len(JOBS) == 63 and Counter((j["split"], j["kind"]) for j in JOBS) == {
        (split, kind): n for split, kinds in chat_gaps.COUNTS.items() for kind, n in kinds.items()} | {
        ("train", f"{gap}-her"): n for gap, n in chat_gaps.MORE.items()}
    assert chat_gaps.kept(JOBS) == JOBS  # every last turn has an answer
    users = {s: {j["user"] for j in JOBS if j["split"] == s} for s in ("train", "validation")}
    assert users["train"] <= set(batch5.TRAIN) and users["validation"] <= set(batch5.VALIDATION)


def test_every_stored_turn_is_her_approved_line_with_its_own_gold():
    for job in JOBS:
        for turn in (t for t in job["turns"] if t["who"] == "stored" and not t.get("her_form")):
            source = N7.get(turn["spec"]) or chat_gaps._first_from_stored(STORED[turn["spec"]])
            assert turn["reply"] == source["reply"] and turn["versions"] == source["versions"], job["job_id"]
            assert source["user"] == job["user"]


def test_an_added_month_has_her_two_forms_as_more_versions():
    for job in _of("G1B-N7") + _of("G1B-her"):
        extra = VERSIONS[job["job_id"]][len(chat_gaps.VERSIONS):]
        assert [v["language"] for v in extra] == ["arabizi", "arabizi"], job["job_id"]
        assert re.fullmatch(r"2aren ma3on .+", extra[0]["lines"][-1]) and re.fullmatch(r"2arenle .+ ma3on", extra[1]["lines"][-1])
        assert not re.search(r"(teshreen|kanoun)(?! el (awal|tene))", " ".join(v["lines"][-1] for v in extra))
    bad = json.loads(json.dumps(VERSIONS))
    job_id = _of("G1B-N7")[0]["job_id"]
    bad[job_id][-1]["language"] = "english"  # more versions after the English one are Arabizi only
    with pytest.raises(chat_gaps.ChatGapError):
        chat_gaps.check_versions(JOBS, bad)


def test_her_own_form_of_the_comparison_is_her_line_with_the_same_sql():
    her = [j for j in JOBS if j["kind"].endswith("-her")]
    assert len(her) == sum(chat_gaps.MORE.values())
    for job in her:
        first = job["turns"][0]
        forms = {f.format(x=w) for f in chat_gaps.HER_FORMS for _, _, w in chat_gaps.HER_ITEMS}
        edits = chat_gaps.HER_FIRST_EDITS.get(job["job_id"], {})
        asked = [q for lang, q in first["versions"] if lang != "english"]
        assert all(q in forms or q in edits.values() for q in asked)
        assert all(new in asked and old not in asked for old, new in edits.items())  # her edits are in, the old lines out
        assert first["reply"] == chat_gaps._n7_target(first["compared"], first["name"], chat_gaps.N7_SPAN)
        if first["compared"] == "category":  # "7a2" is a price: never for a category
            assert not any("7a2" in q for _, q in first["versions"])


def test_after_a_comparison_a_new_subject_keeps_both_sides_and_a_new_side_is_added():
    for job in _of("G1A-N7") + _of("G1B-N7") + _of("G1A-her") + _of("G1B-her"):
        first, new = job["turns"][0], _new(job)[0]
        assert first["template"] == "N7" and chat_gaps.N7_SPAN in new["reply"]
        if job["kind"] in ("G1A-N7", "G1A-her"):
            assert new["reply"] == chat_gaps._n7_target(first["compared"], new["labels"]["new"], chat_gaps.N7_SPAN)
            assert new["labels"]["new"] != first["name"]
        else:
            month = periods.named_month(date.fromisoformat(job["today"]), new["labels"]["added_month"])
            assert new["reply"] == chat_gaps._n7_target(first["compared"], first["name"],
                                                        f"(({chat_gaps.N7_SPAN}) OR ({month.sql}))")  # fmt: skip
            assert first["reply"] == chat_gaps._n7_target(first["compared"], first["name"], chat_gaps.N7_SPAN)
    for job in _of("G1A-T13") + _of("G1B-T13"):
        first, new = job["turns"][0], _new(job)[0]
        before, after = VENDORS_IN.search(first["reply"]).group(1), VENDORS_IN.search(new["reply"]).group(1)
        if job["kind"] == "G1A-T13":
            assert before == after and new["labels"]["new"] not in first["reply"]
        else:
            assert after.startswith(before + ", ") and after.count("'") == before.count("'") + 2
            assert first["reply"].split(" WHERE ")[1].split(" AND ")[0] == new["reply"].split(" WHERE ")[1].split(" AND ")[0]


def test_w_3al_akel_after_a_comparison_asks_which_with_her_forms_and_is_flagged():
    from research.dataset.genders import AKEL

    assert _of("G1K-N7") and _of("G1K-her")
    for job in _of("G1K-N7") + _of("G1K-her"):
        first, last = job["turns"]
        assert first["template"] == "N7" and first["name"] not in ("Dining", "Groceries")
        assert last["reply"] == AKEL.man and last["english_reply"] == chat_gaps.AKEL_ENGLISH
        for v in VERSIONS[job["job_id"]]:
            assert not v["confident"] and ("akel" in v["lines"][-1] or v["language"] == "english"), v


def test_honik_is_the_one_shop_named_earlier_and_asks_which_after_two():
    for job in _of("G2A") + _of("G2A-older"):
        first, last = job["turns"][0], job["turns"][-1]
        assert VENDOR.findall(last["reply"]) == VENDOR.findall(first["reply"]) != []
        assert ("visits" in last["reply"]) != ("visits" in first["reply"])  # never turn 1 asked again
        data = batch5.user_data(job["user"])
        assert data.shop(VENDOR.findall(first["reply"])[0]).kind not in chat_gaps.NOT_A_PLACE
        if job["kind"] == "G2A-older":
            assert not VENDOR.search(job["turns"][1]["reply"])  # a turn with no shop in between
    for job in _of("G2C"):
        shops = re.findall(r"'([^']*)'", VENDORS_IN.search(job["turns"][0]["reply"]).group(1))
        assert job["turns"][-1]["reply"] == PHARMACIES.man.format(x=shops[0], y=shops[1])
        assert job["turns"][-1]["english_reply"] == f"CLARIFY: {shops[0]} or {shops[1]}?"


def test_el_tene_is_the_other_of_two_shops_and_kanoun_el_tene_stays_a_month():
    for job in _of("G2B"):
        shops = set(re.findall(r"'([^']*)'", VENDORS_IN.search(job["turns"][0]["reply"]).group(1)))
        middle, last = job["turns"][1]["reply"], job["turns"][2]["reply"]
        one, other = VENDOR.findall(middle)[0], VENDOR.findall(last)[0]
        assert {one, other} == shops and last == middle.replace(f"'{one}'", f"'{other}'")
    for job in _of("G2N"):
        assert len(VENDOR.findall(job["turns"][0]["reply"])) == 1 and job["turns"][-1]["reply"] == chat_gaps.PLACE_BACK
    for job in _of("G2M"):
        assert "-01-01' AND receipt_date < '" in job["turns"][-1]["reply"]
        assert job["turns"][-1]["reply"].split(" WHERE ")[1].split(" AND ")[0] == job["turns"][0]["reply"].split(" WHERE ")[1].split(" AND ")[0]
    for v in (v for j in _of("G2B") + _of("G2N") for v in VERSIONS[j["job_id"]] if v["language"] != "english"):
        assert re.search(r"\bel tene\b", v["lines"][-1]), v
    for v in (v for j in _of("G2M") for v in VERSIONS[j["job_id"]] if v["language"] != "english"):
        assert "kanoun el tene" in v["lines"][-1]


def test_going_back_takes_the_older_turn():
    for job in _of("G3") + _of("G3-back") + _of("G3-back-period") + _of("G3-last"):
        first, middle, last = job["turns"]
        item = re.search(r"item_name = '((?:[^']|'')*)'", first["reply"]).group(1)
        assert f"item_name = '{item}'" in last["reply"] and item not in middle["reply"]
        assert last["reply"].split(" FROM ")[0] == first["reply"].split(" FROM ")[0]  # the first turn's measure
        if job["kind"] == "G3-back":
            assert last["reply"] == first["reply"]
        else:
            assert last["reply"] != first["reply"]
        if job["kind"] == "G3-last":
            assert middle["reply"] == "UNSUPPORTED"
    for job in _of("G3-back") + _of("G3-back-period"):
        for v in (v for v in VERSIONS[job["job_id"]] if v["language"] != "english"):
            assert any(form in v["lines"][-1] for form in BERJA3), v
    for job in _of("G3-last"):
        for v in (v for v in VERSIONS[job["job_id"]] if v["language"] != "english"):
            assert any(form in v["lines"][-1] for form in LAST) and not v["confident"], v  # flagged, as she asked


def test_hedek_el_mat3am_is_the_restaurant_named_earlier_else_ask_back():
    for job in _of("G4"):
        data = batch5.user_data(job["user"])
        shop = VENDOR.findall(job["turns"][0]["reply"])[0]
        assert data.shop(shop).kind in chat_gaps.EATING_OUT and VENDOR.findall(job["turns"][-1]["reply"]) == [shop]
        # her ruling: "hedek el mat3am" points back a few turns; one of her lines with no shop comes in between
        assert len(job["turns"]) == 3 and job["turns"][1]["who"] == "stored" and not VENDOR.search(job["turns"][1]["reply"])
    for job in JOBS:  # no "hedek el ..." line right after the turn that names the place
        for v in VERSIONS[job["job_id"]]:
            if re.search(r"hedek el", v["lines"][-1]) and job["kind"] == "G4":
                assert len(job["turns"]) >= 3
    for job in _of("G4N") + _of("G4S"):
        assert job["turns"][-1]["reply"] == chat_gaps.RESTAURANT_BACK
        found = VENDOR.findall(job["turns"][0]["reply"])
        if job["kind"] == "G4N":
            assert not found
        else:
            assert batch5.user_data(job["user"]).shop(found[0]).kind not in chat_gaps.EATING_OUT


def test_every_line_passes_the_checks_no_fronting_and_the_speakers_own_forms():
    chat_gaps.check_versions(JOBS, VERSIONS)
    woman, man = ("def3a", "meshtreye", "7esa", "hase"), ("defe3", "meshtere", "7eses", "hases")
    for job_id, versions in VERSIONS.items():
        gender = gender_of(BY_ID[job_id]["user"])
        for v in versions:
            for line in v["lines"]:
                words = set(re.findall(r"[\w']+", line.lower()))
                if gender is not Gender.WOMAN:
                    assert not words & set(woman), (job_id, line)
                if gender is not Gender.MAN:
                    assert not words & set(man), (job_id, line)
    for line in ("tawouk, mn 3and aya ma7al 3am jibo?", "Toters w Uber, how much each ekher shaher?",
                 "e5er fatoura, shu hiye?"):  # her examples of fronting
        assert chat_gaps.line_problems("arabizi", line)
    assert chat_gaps.line_problems("arabizi", "adde sarafet bel yomein li fetou?")  # a rejected spelling
    for line in ("el shaher el madi, aday sarafet 3and X?", "tab w ekher jemaa, kam mara ro7t la 3endon?",
                 "berja3 la awal su2al, bas el shaher el madi"):  # a time, an opener, her form: fine
        assert not chat_gaps.line_problems("arabizi", line)


@pytest.fixture(scope="module")
def examples():
    return chat_gaps.examples(JOBS, VERSIONS)


def test_each_version_is_one_example_with_its_chat_in_front_as_the_mix_reads_it(examples):
    assert len(examples) == 266 and Counter(e["labels"]["split"] for e in examples) == {"train": 240, "validation": 26}
    for example in examples:
        job = BY_ID[example["labels"]["spec"].rsplit(".", 1)[0]]
        parts = read_prompt(example["messages"][0]["content"])
        assert len(parts.history) == len(job["turns"]) - 1 == example["labels"]["history"]
        english = example["labels"]["language"] == "english"
        last = job["turns"][-1]
        assert example["messages"][1]["content"] == (last.get("english_reply", last["reply"]) if english else last["reply"])
        assert history_problem(parts.history, parts.names) is None
        for turn in parts.history:  # an approved version with a spelling rejected since is never in front
            assert not chat_gaps.line_problems("english", turn.question), turn.question
        rerender(example)  # the mix can rebuild it (a reply with no approved gender forms would refuse it)
        assert example["labels"]["spec"].startswith("b5-")  # history.py treats it as a written chat


def test_the_review_file_puts_the_flagged_lines_first_with_why_and_meaning():
    text = chat_gaps.review(JOBS, VERSIONS)
    flagged = text.split("## Flagged")[1].split("\n## ")[0]
    unsure = sum(1 for vs in VERSIONS.values() for v in vs if not v["confident"])
    assert flagged.count("\n- `") == unsure and flagged.count("⚠") == unsure and flagged.count("  — ") == unsure
    sample = chat_gaps.sample30(JOBS, VERSIONS)
    lines = [line for line in sample.splitlines() if line.startswith("- `")]
    assert len(lines) == 30 and "Would someone actually type this?" in sample
    unflagged = {line for vs in VERSIONS.values() for v in vs if v["confident"] and v["language"] != "english"
                 for line in v["lines"]}  # fmt: skip
    assert all(any(f" {u} — " in line for u in unflagged) for line in lines)


def test_replay_refuses_versions_that_do_not_fit(tmp_path):
    bad = json.loads(json.dumps(VERSIONS))
    job_id = next(iter(bad))
    bad[job_id][0]["lines"][-1] = "tawouk, mn 3and aya ma7al 3am jibo?"  # a topic first
    path = tmp_path / "reviewed.json"
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(chat_gaps.ChatGapError):
        chat_gaps.replay(path, out_dir=tmp_path, held_out=())
    del bad[job_id]
    path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(chat_gaps.ChatGapError):
        chat_gaps.replay(path, out_dir=tmp_path, held_out=())
