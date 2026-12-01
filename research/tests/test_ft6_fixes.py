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


def test_barra_in_a_question_is_bara_in_about_half_and_a_capital_stays():
    # Changed on 2026-11-27: with her ft6 lines in the spread (19 of 36 uses), half is enough for single >= double;
    # all of them made the whole mix 13/65 (her: both forms right).
    fixed = [spread_letters(f"aday sarafet 3al akel barra {n} hal shaher?") for n in range(400)]
    assert 0.4 <= sum(" bara " in f for f in fixed) / len(fixed) <= 0.6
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


def test_her_ft6_lines_get_only_the_double_letter_spread():
    # Changed on 2026-11-27 by her ruling (ft6 was 81% "marra" and 24:1 "barra"; both forms right, single at least as
    # common): her ft6 lines now take the double-letter spread too, and nothing else of her wording changes.
    row = decision_row("aday sarafet bi kel el ma7allet 3al akel barra 7asab no3 el masrouf?", "SELECT 1",
                       spec="ft6-w01")
    new = spelled(row)["messages"][0]["content"]
    assert "Question: aday sarafet bi kel el ma7allet 3al akel bara 7asab no3 el masrouf?\n" in new
    prompt = spelled(_barra_row(specs=["ft6-w02"]))["messages"][0]["content"]
    assert "Question: aday sarafet 3al akel bara?" in prompt and "Question: w akel bara hal jem3a?" in prompt
    shops = decision_row("w kam marra rehet aal Sushi Co?", "SELECT 1", spec="ft6-w03")
    assert "aal Sushi Co" in spelled(shops)["messages"][0]["content"]  # her wording: only the letters


def test_an_answer_example_gets_the_spread_in_its_question_and_sentence_only():
    prompt = "Write the answer.\nQuestion: w el akel barra?\nResult columns: vendor\nRow: Barra Cafe\n\nAnswer:"
    row = {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "Akalte barra 3 marrat."}],
           "labels": {"kind": "answer", "spec": "b5-a-1", "user": 1}}
    new = spelled(row)
    assert "Question: w el akel bara?" in new["messages"][0]["content"] and "Row: Barra Cafe" in new["messages"][0]["content"]
    assert new["messages"][1]["content"] in ("Akalte barra 3 marrat.", "Akalte bara 3 marrat.", "Akalte barra 3 marat.",
                                             "Akalte bara 3 marat.")
    ft6 = {**row, "labels": {**row["labels"], "spec": "ft6-answer-1"}}  # since 2026-11-27: letters only, for hers too
    assert "Question: w el akel bara?" in spelled(ft6)["messages"][0]["content"]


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
    assert spelled(ft6) is ft6  # no listed double letters: her line stays as it is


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


# --- The pre-ft6 audits (her answers of 2026-11-27) ---

from research.dataset.fixes import (MONTHLY_TREND, PRICES_REPLY, TIRED_REPLY, TIRED_SHORT,  # noqa: E402
                                    fixed_question, question_place_words)

F01_GOLD = ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts WHERE "
            "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP BY month ORDER BY month")


@pytest.mark.parametrize("question", ["Bte2dar tfarjine kel shaher la7alo?", "bte2dar t2elle adde sarafet kel shaher la7alo?",
                                      "Can you show me each month separately?",
                                      "Bade e2dar 2aren masroufe men shaher la shaher.",
                                      "be2dar 2aren adde sarafet shaher b shaher?"])  # fmt: skip
def test_month_by_month_with_no_period_is_the_trend_query_of_ft6_f01(question):
    assert advice_reply("CLARIFY: azdak ayya ashhor bel zabt?", question) == MONTHLY_TREND == F01_GOLD
    assert advice_reply("CLARIFY: Which months exactly?", question) == F01_GOLD


def test_the_trend_query_passes_the_apps_query_checks_and_other_questions_back_stay():
    from app.infrastructure.sql.query_rules import SqlGlotQueryRules

    SqlGlotQueryRules().prepare(MONTHLY_TREND, NAMES, TODAY)  # raises if the app would send it back
    assert advice_reply("CLARIFY: azdak ayya ashhor bel zabt?", "aday sarafet bel ashhor el ekhira?") == (
        "CLARIFY: azdak ayya ashhor bel zabt?")


def test_a_tired_user_gets_her_yaatik_el_aafye_never_ma3lesh_and_not_well_keeps_its_reply():
    ma3lesh = "REPLY: Ma3lesh, inshalla kel shi bi sir a7san! Fiye se3dak b shi?"
    assert advice_reply(ma3lesh, "msh ktir mni7, ta3ben") == TIRED_REPLY
    assert advice_reply(ma3lesh.replace("se3dak", "se3dik"), "meshe el 7al bs ta3bene") == TIRED_REPLY
    assert for_gender(TIRED_REPLY, Gender.WOMAN) == "REPLY: Yaatike el aafye, rte7e shwe! W eza baddik shi ba3den, ana hon."
    assert advice_reply(ma3lesh, "msh mnih") == ma3lesh  # not well: her approved reply


