"""Batch 5: money talk with no question and detours in a chat (talk.py; her raw/batch5/talk_and_detours.md of
2026-11-24, her 13 rules approved as written). The rules: talk gets a short REPLY with no query and no number, in the
user's gender; a real question gets SQL (her rule 5); after chatter a follow-up takes the last real question (8); never
mind after a question back is a REPLY (9), with a new question that question's SQL (10); "akel" alone asks back; her
lines word for word. Do not change an expected value to make a test pass. These tests read the saved plan and lines."""

import json
import re
from collections import Counter

import pytest

from app.domain.assistant.prompt import Gender

from research.dataset import batch5, talk
from research.evaluation.ft5_leak import leaks
from research.evaluation.ft5_sets import question_texts
from research.dataset.genders import AKEL, Forms
from research.dataset.users import gender_of

JOBS = json.loads(talk.PLAN_FILE.read_text(encoding="utf-8"))
BY_ID = {j["job_id"]: j for j in JOBS}
VERSIONS = json.loads(talk.VERSIONS_FILE.read_text(encoding="utf-8"))
HER = talk.her_text()
HER_LINES = talk.her_lines()
STORED = {s.spec: s for ss in batch5.load_stored().values() for s in ss}
REPLY_ONLY = ("1", "2", "3", "4", "6", "7", "8", "9", "10", "3abele-talk", "12-react", "14", "16")
QUESTIONS = ("11", "3abele-q", "3abele-ask", "12-ask", "15", "top-month", "top-day", "top-category")


def _new(job):
    return [t for t in job["turns"] if t["who"] == "new"]


def _of(situation):
    return [j for j in JOBS if j["situation"] == situation]


def _lines(situation=None):
    return [(job_id, line) for job_id, v in VERSIONS.items() for line in v["lines"]
            if situation is None or BY_ID[job_id]["situation"] == situation]  # fmt: skip


def test_the_saved_plan_is_the_plan_with_its_counts():
    assert talk.plan() == JOBS
    assert len({j["job_id"] for j in JOBS}) == len(JOBS) == 353
    for split, counts in talk.COUNTS.items():
        top = Counter(s for s, where, _ in talk.TOP if where == split)
        extra = Counter(e[0] for e in talk.EXTRA if e[1] == split)
        assert Counter(j["situation"] for j in JOBS if j["split"] == split) == Counter(counts) + top + extra
    assert all(j["user"] in (batch5.TRAIN if j["split"] == "train" else batch5.VALIDATION) for j in JOBS)
    assert all(j["gender"] == gender_of(j["user"]).value for j in JOBS)
    first = [j for j in JOBS if j["situation"] in talk.COUNTS["train"] or j["situation"] in talk.COUNTS["validation"]]
    a = sum(1 for j in first if j["situation"] in talk.A_SITUATIONS and j["situation"] not in QUESTIONS)
    b = sum(1 for j in first if j["situation"] not in talk.A_SITUATIONS)
    assert 95 <= a <= 115 and 70 <= b <= 90  # about 100 and 80 (the brief)


def test_every_line_passes_its_checks_and_a_bad_one_is_refused():
    talk.check_versions(JOBS, VERSIONS)
    some = next(k for k, v in VERSIONS.items() if BY_ID[k]["situation"] == "1")
    for change in (lambda v: v["replies"].__setitem__(0, "deal"),  # not one of situation 1's replies
                   lambda v: v["from"].__setitem__(0, "a line she never wrote"),
                   lambda v: v["lines"].__setitem__(0, "aday sarafet el jem3at li fetou"),  # rejected spellings
                   lambda v: v["lines"].__setitem__(0, "مرحبا")):  # fmt: skip
        bad = json.loads(json.dumps(VERSIONS))
        change(bad[some])
        with pytest.raises(talk.TalkError):
            talk.check_versions(JOBS, bad)
    woman = next(k for k, v in VERSIONS.items() if BY_ID[k]["gender"] == "man" and BY_ID[k]["situation"] == "10")
    bad = json.loads(json.dumps(VERSIONS))
    bad[woman]["lines"][0] = "Ana ktir sakhne"  # a woman's line on a man
    with pytest.raises(talk.TalkError, match="woman's line"):
        talk.check_versions(JOBS, bad)


