"""Fine-tune 6, batch 5 (research/dataset/ft6_ra2em.py): "hayda el ra2em" follow-ups and receipt counts.

The draft checks read raw/ft6/batch5 (drafts.txt, and jobs.jsonl from --prepare); they are skipped when the raw folder
is not there (it is git-ignored).
"""

import re
from collections import Counter

import pytest

from app.domain.assistant import answer
from app.domain.assistant.errors import UnusableReply

from research.dataset import ft6_chats as c
from research.dataset import ft6_ra2em as r
from research.dataset import ft6_words as w

HAVE_DRAFTS = r.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/batch5/drafts.txt here")
CHATS = r.read_drafts() if HAVE_DRAFTS else []
HAVE_JOBS = r.JOBS_FILE.exists()
needs_jobs = pytest.mark.skipif(not (HAVE_DRAFTS and HAVE_JOBS), reason="no raw/ft6/batch5/jobs.jsonl here")
JOBS = {j["id"]: j for j in c.read_jobs(r.JOBS_FILE)} if HAVE_JOBS else {}
HERS = {1: "Hal ra2em houwe kel masroufe hal shaher?", 2: "Hayda el ra2em la hal shaher aw lal shaher el madi?",
        3: "Hayda el ra2em ma3 el tax aw bala?", 4: "Hayda el ra2em abel el discount aw ba3do?",
        5: "Men wen eja hal ra2em? Farjine el tafasil.", 6: "3anjad hal raem mazbout? 7assayto ktir."}  # fmt: skip
BEHIND = {"shop": "receiptlist", "total": "receiptlist", "item": "listitems", "cat": "listcat"}


def kind(chat) -> int:
    return int(chat.id[1])


def ra2em():
    return [chat for chat in CHATS if chat.part == "ra2em"]


def counts():
    return [chat for chat in CHATS if chat.part == "count"]


def parts(turn):
    return c.gold_parts(turn.gold)


@needs_drafts
def test_each_part_and_kind_has_the_lines_asked_for():
    assert Counter(chat.part for chat in CHATS)["ra2em"] >= r.WANTED["ra2em"]
    assert Counter(chat.part for chat in CHATS)["count"] >= r.WANTED["count"]
    assert all(n >= 9 for n in Counter(kind(chat) for chat in ra2em()).values())
    assert set(Counter(kind(chat) for chat in ra2em())) == set(HERS)


@needs_drafts
def test_her_six_lines_are_there_word_for_word_as_the_last_turn_of_their_kind():
    for number, line in HERS.items():
        assert [chat for chat in ra2em() if chat.final.question == line and kind(chat) == number], line


@needs_drafts
def test_users_splits_and_languages():
    assert not [chat.id for chat in CHATS if chat.user >= 900]
    assert {chat.split for chat in CHATS if chat.user in w.VALIDATION} == {"validation"}
    assert 0.05 <= sum(chat.split == "validation" for chat in CHATS) / len(CHATS) <= 0.25
    languages = Counter(chat.language for chat in CHATS)
    assert languages["ar"] / len(CHATS) >= 0.5 and languages["en"] >= 8 and languages["mix"] >= 3


@needs_drafts
def test_a_ra2em_chat_has_one_spending_question_before_it():
    for chat in ra2em():
        (first,) = chat.earlier
        assert first.form == "SQL" and parts(first)[0] in BEHIND, chat.id


@needs_drafts
def test_is_that_all_my_spending_is_all_spending_in_the_earlier_period():
    for chat in (chat for chat in ra2em() if kind(chat) == 1):
        first = parts(chat.earlier[0])
        assert first[0] != "total" and first[1:3] != ("", "none"), chat.id  # a partial total before
        assert parts(chat.final)[:2] == ("total", "") and parts(chat.final)[2] == first[2], chat.id


@needs_drafts
def test_the_period_reply_names_the_earlier_querys_period():
    for chat in (chat for chat in ra2em() if kind(chat) == 2):
        period = parts(chat.earlier[0])[2]
        allowed = {f"REPLY: {x.split(': ', 1)[1]}" for x in r.PERIOD_REPLIES[period]} | {r.PERIOD_REPLIES_ENGLISH[period]}
        assert c.build_gold(chat.final, chat.user) in allowed, chat.id
        english = chat.language == "en"
        assert (c.build_gold(chat.final, chat.user) == r.PERIOD_REPLIES_ENGLISH[period]) == english, chat.id


