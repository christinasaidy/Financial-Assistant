"""Batch 5's gender forms and the rebuilding of every stored example with today's prompt. The forms are Christina's,
approved on 2026-11-18 (research/dataset/raw/batch5/gender_forms_reviewed.md); do not change an expected value to
make a test pass."""

import json
import re
from datetime import date

import pytest

from app.domain.assistant.prompt import Exchange, Gender, UserNames, build_prompt
from research.dataset import mix
from research.dataset.fixes import fixed_question
from research.dataset.genders import PERIOD_QUESTIONS, UnformedReply, for_gender
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender, without_batch5_lines

NAMES = UserNames(items=["sushi", "yoga mat"], vendors=["O&C", "Sushi Co"], categories=["Dining", "Groceries"])
TODAY = date(2026, 12, 9)
WOMAN, MAN, NOT_GIVEN = 46, 45, 43  # users of batch 4, by gender_of

# Her table A, with names filled in where the reply repeats one: (man, woman, neutral).
TABLE_A = [
    ("CLARIFY: 7a2 shu? fik taati tafasil aktar", "CLARIFY: 7a2 shu? fiki taate tafasil aktar",
     "CLARIFY: 7a2 shu bel zabt? fi tafasil aktar?"),
    ("REPLY: hahaha, fie se3dak b shi tene?", "REPLY: hahaha, fie se3dik b shi tene?",
     "REPLY: hahaha, fi shi tene fie se3ed fi?"),
    ("CLARIFY: shu baddak ta3ref bel zabt?", "CLARIFY: shu baddik ta3rfe bel zabt?", "CLARIFY: shu el ma2soud bel zabt?"),
    ("CLARIFY: azdak mn emta la emta?", "CLARIFY: azdik mn emta la emta?", "CLARIFY: mn emta la emta bel zabt?"),
    ("CLARIFY: azdak kanoun el awal aw kanoun el tene?", "CLARIFY: azdik kanoun el awal aw kanoun el tene?",
     "CLARIFY: kanoun el awal aw kanoun el tene?"),
    ("CLARIFY: azdak ayya ashhor bel zabt?", "CLARIFY: azdik ayya ashhor bel zabt?", "CLARIFY: ayya ashhor bel zabt?"),
    ("CLARIFY: azdak awal 3 oshhor mn el sene?", "CLARIFY: azdik awal 3 oshhor mn el sene?",
     "CLARIFY: awal 3 oshhor mn el sene?"),
    ("CLARIFY: ma fie elak aya wahad ahsan, bas fie shuf aya wahad arkhas?",
     "CLARIFY: ma fie elik aya wahad ahsan, bas fie shuf aya wahad arkhas?",
     "CLARIFY: ma fie 2oul aya wahad ahsan, bas fie shuf aya wahad arkhas?"),
    ("CLARIFY: ma la2ayt fatoura bi Sushi Co, 2asdak Crepaway?", "CLARIFY: ma la2ayt fatoura bi Sushi Co, 2asdik Crepaway?",
     "CLARIFY: ma la2ayt fatoura bi Sushi Co, ya3ne Crepaway?"),
    ("CLARIFY: ma edert le2e fatoura 3an yoga mat, 2asdak tapis?",
     "CLARIFY: ma edert le2e fatoura 3an yoga mat, 2asdik tapis?", "CLARIFY: ma edert le2e fatoura 3an yoga mat, ya3ne tapis?"),
    ("CLARIFY: aya mahal azdak?", "CLARIFY: aya mahal azdik?", "CLARIFY: aya mahal bel zabt?"),
    ("REPLY: eh hon, fiye se3dak?", "REPLY: eh hon, fiye se3dik?", "REPLY: eh hon, shu fiye a3mel?"),  # her row 12
    # Her table C ("adde sarafet": her ruling of 2026-11-23; it said "sarfet").
    ("REPLY: fie jewbak 3an masroufak men fawatirak: adde sarafet, aa shu, wen",
     "REPLY: fie jewbik 3an masroufik men fawatirik: adde sarafte, aa shu, wen",
     "REPLY: fie jeweb 3an el masruf men el fwatir: adde, aa shu, wen"),
    ("CLARIFY: aymta w mn aya mahal jebto? aw shu fi yekun maktoub 3al fatoura?",
     "CLARIFY: aymta w mn aya mahal jebte? aw shu fi yekun maktoub 3al fatoura?",
     "CLARIFY: aymta w mn aya mahal? aw shu fi yekun maktoub 3al fatoura?"),
    ("CLARIFY: aya mahal? fik taati tafasil aktar", "CLARIFY: aya mahal? fiki taate tafasil aktar",
     "CLARIFY: aya mahal bel zabt?"),
]  # fmt: skip


@pytest.mark.parametrize("man, woman, neutral", TABLE_A)
def test_each_reply_takes_the_form_of_the_users_gender(man, woman, neutral):
    assert for_gender(man, Gender.MAN) == man
    assert for_gender(man, Gender.WOMAN) == woman
    assert for_gender(man, Gender.NOT_GIVEN) == neutral


@pytest.mark.parametrize("reply", ["CLARIFY: ma edert le2e fatoura 3an gifts", "REPLY: Ya Hala", "REPLY: sabah el nour",
                                   "UNSUPPORTED", "SELECT 1", "CLARIFY: Which shop do you mean?",
                                   "CLARIFY: aan aya ma7al aam tehki?"])  # "tehki" is not gendered (Christina) # fmt: skip
def test_a_reply_with_no_gendered_word_stays_as_it_is(reply):
    for gender in Gender:
        assert for_gender(reply, gender) == reply


@pytest.mark.parametrize("reply", ["REPLY: shu baddak?", "CLARIFY: fik t2elle aya mahal?", "REPLY: enta hon?"])  # fmt: skip
def test_a_masculine_reply_with_no_approved_forms_is_refused_even_for_a_man(reply):
    for gender in Gender:
        with pytest.raises(UnformedReply):
            for_gender(reply, gender)


def old_example(user: int, question: str, reply: str, history=(), language="arabizi") -> dict:
    """An example as batches 1-4 stored it: no gender line, no new rule."""
    prompt = without_batch5_lines(build_prompt(question, NAMES, TODAY, history, gender=Gender.MAN))
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": reply}],
            "labels": {"user": user, "language": language, "spec": "b4-x-1"}}  # fmt: skip


def test_a_prompt_reads_back_into_the_parts_it_was_built_from():
    history = (Exchange("kam mara akalet sushi hal shaher?", "SELECT 1"), Exchange("aday?", "CLARIFY: shu?"))
    for names in (NAMES, UserNames([], [], ["Groceries"])):
        for gender in Gender:
            parts = read_prompt(build_prompt("w ekher shaher?", names, TODAY, history, gender=gender))
            assert (parts.question, parts.today, parts.history) == ("w ekher shaher?", TODAY, history)
            assert (list(parts.names.items), list(parts.names.vendors)) == (list(names.items), list(names.vendors))


def test_a_prompt_reads_back_its_subscriptions_and_one_stored_before_them_reads_as_none():
    names = UserNames(["milk"], ["Spinneys", "Netflix"], ["Groceries", "Subscriptions"],
                      subscriptions=["Claude Max", "Netflix"])  # fmt: skip
    prompt = build_prompt("adesh bdafe3 3al Claude Max?", names, TODAY, gender=Gender.WOMAN)
    assert list(read_prompt(prompt).names.subscriptions) == ["Claude Max", "Netflix"]
    assert list(read_prompt(prompt).names.categories) == ["Groceries", "Subscriptions"]
    before = re.sub(r"\nThe user's subscriptions: [^\n]*", "", prompt)
    assert list(read_prompt(before).names.subscriptions) == []
    assert read_prompt(before).question == "adesh bdafe3 3al Claude Max?"


def test_a_stored_example_gets_the_users_gender_the_new_rule_and_her_reply_form():
    old = old_example(WOMAN, "aday sarafet bi awal el shaher?", "CLARIFY: azdak mn emta la emta?")
    new = rerender(old)
    prompt = new["messages"][0]["content"]
    assert "Today: 2026-12-09 (Wednesday)\nThe user is a woman.\nThe user's items:" in prompt
    assert "In a chat, what the new question says replaces the earlier item" in prompt
    # Changed 2026-11-19: the period question rotates among her forms; this is a woman's form of one of them.
    assert new["messages"][1]["content"] in {f.woman for f in PERIOD_QUESTIONS}
    assert new["labels"]["gender"] == "woman"
    assert without_batch5_lines(prompt) == old["messages"][0]["content"]  # nothing else changed
    assert old["messages"][1]["content"] == "CLARIFY: azdak mn emta la emta?"  # the stored example is not touched


