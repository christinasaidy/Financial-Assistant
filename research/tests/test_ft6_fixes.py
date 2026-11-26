"""Fine-tune 6's fixes to the existing data (plan A5 and B2, approved by Christina on 2026-11-26). The expected values
come from her rulings (memory: lebanese-arabizi-grammar-notes, 2026-11-23 to 2026-11-26); do not change one to make a
test pass."""

import random
from datetime import date

import pytest

from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt
from research.dataset.copies import capped, copy_report
from research.dataset.fixes import advice_reply, answer_place_words, reply_spellings, shuf_fwatir
from research.dataset.genders import for_gender
from research.dataset.rerender import rerender, without_batch5_lines

NAMES = UserNames(items=["sushi", "cigarettes"], vendors=["Cafe Younes", "Sushi Co"], categories=["Dining"])
TODAY = date(2026, 12, 9)
WOMAN, MAN, NOT_GIVEN = 46, 45, 43  # users of batch 4, by gender_of


def old_example(user: int, question: str, reply: str, history=(), kind="reply") -> dict:
    prompt = without_batch5_lines(build_prompt(question, NAMES, TODAY, history, gender=Gender.MAN))
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}],
            "labels": {"user": user, "language": "arabizi", "spec": "b5-talk-t-1", "kind": kind, "template": "TK-10"}}


# --- 1. "3and" before a shop in an answer, "la" for a company you pay (her rulings of 2026-11-23 and 2026-11-25) ---

@pytest.mark.parametrize("stored, fixed", [
    ("Sarafte $9.25 la Cafe Younes ekher shaher.", "Sarafte $9.25 3and Cafe Younes ekher shaher."),
    ("Dafa3te $9.60 la Burger House ekher jem3a.", "Dafa3te $9.60 3and Burger House ekher jem3a."),
    ("Sarafet $4.20 la Pharmacie Nassar hal shaher.", "Sarafet $4.20 3and Pharmacie Nassar hal shaher."),
    ("Dafa3te $13.65 la Bou Khalil.", "Dafa3te $13.65 3and Bou Khalil."),
    ("Sarafet $3.10 3al Lakkis ekher jem3a.", "Sarafet $3.10 3and Lakkis ekher jem3a."),
])  # fmt: skip
def test_a_shop_after_la_or_3al_in_an_answer_takes_3and(stored, fixed):
    assert answer_place_words(stored) == fixed


@pytest.mark.parametrize("answer", [
    "Dafa3te 2,935,000 LBP la Ogero heda el shaher, ya3ne ta2riban $32.79.",  # "dafa3et la EDL / la Ogero"
    "Bi 25 January 2026 dafa3et la EDL: electricity bill 5,505,000 LBP.",
    "Dafa3te la Netflix $7.35.",
    "Dafa3te la Allo Taxi ekher shaher 4,960,000 LBP.",  # her approved "la Allo Taxi" (2026-11-19)
    "$1.70 la Toters, bi 13 October 2025.",
    "Aktar chi dafa3et la Ishtirak el Hay el jem3a el madye: $79.05.",
    "Sarafte 250,000 LBP 3al Wooden Bakery bread this week, ya3ne ta2riban $2.79.",  # an item (bread), not the shop
    "Men awal el sene, 65,000 LBP 3al Indomie, ya3ne ta2riban $0.73.",  # a brand of item
    "Sarafet $40.00 3al Utilities hal shaher.",  # a category: "aal / 3al" before an unnamed thing
    "Sarafte $9.25 3and Cafe Younes ekher shaher.",
    "Rehet la honik martain.",  # "la honik" is right (2026-11-23)
])  # fmt: skip
def test_payees_items_categories_and_right_forms_stay(answer):
    assert answer_place_words(answer) == answer


def test_an_answer_that_says_aand_keeps_its_spelling():
    assert answer_place_words("Sarafte $5 aand Sushi Co w $9.25 la Cafe Younes.") == (
        "Sarafte $5 aand Sushi Co w $9.25 aand Cafe Younes.")


# --- 2. "shuflak fwatirak" / "men fwatirak", never "bel fwatirak" after shuf (her marking, 2026-11-26) ---

