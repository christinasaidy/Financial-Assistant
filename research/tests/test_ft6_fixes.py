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


# --- Double letters, round 2, and ma7allet in both answer types (her rulings of 2026-11-26) ---

from research.dataset.fixes import spelled, spread_letters, spread_shops_word  # noqa: E402

QUESTIONS = [f"kam marra rehet aa Spinneys {n} hal shaher?" for n in range(400)]


def test_marra_is_single_in_about_half_the_questions_and_the_same_text_keeps_its_form():
    fixed = [spread_letters(q) for q in QUESTIONS]
    share = sum("kam mara " in f for f in fixed) / len(fixed)
    assert 0.4 <= share <= 0.6
    assert all(f in (q, q.replace("marra", "mara")) for f, q in zip(fixed, QUESTIONS))
    assert fixed == [spread_letters(q) for q in QUESTIONS] == [spread_letters(f) for f in fixed]  # stable


def test_in_replies_and_answers_single_is_at_least_as_common():
    for double, single in (("marra", "mara"), ("baddak", "badak"), ("baddik", "badik"), ("barra", "bara")):
        replies = [spread_letters(f"REPLY: Eza {double} shi, ana hon", f"q {n}", reply=True) for n in range(400)]
        share = sum(f" {single} " in r or f" {single}," in r for r in replies) / len(replies)
        assert 0.45 <= share <= 0.7, (double, share)


def test_barra_in_a_question_is_always_bara_and_a_capital_stays():
    assert spread_letters("aday sarafet 3al akel barra hal shaher?") == "aday sarafet 3al akel bara hal shaher?"
    capitals = [spread_letters(f"Marra {n}, aday sarafet?") for n in range(60)]
    assert {c.split()[0] for c in capitals} == {"Marra", "Mara"}


def test_a_query_a_listed_name_and_other_words_are_never_respelled():
    assert spread_letters("SELECT 'marra', 'barra' FROM purchases", reply=True) == "SELECT 'marra', 'barra' FROM purchases"
    assert spread_letters("aday sarafet 3and Barra Cafe?", names=("Barra Cafe",)) == "aday sarafet 3and Barra Cafe?"
    assert spread_letters("aday sarafet marti w ekhte, w kam mara?") == "aday sarafet marti w ekhte, w kam mara?"
    assert spread_letters("baddi a3ref kam marrakech") == "baddi a3ref kam marrakech"


def test_ma7allet_and_ma7alet_take_half_each_whatever_was_written():
    questions = [f"adde el laptop {n} halla2 bi kel el ma7allet?" for n in range(400)]
    fixed = [spread_shops_word(q) for q in questions]
    share = sum("ma7allet" in f for f in fixed) / len(fixed)
    assert 0.4 <= share <= 0.6
    assert fixed == [spread_shops_word(q.replace("ma7allet", "ma7alet")) for q in questions]  # not by the old spelling


def decision_row(question, reply, history=(), spec="b4-1-1", specs=None):
    prompt = build_prompt(question, NAMES, TODAY, history, gender=Gender.MAN)
    labels = {"user": MAN, "spec": spec, "kind": "sql", "language": "arabizi"}
    if specs is not None:
        labels["history_specs"] = specs
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}], "labels": labels}


def _barra_row(**kwargs):
    history = (Exchange("aday sarafet 3al akel barra?", "SELECT 1"), Exchange("w akel barra hal jem3a?", "SELECT 2"))
    return decision_row("w kam marra akalt barra?", "SELECT 'barra'", history, **kwargs)


def test_a_row_gets_the_spread_in_its_question_and_earlier_turns_but_never_in_sql():
    new = spelled(_barra_row())
    prompt = new["messages"][0]["content"]
    assert "Question: aday sarafet 3al akel bara?" in prompt and "Question: w akel bara hal jem3a?" in prompt
    assert new["messages"][1]["content"] == "SELECT 'barra'" and new["labels"] == _barra_row()["labels"]