def test_her_lines_are_used_word_for_word_and_her_swear_line_is_left_out():
    lines = {line for _, line in _lines()}
    hers = ("ktir ghale hal balad khalas t3ebet", "kholis el ma3ash abel ma yekhlas el shaher", "2abadet !!!!!",
            "ktir saraf khaye masari hal fatra! msh maaoul", "ma sarafet masare bala taami heda shaher",
            "Ya rayt ma shtaret hal shaghle, ma ken ela 3aze.", "lah lah mas7oube, aam emzah", "3ende fahes bokra",
            "leh msh mfadil ma3i masare abadan heda shaher", "ma habait, ley hal2ad def3a",
            "tayeb, w el shaher li ablo?", "eh sa7, w 3al akel adde?", "yalla nkammel, w hal shaher?",
            "nerja3 lal masrouf, w 3al shopping adde?", "meshe, w el mara yali abla?", "khalas ensa", "khalas mashi",
            "lae khalas mashi", "khalas nayyim", "khalas maash fi de3e merci", "ma ba2a fi de3e",
            "lae khalas meshe el hal merci", "merci ma drure ba2a", "khalas ca va", "khalas lae, shu masrufe ekher shaher",
            "ma3sh badi 2a3ref sarafa khalas", "khalas lae", "kent aam emzah")
    notes = ("3abele gateaux", "Hal2ad?!", "ley hal2ad defe3", "Ktir hek!", "Uf, ktir!", "Hayda ktir!", "c'est trop")
    assert [h for h in (*hers, *notes) if h not in lines] == []
    assert all(h in HER_LINES for h in hers) and all(n in talk.HER_NOTES for n in notes)
    assert not any("swear" in line or "er(" in line for line in lines)
    for job_id, v in VERSIONS.items():  # a line marked hers is one of her own bullets (or a form of it), or her note
        assert all(s is None or s in HER_LINES or s in talk.HER_NOTES for s in v["from"]), job_id
        for s, line in zip(v["from"], v["lines"]):
            if s in HER_LINES and s != line:  # a slash form or a filled-in X: her bullet has a slash or an X
                assert "/" in s or " X" in s, (job_id, line)


def test_yours_means_her_own_lines_in_her_file_only():
    # Step 1's examples, the worked example and the headings are not hers (her review, 2026-11-24)
    for not_hers in ("ya alla shu ghele", "wow ktir!", "la2 khalas, ma badde a3ref", "kel yom taxi, khalas zhe2et",
                     "tayeb, w el shaher li abl?", "3abele gateaux, mn wen jebton ekher mara?"):
        assert not_hers not in HER_LINES and not_hers not in talk.HER_NOTES
    for hers in ("7a balish jem3a", "saraha, 3ende date lyom", "ma habait, ley hal2ad def3a", "khalas ensa"):
        assert hers in HER_LINES  # her notes in brackets left out
    text = talk.review(JOBS, VERSIONS)
    for job_id, v in VERSIONS.items():
        entry = next(line for line in text.splitlines() if line.startswith(f"- `{job_id}`"))
        exact = any(s == line and s in HER_LINES for s, line in zip(v["from"], v["lines"]))
        label = re.match(r"^- `[^`]+` \([^)]*\)( \(yours\))?", entry).group(1)  # the line's label, not the stored turn's
        assert bool(label) == (exact and not any(s in talk.HER_NOTES for s in v["from"] if s)), job_id
    bad = json.loads(json.dumps(VERSIONS))
    some = next(k for k, v in VERSIONS.items() if v["from"] == [None] and v["language"] == "arabizi")
    bad[some]["from"] = list(VERSIONS[some]["lines"])  # a line of mine claimed as hers
    with pytest.raises(talk.TalkError, match="not one of her lines"):
        talk.check_versions(JOBS, bad)


