"""Fine-tune 6 small talk (research/dataset/ft6_talk.py): chains that never repeat a reply, the right reaction, and
no "you" form for users whose gender is not given.

The draft checks read raw/ft6/talk (drafts.txt, and jobs.jsonl from --prepare, which ran every turn of every chat
through the app); they are skipped when the raw folder is not there (it is git-ignored).
"""

import json
import re
from collections import Counter

import pytest

from app.domain.assistant import follow_ups
from app.domain.assistant.prompt import Gender, Exchange

from research.dataset import ft6_talk as t
from research.dataset import ft6_words as w
from research.dataset import genders

HAVE_DRAFTS = t.DRAFTS.exists()
needs_drafts = pytest.mark.skipif(not HAVE_DRAFTS, reason="no raw/ft6/talk/drafts.txt here")
CHATS = t.read_drafts() if HAVE_DRAFTS else []
HAVE_JOBS = t.JOBS_FILE.exists()
needs_jobs = pytest.mark.skipif(not (HAVE_DRAFTS and HAVE_JOBS), reason="no raw/ft6/talk/jobs.jsonl here")
JOBS = t.read_jobs() if HAVE_JOBS else []
TEST_USERS = range(900, 1000)
SING = re.compile(r"\b(ghann\w*|ghanni|tghanne|sing\w*|song)\b", re.IGNORECASE)
DANCE = re.compile(r"\b(\w*r2os\w*|dance)\b", re.IGNORECASE)


def in_part(part):
    return [chat for chat in CHATS if chat.part == part]


# --- the replies ---


def test_every_reply_passes_its_checks():
    assert [p for key, reply in t.REPLIES.items() for p in t.reply_problems(key, reply)] == []


def test_her_approved_replies_are_her_texts():
    assert t.REPLIES["F7"].forms == genders.SMALLTALK[7]
    assert t.REPLIES["I:life-tired"].forms == genders.TALK["life-tired"]
    assert t.REPLIES["F9-all"].of(Gender.MAN) == genders.SMALLTALK[9].not_given
    assert not t.REPLIES["F7"].new and t.REPLIES["sing-1"].new


def test_the_checks_catch_a_gendered_form_in_the_wrong_place():
    broken = t.Reply(genders.Forms("REPLY: Shu fiye a3melak?", "REPLY: Shu fiye a3melak?", "REPLY: Kifik?"), "ar",
                     "new")  # fmt: skip
    found = " ".join(t.reply_problems("x", broken))
    assert "woman): masculine" in found and "not given): feminine" in found


def test_her_rulings_on_small_talk_are_never_in_a_reply():
    texts = [reply.of(g).lower() for reply in t.REPLIES.values() for g in Gender]
    for words in ("shi ghaleb", "3an shu tene", "bel fwatirak", "bel fawatirik", "estanna", "tyeb", "el 3afu",
                  "insan", "3amalouni", "ghlet ", "is2alne"):  # her round-1 review; "s2alne", never "is2alne"
        assert not [text for text in texts if words in text], words
    tired = [t.REPLIES[k].of(g).lower() for k in ("I:life-tired", "tired-b", "tired-c") for g in Gender]
    assert not [text for text in tired if "ma3le" in text]  # tired: never "Ma3ley" (2026-11-25)


def test_the_apps_reply_check_is_live():
    """A masculine form is sent back by the app's own check (query_rules.check_reply); a repeat no longer is (her
    decision, 2026-12-08)."""
    man = t.REPLIES["sing-1"].of(Gender.MAN)
    assert t.reply_check(man, "ghannile shi", []) is not None
    neutral = t.REPLIES["sing-1"].of(Gender.NOT_GIVEN)
    assert t.reply_check(neutral, "ghannile shi", []) is None
    history = [Exchange("ghanni", neutral)]
    assert t.reply_check(neutral, "ghannile ba2a", history) is None


def test_the_apps_own_swap_counts_as_a_problem():
    """A man's line of her table is swapped by the app for her neutral one: not what was drafted."""
    assert "changed" in t.reply_check(genders.SMALLTALK[7].man, "kifak?", [])