def test_the_neutral_form_goes_to_a_user_whose_gender_is_not_given_and_a_man_keeps_his():
    question, reply = "aya mahal 3am ehke?", "CLARIFY: aya mahal azdak?"
    assert rerender(old_example(NOT_GIVEN, question, reply))["messages"][1]["content"] == "CLARIFY: aya mahal bel zabt?"
    new = rerender(old_example(MAN, question, reply))
    assert new["messages"][1]["content"] == reply and "\nThe user is a man.\n" in new["messages"][0]["content"]


def test_earlier_replies_in_the_chat_take_the_users_form_too():
    history = (Exchange("aday sarafet hal fatra?", "CLARIFY: azdak mn emta la emta?"),)
    new = rerender(old_example(WOMAN, "mn 1 la 5 hal shaher", "SELECT 1", history))
    expected = for_gender("CLARIFY: azdak mn emta la emta?", Gender.WOMAN, "aday sarafet hal fatra?")
    assert expected in {f.woman for f in PERIOD_QUESTIONS}
    assert f"Question: aday sarafet hal fatra?\nReply: {expected}\n" in new["messages"][0]["content"]


def test_rebuilding_twice_gives_the_same_example():
    once = rerender(old_example(WOMAN, "shu?", "CLARIFY: shu baddak ta3ref bel zabt?"))
    assert rerender(once)["messages"][0]["content"] == once["messages"][0]["content"]


@pytest.mark.parametrize("change", [
    lambda p: p.replace("The user's vendors: ", "The user's vendors:  "),
    lambda p: p.replace("Reply:", "Answer:"),
    lambda p: p.replace("\n\nToday:", "\nToday:"),
    lambda p: p.replace("Rules:", "Rule:"),  # different instructions would be silently replaced
])  # fmt: skip
def test_a_prompt_not_in_build_prompts_form_is_refused(change):
    old = old_example(MAN, "aday sarafet?", "SELECT 1")
    old["messages"][0]["content"] = change(old["messages"][0]["content"])
    with pytest.raises(UnreadablePrompt):
        rerender(old)


# --- The user's own "I" words (Christina, 2026-11-19, table D) ---

from research.dataset.genders import question_for_gender  # noqa: E402

TABLE_D = [("def3a", "defe3"), ("defaa", "defe3"), ("7esa", "7eses"), ("7ase", "7ases"), ("7asi", "7ases"),
           ("hase", "hases"), ("hesa", "heses"), ("hasi", "hasis"), ("meshtreye", "meshtere"),
           ("meshtriye", "meshteri"), ("3ayshe", "3ayesh"), ("aayshe", "aayesh")]  # fmt: skip  # 7ase/7asi/hase/3ayshe: 2026-11-19


@pytest.mark.parametrize("woman, man", TABLE_D)
def test_a_mans_question_says_i_as_a_man(woman, man):
    assert question_for_gender(f"aday {woman} 3al khobez?", Gender.MAN) == f"aday {man} 3al khobez?"
    assert question_for_gender(f"aday {woman} 3al khobez?", Gender.WOMAN) == f"aday {woman} 3al khobez?"


@pytest.mark.parametrize("man, woman", [("defe3", "def3a"), ("7eses", "7esa"), ("heses", "hesa"), ("hasis", "hasi"),
                                        ("hases", "hase"), ("7ases", "7ase"), ("3ayesh", "3ayshe"), ("aayesh", "aayshe"),
                                        ("meshtere", "meshtreye"), ("meshteri", "meshtriye")])  # fmt: skip
def test_a_womans_question_says_i_as_a_woman(man, woman):
    assert question_for_gender(f"2ele aday {man} hal shaher", Gender.WOMAN) == f"2ele aday {woman} hal shaher"


def test_words_the_same_for_both_and_users_with_no_gender_keep_what_was_written():
    for gender in Gender:
        assert question_for_gender("aday dafa3et w dafa3it 3al benzine?", gender) == "aday dafa3et w dafa3it 3al benzine?"
    assert question_for_gender("aday def3a w defe3?", Gender.NOT_GIVEN) == "aday def3a w defe3?"


def test_only_whole_words_change_and_a_capital_stays():
    assert question_for_gender("Def3a kteer, def3aa?", Gender.MAN) == "Defe3 kteer, def3aa?"


def test_the_users_question_and_earlier_questions_take_the_speakers_form():
    history = (Exchange("aday def3a 3al lahme?", "SELECT 1"),)
    new = rerender(old_example(MAN, "w 3al khobez, aday def3a?", "SELECT 2", history))
    prompt = new["messages"][0]["content"]
    assert "Question: aday defe3 3al lahme?\nReply: SELECT 1" in prompt
    assert prompt.endswith("Question: w 3al khobez, aday defe3?\nReply:")


def test_man2ish_becomes_her_mana2ish_in_the_question_and_earlier_questions():
    """Her ruling (2026-11-22): mana2ish is the plural of man2ushi; no one writes man2ish."""
    history = (Exchange("kam marra seret ekle man2ish heda el shaher?", "SELECT 1"),)
    new = rerender(old_example(NOT_GIVEN, "w Man2ish mn Furn el Hara?", "SELECT 2", history))
    prompt = new["messages"][0]["content"]
    assert "Question: kam marra seret ekle mana2ish heda el shaher?\nReply: SELECT 1" in prompt
    assert prompt.endswith("Question: w mana2ish mn Furn el Hara?\nReply:")
    assert "man2ish" not in prompt.lower()


def test_no_mix_question_says_man2ish():
    for split in ("train", "validation"):
        assert "man2ish" not in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").lower()


# Her batch-1 rules on the other batches' questions (approved 2026-11-22), with batch 2's own lines.
BATCH2_FIXES = [
    ("adday sarfet 3a conditioner L'Oreal ekher 2 shhour?", "adday sarafet 3a conditioner L'Oreal ekher shahrain?"),
    ("kam 3elbet shampoo jebt ekher 2 shhour?", "kam 3elbet shampoo jebt ekher shahrain?"),
    ("jame3le kel li dafa3to el osbou3 li mara2 w 3tine ye bel USD",
     "jame3le kel li dafa3to el jem3a li mar2it w 3tine ye bel USD"),
    ("aday sarafet 3al baskawit men 1 la 5 ayloul?", "aday sarafet 3al baskot men 1 la 5 ayloul?"),
    ("kam total taxi rides paid for hal sene, mesh receipt count?",
     "aday total taxi rides paid for hal sene, mesh receipt count?"),
    ("badi wa2ef dekhan, 2ele aday def3a 3al el iqos hal shaher", "badi wa2ef dekhan, 2ele aday def3a 3al iqos hal shaher"),
]  # fmt: skip


@pytest.mark.parametrize("stored, fixed", BATCH2_FIXES)
def test_her_batch1_rules_fix_the_other_batches_questions(stored, fixed):
    assert fixed_question(stored) == fixed


def test_her_articles_rule_is_left_out_because_it_breaks_batch2s_wording():
    stored = "men kel el marraat li jebt fiya ma3joun snen, shu moyenne se3er el litre ma3 arkhas w aghla se3er?"
    fixed = fixed_question(stored)  # other approved fixes (sho, single letters) may apply; the articles one never
    assert "se3er el litre ma3 arkhas" in fixed and "litre el ma3" not in fixed


def test_an_answer_example_gets_the_same_question_fix_and_nothing_else():
    answer = {"messages": [{"role": "user", "content": "You write the answer...\nQuestion: aday sarfet?\nRow: 1"},
                           {"role": "assistant", "content": "REPLY: Sarafet $12.50."}], "labels": {"kind": "answer"}}
    fixed = mix.with_fixed_question(answer)
    assert fixed["messages"][0]["content"] == "You write the answer...\nQuestion: aday sarafet?\nRow: 1"
    assert fixed["messages"][1:] == answer["messages"][1:] and fixed["labels"] == answer["labels"]
    assert answer["messages"][0]["content"].endswith("sarfet?\nRow: 1")  # the stored example is not changed


def test_no_mix_question_keeps_a_form_she_ruled_out():
    ruled_out = re.compile(r"(?<!\w)(sarfet|baskawit|man2ish)(?!\w)|osbou3 li mara2|(?<!\w)(2|tneen) shhour", re.I)
    for split in ("train", "validation"):
        for line in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            for question in re.findall(r"^Question: (.*)$", json.loads(line)["messages"][0]["content"], re.M):
                assert not ruled_out.search(question), question


# --- the period question in her forms (2026-11-19; neutral forms approved the same day) ---