def test_after_a_total_a_reaction_never_says_expensive_and_gets_eh_ktir():
    totals = [j for j in JOBS if talk._is_total(j["turns"][0]) and j["situation"] in ("12-react",)
              or talk._is_total(j["turns"][0]) and j["situation"].startswith("13")]  # fmt: skip
    assert len(totals) >= 10
    for job in totals:
        v = VERSIONS[job["job_id"]]
        assert not talk._words(v["lines"][0], talk.EXPENSIVE) and v["replies"][0] == "react-annoyed", job["job_id"]
    assert talk.REPLIES["react-annoyed"].forms == Forms("REPLY: Eh, ktir!", "REPLY: Eh, ktir!", "REPLY: Eh, ktir!")
    bad = json.loads(json.dumps(VERSIONS))
    bad[totals[0]["job_id"]]["lines"][0] = "ya alla shu ghele"
    with pytest.raises(talk.TalkError, match="never says expensive"):
        talk.check_versions(JOBS, bad)
    priced = next(j for j in _of("12-react") if not talk._is_total(j["turns"][0]))  # after a price it may
    fine = json.loads(json.dumps(VERSIONS))
    fine[priced["job_id"]]["lines"][0] = "ya alla shu ghele"
    talk.check_versions(JOBS, fine)


def test_her_offer_and_the_held_reply():
    for key, r in talk.REPLIES.items():
        for form in (r.forms.man, r.forms.woman, r.forms.not_given):
            assert not re.search(r"\b(3a shu|aa shu|wen) ra7o? aktar shi|wen ra7o el masari", form), key
        assert not re.search(r"\b(farje|shuf|bshuf)", r.forms.not_given) or key == "life-sick", key  # no offer
    assert talk.REPLIES["casual-2"].forms.man.endswith("Badak farjik 3a shu sarafet aktar shi?")
    assert talk.REPLIES["casual-2"].forms.woman.endswith("Badik farjike aa shu sarafti aktar shi?")
    assert not any(k in talk.HELD for v in VERSIONS.values() for k in v["replies"])


def test_a_held_reply_is_refused(monkeypatch):
    some = next(j["job_id"] for j in _of("3abele-talk"))
    monkeypatch.setattr(talk, "HELD", {VERSIONS[some]["replies"][0]: "held for a test"})
    with pytest.raises(talk.TalkError, match="held"):
        talk.check_versions(JOBS, VERSIONS)


def test_replies_are_short_number_free_and_in_each_gender():
    assert [p for k, r in talk.REPLIES.items() for p in talk.reply_problems(k, r)] == []
    mans = {r.forms.man for r in talk.REPLIES.values()}
    for hers in ("REPLY: Mabruk!", "REPLY: Hahahaha, Deal!", "REPLY: Deal!", "REPLY: Meshe!", "REPLY: Oufff, msh mnih hek.",
                 "REPLY: Khay, Mabruk!", "REPLY: Eh akid, shu ze3jak?", "REPLY: Ouf! Yala maaley, ntebeh tene mara.",
                 "REPLY: Ouf say2a! badak sheflak 3a shu sarafet aktar shi?"):  # fmt: skip
        assert hers in mans
    bad = talk.Reply(Forms("REPLY: Mabruk! adde sarafte?", "REPLY: Mabruk! adde sarafet?", "REPLY: baddak 2?"),
                     "REPLY: Congrats!", ("3",), False)  # fmt: skip
    problems = " ".join(talk.reply_problems("bad", bad))
    assert "man's form" in problems and "woman's form" in problems and "not-given" in problems and "number" in problems
    for key, r in talk.REPLIES.items():  # hers are marked hers, the drafts are not
        assert r.hers == (key in ("pricey", "spent-too-much", "vent", "salary", "salary-gone", "news", "proud", "regret",
                                  "joking", "life-sick", "react-walla", "react-receipts", "react-annoyed",
                                  "react-pricey", "memory", "memory-said", "khabas-spent", "khabas-akel", "deal",
                                  "meshe")), key


def test_talk_gets_a_reply_and_a_question_gets_sql():
    for job in JOBS:
        news, first = _new(job), job["turns"][0]
        if job["situation"] in REPLY_ONLY:
            assert all(t["kind"] == "reply" for t in news), job["job_id"]
        if job["situation"] in QUESTIONS:
            assert news[-1]["kind"] == "sql" and news[-1]["slot"]["kind"], job["job_id"]
        if job["situation"] in ("14", "15"):
            assert STORED[first["spec"]].kind == "clarify" and first["reply"].startswith("CLARIFY:")
        if job["situation"] in ("12-react", "12-ask", "16") or job["situation"].startswith("13"):
            assert STORED[first["spec"]].kind == "sql" and first["reply"].startswith("SELECT")
        if job["situation"] in ("9",) or job["situation"].startswith("13"):
            assert len(news) == 2 and news[0]["kind"] == "reply"  # the vow; the chatter
    for job in _of("13-akel"):
        assert _new(job)[-1]["kind"] == "clarify" and _new(job)[-1]["reply"] == AKEL.man