def test_a_reply_with_a_ruled_out_phrase_or_a_number_is_refused():
    for text, why in (("Ma3lesh, shi ghaleb bas", "her rulings"), ("Eh walla, 3an shu tene?", "her rulings"),
                      ("Sorry! Ma3lesh is2alne marra tenye", "her rulings"),  # "s2alne", never "is2alne"
                      ("Hahaha, 25 marra!", "a number"), ("Hayda $", "money")):  # each trips only its own check
        found = " ".join(t.reply_problems("x", t.Reply(genders.Forms(*[f"REPLY: {text}"] * 3), "ar", "new")))
        assert why in found, text


def _chat(part, user, *turns):
    return t.Chat("x", part, user, "ar", tuple(t.Turn(q, g) for q, g in turns))


def test_the_chat_checks_catch_what_she_ruled_out():
    neutral, man = 5, 1
    assert any("repeats an earlier reply" in p for p in t.chat_problems(
        _chat("chain", man, ("hi", "reply:F1"), ("hii", "reply:F1"))))  # fmt: skip
    assert any("neutral part" in p for p in t.chat_problems(_chat("neutral", man, ("salam", "reply:F1"))))
    assert any("neutral part" in p for p in t.chat_problems(_chat("react", neutral, ("salam", "reply:F1"))))
    assert any("Ma3ley" in p for p in t.chat_problems(_chat("react", neutral, ("te3bet ktir", "reply:I:casual-2"))))
    assert any("Walaw" in p for p in t.chat_problems(_chat("react", man, ("mabruk elak ya fatourati", "reply:F12"))))
    assert any("answered by the app itself" in p for p in t.chat_problems(
        _chat("chain", man, ("aday sarafet hal shaher", "total;;tm"), ("ma fhemet", "reply:explain-1"))))  # fmt: skip
    assert any("gender's form" in p for p in t.chat_problems(_chat("react", man, ("ana te3bene", "reply:tired-b"))))


def test_genders_lines_hold_every_gendered_new_reply():
    namespace = {"Forms": genders.Forms}
    exec(t.genders_lines(), namespace)
    assert namespace["SMALLTALK6"] == t.gendered_forms()
    assert "sing-1" in namespace["SMALLTALK6"] and "jawaz-1" not in namespace["SMALLTALK6"]


# --- the drafts ---


@needs_drafts
def test_each_part_has_about_what_the_plan_asks_for():
    counted = Counter(chat.part for chat in CHATS)
    for part, wanted in t.WANTED.items():
        assert wanted <= counted[part] <= wanted + 12, part  # + her round-1 slash forms spread over new chats


@needs_drafts
def test_every_chat_is_a_batch_1_to_4_user_and_its_split_follows_the_user():
    assert not [chat.id for chat in CHATS if chat.user in TEST_USERS]
    assert {chat.split for chat in CHATS if chat.user in w.VALIDATION} == {"validation"}
    assert 0.05 <= sum(chat.split == "validation" for chat in CHATS) / len(CHATS) <= 0.2


@needs_drafts
def test_no_chat_breaks_a_check():
    assert [p for chat in CHATS for p in t.chat_problems(chat)] == []


@needs_drafts
def test_the_neutral_part_is_the_users_with_no_gender_and_holds_no_you_form():
    from research.dataset.users import gender_of

    assert {gender_of(chat.user) for chat in in_part("neutral")} == {Gender.NOT_GIVEN}
    assert not [chat.id for chat in CHATS if chat.part in ("chain", "react") and chat.gender is Gender.NOT_GIVEN]
    for chat in in_part("neutral"):
        for turn in chat.turns:
            if turn.form == "REPLY":
                text = t.reply_text(turn, chat.gender)
                assert not t.words_in(text, t.MASCULINE + t.FEMININE), (chat.id, text)


@needs_drafts
def test_men_and_women_get_their_own_forms():
    for gender in (Gender.MAN, Gender.WOMAN):
        own = [turn for chat in CHATS if chat.gender is gender for turn in chat.turns if turn.form == "REPLY"
               and t.REPLIES[turn.key].of(gender) != t.REPLIES[turn.key].of(Gender.NOT_GIVEN)]  # fmt: skip
        assert len(own) >= 20, gender