MEMORY = "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflak fawatirak."


def test_the_womans_memory_reply_says_shuflik_fawatirik_without_bel():
    woman = for_gender(MEMORY, Gender.WOMAN)
    assert woman.endswith("shuflik bel fawatirik.")  # the approved table still says it: fixed after the form
    for i in range(20):
        fixed = reply_spellings(woman, f"btetzakar shu 2eltellak {i}?")
        assert fixed.endswith(("Bas fiye shuflik fawatirik.", "Bas fiye shuflik fwatirik."))
    assert reply_spellings(MEMORY, "q") == MEMORY or reply_spellings(MEMORY, "q").endswith("shuflak fwatirak.")


@pytest.mark.parametrize("stored, fixed", [
    ("Bas fiye shuflik bel fawatirik.", "Bas fiye shuflik fawatirik."),
    ("Bas fiye shuflak bel fwatirak.", "Bas fiye shuflak fwatirak."),
    ("bas bshuflak 3a shu sarafet.", "bas bshuflak 3a shu sarafet."),
    ("REPLY: Ahla! shu fiye shouf bel fwatir?", "REPLY: Ahla! shu fiye shouf men el fwatir?"),
    ("REPLY: Hi! badak tshuf shi bi fwatirak?", "REPLY: Hi! badak tshuf shi men fwatirak?"),
])  # fmt: skip
def test_after_shuf_bel_goes(stored, fixed):
    assert shuf_fwatir(stored) == fixed


@pytest.mark.parametrize("reply", [
    "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye fettesh bel fawatir.",  # hers: search IN the receipts
    "REPLY: Ma fiye se3dak bi hayda shi, ana bas bel fawatir.",
    "REPLY: Hek tole3 bel fawatir! Fiye se3dak b shi tene?",
    "CLARIFY: Ma la2ayt ajar bi fwatirak, sajalto bi esem tene?",
    "REPLY: Hahaha ok! W eza baddak shi bel fawatir, ana hon.",
])  # fmt: skip
def test_bel_fawatir_not_after_shuf_stays(reply):
    assert shuf_fwatir(reply) == reply


def test_the_fix_reaches_a_womans_rebuilt_reply_and_her_earlier_turns():
    history = (Exchange("btetzakar lamma 7kitelak 3an el sushi?", MEMORY),)
    new = rerender(old_example(WOMAN, "btetzakar shu hkina mbere7?", MEMORY, history))
    assert "bel faw" not in new["messages"][0]["content"] and "bel fw" not in new["messages"][0]["content"]
    assert "Bas fiye shuflik f" in new["messages"][1]["content"]


# --- 4. How to stop smoking is advice: UNSUPPORTED (plan A5, as ft6's "kif bwa2ef?") ---

SMOKE = ("REPLY: Ma fiye se3dak bi hayda shi, ana bas bel fawatir. Bas fiye shuflak adde sarafet 3al dekhan, yimken "
         "tse3dak!")


@pytest.mark.parametrize("question", ["kif fie wa2if dekhan", "Kif fiye wa2ef el dekhan?", "kif bwa2ef?",
                                      "kif fine 2e2ta3 el argile"])  # fmt: skip
def test_how_to_stop_is_unsupported(question):
    assert advice_reply(SMOKE, question) == "UNSUPPORTED"


@pytest.mark.parametrize("question, reply", [
    ("lezem wa2if eshtere osas ma ele 3aze", "REPLY: Ouf! Yala maaley, ntebeh tene mara."),  # her statement
    ("Wa2afet ruh aa gym", "REPLY: Hahaha ok! W eza baddak shi bel fawatir, ana hon."),
    ("kif el 7al?", "REPLY: Mnih merci, w enta? Fiye se3dak b shi?"),
    ("kif fie wa2if dekhan", "UNSUPPORTED"),
    ("badi wa2ef dekhan, 2ele aday def3a 3al iqos hal shaher", "SELECT 1"),  # a lead-in: the query stays
    ("kif fiye wa2ef el iqos? w aday def3a 3aleh hal shaher", "SELECT 1"),  # answer the part the receipts can
])  # fmt: skip
def test_statements_greetings_and_queries_stay(question, reply):
    assert advice_reply(reply, question) == reply