def test_after_chatter_the_follow_up_takes_the_last_real_question():
    for situation, before, after in (("13-prev-month", {"this_month"}, "last_month"),
                                     ("13-this-month", {"last_month", "this_week", "last_week"}, "this_month")):
        for job in _of(situation):
            first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
            assert first.labels["period"] in before and slot["period"] == after
            assert (slot["first"], slot["view"], slot["what"], slot["measure"]) == (
                first.spec, first.view, first.what, batch5._measure(first))  # fmt: skip
    for job in _of("13-category"):
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert slot["period"] == first.labels["period"] and slot["first"] == first.spec
    assert _new(_of("13-category")[0])[-1]["slot"]["category"] == "Shopping"  # her "w 3al shopping adde?"
    for job in _of("13-time-before"):
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert first.template == "B11" and slot["item"] == first.labels["item"]


def test_every_question_asks_about_something_the_user_has():
    for job in JOBS:
        for turn in _new(job):
            slot = turn.get("slot")
            if not slot or slot["kind"] == "again":
                continue
            data = batch5.user_data(job["user"])
            p = talk._period(slot["period"], data.today)
            if "item" in slot:
                assert data.bought(p, slot["item"]), job["job_id"]
            if "shop" in slot:
                assert any(r.shop == slot["shop"] for r in data.receipts_in(p)), job["job_id"]
            if "category" in slot:
                assert slot["category"] in talk._categories(data, p), job["job_id"]
            assert data.receipts_in(p), job["job_id"]
    craving = [_new(j)[-1]["slot"]["item"] for j in _of("3abele-ask")]
    assert craving[0] == "cake"  # her "3abele gateaux, mn wen jebton ekher mara?"
    assert all(batch5.user_data(j["user"]).catalogue.item(i).category in talk.FOOD for j, i in zip(_of("3abele-ask"), craving))


def test_3abele_both_spellings_ana_and_the_languages():
    asks = [line for _, line in _lines("3abele-q")]
    assert all(re.search(r"\b(3abele|aabele) 2a3ref\b", line) for line in asks)
    assert sum("3abele" in line for line in asks) >= 4 and sum("aabele" in line for line in asks) >= 4
    assert sum(line.startswith("ana ") for line in asks) >= 2
    arabizi = [line for job_id, v in VERSIONS.items() if v["language"] == "arabizi" for line in v["lines"]]
    assert sum(bool(re.search(r"(?<!\w)ana(?!\w)", line, re.IGNORECASE)) for line in arabizi) >= 20  # her "ana"
    languages = Counter(v["language"] for v in VERSIONS.values())
    assert languages["english"] >= 25 and languages["mixed"] >= 20


def test_a_lead_in_is_not_topic_fronting():
    for fine in ("khalas ensa, kam marra akhadet Bolt el jem3a li mar2it?", "3abele gateaux, mn wen jebton ekher mara?",
                 "tayeb, w el shaher li ablo?", "ma ba2a fi de3e, farjine aday sarafet 3al djej hal shaher"):
        assert not talk.fronted(fine), fine
    assert talk.fronted("tawouk, mn wen jebto?")
    assert talk.line_problems("arabizi", "tawouk, mn wen jebto?", question=True)


def test_her_review_and_sample():
    text = talk.review(JOBS, VERSIONS)
    assert all(text.count(f"`{j['job_id']}`") == 1 for j in JOBS)
    flagged = sum(not v["confident"] for v in VERSIONS.values())
    assert f"## Flagged ({flagged})" in text and flagged == 18
    assert all(f"`{k}`" in text for k in talk.REPLIES)
    woman = next(j for j in _of("1") if j["gender"] == "woman" and VERSIONS[j["job_id"]]["language"] != "english")
    forms = talk.REPLIES[VERSIONS[woman["job_id"]]["replies"][0]].forms
    assert forms.woman != forms.man
    entry = next(line for line in text.splitlines() if line.startswith(f"- `{woman['job_id']}`"))
    assert forms.woman.removeprefix("REPLY: ") in entry and forms.man.removeprefix("REPLY: ") not in entry  # her form
    sample = talk.sample30(JOBS, VERSIONS)
    assert sample == talk.sample30(JOBS, VERSIONS)
    picked = re.findall(r"^- `([^`]+)` (.*) — ", sample, re.MULTILINE)
    assert len(picked) == 30 and len(set(picked)) == 30
    for job_id, line in picked:
        v = VERSIONS[job_id]
        assert v["language"] != "english" and v["confident"] and v["from"][v["lines"].index(line)] is None
    assert "Would someone actually type this?" in sample