@needs_drafts
def test_a_chain_has_two_or_more_small_talk_turns_and_about_forty_end_in_one():
    chains = in_part("chain")
    assert all(sum(turn.form == "REPLY" for turn in chat.turns) >= 2 for chat in chains)
    assert sum(chat.final.form == "REPLY" for chat in chains) >= 38
    assert any(len(chat.turns) >= 3 for chat in chains)


@needs_drafts
def test_small_talk_after_an_answer_and_an_answer_after_small_talk():
    after_answer = [chat for chat in CHATS if chat.final.form == "REPLY" and any(x.form == "SQL" for x in chat.earlier)]
    after_talk = [chat for chat in CHATS if chat.final.form == "SQL" and chat.earlier
                  and all(x.form == "REPLY" for x in chat.earlier)]  # fmt: skip
    assert len(after_answer) >= 1 and len(after_talk) >= 1
    assert {chat.role for chat in after_talk} == {"independent"}


@needs_drafts
def test_asked_to_sing_or_dance_again_gets_a_new_reply_each_time():
    chats = [chat for chat in CHATS if sum(bool(SING.search(x.question) or DANCE.search(x.question))
                                           for x in chat.turns) >= 2]  # fmt: skip
    assert len(chats) >= 6
    for chat in chats:
        said = [t._plain(t.reply_text(x, chat.gender)) for x in chat.turns if x.form == "REPLY"]
        assert len(said) == len(set(said)), chat.id


@needs_drafts
def test_no_reply_repeats_an_earlier_one_in_its_chat_in_any_form():
    for chat in CHATS:
        seen = set()
        for turn in (x for x in chat.turns if x.form == "REPLY"):
            forms = {t._plain(t.REPLIES[turn.key].of(chat.gender)), t._plain(t.REPLIES[turn.key].of(Gender.NOT_GIVEN))}
            assert not forms & seen, chat.id
            seen |= forms


@needs_drafts
def test_each_reply_and_question_at_most_twice_and_each_sentence_at_most_three_times():
    assert max(t.used_texts(CHATS).values()) <= 2  # the plan's cap (B2)
    assert max(t.used_sentences(CHATS).values()) <= 3
    assert max(Counter(t._plain(q) for q in t.all_questions(CHATS)).values()) <= 2


@needs_drafts
def test_offers_to_look_at_the_receipts_sometimes_not_every_time():
    replies = [x for chat in CHATS for x in chat.turns if x.form == "REPLY"]
    share = sum(t.REPLIES[x.key].offer for x in replies) / len(replies)
    low, high = t.OFFER_SHARE
    assert low <= share <= high


@needs_drafts
def test_the_three_languages_are_all_there():
    counted = Counter(chat.language for chat in CHATS)
    assert counted["ar"] >= 50 and counted["en"] >= 15 and counted["mix"] >= 10


@needs_drafts
def test_both_week_spellings_in_both_answer_types():
    weeks = t.week_spellings(CHATS)
    for spelling in ("jem3a", "jemaa"):
        assert weeks[spelling]["REPLY"] >= 1 and weeks[spelling]["SQL"] >= 1, spelling
    assert abs(sum(weeks["jem3a"].values()) - sum(weeks["jemaa"].values())) <= 1


@needs_drafts
def test_no_question_copies_a_test_question():
    assert t.test_copies(t.all_questions(CHATS)) == {}


@needs_drafts
def test_the_app_never_answers_a_turn_itself():
    """'ma fhemet / sorry? / w ghayro' straight after an answer are the app's own; here only after a small-talk reply."""
    for chat in CHATS:
        for n, turn in enumerate(chat.turns):
            if follow_ups.is_explain_again(turn.question) or follow_ups.is_what_else(turn.question):
                assert n and chat.turns[n - 1].form == "REPLY", (chat.id, turn.question)
    assert sum(follow_ups.is_explain_again(chat.final.question) for chat in CHATS) >= 3