def test_her_ft6_lines_and_earlier_turns_taken_from_them_keep_their_words():
    row = _barra_row(spec="ft6-w01")
    assert spelled(row) is row
    prompt = spelled(_barra_row(specs=["ft6-w02"]))["messages"][0]["content"]
    assert "Question: aday sarafet 3al akel barra?" in prompt  # from an ft6 line: kept
    assert "Question: w akel bara hal jem3a?" in prompt  # the row's own turn: respelled


def test_an_answer_example_gets_the_spread_in_its_question_and_sentence_only():
    prompt = "Write the answer.\nQuestion: w akel barra?\nResult columns: vendor\nRow: Barra Cafe\n\nAnswer:"
    row = {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "Akalte barra 3 marrat."}],
           "labels": {"kind": "answer", "spec": "b5-a-1", "user": 1}}
    new = spelled(row)
    assert "Question: w akel bara?" in new["messages"][0]["content"] and "Row: Barra Cafe" in new["messages"][0]["content"]
    assert new["messages"][1]["content"] in ("Akalte barra 3 marrat.", "Akalte bara 3 marrat.", "Akalte barra 3 marat.",
                                             "Akalte bara 3 marat.")
    ft6 = {**row, "labels": {**row["labels"], "spec": "ft6-answer-1"}}
    assert spelled(ft6) is ft6


# --- "7asab no3 el masrouf" in her other words (her, 2026-11-26: not the most natural, repeats a lot) ---

from research.dataset.fixes import AFTER_M2ASSAM, BY_CATEGORY, by_category_words  # noqa: E402


def test_no3_el_masrouf_takes_her_forms_and_about_one_in_six_keep_it():
    questions = [f"wen ra7o mosriyete {n}? farjine 7asab no3 el masrouf" for n in range(600)]
    fixed = [by_category_words(q) for q in questions]
    kept = sum(f == q for f, q in zip(fixed, questions)) / len(questions)
    assert 0.1 <= kept <= 0.25
    endings = {f.split("? farjine ", 1)[1] for f in fixed}
    assert endings == {"7asab no3 el masrouf", *BY_CATEGORY}
    assert [by_category_words(f) for f in fixed] == fixed  # stable


def test_after_m2assam_only_the_forms_that_follow_it_and_ra7o_only_with_plural_money():
    fixed = {by_category_words(f"farjine masroufe {n} m2assam 7asab no3 el masrouf") for n in range(300)}
    assert {f.split(" m2assam ", 1)[1] for f in fixed} == {"7asab no3 el masrouf", *AFTER_M2ASSAM}
    fixed = {by_category_words(f"3tine breakdown la masroufe {n} 7asab no3 el masrouf") for n in range(300)}
    assert not any("ra7o" in f or "m2assam m2assam" in f for f in fixed)


def test_the_rewording_reaches_a_row_but_not_its_query_nor_her_ft6_lines():
    question = "wen ra7o mosriyete hal sene? farjine 7asab no3 el masrouf"
    expected = by_category_words(question)
    assert expected != question  # this one is reworded
    new = spelled(decision_row(question, "SELECT category FROM category_spending"))
    assert f"Question: {expected}\n" in new["messages"][0]["content"]
    assert new["messages"][1]["content"] == "SELECT category FROM category_spending"
    ft6 = decision_row(question, "SELECT 1", spec="ft6-k01")
    assert spelled(ft6) is ft6


def test_running_the_spread_again_changes_nothing_when_a_text_has_two_listed_words():
    replies = [spread_letters(f"REPLY: Eza baddak marra {n} shi, ana hon", f"q {n}", reply=True) for n in range(300)]
    assert [spread_letters(r, f"q {n}", reply=True) for n, r in enumerate(replies)] == replies


def test_answer_sentences_get_the_spread_too():
    prompt = "Write the answer.\nQuestion: kam marra jebet {n}?\nResult columns: times\nRow: 3\n\nAnswer:"
    rows = [{"messages": [{"role": "user", "content": prompt.format(n=n)},
                          {"role": "assistant", "content": f"Jebte {n} marra wa7de."}],
             "labels": {"kind": "answer", "spec": f"b5-a-{n}", "user": 1}} for n in range(100)]
    sentences = [spelled(r)["messages"][1]["content"] for r in rows]
    assert 0.45 <= sum(" mara " in s for s in sentences) / len(sentences) <= 0.75