def test_her_top_questions_word_for_word_with_their_slots():
    top = [j for j in JOBS if j["situation"].startswith("top-")]
    assert [(j["situation"], j["split"], _new(j)[0]["slot"]["period"]) for j in top] == list(talk.TOP)
    assert all(_new(j)[0]["slot"]["kind"] == j["situation"].replace("-", " ") for j in top)
    assert JOBS[216: 216 + len(top)] == top  # after the first 216 jobs, before the extra ones (no id moved)
    lines = [line for j in top for line in VERSIONS[j["job_id"]]["lines"]]
    for her in talk.HER_TOP:  # each slash form its own line
        forms = [her.replace("fi/mene", f) for f in ("fi", "mene")] if "fi/mene" in her else [her]
        assert all(f in lines for f in forms), her
    assert sum(1 for j in top for s in VERSIONS[j["job_id"]]["from"] if s) == 10
    for job in top:  # a top one exists: more than one month / day / category in the period
        data = batch5.user_data(job["user"])
        p = talk._period(_new(job)[0]["slot"]["period"], data.today)
        spread = {"top-month": talk._months_with_receipts(data, p), "top-day": len({r.day for r in data.receipts_in(p)}),
                  "top-category": len(talk._categories(data, p))}[job["situation"]]  # fmt: skip
        assert spread > 1, job["job_id"]
    assert Counter(VERSIONS[j["job_id"]]["language"] for j in top)["english"] >= 6


def test_after_a_price_both_her_replies_a_stable_pick_after_a_total_only_eh_ktir():
    after_price = [(k, v["replies"][0]) for k, v in VERSIONS.items() if v["replies"] and v["replies"][0] in (
        "react-annoyed", "react-pricey") and not talk._is_total(BY_ID[k]["turns"][0])]  # fmt: skip
    assert after_price and all(key == talk.after_price(k) for k, key in after_price)
    assert {key for _, key in after_price} == {"react-annoyed", "react-pricey"}  # both are used
    assert talk.REPLIES["react-pricey"].forms.man == "REPLY: Eh, ktir ghale!"
    total = next(j["job_id"] for j in _of("12-react") if talk._is_total(j["turns"][0]))
    bad = json.loads(json.dumps(VERSIONS))
    bad[total]["replies"][0] = "react-pricey"
    with pytest.raises(talk.TalkError, match="only"):
        talk.check_versions(JOBS, bad)
    k, key = after_price[0]
    bad = json.loads(json.dumps(VERSIONS))
    bad[k]["replies"][0] = "react-pricey" if key == "react-annoyed" else "react-annoyed"
    with pytest.raises(talk.TalkError, match="stable pick"):
        talk.check_versions(JOBS, bad)