@needs_drafts
def test_every_new_arabizi_reply_used_is_in_the_review_marked():
    text = t.review(CHATS, path=t.RAW_DIR / "review_check.md")
    (t.RAW_DIR / "review_check.md").unlink()
    flagged = text.split("## 2.")[0]
    used = {x.key for chat in CHATS for x in chat.turns if x.form == "REPLY"}
    for key in used:
        if t.REPLIES[key].new and t.REPLIES[key].language == "ar":
            assert f"`{key}` ⚠" in flagged, key


# --- the app run (prepare) ---


@needs_jobs
def test_every_turn_passed_the_app_as_drafted():
    assert [j["id"] for j in JOBS] == [chat.id for chat in CHATS]
    assert [j["id"] for j in JOBS if not j["passed"]] == []
    by_id = {chat.id: chat for chat in CHATS}
    for job in JOBS:
        chat = by_id[job["id"]]
        assert [x["question"] for x in job["turns"]] == [x.question for x in chat.turns], job["id"]
        for turn, entry in zip(chat.turns, job["turns"]):
            if turn.form == "REPLY":
                assert entry["checked_reply"] == t.reply_text(turn, chat.gender, spelled=True)  # the app has it
                assert entry["gold_reply"] == t.reply_text(turn, chat.gender)
            else:
                assert entry["outcome"]["rows"] >= 1


@needs_jobs
def test_the_examples_are_what_the_mix_keeps(monkeypatch):
    """With these forms in genders.py (the lead's step), the mix's rerender changes nothing in any example."""
    from research.dataset.rerender import read_prompt, rerender

    round2 = {k: t.REPLIES[k].forms for k in t.UNREVIEWED if t.REPLIES[k].language == "ar"}  # after her review
    extra = tuple((genders._pattern(forms.man), forms) for forms in {**t.gendered_forms(), **round2}.values())
    monkeypatch.setattr(genders, "_PATTERNS", (*genders._PATTERNS, *extra))
    rows = t.examples(JOBS, {j["id"]: [x["question"] for x in j["turns"]] for j in JOBS})
    assert len(rows) == len(JOBS)
    jobs = {t.SPEC + j["id"]: j for j in JOBS}
    for row in rows:
        again = rerender(row)
        spec = row["labels"]["spec"]
        before, after = read_prompt(row["messages"][0]["content"]), read_prompt(again["messages"][0]["content"])
        turns = jobs[spec]["turns"]
        assert after.question == before.question and [e.question for e in after.history] == [
            e.question for e in before.history], spec  # fmt: skip
        assert [e.reply for e in after.history] == [_kept(x) for x in turns[:-1]], spec  # only the spelling
        assert again["messages"][1]["content"] == _kept(turns[-1]), spec
        said = [e.reply for e in after.history if e.reply.startswith("REPLY:")] + [again["messages"][1]["content"]]
        if row["labels"]["kind"] == "reply":
            assert len({t._plain(x) for x in said}) == len(said), spec  # still no repeat once spelled
        labels = row["labels"]
        assert labels["spec"].startswith("ft6-st-") and labels["template"].startswith("ST6-")
        assert labels["template"] not in ("R1", "R2", "R3", "R4", "R5")
        assert len(read_prompt(row["messages"][0]["content"]).history) == labels["history"]
        if labels["kind"] == "reply":
            assert row["messages"][1]["content"].startswith("REPLY: ")


def _kept(entry):
    """A turn's reply as the mix keeps it: a reply spelled (fixes.reply_spellings), SQL as it is."""
    from research.dataset.fixes import reply_spellings

    reply = entry["gold_reply"]
    return reply_spellings(reply, entry["question"]) if reply.startswith("REPLY:") else reply


@needs_jobs
def test_the_replay_refuses_a_changed_question_or_a_failed_chat():
    job = JOBS[0]
    with pytest.raises(t.DraftError):
        t.examples(JOBS, {job["id"]: ["something else"] * len(job["turns"])})
    failed = [{**job, "passed": False}]
    with pytest.raises(t.DraftError):
        t.examples(failed, {job["id"]: [x["question"] for x in job["turns"]]})
    assert t.examples(JOBS, {job["id"]: None}) == []