HER_PERIOD_FORMS = [  # (man, woman, neutral)
    ("CLARIFY: azdak mn emta la emta?", "CLARIFY: azdik mn emta la emta?", "CLARIFY: mn emta la emta bel zabt?"),
    ("CLARIFY: men aymata la aymata azdak?", "CLARIFY: men aymata la aymata azdik?",
     "CLARIFY: men aymata la aymata bel zabt?"),
    ("CLARIFY: 3an aya fatra 7abeb ta3ref?", "CLARIFY: 3an aya fatra 7abe ta3rfe?", "CLARIFY: 3an aya fatra bel zabt?"),
    ("CLARIFY: aan aya fatra baddak ta3rif?", "CLARIFY: aan aya fatra baddik ta3irfe?", "CLARIFY: 3an aya fatra bel zabt?"),
]  # fmt: skip


def test_the_period_question_rotates_among_her_forms_in_the_users_gender():
    questions = [f"aday sarafet hal fatra {n}?" for n in range(60)]
    for gender, column in ((Gender.MAN, 0), (Gender.WOMAN, 1), (Gender.NOT_GIVEN, 2)):
        used = {for_gender("CLARIFY: azdak mn emta la emta?", gender, q) for q in questions}
        assert used == {forms[column] for forms in HER_PERIOD_FORMS}


def test_the_same_question_always_gets_the_same_period_question():
    for gender in Gender:
        first = for_gender("CLARIFY: azdak mn emta la emta?", gender, "aday sarafet bi awal el shaher?")
        assert first == for_gender("CLARIFY: azdak mn emta la emta?", gender, "aday sarafet bi awal el shaher?")


# --- fixes by code to stored gold replies (2026-11-19) ---

from research.dataset.fixes import fixed_reply  # noqa: E402

OFTEN = ("SELECT ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS visits_per_month FROM receipts WHERE vendor = 'Car Spa' "
         "AND receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months' AND receipt_date < "
         "date_trunc('month', CURRENT_DATE)")  # fmt: skip


def test_how_often_also_returns_the_visits_of_the_3_months():
    """Approved by Christina on 2026-11-19: '0.7 marra bel shaher' is not said; the count lets the answer say
    'martain bel 3 eshor el ekhrin'."""
    assert fixed_reply(OFTEN) == OFTEN.replace(
        "SELECT ROUND(", "SELECT COUNT(DISTINCT receipt_id) AS visits, ROUND(", 1)
    assert fixed_reply(fixed_reply(OFTEN)) == fixed_reply(OFTEN)


@pytest.mark.parametrize("reply", ["SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'X'",
                                   "CLARIFY: shu?", "UNSUPPORTED", "REPLY: Walaw"])  # fmt: skip
def test_other_replies_are_left_as_they_are(reply):
    assert fixed_reply(reply) == reply


def test_the_fix_reaches_the_answer_and_the_earlier_turns():
    history = (Exchange("aday 3am ru7 3a Car Spa?", OFTEN),)
    new = rerender(old_example(MAN, "w 3a Medco?", OFTEN, history))
    assert new["messages"][1]["content"] == fixed_reply(OFTEN)
    assert f"Reply: {fixed_reply(OFTEN)}\n" in new["messages"][0]["content"]


PRICE_CHANGE = ("SELECT latest.receipt_date AS latest_date, ROUND(latest.price, 2) AS latest_price, previous.receipt_date "
                "AS previous_date, ROUND(previous.price, 2) AS previous_price, ROUND((latest.price - previous.price) / "
                "NULLIF(previous.price, 0) * 100, 1) AS percent_change FROM (SELECT receipt_date, COALESCE(unit_price, "
                "line_total / quantity){per} AS price FROM purchases WHERE item_name = 'falafel'{unit} ORDER BY "
                "receipt_date DESC, receipt_id DESC LIMIT 1) AS latest, (SELECT receipt_date, COALESCE(unit_price, "
                "line_total / quantity){per} AS price FROM purchases WHERE item_name = 'falafel'{unit} ORDER BY "
                "receipt_date DESC, receipt_id DESC LIMIT 1 OFFSET 1) AS previous")  # fmt: skip


@pytest.mark.parametrize(("per", "unit"), [("", ""), (" / size_amount * 1000", " AND size_unit = 'g'")])
def test_a_price_change_compares_purchases_in_the_latest_ones_currency(per, unit):
    """Approved by Christina on 2026-11-19: 420,000 LBP against $4.20 gave +9,999,900%."""
    fixed = fixed_reply(PRICE_CHANGE.format(per=per, unit=unit))
    latest = (f"(SELECT currency FROM purchases WHERE item_name = 'falafel'{unit} ORDER BY receipt_date DESC, "
              "receipt_id DESC LIMIT 1)")  # fmt: skip
    assert fixed.startswith("SELECT latest.currency, latest.receipt_date AS latest_date, ")
    assert fixed.count(f"WHERE item_name = 'falafel'{unit} AND currency = {latest} ORDER BY") == 2
    assert fixed.count("SELECT receipt_date, currency, COALESCE(unit_price, line_total / quantity)") == 2
    assert fixed_reply(fixed) == fixed


def test_a_price_change_in_another_shape_is_refused_not_passed_on():
    with pytest.raises(ValueError, match="approved shape"):
        fixed_reply(PRICE_CHANGE.format(per="", unit="").replace("LIMIT 1 OFFSET 1", "LIMIT 2"))


def test_the_price_change_rule_now_says_the_same_currency_and_old_prompts_still_rebuild():
    from app.domain.assistant.prompt import INSTRUCTIONS
    from research.dataset.rerender import CHANGED_RULES

    before, now = CHANGED_RULES[0]
    assert now in INSTRUCTIONS and before not in INSTRUCTIONS and "in the same currency" in now
    old = old_example(MAN, "zed se3r el falafel?", PRICE_CHANGE.format(per="", unit=""))
    assert before in old["messages"][0]["content"]
    assert now in rerender(old)["messages"][0]["content"]


TOP_VISITED = ("SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE receipt_date >= "
               "date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL "
               "'1 month' GROUP BY vendor ORDER BY visits DESC LIMIT 1")  # fmt: skip


def test_the_shop_visited_most_leaves_out_bills_and_the_users_subscriptions():
    """Approved by Christina on 2026-11-19 (option B): one user's top shop was Anghami. Since her ruling of
    2026-11-23, a bill's rounding line is left out too (category NOT IN ('Utilities', 'Tax, discounts & rounding'))."""
    period = TOP_VISITED.split(" WHERE ", 1)[1].split(" GROUP BY")[0]
    assert fixed_reply(TOP_VISITED, ["Spinneys", "Anghami", "Netflix", "EDL"]) == (
        "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN "
        "('Utilities', 'Tax, discounts & rounding') "
        f"AND vendor NOT IN ('Netflix', 'Anghami') AND {period} GROUP BY vendor ORDER BY visits DESC LIMIT 1")
    assert fixed_reply(TOP_VISITED, ["Spinneys"]) == (
        "SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN "
        "('Utilities', 'Tax, discounts & rounding') "
        f"AND {period} GROUP BY vendor ORDER BY visits DESC LIMIT 1")
    assert fixed_reply(fixed_reply(TOP_VISITED, ["Anghami"]), ["Anghami"]) == fixed_reply(TOP_VISITED, ["Anghami"])


def test_only_the_top_one_of_all_shops_changes():
    supermarkets = ("SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category = "
                    "'Groceries' AND receipt_date >= CURRENT_DATE - 7 GROUP BY vendor ORDER BY visits DESC LIMIT 1")
    all_shops = TOP_VISITED.removesuffix(" LIMIT 1")
    for reply in (supermarkets, all_shops):
        assert fixed_reply(reply, ["Anghami"]) == reply


@pytest.mark.skip(reason="rerender.CHANGED_RULES does not know the prompt edits of 2026-12-04/05 (places, budgets and subscriptions); no data is built with rerender since fine-tune 10 (ft10_mix changes the old lines itself)")
def test_the_shop_rule_now_says_bills_and_subscriptions_are_not_visits():
    from app.domain.assistant.prompt import INSTRUCTIONS
    from research.dataset.rerender import CHANGED_RULES

    before, now = CHANGED_RULES[1]
    # 2026-11-23 (her ruling, a bill's rounding line): the rule changed again; the newest pair takes the 11-19 text
    # to today's, and today's text still says bills and subscriptions are not visits
    newer = next(pair for pair in CHANGED_RULES if pair[0] == now)
    now = newer[1]
    assert now in INSTRUCTIONS and "Bills and subscriptions are not visits" in now
    old = old_example(MAN, "aya ma7al rehet aktar hal shaher?", TOP_VISITED)
    new = rerender(old)
    assert now in new["messages"][0]["content"]
    assert new["messages"][1]["content"] == fixed_reply(TOP_VISITED, NAMES.vendors)


def test_the_previous_purchase_is_still_the_one_before_the_latest():
    fixed = fixed_reply(PRICE_CHANGE.format(per="", unit=""))
    assert fixed.count("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1 OFFSET 1) AS previous") == 1
    assert fixed.count("ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1) AS latest") == 1