def test_her_review_of_the_replies_is_done_silence_approves_and_her_edits_are_in():
    for key, r in talk.REPLIES.items():  # every reply of mine approved, but mind-3's man's form (mine, from her "mashak")
        expected = ("man", "woman", "not_given")
        assert r.hers or r.approved == expected, key
    text = talk.review(JOBS, VERSIONS)
    rows = [line for line in text.splitlines() if line.startswith("| ")]
    drafts = [row for row in rows if row.startswith("| ⚠") and any(f"`{k}`" in row for k in talk.REPLIES)]
    assert drafts == [next(r for r in rows if f"`{k}`" in r) for k in talk.REPLIES if k in talk.UNREVIEWED]
    edits = {"casual-1": ("el wad3 ktir bu ta3ib", "el wad3 ktir met3ib", "el wad3 ktir b ta3ib"),
             "life-wedding": ("3a2belak!", "3a2belik!", None), "life-tired": ("Rte7 shwe", "Rte7e shwe", "Allah ya3te el 3afye"),
             "life-sick": ("Salemtak!", "Salemtik!", None), "crave-1": ("sa7tein salaf", "sahtein salaf", "sahtein"),
             "crave-3": ("Ghanej 7alak", "Ghanke 7alik", "go for it"), "crave-4": ("Dale3 7alak", "Dal3e 7alik", "go for it"),
             "advice-smoke": ("hayda shi", "hayda shi", None), "vow": (None, None, "menshuf"),
             "life-trip": (None, None, "raw7a w raj3a"), "mind-3": (None, "mashak", "mashak")}  # fmt: skip
    for key, parts in edits.items():
        forms = talk.REPLIES[key].forms
        for part, form in zip(parts, (forms.man, forms.woman, forms.not_given)):
            assert part is None or part in form, (key, part)
    assert not any(talk._words(f, ("t3ib",)) for r in talk.REPLIES.values() for f in (r.forms.man, r.forms.woman,
                                                                                      r.forms.not_given))  # her "met3ib" stays
    lines = {line for _, line in _lines()}
    for her in ("leh tar el ma3ash bser3a ekher shaher? 3a shu sarafet aktar shi?",
                "bas 3abele 2a3ref aday sarafet 3al lambet hal shaher", "ana aabele 2a3ref aday sarafet 3al khyar",
                "aabele 2a3ref kam marra rehet 3a Boucherie Kassab"):
        assert her in lines


def test_no_line_says_3a_shu_ra7_without_masroufe_and_none_leaks_into_the_ft5_tests():
    lines = [line for _, line in _lines()]
    assert not [line for line in lines if re.search(r"(?<!\w)(3a|aa) shu ra7(?! aktar shi masroufe)", line)]
    tests = question_texts()
    assert len(tests) > 100 and leaks(tests, lines) == []


def test_her_approved_top_versions_are_marked_approved_not_hers_and_not_sampled():
    top = [j["job_id"] for j in JOBS if j["situation"].startswith("top-")]
    mine = [k for k in top if not any(VERSIONS[k]["from"])]
    assert len(mine) == 15 and all(VERSIONS[k].get("approved") == "2026-11-24" for k in mine)
    assert not any(VERSIONS[k].get("approved") for k in VERSIONS if k not in mine)  # hers are hers, not "approved"
    text = talk.review(JOBS, VERSIONS)
    for k in mine:
        entry = next(line for line in text.splitlines() if line.startswith(f"- `{k}`"))
        assert "(approved by you on 2026-11-24)" in entry and "(yours" not in entry.split("**")[0]
    assert not any(f"`{k}`" in talk.sample30(JOBS, VERSIONS) for k in mine)
    top_jobs = [BY_ID[k] for k in top]  # the pool itself: only her lines and approved ones there, so nothing to sample
    assert "- `" not in talk.sample30(top_jobs, {k: VERSIONS[k] for k in top})


def test_her_3anjad_in_reactions_to_a_number_and_complaints_both_spellings():
    found = [(k, v) for k, v in VERSIONS.items() if v["replies"] and re.search(r"(?i)\b(3|a)anjad\b", v["lines"][0])]
    spellings = Counter("3anjad" if "3anjad" in v["lines"][0].lower() else "aanjad" for _, v in found)
    assert spellings["3anjad"] >= 3 and spellings["aanjad"] >= 3 and abs(spellings["3anjad"] - spellings["aanjad"]) <= 1
    hers = [n for n in talk.HER_NOTES if "anjad" in n.lower()]
    assert sorted(v["lines"][0] for _, v in found if v["from"][0]) == sorted(hers)  # each of her uses, once
    for k, v in found:
        if v["from"][0]:
            assert v["from"][0] == v["lines"][0] and v["confident"], k  # hers: "(your note)"
        else:
            assert not v["confident"], k  # my combinations: drafts
        first = BY_ID[k]["turns"][0]
        if BY_ID[k]["situation"] == "1":
            assert first["who"] == "new", k  # a complaint
            continue
        assert first["who"] == "stored" and first["reply"].startswith("SELECT"), k  # a reaction to a number
        if talk._is_total(first):
            assert v["replies"][0] == "react-annoyed", k
    reactions = [k for k, _ in found if BY_ID[k]["situation"] != "1"]
    assert {talk._is_total(BY_ID[k]["turns"][0]) for k in reactions} == {True, False}  # after a total and a price