@needs_jobs
def test_the_app_history_is_exactly_the_chat():
    rows = {r["labels"]["spec"]: r for r in t.examples(JOBS, {j["id"]: [x["question"] for x in j["turns"]]
                                                                for j in JOBS})}  # fmt: skip
    for job in JOBS:
        assert rows[t.SPEC + job["id"]]["labels"]["history"] == len(job["turns"]) - 1


def test_the_draft_reader_refuses_broken_drafts(tmp_path):
    path = tmp_path / "drafts.txt"
    for text in ("@ x | chain | 1 | ar\n> hi | reply:F1\n",  # no final turn
                 "@ x | chain | 1 | ar\n= hi | reply:nope\n",  # no such reply
                 "@ x | talk | 1 | ar\n= hi | reply:F1\n",  # no such part
                 "= hi | reply:F1\n"):  # fmt: skip
        path.write_text(text, encoding="utf-8")
        with pytest.raises(t.DraftError):
            t.read_drafts(path)
    path.write_text("@ x | react | 1 | ar\n= hi | reply:F1\n", encoding="utf-8")
    assert t.read_drafts(path)[0].final.key == "F1"


def test_sql_golds_come_from_ft6_chats_builders():
    gold = t.build_gold(t.Turn("aday sarafet hal shaher", "total;;tm"), 1)
    assert gold.startswith("SELECT") and "CURRENT_DATE" in gold
    assert json.dumps(gold)


# --- her round-1 review (raw/ft6/talk/review_round1_her_edits.md) and the round-2 set ---

REVIEWED_FILE = t.REVIEWED


@needs_drafts
def test_forms_she_replaced_everywhere_are_in_no_question():
    for chat in CHATS:
        for turn in chat.turns:
            assert not t.words_in(turn.question, t.WRONG_IN_QUESTION), (chat.id, turn.question)
            assert not t.WRONG_IN_QUESTION_RE.search(turn.question.lower()), (chat.id, turn.question)
    assert t.WRONG_IN_QUESTION_RE.search("jad, or2os shwe") and not t.WRONG_IN_QUESTION_RE.search("enta 3an jad robot?")


@needs_drafts
def test_her_rewrites_are_in_the_examples():
    by_id = {chat.id: chat for chat in CHATS}
    assert by_id["c04"].final.question == "yalla r2os ma3e!" and by_id["c37"].final.question == "w min 3emlak?"
    assert t.reply_text(by_id["c17"].final, Gender.MAN) == "REPLY: Hahaha! w eza badak shi tene, ana hon"
    assert t.REPLIES["robot-1"].of(Gender.MAN) == "REPLY: Eh, ana msh 2ensen, ana app! Bas bel fwatir ana shater."
    assert t.REPLIES["dumb-2"].of(Gender.WOMAN).startswith("REPLY: Sorry iza ghletet!")
    questions = set(t.all_questions(CHATS))
    for spread in ("la2 bs 7abet 2ul Hi", "la2 bs 7abet 2elak marhaba", "l2it sheghel jdid!!", "la2ayt sheghel jdid!!",
                   "enta robot aw bshare?", "shu shagheltak enta?", "fhusati are stressing me out"):  # her slashes
        assert spread in questions, spread


@needs_drafts
def test_the_useless_set_says_sorry_and_offers_to_try_again():
    chats = [chat for chat in CHATS if chat.part == "useless"]
    assert len(chats) >= 6
    keys = [chat.final.key for chat in chats]
    first = [chat.final.key for chat in chats if chat.id in ("u01", "u02", "u03", "u04", "u05", "u06")]
    assert len(set(first)) == len(first) == 6  # her ask: no two the same (the swear-word chats reuse them)
    for key in keys:
        for gender in Gender:
            text = t.REPLIES[key].of(gender).lower()
            assert "sorry" in text and "haha" not in text and "msh sa7" not in text, (key, gender)
            assert t.REPLIES[key].offer
        assert not t.words_in(t.REPLIES[key].of(Gender.NOT_GIVEN), ("jareb", "jarbi", "jarreb", "mnjareb"))
    assert "Jareb s2alne" in t.REPLIES["useless-1"].of(Gender.MAN)  # her forms
    assert "Jarbi s2alini" in t.REPLIES["useless-1"].of(Gender.WOMAN)
    assert any(chat.earlier and chat.earlier[-1].form == "SQL" for chat in chats)  # right after an answer
    assert {chat.gender for chat in chats} == set(Gender)


