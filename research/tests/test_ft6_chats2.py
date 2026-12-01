"""Fine-tune 6, batch 6 (research/dataset/ft6_chats2.py): "ma fhemet" after a question back, and English refused
follow-ups. The draft checks read raw/ft6/batch6 and are skipped when it is not there (it is git-ignored)."""

import re
from collections import Counter

import pytest

from app.domain.assistant import follow_ups
from app.domain.assistant.checks import is_arabizi

from research.dataset import ft6_chats as c
from research.dataset import ft6_chats2 as r
from research.dataset import ft6_words as w
from research.dataset import genders

HAVE_DRAFTS = r.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch6/drafts.txt here")
CHATS = r.chats() if HAVE_DRAFTS else []
HAVE_JOBS = r.JOBS_FILE.exists()
needs_jobs = pytest.mark.skipif(not (HAVE_DRAFTS and HAVE_JOBS), reason="no raw/ft6/batch6/jobs.jsonl here")
JOBS = {j["id"]: j for j in c.read_jobs(r.JOBS_FILE)} if HAVE_JOBS else {}
HER_BACKS = [f.man for f in (*genders.FORMS, *genders.PERIOD_QUESTIONS, genders.AKEL, genders.TESHREEN)]


def part(name):
    return [chat for chat in CHATS if chat.part == name]


def any_period(chat) -> bool:
    return chat.final.question.startswith(r.ANY_PERIOD)


def asked_back():
    return [chat for chat in part("explain") if not any_period(chat)]


def her_back(text: str) -> bool:
    pharmacies = re.escape(genders.PHARMACIES.man).replace(r"\{x\}", ".+").replace(r"\{y\}", ".+")
    return text in HER_BACKS or re.fullmatch(pharmacies, text) is not None


@needs_drafts
def test_each_part_has_the_chats_asked_for_on_batch_1_to_4_users():
    counted = Counter(chat.part for chat in CHATS)
    assert all(counted[p] >= n for p, n in r.WANTED.items())
    assert not [chat.id for chat in CHATS if chat.user >= 900]
    assert {chat.split for chat in CHATS if chat.user in w.VALIDATION} == {"validation"}
    assert 0.05 <= sum(chat.split == "validation" for chat in CHATS) / len(CHATS) <= 0.25


@needs_drafts
def test_ma_fhemet_follows_one_of_her_questions_back():
    for chat in part("explain"):
        (first,) = chat.earlier
        assert first.form == "CLARIFY" and her_back(c.drafted(first)), chat.id
        said = chat.final.question
        assert (follow_ups.is_explain_again(said) or said.startswith(r.HER_TURNS)
                or said.lower() == first.question.lower()), chat.id  # her list: e01, round 1
        assert not c._app_takes_it(chat.earlier, chat.final.question), chat.id  # it reaches the model


@needs_drafts
def test_it_does_not_matter_is_answered_over_all_receipts_never_a_third_question_back():
    chats = [chat for chat in part("explain") if any_period(chat)]
    assert len(chats) >= 6
    for chat in chats:  # her option b (2026-11-27)
        assert chat.final.form == "SQL" and c.gold_parts(chat.final.gold)[2] == "none", chat.id


def test_the_gold_is_the_same_question_asked_more_simply_never_the_first_one_again():
    simpler = {f.man for f in r.SIMPLER} | set(r.SAME)
    for chat in asked_back():
        gold = c.drafted(chat.final)
        assert chat.final.form == "CLARIFY", chat.id
        assert gold != c.drafted(chat.earlier[0]) and c.build_gold(chat.final, chat.user) != c.build_gold(
            chat.earlier[0], chat.user), chat.id
        pattern = "|".join(re.escape(s).replace(r"\{x\}", r"\w+").replace(r"\{y\}", r"\w+") for s in simpler)
        assert re.fullmatch(pattern, gold), chat.id