def test_ma_betzakkar_only_when_nothing_earlier_says_it_and_btetzakar_with_a_receipts_question_is_sql():
    assert talk.REPLIES["memory"].hers and talk.REPLIES["memory"].forms.man == (
        "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflak fawatirak.")  # fmt: skip
    for k, v in VERSIONS.items():
        job = BY_ID[k]
        if "memory" in v["replies"]:  # never after a chat: nothing earlier, so X is never said before
            assert job["situation"] == "memory" and len(job["turns"]) == 1 and len(v["lines"]) == 1, k
        if job["situation"] == "memory-said":  # X said earlier in the same chat: not "ma betzakkar"
            earlier = " ".join(v["lines"][:-1]).lower()
            assert v["x"].lower() in earlier and v["x"].lower() in v["lines"][-1].lower(), k
            assert v["replies"][-1] == "memory-said" != "memory", k
        if job["situation"] == "memory-sql":
            assert re.search(r"(?i)btetzak|bteztak|remember", v["lines"][0]) and _new(job)[0]["kind"] == "sql", k
            assert _new(job)[0]["slot"]["kind"], k
    said = next(k for k, v in VERSIONS.items() if BY_ID[k]["situation"] == "memory-said")
    bad = json.loads(json.dumps(VERSIONS))
    bad[said]["replies"][-1] = "memory"
    with pytest.raises(talk.TalkError, match="betzakkar"):
        talk.check_versions(JOBS, bad)
    assert talk.memory_problems(BY_ID[said], {**VERSIONS[said], "replies": [None, "memory"]})
    assert sum(1 for j in JOBS if j["situation"].startswith("memory")) >= 38
    shops = [_new(j)[0]["slot"] for j in _of("memory-sql")]
    assert {"kind": "money shop", "shop": "Spinneys", "period": "last_month"} in shops
    assert {"kind": "last time item", "item": "laban", "period": "none"} in shops


def test_her_can_lines_word_for_word_with_what_fatourati_does():
    lines = {line for _, line in _lines()}
    for her in talk.HER_NEW:
        if " X" in her:
            continue
        slash = re.search(r"(\w+)/(\w+)", her)  # "3am tkhabes/tkhabis, ...": each form its own line
        forms = [her[: slash.start()] + w + her[slash.end():] for w in slash.groups()] if slash else [her]
        assert all(f in lines for f in forms), (her, forms)
    kinds = {"can-total": "money total", "can-receipts": "receipts list", "can-year-ago": "money total"}
    for situation, kind in kinds.items():
        assert all(_new(j)[0]["slot"]["kind"] == kind for j in _of(situation)), situation
    assert all(_new(j)[0]["slot"]["period"] == "this_month_last_year" for j in _of("can-year-ago"))
    for job in _of("can-per-month"):
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert first.labels["period"] in talk.MULTI_MONTH and slot["kind"] == "again per month"
        assert (slot["first"], slot["what"], slot["period"]) == (first.spec, first.what, first.labels["period"])
    for job in _of("can-explain"):
        first, slot = job["turns"][0], _new(job)[-1]["slot"]
        assert talk._is_total(first) and slot == {"kind": "categories", "period": STORED[first["spec"]].labels["period"],
                                                  "first": first["spec"]}  # fmt: skip
    backs = {"can-per-month-alone": "months", "can-compare": "months", "can-explain-alone": "which-number",
             "can-find": "which-receipt", "can-find-date": "find-date", "simpler": "what-exactly"}
    for situation, key in backs.items():
        for job in _of(situation):
            turn = _new(job)[-1]
            assert turn["kind"] == "clarify" and turn["forms"] == key and turn["reply"] == talk.CLARIFIES[key].forms.man
    assert talk.CLARIFIES["months"].forms.man == "CLARIFY: azdak ayya ashhor bel zabt?"
    assert talk.CLARIFIES["find-date"].forms.man == "CLARIFY: Eh akid! Shu btetzakar 3anha, el ma7al aw shu jebt?"
    text = talk.review(JOBS, VERSIONS)
    for key, draft in (("which-number", False), ("which-receipt", False), ("find-date", False)):  # all approved
        assert next(r for r in text.splitlines() if r.startswith("| ") and f"`{key}`" in r).startswith("| ⚠") == draft
    replies = [f for r in talk.REPLIES.values() for f in (r.forms.man, r.forms.woman, r.forms.not_given)]
    assert not any(re.search(r"7kit(le|ile|ele)\b", f) for f in replies)  # her ruling: not in replies
    for job in _of("simpler"):  # after an answer, as the stored "ma fhemet" lines
        assert job["turns"][0]["who"] == "stored" and job["turns"][0]["reply"].startswith("SELECT")
    everything = [*lines, *(f for r in talk.REPLIES.values() for f in (r.forms.man, r.forms.woman, r.forms.not_given)),
                  *(f for b in talk.CLARIFIES.values() for f in (b.forms.man, b.forms.woman, b.forms.not_given))]
    assert not any("abssat" in x.lower() for x in everything)  # her "absat"