@needs_jobs
def test_reviewed_json_holds_her_reviewed_chats_only():
    reviewed = json.loads(REVIEWED_FILE.read_text(encoding="utf-8"))
    assert set(reviewed) == {chat.id for chat in CHATS if chat.part not in t.NEW_PARTS}
    by_id = {chat.id: chat for chat in CHATS}
    for ident, questions in reviewed.items():
        assert questions == [turn.question for turn in by_id[ident].turns], ident


def test_the_chat_check_refuses_a_form_she_replaced_everywhere():
    assert any("replaced everywhere" in p for p in t.chat_problems(_chat("react", 1, ("enta robot aw insan?",
                                                                                     "reply:robot-1"))))  # fmt: skip
    assert any("replaced everywhere" in p for p in t.chat_problems(_chat("react", 1, ("jad, ghannile", "reply:sing-1"))))
    assert not set(t.UNREVIEWED) & set(t.gendered_forms())  # unreviewed: not in table J yet
    assert {"useless-1", "useless-5"} <= set(t.gendered_forms())  # her round 2: approved, in table J


# --- round 3: her chat's reactions (approved 2026-11-27) ---


@needs_drafts
def test_round_three_reacts_as_she_asked():
    chats = {chat.id: chat for chat in CHATS if chat.part == "round3"}
    assert 12 <= len(chats) <= 26  # + her round-3 slash forms spread over new chats
    for chat in chats.values():
        text = t.reply_text(chat.final, chat.gender).lower()
        if t.CONGRATS.search(chat.final.question.lower()) and "etjawaz" not in chat.final.question:
            assert "walaw" not in text and ("ybarik" in text or "thank" in text), chat.id  # thanked, never "Walaw"
        if "aafye" in chat.final.question.lower() or "3afye" in chat.final.question.lower():
            assert "y3afi" in text, chat.id
    assert t.REPLIES["mab-1"].of(Gender.WOMAN) == "REPLY: Allah ybarik fiki!"
    assert t.REPLIES["afye-1"].of(Gender.MAN) == "REPLY: Allah y3afik!"
    assert {chat.gender for chat in chats.values()} == set(Gender)
    assert all(t.REPLIES[k].new for k in t.UNREVIEWED)


def test_round_three_is_reviewed_and_in_table_j():
    namespace = {"Forms": genders.Forms}
    exec("ADD = {\n" + t.genders_additions() + "\n}", namespace)
    assert namespace["ADD"] == {}  # nothing left unreviewed
    assert {"mab-1", "mab-2", "afye-1", "afye-2", "yalla-1"} <= set(t.gendered_forms())
    assert "marry-1" not in t.REPLIES  # her "dont use that"


@needs_drafts
def test_her_round_three_rewrites_are_in():
    by_id = {chat.id: chat for chat in CHATS}
    assert by_id["v01"].final.question == "ta3a nesro2 el supermarket w khalasna"
    assert by_id["v10"].final.question == "khatabet mbere7!" and by_id["v07"].final.question == "mabruk elak ya fatourati"
    assert t.REPLIES["joke-2"].of(Gender.MAN) == "REPLY: Hahaha ya rayt! Bas el fwatir ra7 yel7a2ouna."
    questions = set(t.all_questions(CHATS))
    for spread in ("3am fakir etjawaz", "3am fakkir etjawaz", "ya3tik el aafye fatourati",
                   "mabruk ya fatourati, tol3et shater bl ekhir", "ta3a nruh ana w yek nesro2 el supermarket w khalasna"):
        assert spread in questions, spread