@needs_drafts
def test_a_question_back_is_in_the_users_own_gender_form():
    from research.dataset.users import gender_of

    for chat in part("explain"):
        for turn in chat.turns:
            if turn.form != "CLARIFY":
                continue
            text = c.build_gold(turn, chat.user)
            gender = gender_of(chat.user).value
            assert not (gender != "man" and re.search(r"\b(azdak|baddak|2asdak|7abeb)\b", text)), (chat.id, text)
            assert not (gender != "woman" and re.search(r"\b(azdik|baddik|2asdik|7abe)\b", text)), (chat.id, text)


@needs_drafts
def test_a_pharmacy_question_back_names_both_pharmacies():
    for chat in part("explain"):
        if "saydaliye" in chat.earlier[0].question:
            final = c.drafted(chat.final)
            assert "Mazloum" in final and "Nassar" in final, chat.id


@needs_drafts
def test_english_refused_follow_ups_after_an_english_question():
    for chat in part("refused"):
        assert chat.language == "en" and chat.form == "UNSUPPORTED", chat.id
        assert chat.earlier[-1].form == "SQL" and not is_arabizi(chat.earlier[-1].question), chat.id
        assert len(chat.final.question.split()) <= 5, chat.id
    words = Counter(v for chat in part("refused") for v in r.VARIANTS["refused"] if v in chat.final.question)
    assert len(words) >= 10


@needs_drafts
def test_no_copy_no_leak_no_wording_problem_and_no_reply_more_than_twice_in_train():
    assert c.test_copies(c.all_questions(CHATS)) == {}
    assert w.copies([chat.final.question for chat in CHATS]) == {}
    found = {chat.id: c.wording_problems(chat) for chat in CHATS}
    assert {i: p for i, p in found.items() if p} == {}
    golds = Counter(c.build_gold(chat.final, chat.user) for chat in asked_back() if chat.split == "train")
    assert {g: n for g, n in golds.items() if n > 2} == {}


@needs_jobs
def test_every_turn_went_through_the_app_at_once_with_full_history():
    assert set(JOBS) == {chat.id for chat in CHATS}
    for chat in CHATS:
        job = JOBS[chat.id]
        assert job["passed"], chat.id
        for n, entry in enumerate(job["turns"]):
            assert entry["outcome"]["attempts"] == 1 and entry["outcome"]["history"] == n, (chat.id, n)
        if chat in asked_back():
            assert f"CLARIFY: {job['turns'][-1]['outcome']['text']}" == c.app_reply(c.drafted(chat.final)), chat.id


def test_the_app_explains_again_only_right_after_an_answer():
    sql, back = c.Turn("aday sarafet hal shaher?", "total;;tm"), c.Turn("aday sarafet?", "clarify;azdak mn emta la emta?")
    assert c._app_takes_it((sql,), "ma fhemet")
    assert not c._app_takes_it((back,), "ma fhemet") and not c._app_takes_it((), "ma fhemet")
    assert c._app_takes_it((sql, back), "w ghayro?") and not c._app_takes_it((back,), "w ghayro?")


def test_a_pharmacy_simpler_form_is_registered_in_each_gender():
    chat = c.Chat("z", "explain", 14, "ar", (c.Turn("q", "clarify;azdak Pharmacie Mazloum aw Pharmacie Nassar?"),
                                            c.Turn("ma fhemet 3alayk", "clarify;ya3ne aya wa7de azdak: Mazloum wala Nassar?")))
    r._register_simpler([chat])
    assert c.build_gold(chat.final, 14) == "CLARIFY: ya3ne aya wa7de azdik: Mazloum wala Nassar?"
    assert c.build_gold(chat.final, 16) == c.app_reply(c.drafted(chat.final)) == "CLARIFY: ya3ne aya wa7de: Mazloum wala Nassar?"


def test_aya_aan_is_never_written_in_a_question_or_a_reply():
    chat = c.Chat("z", "explain", 12, "ar", (c.Turn("aday sarafet hal fatra?", "clarify;azdak mn emta la emta?"),
                                            c.Turn("ma fhemet", "clarify;ya3ne aya aan fatra badak ta3eref?")))
    assert any("aya aan" in x for x in c.wording_problems(chat))