def test_a_question_back_in_the_wrong_gender_is_refused(monkeypatch):
    bad = talk.Back(Forms("CLARIFY: aya ra2em azdik?", "CLARIFY: aya ra2em azdak?", "CLARIFY: aya ra2em azdak?"),
                    "CLARIFY: Which number?", "draft")  # fmt: skip
    monkeypatch.setattr(talk, "CLARIFIES", {**talk.CLARIFIES, "which-number": bad})
    with pytest.raises(talk.TalkError, match="form"):
        talk.check_versions(JOBS, VERSIONS)



def test_her_tkhabes_lines_with_what_fatourati_does():
    for job in _of("khabes-month"):  # after an answer for last month: the same question for this month
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert first.labels["period"] == "last_month" and slot["kind"] == "again" and slot["period"] == "this_month"
        assert (slot["first"], slot["what"]) == (first.spec, first.what)
    for job in _of("khabes-total"):  # after a total: the receipts behind it, same filters and period
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert first.view == "receipts" and batch5._measure(first) == "money" and slot["kind"] == "receipts behind"
        assert (slot["first"], slot["what"], slot["period"]) == (first.spec, first.what, first.labels["period"])
    for job in _of("khabes-per-month"):
        first, slot = STORED[job["turns"][0]["spec"]], _new(job)[-1]["slot"]
        assert first.labels["period"] in talk.MULTI_MONTH and slot["kind"] == "again per month"
    for job in _of("khabes-not-that"):
        assert job["turns"][0]["who"] == "stored" and _new(job)[-1]["forms"] == "what-exactly"
    assert talk.CLARIFIES["what-exactly"].forms == Forms("CLARIFY: shu baddak ta3ref bel zabt?",
                                                         "CLARIFY: shu baddik ta3rfe bel zabt?",
                                                         "CLARIFY: shu el ma2soud bel zabt?")  # fmt: skip
    for situation, key in (("khabes-spent", "khabas-spent"), ("khabes-akel", "khabas-akel")):
        assert all(VERSIONS[j["job_id"]]["replies"] == [key] and len(j["turns"]) == 1 for j in _of(situation))
        assert talk.REPLIES[key].hers and talk.REPLIES[key].forms.not_given == "REPLY: Ma3ley!"
    for job in _of("khabes-akel-eh"):  # "eh" to her offer: akel is either, so ask which; only after an offer
        v = VERSIONS[job["job_id"]]
        assert job["gender"] != "not given" and v["replies"] == ["khabas-akel", None]
        assert v["lines"][0] == "3am khabis ktir bl akel." and _new(job)[-1]["forms"] == "akel"
    assert len([j for j in JOBS if j["situation"].startswith("khabes")]) == 29


def test_eh_to_her_akel_offer_only_for_a_user_who_was_offered():
    import random

    no_gender = next(u for u in batch5.TRAIN if gender_of(u).value == "not given")
    man = next(u for u in batch5.TRAIN if gender_of(u).value == "man")
    for number, offered in ((no_gender, False), (man, True)):
        turns = talk._extra_turns("khabes-akel-eh", batch5.user_data(number), [], set(), random.Random(0), None, None,
                                  None, number)  # fmt: skip
        assert (turns is not None) == offered, number