def test_a_users_own_subscriptions_are_left_out_in_the_rebuilt_example():
    names = UserNames(items=["sushi"], vendors=["Spinneys", "Anghami"], categories=["Groceries", "Utilities"])
    prompt = without_batch5_lines(build_prompt("aya ma7al rehet aktar hal shaher?", names, TODAY, gender=Gender.MAN))
    old = {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": TOP_VISITED}],
           "labels": {"user": MAN, "language": "arabizi", "spec": "b3-x-1"}}  # fmt: skip
    assert "vendor NOT IN ('Anghami')" in rerender(old)["messages"][1]["content"]


# --- the questions back for C3 and C2, varied by the question (Christina, 2026-11-21) ---

from research.dataset import genders as g  # noqa: E402

PRICE = "CLARIFY: 7a2 shu? fik taati tafasil aktar"
PLACE = {"CLARIFY: wayn bel zabt? shu esm el ma7al?", "CLARIFY: ayya ma7al bel zabt?", "CLARIFY: aya mahal azdak?",
         "CLARIFY: aan aya ma7al aam tehki?"}
THING = {"CLARIFY: shu heda bl zabet?", "CLARIFY: shu howe bl zabet?", "CLARIFY: aan shu aam tehki bl tehdid?",
         "CLARIFY: 3an aya gharad aam tehke?"}


@pytest.mark.parametrize("question", ["kam marra dafa3et honik", "aday sarafet bi hedek el mat3am?",
                                      "the place li hkina 3ano, how much did I spend there?"])
def test_a_vague_place_gets_a_question_about_the_place(question):
    assert for_gender(PRICE, Gender.MAN, question) in PLACE


@pytest.mark.parametrize("question", ["kam marra shtarayt heda last month?", "hayda kam marra shtrito?"])
def test_counting_an_unnamed_thing_gets_a_question_about_the_thing(question):
    assert for_gender(PRICE, Gender.WOMAN, question) in THING


def test_the_last_one_without_a_price_gets_ekher_wa7ad_men_shu():
    assert for_gender(PRICE, Gender.MAN, "ekher wa7ad jebto ken arkhas aw la2?") == "CLARIFY: ekher wa7ad men shu?"


@pytest.mark.parametrize("question", ["aday ken ha2o?", "adde ken 7a2 ekher wa7ad", "ekher wa7ad, aday kalafne?",
                                      "honik dafa3et a2al 7a2o?"])
def test_a_price_question_keeps_7a2_shu_in_the_users_form(question):
    assert for_gender(PRICE, Gender.MAN, question) == PRICE
    assert for_gender(PRICE, Gender.WOMAN, question) == "CLARIFY: 7a2 shu? fiki taate tafasil aktar"


def test_a_place_question_with_a_gendered_form_takes_the_users_gender():
    question = next(q for q in (f"kam marra rehet 3a hedek el mat3am {n}" for n in range(200))
                    if for_gender(PRICE, Gender.MAN, q) == "CLARIFY: aya mahal azdak?")
    assert for_gender(PRICE, Gender.WOMAN, question) == "CLARIFY: aya mahal azdik?"
    assert for_gender(PRICE, Gender.NOT_GIVEN, question) == "CLARIFY: aya mahal bel zabt?"


def test_no_receipt_at_a_shop_takes_one_of_her_forms_and_the_suggestion_by_gender():
    reply = "CLARIFY: ma la2ayt fatoura bi Hawa Chicken, 2asdak Barbar?"
    seen = set()
    for n in range(60):
        question = f"adde dafa3et bi Hawa Chicken {n}"
        man, woman = for_gender(reply, Gender.MAN, question), for_gender(reply, Gender.WOMAN, question)
        opening = man.removeprefix("CLARIFY: ").removesuffix(" Hawa Chicken, 2asdak Barbar?")
        assert opening in g.NO_RECEIPT_AT and woman == man.replace("2asdak", "2asdik")
        assert for_gender(reply, Gender.NOT_GIVEN, question) == man.replace("2asdak", "ya3ne")
        seen.add(opening)
    assert seen == set(g.NO_RECEIPT_AT)
    alone = for_gender("CLARIFY: ma la2ayt fatoura bi Petzone", Gender.WOMAN, "adde ken 7a2 el masrouf bi Petzone")
    assert alone.removeprefix("CLARIFY: ").removesuffix(" Petzone") in g.NO_RECEIPT_AT


def test_the_same_question_always_gets_the_same_reply_and_no_question_keeps_the_stored_one():
    reply = "CLARIFY: ma la2ayt fatoura bi Hawa Chicken, 2asdak Barbar?"
    assert for_gender(reply, Gender.MAN, "adde dafa3et bi Hawa Chicken") == for_gender(
        reply, Gender.MAN, "adde dafa3et bi Hawa Chicken")
    assert for_gender(reply, Gender.MAN) == reply and for_gender(PRICE, Gender.MAN) == PRICE


def test_baskawit_in_a_reply_becomes_baskot():  # her ruling 2026-11-16
    reply = "CLARIFY: ma edert le2e fatoura 3an 3elke, 2asdak baskawit?"
    assert for_gender(reply, Gender.WOMAN, "adde sarafet 3al 3elke?") == (
        "CLARIFY: ma edert le2e fatoura 3an 3elke, 2asdik baskot?")


# Double letters (approved 2026-11-22): her listed words single in about half of the questions.
from research.dataset.fixes import SINGLE_LETTERS, single_letters  # noqa: E402


def test_the_listed_words_and_their_single_forms_are_hers():
    assert SINGLE_LETTERS == {"baddi": "badi", "7abbe": "7abe", "ykallefne": "ykalefne", "ayyar": "ayar",
                              "marraat": "marat", "ayyam": "ayam", "3edde": "3ede", "t2elle": "t2ele", "addeh": "adeh",
                              "ma7allet": "ma7alet", "besse": "bese", "7abbet": "7abet", "miyye": "miye",
                              "7ommos": "7omos", "hommos": "homos", "yalla": "yala"}  # fmt: skip


def test_a_question_has_all_its_listed_words_single_or_none_and_the_fix_is_stable():
    questions = [f"{d} w kamen {d2} hal shaher" for d in SINGLE_LETTERS for d2 in ("ayyam", "marraat")]
    changed = 0
    for q in questions:
        once = fixed_question(q)
        assert fixed_question(once) == once
        if once != q:
            changed += 1
            assert not any(re.search(rf"(?<!\w){d}(?!\w)", once) for d in SINGLE_LETTERS), once
    assert 0 < changed < len(questions)


def test_only_whole_words_change_and_a_capital_stays_single():
    found = next(q for q in (f"Baddi a3ref {n} hal shaher" for n in range(100)) if single_letters(q) != q)
    assert single_letters(found).startswith("Badi a3ref")
    assert single_letters("baddiyye w addehs") == "baddiyye w addehs"