@needs_drafts
def test_tax_and_discount_get_their_replies_in_the_questions_language():
    for chat in ra2em():
        if kind(chat) not in (3, 4):
            continue
        gold = c.app_reply(c.drafted(chat.final))
        if kind(chat) == 3:
            expected = {r.TAX_REPLY_ENGLISH} if chat.language == "en" else set(r.TAX_REPLIES)
        else:
            expected = {r.DISCOUNT_REPLY_ENGLISH} if chat.language == "en" else {
                c.app_reply(x) for x in r.DISCOUNT_REPLIES}
        assert gold in expected, chat.id


@needs_drafts
def test_no_reply_states_a_number():
    for chat in CHATS:
        if chat.form == "REPLY":
            assert not answer.numbers_in(c.build_gold(chat.final, chat.user)), chat.id  # as the app reads numbers


@needs_drafts
def test_where_did_it_come_from_lists_what_is_behind_the_number_with_its_filters():
    for chat in ra2em():
        if kind(chat) not in (5, 6):
            continue
        first, final = parts(chat.earlier[0]), parts(chat.final)
        assert final[0] == BEHIND[first[0]], chat.id
        assert final[2] == first[2], chat.id  # the same period
        assert final[1] == first[1], chat.id  # the same shop, item or category (none for all spending)


@needs_drafts
def test_receipt_counts_and_lists():
    lines = counts()
    assert all(not chat.earlier for chat in lines)
    for chat in lines:
        listed = bool(re.search(r"3edele|list|show|farjine|2ele aan|hene el fwatir", chat.final.question))
        assert parts(chat.final)[0] == ("receiptlist" if listed else "receipts"), chat.id
    periods = [parts(chat.final)[2] for chat in lines]
    assert sum(p != "none" for p in periods) / len(periods) >= 0.6 and periods.count("none") >= 3
    asked = " ".join(chat.final.question for chat in lines)
    for spelling in ("sar 3ande", "sar eende", "sar aande", "yali 3ande", "yali eendi"):
        assert asked.count(spelling) >= 2, spelling


@needs_drafts
def test_the_variant_words_vary_and_single_letters_are_at_least_as_common_as_double():
    found = c.variant_counts(CHATS, r.VARIANTS)
    for group in ("number", "this / that"):
        assert all(n >= 5 for n in found[group].values()), (group, found[group])
    assert found["week"]["jemaa"] >= 3 and found["week"]["jem3a"] >= 3
    words = Counter(x for chat in CHATS if chat.language != "en" for t in chat.turns  # Arabizi spellings, not "too"
                    for x in re.findall(r"[a-z0-9]+", t.question.lower()) if x not in ("too", "all", "seems"))
    for word, n in words.items():
        single = re.sub(r"([a-z])\1", r"\1", word)
        if single != word and single in words:
            assert words[single] >= n, word


@needs_drafts
def test_no_copy_no_leak_no_wording_problem_and_no_wrong_ask_me():
    assert c.test_copies(c.all_questions(CHATS)) == {}
    assert w.copies([chat.final.question for chat in CHATS]) == {}
    assert {chat.id: p for chat in CHATS if (p := c.wording_problems(chat))} == {}
    asked = " ".join(t.question.lower() for chat in CHATS for t in chat.turns)
    assert "is2alne" not in asked and "es2alne" not in asked


@needs_jobs
def test_every_turn_went_through_the_app_at_once_with_full_history():
    assert set(JOBS) == {chat.id for chat in CHATS}
    for chat in CHATS:
        job = JOBS[chat.id]
        assert job["passed"] and [t["question"] for t in job["turns"]] == [t.question for t in chat.turns], chat.id
        for n, entry in enumerate(job["turns"]):
            assert entry["outcome"]["attempts"] == 1 and entry["outcome"]["history"] == n, (chat.id, n)
            if entry["outcome"]["form"] == "SQL":
                assert entry["outcome"]["rows"] > 0, (chat.id, n)
            if entry["outcome"]["form"] == "REPLY":
                assert f"REPLY: {entry['outcome']['text']}" == c.app_reply(c.drafted(chat.turns[n])), (chat.id, n)


def test_the_discount_reply_is_in_the_users_form_and_neutral_for_the_app():
    turn = c.Turn("Hayda el ra2em abel el discount aw ba3do?", "reply;Ba3d el discount: hayda li dafa3et 3al fatoura.")
    assert c.build_gold(turn, 12) == "REPLY: Ba3d el discount: hayda li dafa3et 3al fatoura."
    assert c.build_gold(turn, 14) == "REPLY: Ba3d el discount: hayda li dafa3te 3al fatoura."
    assert c.build_gold(turn, 16) == c.app_reply(c.drafted(turn)) == "REPLY: Ba3d el discount: hayda li ndafa3 3al fatoura."