@pytest.mark.parametrize("stored, question, fixed", [
    ("REPLY: Wallah ma3ak 7a2, el wad3 ktir bu ta3ib! Eza baddak shuf adde sarafet, 2elle.", "ktir ghalye hal hayet",
     PRICES_REPLY),
    ("REPLY: Wallah el wad3 ktir b ta3ib! W eza fi shi bel fwatir, ana hon.", "Ma aam sade2 aday fi ghala wain maken",
     PRICES_REPLY),
    ("REPLY: Wallah ma3ik 7a2, el wad3 ktir met3ib! Eza baddik shuf adde sarafte, 2elile.", "Ana 3anjad te3bene",
     TIRED_SHORT),
])  # fmt: skip
def test_el_wad3_ktir_met3ib_becomes_her_own_replies(stored, question, fixed):
    assert advice_reply(stored, question) == fixed
    assert for_gender(fixed, Gender.WOMAN) in ("REPLY: Ktir fi ghala, ma3ik 7a2!", "REPLY: Ya3tike el 3afye! Rte7e shwe.")


def test_sarafit_to_a_woman_is_sarafte():
    assert reply_spellings("REPLY: Ma3ley! Badik sheflik adde sarafit 3al akel?", "q") == (
        "REPLY: Ma3ley! Badik sheflik adde sarafte 3al akel?")
    assert reply_spellings("SELECT 'sarafit'", "q") == "SELECT 'sarafit'"


@pytest.mark.parametrize("stored, fixed", [
    ("aday dafa3et ijar ekher shaher?", "aday dafa3et ajar ekher shaher?"),
    ("el ijar aday ken bi teshreen el awal?", "el ajar aday ken bi teshreen el awal?"),
    ("sho hiye aktar 5 categories sarafet 3layon lyom?", "sho hine aktar 5 categories sarafet 3layon lyom?"),
    ("shu hiye aktar 3 categories sarafet 3layon bi tamouz?", "shu hine aktar 3 categories sarafet 3layon bi tamouz?"),
    ("shu hiye aktar supermarket rehet 3leh?", "shu hiye aktar supermarket rehet 3leh?"),  # one: "hiye" stays
    ("adde defe3t 3a kel category b ekher jem3ten?", "adde defe3 3a kel category b ekher jem3ten?"),
])  # fmt: skip
def test_her_question_words_of_2026_11_27(stored, fixed):
    assert fixed_question(stored) == fixed


@pytest.mark.parametrize("question, vendors, fixed", [
    ("merci, w aday sarafet 3al Furn Assaf ekher tlet jema3?", ["Furn Assaf"],
     "merci, w aday sarafet 3and Furn Assaf ekher tlet jema3?"),
    ("Shu 3adad el marat yali rehet fiha aal Furn Karam el shaher li mara2?", ["Furn Karam"],
     "Shu 3adad el marat yali rehet fiha aa Furn Karam el shaher li mara2?"),
    ("shu el masrouf 3al Tohme Pet Shop hal shaher?", ["Tohme Pet Shop"], "shu el masrouf 3and Tohme Pet Shop hal shaher?"),
    ("aday spent 3al wooden bakery bread in the last 7 days?", ["Wooden Bakery"],
     "aday spent 3al wooden bakery bread in the last 7 days?"),  # an item (bread), not the shop
    ("aday dafa3et 3al Toters hal shaher?", ["Toters"], "aday dafa3et 3al Toters hal shaher?"),  # a company you pay
    ("nafs el shi la Petzone?", ["Petzone"], "nafs el shi la Petzone?"),  # "la" = for
    ("aday sarafet 3al akel hal shaher?", ["Furn Assaf"], "aday sarafet 3al akel hal shaher?"),
])  # fmt: skip
def test_3al_before_a_named_shop_in_a_question_is_3and_or_aa_after_going(question, vendors, fixed):
    assert question_place_words(question, vendors) == fixed


def test_the_place_fix_reaches_older_rows_through_spelled_but_never_her_ft6_wording():
    names = UserNames(items=["bread"], vendors=["Furn Assaf"], categories=["Groceries"])
    prompt = build_prompt("merci, w aday sarafet 3al Furn Assaf ekher tlet jema3?", names, TODAY, (), gender=Gender.MAN)
    row = {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": "SELECT 1"}],
           "labels": {"user": MAN, "spec": "b5-35-2", "kind": "sql", "language": "arabizi"}}
    assert "3and Furn Assaf" in spelled(row)["messages"][0]["content"]
    hers = {**row, "labels": {**row["labels"], "spec": "ft6-x01"}}
    assert spelled(hers) is hers