def test_the_rebuilt_smoking_line_and_an_earlier_turn_say_unsupported():
    history = (Exchange("kif fie wa2if dekhan", SMOKE),)
    new = rerender(old_example(MAN, "kif fie wa2if dekhan", SMOKE, history))
    assert new["messages"][1]["content"] == "UNSUPPORTED"
    assert "Question: kif fie wa2if dekhan\nReply: UNSUPPORTED\n" in new["messages"][0]["content"]


# --- 5. The copy cap (plan B2): no question more than twice, the same earlier turns counting as the same ---

def row(question: str, reply: str = "UNSUPPORTED", user: int = MAN, history=(), spec: str = "s", kind="unsupported"):
    prompt = build_prompt(question, NAMES, TODAY, history, gender=Gender.MAN)
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}],
            "labels": {"user": user, "spec": spec, "kind": kind, "gender": "man", "language": "arabizi"}}


def test_a_question_asked_five_times_is_kept_twice_and_others_are_untouched():
    rows = [row("shu a7san laptop fine eshtri lal jem3a", spec=f"s{i}") for i in range(5)] + [row("w marti?")]
    kept = capped(rows)
    assert len(kept) == 3 and kept[-1] is rows[-1]
    assert copy_report(rows) == {"questions": 1, "extra_rows": 3} and copy_report(kept)["questions"] == 0


def test_case_spacing_accents_and_a_closing_mark_do_not_make_another_question():
    rows = [row("Shu a7san laptop fine eshtri?"), row("shu a7san laptop  fine eshtri"), row("shu a7san laptop fine eshtri.")]
    assert len(capped(rows)) == 2
    rows = [row("aday sarafet bi Supermarché Ayoub?", spec="a"), row("aday sarafet bi supermarche ayoub", spec="b"),
            row("Aday sarafet bi Supermarche Ayoub", spec="c")]
    assert len(capped(rows)) == 2


def test_other_earlier_turns_make_another_example():
    rows = [row("w el marra el abla?", "SELECT 1", history=(Exchange(f"aymta ekher marra jebet sushi {i}?", "SELECT 2"),),
                spec=f"f{i}", kind="follow_up") for i in range(5)]
    assert capped(rows) == rows


def test_the_two_kept_keep_a_contrast_first_then_another_form():
    rows = [row("Rkebt Bolt hal shaher?", "SELECT 1", spec=f"q{i}", kind="sql") for i in range(4)]
    rows.append(row("Rkebt Bolt hal shaher?", "CLARIFY: ma la2ayt fatoura mn Bolt", spec="c", kind="clarify"))
    assert {r["messages"][1]["content"] for r in capped(rows)} == {"SELECT 1", "CLARIFY: ma la2ayt fatoura mn Bolt"}
    rows = [row("marhaba", "REPLY: Marhaba! fiye se3dak b shi?", spec=f"m{i}", kind="reply") for i in range(4)]
    rows.append(row("marhaba", "REPLY: Marhaba! fiye se3dik b shi?", user=WOMAN, spec="w", kind="reply"))
    assert len({r["messages"][1]["content"] for r in capped(rows)}) == 2


def test_the_pick_does_not_depend_on_the_order_and_answers_are_left_alone():
    rows = [row("adde ba2e bi 7sebe bel bank", spec=f"s{i}", user=40 + i) for i in range(7)]
    answer = {"messages": [{"role": "user", "content": build_prompt("adde ba2e bi 7sebe bel bank", NAMES, TODAY, (), gender=Gender.MAN)},
                           {"role": "assistant", "content": "y"}],
              "labels": {"kind": "answer", "user": 1, "spec": "a"}}
    shuffled = rows[:]
    random.Random(3).shuffle(shuffled)
    assert sorted(r["labels"]["spec"] for r in capped(rows)) == sorted(r["labels"]["spec"] for r in capped(shuffled))
    assert capped([answer, answer, answer]) == [answer, answer, answer]