def test_the_lists_behind_a_number_have_the_shapes_taught():
    data = w.user_data(37)
    p = w.PERIODS["tm"]
    assert c.BUILDERS["receiptlist"]("Wooden Bakery", p, "", data) == (
        f"SELECT receipt_date, vendor, currency, total FROM receipts WHERE vendor = 'Wooden Bakery' AND {p} "
        "ORDER BY receipt_date")
    assert c.BUILDERS["receiptlist"]("", "", "", data) == (
        "SELECT receipt_date, vendor, currency, total FROM receipts ORDER BY receipt_date")
    assert c.BUILDERS["listcat"]("Dining", p, "", data) == (
        f"SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE category = 'Dining' AND {p} "
        "ORDER BY receipt_date")


def test_the_app_sends_back_a_reply_with_a_date_the_question_does_not_have():
    """Why the period reply names the period in words: digits in a REPLY are refused by the app's own check."""
    with pytest.raises(UnusableReply):
        answer.check_numbers("hayda la hal shaher, mn 1 la 26 teshreen el tene",
                             answer.numbers_in("Hayda el ra2em la hal shaher aw lal shaher el madi?"), "the question")
    answer.check_numbers("Hayda la hal shaher, mn awalo la lyom.", [], "the question")


def test_a_count_line_may_have_no_earlier_turn_but_a_ra2em_chat_must(tmp_path):
    path = tmp_path / "drafts.txt"
    path.write_text("@ n1 | count | 12 | ar\n= kam fetoura sar 3ande hal shaher? | receipts;;tm\n", encoding="utf-8")
    assert len(r.read_drafts(path)) == 1
    path.write_text("@ k1 | ra2em | 12 | ar\n= heda el raem mazbout? | receiptlist;;tm\n", encoding="utf-8")
    with pytest.raises(c.DraftError):
        r.read_drafts(path)


@needs_drafts
def test_tax_and_discount_are_also_queries_so_neither_word_is_mostly_replies():
    contrast = [chat for chat in CHATS if chat.part == "contrast"]
    assert contrast and all(parts(chat.final)[:2] == ("cat", "Tax, discounts & rounding") for chat in contrast)
    for word in ("tax", "discount"):
        forms = Counter(chat.form for chat in CHATS if word in chat.final.question.lower())
        assert max(forms.values()) / sum(forms.values()) <= w.SKEW, (word, forms)


def test_her_felt_it_forms_follow_the_users_gender():
    def problems(user, question):
        return c.wording_problems(c.Chat("g", "ra2em", user, "ar", (c.Turn("x", "total;;tm"), c.Turn(question, "total;;tm"))))

    assert problems(14, "hal raem mazbout? heseto ktir") == []  # a woman
    assert problems(12, "hal raem mazbout? 7eso ktir") == []  # a man
    assert problems(12, "hal raem mazbout? heseto ktir") and problems(14, "hal raem mazbout? 7eso ktir")
    assert problems(16, "hal raem mazbout? heso ktir")  # gender not given: neither
    assert problems(16, "hal raem mazbout? hasayto ktir") == []  # for anyone


@needs_drafts
def test_her_felt_it_forms_are_spread():
    asked = Counter(x for chat in CHATS for x in re.findall(r"[a-z0-9]+", chat.final.question.lower()))
    for form in ("7assayto", "hassayto", "7asayto", "hasayto", "heseto", "7eseto", "7eso", "heso"):
        assert asked[form] >= 1, form
    assert asked["7asayto"] + asked["hasayto"] >= asked["7assayto"] + asked["hassayto"]


@needs_drafts
def test_no_reply_text_is_in_train_more_than_twice():
    golds = Counter(c.build_gold(chat.final, chat.user) for chat in CHATS
                    if chat.form == "REPLY" and chat.split == "train")  # fmt: skip
    assert {g: n for g, n in golds.items() if n > 2} == {}


@needs_drafts
def test_tax_and_discount_replies_follow_only_a_receipt_total():
    """A category or item total holds no tax or discount (category_spending keeps them in their own category), so
    "with tax / after the discount" is true only after a shop total or the whole total (outside review, 2026-11-28)."""
    for chat in ra2em():
        if kind(chat) in (3, 4):
            assert parts(chat.earlier[0])[0] in ("shop", "total"), chat.id