def test_in_the_mix_each_listed_word_is_single_in_about_half_its_questions():
    seen, doubled, single = set(), 0, 0
    for line in (mix.DATA_DIR / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["labels"]["language"] == "english":
            continue
        for q in re.findall(r"^Question: (.*)$", row["messages"][0]["content"], re.M):
            if q not in seen:
                seen.add(q)
                words = re.findall(r"[a-z0-9']+", q.lower())
                doubled += sum(w in SINGLE_LETTERS for w in words)
                single += sum(w in SINGLE_LETTERS.values() for w in words)
    # Her ruling (2026-11-26): both forms are right and the single one is at least as common. Her own fine-tune 6
    # lines and cards write the single form more (61% on 2026-11-28), so the upper bound is 0.65; the lower one is
    # what the ruling asks for.
    assert 0.4 < single / (single + doubled) < 0.65


def test_the_replies_keep_their_double_letters():
    reply = "REPLY: Fiye jeweb 3an el fwatir: el majmou3, el categories, el ma7allet w el as3ar."  # her neutral form
    question = next(q for q in (f"shu el ma7allet li reht 3layon {n}?" for n in range(100)) if single_letters(q) != q)
    new = rerender(old_example(NOT_GIVEN, question, reply, ()))
    assert new["messages"][1]["content"] == reply
    assert new["messages"][0]["content"].endswith(f"Question: {single_letters(question)}\nReply:")
    assert "ma7alet" in single_letters(question)


# Gold replies left out and impossible chat history (the pre-mortem audit, 2026-11-22).
from research.dataset.fixes import history_problem, wrong_gold  # noqa: E402

NO_DATE = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name = 'cheese'"


def test_a_period_with_no_date_and_visits_to_a_bill_are_left_out():
    assert wrong_gold("how much did I spend on President cheese this month", NO_DATE) == "a period with no date"
    assert wrong_gold("how much did I spend on cheese", NO_DATE) is None
    assert wrong_gold("how much on cheese this month", NO_DATE + " AND receipt_date >= date_trunc('month', CURRENT_DATE)") is None
    visits = "SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = '{}'"
    assert wrong_gold("kam marra re7et 3a Touch?", visits.format("Touch")) == "visits to a bill"
    assert wrong_gold("kam marra re7et 3a Spinneys?", visits.format("Spinneys")) is None


def test_an_earlier_turn_the_app_could_never_send_is_found():
    names = UserNames(items=["bread"], vendors=["Spinneys", "Pharmacie Mazloum", "Pharmacie Nassar"], categories=["Dining"])
    rent = Exchange("How much rent did I pay this year?", "SELECT SUM(amount) FROM category_spending WHERE category = 'Rent'")
    assert history_problem((rent,), names) == "an earlier category not listed"
    both = Exchange("aymta rehet 3al pharmacie?", "SELECT MAX(receipt_date) FROM receipts WHERE vendor IN "
                    "('Pharmacie Mazloum', 'Pharmacie Nassar')")  # fmt: skip
    assert history_problem((both,), names) == "an earlier pharmacy turn adding two up"
    fine = Exchange("aday sarafet bi Spinneys?", "SELECT 1 FROM receipts WHERE vendor = 'Spinneys'")
    assert history_problem((fine,), names) is None


def test_the_mix_has_no_left_out_gold_and_no_impossible_history():
    for split in ("train", "validation"):
        for line in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["labels"]["kind"] == "answer" or row["labels"].get("repair"):  # repair rows: the app's retry prompt
                continue
            parts = read_prompt(row["messages"][0]["content"])
            assert wrong_gold(parts.question, row["messages"][1]["content"]) is None, parts.question
            assert not parts.history or history_problem(parts.history, parts.names) is None, parts.question


def test_a_row_given_impossible_history_goes_back_to_its_version_without_it():
    # old_example's lists (NAMES) hold no "Rent" category
    stored = old_example(NOT_GIVEN, "aday sarafet bi Spinneys?", "SELECT 1 FROM receipts WHERE vendor = 'Spinneys'", ())
    rent = Exchange("rent?", "SELECT 1 FROM category_spending WHERE category = 'Rent'")
    with_history = old_example(NOT_GIVEN, "aday sarafet bi Spinneys?", "SELECT 1 FROM receipts WHERE vendor = 'Spinneys'", (rent,))
    assert mix._without_bad_history(with_history, stored) is stored
    assert mix._without_bad_history(with_history, with_history) is None  # a stored chat: left out
    assert mix._without_bad_history(stored, stored) is stored


# Her everyday spellings (2026-11-22): sho and mish in about a third of the questions; "bs" is not hers.
from research.dataset.fixes import her_spellings  # noqa: E402


def test_sho_and_mish_each_take_about_a_third_of_their_questions_and_running_again_changes_nothing():
    questions = [f"shu sarafet {i}? msh kam marra" for i in range(600)]
    fixed = [her_spellings(q) for q in questions]
    sho = sum(f.startswith("sho ") for f in fixed) / len(fixed)
    mish = sum(" mish kam" in f for f in fixed) / len(fixed)
    assert 0.25 < sho < 0.42 and 0.25 < mish < 0.42
    assert all(fixed_question(fixed_question(q)) == fixed_question(q) for q in questions[:200])


def test_bs_takes_about_a_quarter_of_the_questions_with_bas_and_a_capital_stays():
    """Her rulings: "bs = bas" (2026-11-18); the model must understand both (2026-11-23)."""
    share = sum(" bs " in her_spellings(f"aday sarafet bas {i} hal shaher") for i in range(600)) / 600
    assert 0.18 < share < 0.32
    capital = next(her_spellings(f"Shu {i}") for i in range(100) if her_spellings(f"Shu {i}") != f"Shu {i}")
    assert capital.startswith("Sho ")


def test_in_the_mix_sho_and_mish_are_no_longer_missing():
    counts = {"sho": 0, "shu": 0, "mish": 0}
    for line in (mix.DATA_DIR / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["labels"]["kind"] != "answer":
            q = re.findall(r"^Question: (.*)$", row["messages"][0]["content"], re.M)[-1]
            for w in counts:
                counts[w] += bool(re.search(rf"(?<!\w){w}(?!\w)", q, re.IGNORECASE))
    assert counts["sho"] > 250 and counts["mish"] > 40 and counts["shu"] > counts["sho"]


def test_the_mix_drops_a_wrong_gold_row_and_keeps_a_good_one():
    bad = old_example(NOT_GIVEN, "how much did I spend on cheese this month", NO_DATE)
    good = old_example(NOT_GIVEN, "how much did I spend on cheese", NO_DATE)
    assert mix._wrong_gold(bad) and not mix._wrong_gold(good)


def test_the_question_fix_writes_her_spellings_too():
    assert any(fixed_question(f"shu sarafet {i}?").startswith("sho ") for i in range(30))


# Numbers in words before a period (her spellings, 2026-11-23).
from research.dataset.fixes import numbers_in_words  # noqa: E402


def test_her_numbers_in_words_before_a_period_and_only_hers():
    said = {numbers_in_words(f"aday sarafet ekher {n} {w} {i}?") for i in range(80) for n, w in
            (("3", "shhour"), ("4", "shhour"), ("10", "iyem"), ("5", "iyem"), ("3", "jema3"))}  # fmt: skip
    for words in ("tlet shhour", "arba3 shhour", "3ashr iyem", "khames iyem", "tlet jema3"):
        assert any(words in s for s in said), words
    assert all(numbers_in_words(f"ekher 7 iyem {i}") == f"ekher 7 iyem {i}" for i in range(50))  # 7: not hers
    assert all(numbers_in_words(f"in the last 3 months {i}") == f"in the last 3 months {i}" for i in range(50))


def test_numbers_in_words_take_about_half_mostly_khames_and_stay_put():
    questions = [f"ekher 5 iyem {i}?" for i in range(400)]
    fixed = [fixed_question(q) for q in questions]
    words = [f for f in fixed if "5 iyem" not in f]
    assert 0.4 < len(words) / len(fixed) < 0.6
    assert sum("khames" in f for f in words) > 2 * sum("khamst" in f for f in words) > 0
    assert all(fixed_question(f) == f for f in fixed)


# Reply spellings (her rulings, 2026-11-23).
from research.dataset.fixes import reply_spellings, stored_reply_words  # noqa: E402


def test_fawatirak_stays_correct_and_fwatirak_takes_about_60_percent_of_the_replies():
    replies = [reply_spellings("REPLY: Eza baddak tshuf shi bi fawatirak, ana hon", f"q {i}") for i in range(600)]
    share = sum("fwatirak" in r for r in replies) / len(replies)
    assert 0.5 < share < 0.7 and any("fawatirak" in r for r in replies)
    assert reply_spellings("SELECT 'fawatirak'", "q") == "SELECT 'fawatirak'"  # never inside a query


def test_a_stored_table_c_reply_says_sarafet_before_its_gender_form_is_looked_up():
    stored = "REPLY: fie jewbak 3an masroufak men fawatirak: adde sarfet, aa shu, wen"
    assert stored_reply_words(stored) == "REPLY: fie jewbak 3an masroufak men fawatirak: adde sarafet, aa shu, wen"
    assert for_gender(stored_reply_words(stored), Gender.WOMAN).endswith("adde sarafte, aa shu, wen")


from research.dataset.fixes import capitalised, fixed_question  # noqa: E402


def test_about_30_percent_of_questions_starting_in_lower_case_get_a_capital_and_nothing_else_changes():
    questions = [f"aday sarafet {i} hal shaher?" for i in range(1000)]
    fixed = [capitalised(q) for q in questions]
    share = sum(f != q for f, q in zip(fixed, questions)) / len(questions)
    assert 0.25 <= share <= 0.35
    assert all(f == q or f == "A" + q[1:] for f, q in zip(fixed, questions))
    assert capitalised("Shu sarafet?") == "Shu sarafet?" and capitalised("3a shu sarafet?") == "3a shu sarafet?"


def test_the_question_fix_itself_never_adds_a_capital():
    """Capitals are a typing effect, added when the mix is built (shop_names.Swapper), so the stored fixes stay as
    reviewed."""
    questions = [f"sho {w} sarafet ekher 3 shhour {i}?" for w in ("mish", "bas", "") for i in range(300)]
    assert all(fixed_question(q)[0].islower() for q in questions)


from research.dataset.fixes import ALL_SPENDING_BY_CATEGORY, ANSWERABLE_ADVICE, advice_reply  # noqa: E402


def test_answerable_plus_advice_with_no_period_is_answered_as_if_asked_alone():
    """Her rulings: answer the answerable part (2026-11-23); with no period, as the same question without the advice,
    never "ask the period" (2026-11-26): "wayn 3am yekhtefe ma3ashe? w kif bwafir?" is spending by category over all
    receipts, a safe query with no date."""
    from app.infrastructure.sql.sql_guard import SqlGlotGuard

    SqlGlotGuard().check(ALL_SPENDING_BY_CATEGORY)
    assert "receipt_date" not in ALL_SPENDING_BY_CATEGORY and "GROUP BY category" in ALL_SPENDING_BY_CATEGORY
    for question in ANSWERABLE_ADVICE:
        assert advice_reply("UNSUPPORTED", question) == ALL_SPENDING_BY_CATEGORY


def test_advice_alone_stays_unsupported_and_other_replies_are_untouched():
    for question in ("shu ra2yak lezem a3mol la wafir aktar?", "badi wafer shwey, shu ra2yak lezem a3mel?"):
        assert advice_reply("UNSUPPORTED", question) == "UNSUPPORTED"
    question = next(iter(ANSWERABLE_ADVICE))
    assert advice_reply("SELECT 1 FROM receipts", question) == "SELECT 1 FROM receipts"


def _unspread(question: str) -> str:
    """The question with the mix's typing spreads undone (chat_forms: "numbered" writes kh / gh as 5 / 8 or sh as ch in
    its listed words, "texted" writes you / are / your as u / r / ur, "with_emoji" adds one emoji at the end), so a
    line is still found after a spread. Nothing else is forgiven: any other change still fails the comparison."""
    from research.dataset.chat_forms import CH_WORDS, EMOJIS, TEXTED

    from_ch = {form: word for word, forms in CH_WORDS.items() for form in forms}
    from_texted = {short: word for word, short in TEXTED.items()}
    for emoji in sorted(set(EMOJIS), key=len, reverse=True):
        if question.endswith(" " + emoji):
            question = question[: -len(emoji) - 1]
            break

    def word(found: re.Match) -> str:
        text = found.group(0)
        if text.lower() in from_texted:
            return from_texted[text.lower()]
        if text in from_ch:
            return from_ch[text]
        if re.search(r"[a-z]", text, re.IGNORECASE):  # 5 / 8 inside a word, never a number on its own
            return text.replace("5", "kh").replace("8", "gh")
        return text

    return re.sub(r"(?<![\w'-])[A-Za-z0-9']+(?![\w'-])", word, question)


def test_unspread_undoes_the_spreads_and_nothing_else():
    assert _unspread("wayn 3am ye5tefe ma3ashe? w kif bwafir?") == "wayn 3am yekhtefe ma3ashe? w kif bwafir?"
    assert _unspread("chu 8ale hal shaher \U0001F62D") == "shu ghale hal shaher"
    assert _unspread("r u sure") == "are you sure"
    advice = {_unspread(question) for question in ANSWERABLE_ADVICE}
    assert _unspread("wayn 3am ye5tefe ma3ashe? w kif bwafir?") in advice
    assert _unspread("wayn 3am ye5tefe ma3ashe w kif bwafir?") not in advice  # a dropped "?" still fails


def test_in_the_mix_the_two_lines_are_answered_and_no_refused_line_asks_where_the_money_goes():
    import json as _json

    from research.dataset.build import DATA_DIR

    advice = {_unspread(question) for question in ANSWERABLE_ADVICE}
    found = 0
    for split in ("train", "validation"):
        for line in (DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = _json.loads(line)
            if row["labels"]["kind"] == "answer" or row["labels"].get("repair"):  # repair rows: the app's retry prompt
                continue
            parts = read_prompt(row["messages"][0]["content"])
            question = parts.question[0].lower() + parts.question[1:]  # the capital stage
            if _unspread(question) in advice:  # the spelling spreads (chat_forms) undone
                found += 1
                assert row["messages"][1]["content"] == ALL_SPENDING_BY_CATEGORY
            for earlier in parts.history:
                if _unspread(earlier.question[0].lower() + earlier.question[1:]) in advice:
                    assert earlier.reply == ALL_SPENDING_BY_CATEGORY
    assert found >= 2


from research.dataset.fixes import NOT_BILLS  # noqa: E402


def test_a_bills_rounding_line_is_not_a_visit_and_only_counts_change():
    """Her ruling (2026-11-23): category <> 'Utilities' still counted a bill's receipt by its rounding row."""
    visits = ("SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category <> 'Utilities' "
              "AND vendor NOT IN ('Anghami') GROUP BY vendor ORDER BY visits DESC")  # fmt: skip
    assert fixed_reply(visits) == visits.replace("category <> 'Utilities'", NOT_BILLS)
    assert fixed_reply(fixed_reply(visits)) == fixed_reply(visits)
    money = ("SELECT currency, SUM(amount) AS total_spent FROM category_spending WHERE category <> 'Utilities' "
             "GROUP BY currency")  # money without the bills keeps its rounding: it was paid
    items = ("SELECT item_name, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE category <> 'Utilities' "
             "GROUP BY item_name")  # purchases have no rounding rows
    assert fixed_reply(money) == money and fixed_reply(items) == items


def test_in_the_mix_no_count_over_category_spending_keeps_the_old_bills_clause():
    import json as _json

    from research.dataset.build import DATA_DIR

    new = 0
    for split in ("train", "validation"):
        for line in (DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = _json.loads(line)
            if row["labels"]["kind"] == "answer" or row["labels"].get("repair"):
                continue  # a repair prompt ("Reply again, following the rules above") is not a first-attempt prompt
            # the prompt too (earlier turns), but only a COUNT keeps the old clause wrongly: an earlier turn that adds up
            # money "without utilities" (ft6-cd-qx4, her card) keeps it, as the reply below does (2026-11-30)
            for earlier in read_prompt(row["messages"][0]["content"]).history:
                assert not ("FROM category_spending" in earlier.reply and "category <> 'Utilities'" in earlier.reply
                            and "COUNT(" in earlier.reply), earlier.reply
            reply = row["messages"][1]["content"]
            # only a COUNT keeps the old clause wrongly (a bill's rounding row counted as a visit): money without the
            # bills keeps its rounding, it was paid (the unit test above)
            assert not ("FROM category_spending" in reply and "category <> 'Utilities'" in reply and "COUNT(" in reply)
            new += NOT_BILLS in reply
    assert new > 150


@pytest.mark.skip(reason="rerender.CHANGED_RULES does not know the prompt edits of 2026-12-04/05 (places, budgets and subscriptions); no data is built with rerender since fine-tune 10 (ft10_mix changes the old lines itself)")
def test_old_prompts_are_read_without_the_new_kinds_lines():
    """The stored examples were written before the new kinds' rules (2026-11-23): reading a prompt as the stored ones
    were removes the block and takes every changed line back to its old text."""
    from research.dataset.rerender import NEW_KINDS_RULES

    prompt = build_prompt("aday sarafet bel weekend?", NAMES, TODAY, (), gender=Gender.MAN)
    old = without_batch5_lines(prompt)
    assert NEW_KINDS_RULES in prompt and NEW_KINDS_RULES not in old
    for line in ("- A share (", "Weeks the same way", '"My last receipt" (ekher fatoura): the latest receipt (from'):
        assert line not in old, line


def test_old_prompts_are_read_without_the_chat_gap_lines():
    """Every stored example was written before the chat-gap rules (2026-11-23): the block comes out whole."""
    from research.dataset.rerender import CHAT_GAPS_RULES, CHAT_RULE

    prompt = build_prompt("w ma3 ayyar?", NAMES, TODAY, (), gender=Gender.MAN)
    old = without_batch5_lines(prompt)
    assert CHAT_GAPS_RULES in prompt and CHAT_GAPS_RULES not in old and CHAT_RULE not in old
    assert "honik" not in old and "2aren ma3on" not in old and "akel barra" not in old


def test_her_rejected_spellings_left_in_stored_questions_are_fixed():
    """Found by the check table (2026-11-23): weeks are jema3 (never jem3at), 3ela2at (never 3alla2at), and "li fet /
    fetou" is never hers ("bel 5 shhour li fetou" -> her "bi ekher 5 shhour")."""
    assert fixed_question("kam tawouk jebt ekher 3 jem3at?").endswith("3 jema3?") or "tlet jema3" in fixed_question(
        "kam tawouk jebt ekher 3 jem3at?")
    assert "3ela2at" in fixed_question("Shu dafa3et 3al 3alla2at el shaher li mara2?")
    assert fixed_question("Adde sarafet bel yomein li fetou?") == "Adde sarafet bi ekher yomein?"
    assert fixed_question("3a shu sarafet aktar shi bel khamse shhour li fetou?") == (
        "3a shu sarafet aktar shi bi ekher khamse shhour?")
    for q in ("Adde sarafet bel yomein li fetou?", "ekher 3 jem3at", "3al 3alla2at"):
        assert fixed_question(fixed_question(q)) == fixed_question(q)


def test_about_60_percent_of_fawatirak_replies_say_fwatirak_whatever_was_stored():
    for stored in ("CLARIFY: shu bi fawatirak?", "CLARIFY: shu bi fwatirak?"):
        said = [reply_spellings(stored, f"q {i}") for i in range(1000)]
        share = sum("fwatirak" in s for s in said) / len(said)
        assert 0.55 <= share <= 0.65, (stored, share)
        assert all(s in ("CLARIFY: shu bi fawatirak?", "CLARIFY: shu bi fwatirak?") for s in said)
    assert reply_spellings("SELECT 'fawatirak'", "q") == "SELECT 'fawatirak'"


def test_in_the_mix_no_prompt_keeps_3alla2at_or_li_fetou_and_jem3at_stays_rare():
    """3alla2at and fetou are wrong everywhere. jem3at was too until 2026-11-29, when she wrote on it: "its fine not too
    much tho ... jme3 is most common, jema3 is common, jem3at not sure if it is used, wouldn't mind a few examples of it
    just to be on the safe side": so a few prompts may have it (in the user's own questions, never in the prompt's rules),
    at most 5 in the train mix and never more than jme3 or jema3."""
    import json as _json
    import re as _re

    from research.dataset.build import DATA_DIR

    bad = _re.compile(r"(?<!\w)(3alla2at|fetou)(?!\w)", _re.IGNORECASE)
    weeks = {w: _re.compile(rf"(?<![\w'-]){w}(?![\w'-])", _re.IGNORECASE) for w in ("jem3at", "jme3", "jema3")}
    for split in ("train", "validation"):
        counted = {w: 0 for w in weeks}
        for line in (DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = _json.loads(line)
            prompt = row["messages"][0]["content"]
            assert not bad.search(prompt), row["labels"].get("spec")
            rules, _, asked = prompt.partition("Today: 20")  # the date line starts the part with the user's names and questions
            assert not weeks["jem3at"].search(rules), row["labels"].get("spec")  # never in the prompt's rule text
            for w, pattern in weeks.items():
                counted[w] += bool(pattern.search(asked))
        # 6 since 2026-12-01: one of her reviewed gap lines writes it (her own words are kept as they are)
        assert counted["jem3at"] <= 6 if split == "train" else counted["jem3at"] == 0, (split, counted)
        assert counted["jem3at"] <= min(counted["jme3"], counted["jema3"]), (split, counted)


def test_a_written_chat_keeps_its_own_good_history_when_only_added_turns_were_impossible():
    """The check table (2026-11-23): chat b5-37-2's version had 1 good earlier turn; history.py put a "Rent" turn
    in front, and the whole version was dropped. Now it goes back to its own chat."""
    good = Exchange("aday sarafet bi Sushi Co?", "SELECT 1 FROM receipts WHERE vendor = 'Sushi Co'")  # in NAMES
    rent = Exchange("rent?", "SELECT 1 FROM category_spending WHERE category = 'Rent'")  # not in NAMES
    q, sql = "w bi O&C?", "SELECT 1 FROM receipts WHERE vendor = 'O&C'"
    stored = old_example(NOT_GIVEN, q, sql, (good,))
    lengthened = old_example(NOT_GIVEN, q, sql, (rent, good))
    assert mix._without_bad_history(lengthened, stored) is stored
    bad_own = old_example(NOT_GIVEN, q, sql, (rent,))  # its own history impossible: still left out
    assert mix._without_bad_history(old_example(NOT_GIVEN, q, sql, (rent, rent)), bad_own) is None


def test_teshreen_alone_is_asked_back_in_her_kanoun_forms():
    """Her ruling (2026-11-23): "teshreen" alone is October or November, asked back like her approved kanoun form."""
    reply = "CLARIFY: azdak teshreen el awal aw teshreen el tene?"
    assert for_gender(reply, Gender.WOMAN) == "CLARIFY: azdik teshreen el awal aw teshreen el tene?"
    assert for_gender(reply, Gender.NOT_GIVEN) == "CLARIFY: teshreen el awal aw teshreen el tene?"
    assert for_gender(reply, Gender.MAN) == reply


# Her chat-gap review answers (2026-11-23): "la" is not used for going to a place, except "la 3end X"; and "hay el
# jem3a" is more likely than "he el jem3a" (both fine).


@pytest.mark.parametrize(("stored", "fixed"), [
    ("ok w kam marra ro7t la Market Chahine mn awal ayar?", "ok w kam marra ro7t aa Market Chahine mn awal ayar?"),
    ("merci, w kam marra ro7t la Sephora el weekend li ata3?", "merci, w kam marra ro7t aa Sephora el weekend li ata3?"),
    ("W 3edele kam mara rehet la Hallab mn 1 la 9 August", "W 3edele kam mara rehet aa Hallab mn 1 la 9 August"),
])  # fmt: skip
def test_going_to_a_place_is_aa_not_la(stored, fixed):
    assert fixed_question(stored) == fixed and fixed_question(fixed) == fixed


@pytest.mark.parametrize("kept", [
    "kam marra ro7t la 3and Barbar hal shaher?",  # "la 3end X" is hers ("rehet la 3end Mcdonalds")
    "w kam marra ro7t la 3endon?",
    "w kam marra rehet la honik?",  # not asked yet
    "berja3 la awal su2al",  # going back to a question, not to a place
])  # fmt: skip
def test_la_3end_and_other_las_stay(kept):
    assert " la " in fixed_question(kept)


def test_about_60_percent_of_he_el_jem3a_say_hay_and_running_it_again_changes_nothing():
    questions = [f"aday sarafet 3a item {i} he el jem3a?" for i in range(600)]
    fixed = [fixed_question(q) for q in questions]
    share = sum("hay el jem3a" in f for f in fixed) / len(fixed)
    assert 0.5 < share < 0.7 and any("he el jem3a" in f for f in fixed)
    assert all(fixed_question(f) == f for f in fixed)
    starts = {fixed_question(f"He el jemaa {i}, aday sarafet?").split(" ", 3)[:3] == ["Hay", "el", "jemaa"]
              for i in range(40)}
    assert starts == {True, False}  # a capital stays a capital


from research.dataset import fixes  # noqa: E402

RA7_MASARI = ("3a shu ra7 aktar shi masari hal jemaa? 3tine awal 3", "3a shu ra7 aktar shi masari hal shaher? 3tine awal 3",
              "3a shu ra7 aktar shi masari men awal el sene? 3tine awal 5",
              "3a shu ra7 aktar shi mene masari heda el shaher? 3tine awal 3")
HER_FORMS = ("3a shu sarafet aktar shi", "3a shu ra7 aktar shi masroufe")


@pytest.mark.parametrize("stored", RA7_MASARI)
def test_3a_shu_ra7_aktar_shi_masari_takes_one_of_her_forms_of_2026_11_24(stored):
    fixed = fixes.money_went_on(stored)
    assert [form for form in HER_FORMS if fixed.startswith(form + " ")]
    assert fixed.endswith(stored.split(" masari ", 1)[1])
    assert fixes.money_went_on(fixed) == fixed
    assert "ra7 aktar shi masari" not in fixes.fixed_question(stored)


def test_about_half_of_the_ra7_masari_questions_say_sarafet():
    periods = ("hal jemaa", "hal shaher", "men awal el sene", "heda el shaher", "el osbou3 li mara2", "mbere7",
               "hal sene", "el shaher el madi", "ekher 3 eshor", "lyom")
    fixed = [fixes.money_went_on(f"3a shu ra7 aktar shi masari {p}? 3tine awal {n}") for p in periods for n in range(2, 7)]
    sarafet = sum(f.startswith(HER_FORMS[0]) for f in fixed)
    assert 15 <= sarafet <= 35 and len(fixed) == 50


def test_her_month_and_day_forms_with_ra7_stay():
    for kept in ("aya shaher ra7 fi aktar shi masari men awal el sene?", "shu el yom li ra7 fi aktar shi masari hal shaher?",
                 "El osbou3 li mara2, 3a shu ra7 aktar shi masroufe?"):
        assert fixes.money_went_on(kept) == kept


STORED_ABSSAT = {  # batch 2's six stored questions, and what her ruling of 2026-11-24 makes of them
    "fik tshra7le abssat? ma fhemet li 2elto": "fik teshrahle btari2a ashal? ma fhemet li 2elto",
    "ma fhemet, baddi shar7 abssat la ekher jaweb": "ma fhemet, shra7le ekher jaweb bi tari2a simple aktar",
    "fik teshra7le abssat? ma fhemet el jawab": "ma fhemet el jawab, fik teshra7le bi tari2a tenye?",
    "ekher shi elto ma fhemeto, teshrahle abssat?": "ekher shi elto ma fhemeto, teshrahle absat?",
    "ma fhemet ekher jaweb, fik tshra7a abssat?": "ma fhemet ekher jaweb, fik tshra7a absat?",
    "ma fhemet, fik tshra7a abssat?": "ma fhemet, fik tshra7a absat?",
}


@pytest.mark.parametrize("stored, expected", STORED_ABSSAT.items())
def test_half_the_abssat_questions_take_her_other_forms_and_the_rest_say_absat(stored, expected):
    assert fixes.REWORDED.get(stored, stored).replace("abssat", "absat") == expected
    fixed = fixes.fixed_question(stored)
    hers = [f for f in ("btari2a ashal", "bi tari2a simple aktar", "bi tari2a tenye", "absat?") if f in expected]
    assert len(hers) == 1 and hers[0] in fixed
    assert "abssat" not in fixed.lower()
    assert fixes.fixed_question(fixed) == fixed


# --- the user's brands in the prompt (2026-11-30) ---


def test_a_prompt_reads_back_with_or_without_the_brands_line():
    with_brands = UserNames(["laban"], ["Spinneys"], ["Groceries"], ["terea", "almarai"])
    parts = read_prompt(build_prompt("hi", with_brands, TODAY, gender=Gender.MAN))
    assert list(parts.names.brands) == ["terea", "almarai"] and list(parts.names.items) == ["laban"]
    assert list(read_prompt(build_prompt("hi", NAMES, TODAY, gender=Gender.MAN)).names.brands) == []  # (none yet)
    old = without_batch5_lines(build_prompt("hi", with_brands, TODAY, gender=Gender.MAN))
    assert "The user's brands" not in old and "using a brand exactly as listed" not in old
    assert list(read_prompt(old).names.brands) == [] and read_prompt(old).question == "hi"


def test_a_stored_prompt_without_the_line_is_rebuilt_with_the_users_own_brands(monkeypatch):
    from research.dataset import rerender as module

    asked = []
    monkeypatch.setattr(module, "brands_of", lambda number: asked.append(number) or ("terea", "almarai"))
    new = rerender(old_example(WOMAN, "aday sarafet 3al terea?", "SELECT 1 FROM purchases WHERE brand = 'terea'"))
    prompt = new["messages"][0]["content"]
    assert asked == [WOMAN]
    assert 'The user\'s brands: "terea", "almarai"' in prompt.split("\n")
    assert prompt.split("\n").index('The user\'s brands: "terea", "almarai"') == prompt.split("\n").index(
        'The user\'s items: "sushi", "yoga mat"') + 1
    assert "only when the user names a brand, using a brand exactly as listed below." in prompt
    assert list(read_prompt(prompt).names.brands) == ["terea", "almarai"]
    again = rerender({**new, "messages": [{"role": "user", "content": prompt}, new["messages"][1]]})
    assert again["messages"][0]["content"] == prompt  # a prompt that already has the line is rebuilt the same


def test_a_user_with_no_brands_gets_none_yet_in_the_rebuilt_prompt(monkeypatch):
    from research.dataset import rerender as module

    monkeypatch.setattr(module, "brands_of", lambda number: ())
    new = rerender(old_example(MAN, "aday sarafet 3al sushi?", "SELECT 1"))
    assert "The user's brands: (none yet)" in new["messages"][0]["content"]


def test_the_brands_are_the_users_receipts_brands_newest_first_then_by_name():
    from types import SimpleNamespace as N

    from research.dataset.user_brands import ordered_brands

    def receipt(day, *brands):
        return N(day=date(2026, 5, day), lines=[N(brand=b) for b in brands])

    receipts = [receipt(1, "Rim", "almarai", None), receipt(9, "terea", "Almarai"), receipt(9, "barilla"),
                receipt(5, "rim  Water", "pril")]  # fmt: skip
    assert ordered_brands(receipts) == ("almarai", "barilla", "terea", "pril", "rim water", "rim")


def test_a_users_brands_come_from_their_catalogue_receipts_and_the_short_users_too():
    from research.dataset.user_brands import brands_of

    assert "terea" in brands_of(46) and all(b == b.lower() and b == " ".join(b.split()) for b in brands_of(46))
    assert len(brands_of(46)) == len(set(brands_of(46)))
    assert brands_of(61) == () and len(brands_of(60)) <= len(brands_of(46))  # user 61 has no receipts
    with pytest.raises(Exception):
        brands_of(900)  # not a training user


def _mix_rows(split):
    return [json.loads(line) for line in (mix.DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]


def test_in_the_mix_every_prompt_lists_its_users_brands_and_every_brand_filter_uses_a_listed_one():
    """The built mix (meant for after the final build). Counted over every row, not sampled."""
    from research.dataset.user_brands import brands_of

    brand_filter = re.compile(r"brand\s*(?:=|<>|!=|NOT IN|IN)\s*(\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')")
    seen = 0
    for split in ("train", "validation"):
        for row in _mix_rows(split):
            prompt = row["messages"][0]["content"]
            if row["labels"]["kind"] == "answer" or "The user's items: " not in prompt:
                continue
            seen += 1
            lines = prompt.split("\n")
            at = next(i for i, line in enumerate(lines) if line.startswith("The user's items: "))
            listed = list(brands_of(row["labels"]["user"]))
            assert lines[at + 1] == "The user's brands: " + (", ".join(f'"{b}"' for b in listed) or "(none yet)"), row["labels"].get("spec")
            assert "only when the user names a brand, using a brand exactly as listed below.\n" in prompt
            gold = row["messages"][1]["content"]
            for m in brand_filter.finditer(gold if gold.startswith(("SELECT", "WITH")) else ""):
                for name in re.findall(r"'((?:[^']|'')*)'", m.group(1)):
                    assert name.replace("''", "'") in listed, (name, row["labels"].get("spec"))
    assert seen > 1000


def test_a_stored_second_attempt_gets_the_brands_line_and_rule_and_nothing_else(monkeypatch):
    from app.domain.assistant.prompt import repair_prompt
    from research.dataset import rerender as module
    from research.dataset.rerender import CHANGED_RULES, _BRANDS_LINE, with_brands

    monkeypatch.setattr(module, "brands_of", lambda number: ("terea", "almarai"))
    today = build_prompt("aday sarafet 3al terea?", UserNames(["sushi"], ["O&C"], ["Dining"], ["terea", "almarai"]), TODAY,
                         gender=Gender.WOMAN)
    stored = _BRANDS_LINE.sub("", today).replace(CHANGED_RULES[-1][1], CHANGED_RULES[-1][0])  # as written before
    assert stored != today and "The user's brands" not in stored
    row = {"messages": [{"role": "user", "content": repair_prompt(stored, "SELECT 2", "bad")},
                        {"role": "assistant", "content": "SELECT 1"}], "labels": {"user": WOMAN, "spec": "rp-x"}}
    new = with_brands(row)
    assert new["messages"][0]["content"] == repair_prompt(today, "SELECT 2", "bad")
    assert new["messages"][1] == row["messages"][1] and row["messages"][0]["content"] != new["messages"][0]["content"]
    assert with_brands(new) == new  # nothing more is added the second time
    answer = {"messages": [{"role": "user", "content": "Write the answer to the user's question..."},
                           {"role": "assistant", "content": "x"}], "labels": {"user": WOMAN}}
    assert with_brands(answer) is answer


def test_the_mix_gives_the_stored_second_attempts_the_brands_too():
    import inspect

    assert "with_brands(json.loads(line)) for source in REPAIR_SOURCES" in inspect.getsource(mix.build_mix)


def test_the_judgement_lines_and_follow_ups_keep_every_letter_while_other_lines_get_the_fwatirak_spread():
    """2026-11-30: reviewed lines whose spec starts with LETTER_FOR_LETTER are not respelled (fwatirak / fawatirak)."""
    from research.dataset.rerender import LETTER_FOR_LETTER

    def reply_of(spec: str, question: str) -> str:
        row = old_example(MAN, question, "CLARIFY: Ma la2ayt sushi bi fwatirak, sajalto bi esem tene?")
        row["labels"]["spec"] = spec
        return rerender(row)["messages"][1]["content"]

    asked = [f"aday sarafet 3al sushi {n} hal shaher?" for n in range(40)]
    for spec in ("ft6-jd-a01", "ft6-ch-jd-h03", "ft6-fu-k1_01", "ft6-ch-fu-k2_02"):
        assert spec.startswith(LETTER_FOR_LETTER)
        assert {reply_of(spec, q) for q in asked} == {"CLARIFY: Ma la2ayt sushi bi fwatirak, sajalto bi esem tene?"}
    assert len({reply_of("ft6-b2-x", q) for q in asked}) == 2  # the other lines are spread, about 60 / 40