# --- "On it / on them": the full forms are the main ones (her ruling of 2026-11-28) ---

from research.dataset.fixes import ON_IT, spread_on_it  # noqa: E402

FULL = {"3leh": {"3alay", "aalay"}, "3leha": {"3alaya", "aalaya", "3alayha"},  # her ruling, word for word
        "3layon": {"3alayon", "aalayon"}}


@pytest.mark.parametrize("short", ["3leh", "3leha", "3layon"])
def test_a_short_form_stays_in_at_most_about_1_in_5_and_the_rest_take_her_full_forms(short):
    questions = [f"aday dafa3et {short} {n} hal shaher?" for n in range(500)]
    fixed = [spread_on_it(q) for q in questions]
    kept = sum(f == q for f, q in zip(fixed, questions)) / len(questions)
    assert 0.1 <= kept <= 0.25
    used = {f.split()[2] for f, q in zip(fixed, questions) if f != q}
    assert used == FULL[short]  # every full form of her ruling, nothing else
    assert [spread_on_it(f) for f in fixed] == fixed  # stable


def test_replies_and_answers_get_it_too_but_never_a_query_or_a_name():
    replies = [spread_on_it(f"Dafa3te $5 3leh {n}.", f"q {n}", reply=True) for n in range(300)]
    assert sum(" 3leh " in r for r in replies) / len(replies) <= 0.25
    assert spread_on_it("SELECT '3leh' FROM purchases", reply=True) == "SELECT '3leh' FROM purchases"
    for n in range(50):  # a listed name is never respelled, whatever the pick
        named = f"aday sarafet {n} 3and 3layon Cafe?"
        assert spread_on_it(named, names=("3layon Cafe",)) == named
    assert spread_on_it("aday dafa3et 3alay hal shaher?") == "aday dafa3et 3alay hal shaher?"  # already full


def test_her_ft6_lines_get_the_full_forms_through_spelled():
    rows = [decision_row(f"aday def3a 3layon {n} hal shaher?", "SELECT 1", spec=f"ft6-x{n}") for n in range(100)]
    asked = [read_q(spelled(r)) for r in rows]
    assert sum(" 3layon " in q for q in asked) <= 25 and all(" 3layon " in q or " 3alayon " in q or " aalayon " in q
                                                             for q in asked)


def read_q(row):
    from research.dataset.rerender import read_prompt

    return read_prompt(row["messages"][0]["content"]).question


# --- The shop swap and nicknames (an outside review, 2026-11-28): a shop written in a spelling the swap cannot
#     replace ("Carefour", her spelling of Carrefour) is not swapped ---

from research.dataset.fixes import near_spellings  # noqa: E402

CARREFOUR = ["Carrefour", "kerfour", "carfour"]  # the catalogue's spellings, which the swap replaces


def test_her_carefour_is_a_spelling_the_swap_would_miss():
    assert near_spellings("ekher mara rehet 3a Carefour, shu ken el total?", CARREFOUR, ["Carrefour", "Spinneys"]) == [
        "carefour"]
    assert near_spellings("ekher mara rehet 3a Carrefour?", CARREFOUR, ["Carrefour"]) == []  # a listed spelling
    assert near_spellings("ekher mara rehet 3a kerfour?", CARREFOUR, ["Carrefour"]) == []


@pytest.mark.parametrize("question, spellings, listed", [
    ("how much defe3 3al deodorant la halla2?", ["Hallab"], ["Hallab"]),  # Arabizi with a digit: until now
    ("khali 2ale eno Medco a7san", ["Bou Khalil", "boukhalil"], ["Bou Khalil", "Medco"]),  # my uncle, a prefix
    ("aday ro7t 3al cinema bi Cinema Nasr hal sene?", ["Grand Cinemas"], ["Cinéma Nasr"]),  # a kind word
    ("adesh dafa3et bel saydaliye hal shaher?", ["Pharmacie Mazloum", "saydaliyet mazloum"], ["Pharmacie Aziz"]),
    ("ma 3am tefham aalaye, azdi Pharmacie Nasr", ["Pharmacie Nassar"], ["Pharmacie Nasr", "Pharmacie Tohme"]),
    ("kam zyara 3melet 3a Stories hal shaher?", ["Zara"], ["Zara", "Stories"]),  # short names: never guessed
    ("shu jebet mn el coops?", ["Coop"], ["Coop"]),
    ("adesh dafa3et bel saydaliyeh hal shaher?", ["Pharmacie Mazloum", "saydaliyet mazloum"], ["Pharmacie Aziz"]),
    ("aday sarafet 3and Supermarket Hadad?", ["Supermarket Haddad"], ["Supermarket Hadad"]),  # another listed shop
])  # fmt: skip
def test_words_that_only_look_like_a_shop_are_not_taken_for_it(question, spellings, listed):
    assert near_spellings(question, spellings, listed) == []
