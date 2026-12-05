"""The four checks on what the SQL step meant (approved by the user on 2026-11-25, with her rulings of the same day).
Do not change an expected value just to make a test pass. Her rulings are not fixed (her words, 2026-12-02): a
behaviour may change when a better one is found, with a dated note on the test saying why."""

from datetime import date

import pytest

from app.domain.assistant import checks
from app.domain.assistant.checks import Asked, Money, NameFilter, NotMentioned, QueryFacts
from app.domain.assistant.errors import QueryRejected
from app.domain.assistant.mentions import Mentions, WordTable
from app.domain.assistant.prompt import Exchange, UserNames

TABLE = WordTable.from_dict({
    "items": {
        "rice": {"category": "Groceries", "words": ["roz", "rez"]},
        "bread": {"category": "Groceries", "words": ["khobez"]},
        "chicken": {"category": "Groceries", "words": ["djej", "jej"]},
        "whole chicken": {"category": "Groceries", "words": ["farrouj"]},
        "fuel": {"category": "Transport", "words": ["benzine", "benzin"]},
        "painkillers": {"category": "Health", "kind": "medicine", "words": ["panadol"]},
        "bleach": {"category": "Household", "kind": "cleaning", "words": ["javel", "clorox"]},
        "dishwashing liquid": {"category": "Household", "kind": "cleaning", "words": ["sabon jale"]},
        "sponge": {"category": "Household", "kind": "cleaning", "words": ["sfenje"]},
        "lipstick": {"category": "Beauty", "kind": "makeup", "words": ["rouge"]},
        "lip balm": {"category": "Beauty", "kind": "skincare", "words": []},
    },
    "categories": {"Dining": ["akel barra"], "Rent": ["ajar", "ijar"]},
    "category_fallback": {"Beauty": "Shopping"},
    "kinds": {"cleaning": ["tandif", "mawed tandif"], "skincare": ["skincare"], "makeup": ["makeup"],
              "medicine": ["dawa", "adwiye"]},
    "words": [],
    "shops": {"Total": {"kind": "fuel", "category": "Transport", "words": []}},
    "shop_kinds": {"fuel": ["station"], "pharmacy": ["saydaliye", "saydaliyet", "pharmacies"]},
})  # fmt: skip
MENTIONS = Mentions(TABLE)
NAMES = UserNames(
    items=["rice", "bread", "whole chicken", "bleach", "dishwashing liquid", "sponge", "lipstick", "lip balm"],
    vendors=["Spinneys", "Total", "Coral", "Pharmacie Mazloum", "Pharmacie Nassar"],
    categories=["Groceries", "Dining", "Transport", "Health", "Household", "Shopping", "Uncategorized"],
)  # fmt: skip
ONE_PHARMACY = UserNames(NAMES.items, ["Spinneys", "Pharmacie Mazloum"], NAMES.categories)
THREE_PHARMACIES = UserNames(NAMES.items, [*NAMES.vendors, "Pharmacie Abdallah"], NAMES.categories)
THIS_MONTH = (date(2026, 11, 1), date(2026, 11, 30))
LAST_MONTH = (date(2026, 10, 1), date(2026, 10, 31))
SQL = "SELECT 1"  # an earlier turn's reply: what it filtered on is given as its facts


def items(*values: str, **more) -> QueryFacts:
    return QueryFacts(names=tuple(NameFilter("item_name", v) for v in values), **more)


def names_check(facts: QueryFacts, question: str, history=(), names: UserNames = NAMES) -> None:
    checks.check_names(facts, Asked(question, tuple(history)), names, MENTIONS)


# --- 1: names the user mentioned ---


def test_an_item_the_user_named_passes():
    names_check(items("rice"), "aday sarafet 3al roz hal shaher?")


def test_a_random_item_is_sent_back_with_the_users_word():
    with pytest.raises(NotMentioned) as found:
        names_check(items("bread"), "wayn a3red el roz, Spinneys aw Carrefour?")
    assert "'bread' (item) is not something the user mentioned" in str(found.value)
    assert "the user's word 'roz' is their item 'rice': use item_name = 'rice'" in str(found.value)


def test_a_word_for_an_item_the_user_does_not_have_points_to_its_category():
    with pytest.raises(NotMentioned, match="the user has no 'fuel' item; benzine \\(fuel\\) belongs to the category "
                                           "Transport: use category = 'Transport'"):  # fmt: skip
        names_check(items("dish soap"), "adde sraft 3al benzine men awal September?")


def test_the_category_of_the_word_passes():
    names_check(QueryFacts(names=(NameFilter("category", "Transport"),)), "adde sraft 3al benzine men awal September?")


def test_her_shopera_is_the_shopping_category():  # her chat, "ley def3a hal2ad aal shopera" (2026-12-05)
    from app.infrastructure.sql.word_table import load_word_table  # the app's own table, not this file's

    checks.check_names(QueryFacts(names=(NameFilter("category", "Shopping"),)), Asked("ley def3a hal2ad aal shopera"),
                       UserNames(["shirt"], [], ["Shopping", "Groceries"]), Mentions(load_word_table()))  # fmt: skip


def test_the_fuel_stations_are_not_the_fuel():  # her ruling, 2026-11-25: only the Transport category is right
    with pytest.raises(NotMentioned):
        names_check(QueryFacts(names=(NameFilter("vendor", "Total"), NameFilter("vendor", "Coral"))),
                    "adde sraft 3al benzine men awal September?")  # fmt: skip


def test_the_tables_chicken_word_names_the_users_one_chicken_item():
    # Changed 2026-12-02: on 2026-11-25 "djej" with no item called chicken made the app ask back; she said on
    # 2026-12-02 that earlier rulings are not fixed, and "djej" for her only chicken item is the sensible answer.
    names_check(items("whole chicken"), "aday dafa3et 3al djej hal shaher?")


def test_a_category_word_is_offered_for_the_wrong_item():
    with pytest.raises(NotMentioned, match="the user's words 'akel barra' are the category Dining"):
        names_check(items("bread"), "adde sraft 3al akel barra bel shaher el ablo?")


def test_a_kind_takes_all_the_users_items_of_that_kind():
    with pytest.raises(QueryRejected, match=r"all their cleaning items, not only some: use item_name IN \('bleach', "
                                            r"'dishwashing liquid', 'sponge'\)"):  # fmt: skip
        names_check(items("dishwashing liquid"), "shu tole3 majmou3 mawed el tandif ekher shaher")
    names_check(items("bleach", "dishwashing liquid", "sponge"), "shu tole3 majmou3 mawed el tandif ekher shaher")


FRUIT_TABLE = WordTable.from_dict({
    "items": {"apples": {"category": "Groceries", "words": ["tiffe7"], "kinds": ["fruits"]},
              "bananas": {"category": "Groceries", "words": ["mouz"], "kinds": ["fruits"]},
              "coffee": {"category": "Groceries", "words": ["ahwe"], "kinds": ["coffee"]},
              "latte": {"category": "Dining", "words": ["latte"], "kinds": ["coffee"]},
              "iced coffee": {"category": "Dining", "words": ["iced coffee"], "kinds": ["coffee"]}},
    "categories": {}, "kinds": {"fruits": ["fweke"], "coffee": ["ahwe", "coffee"]}, "words": [], "shops": {},
    "shop_kinds": {},
})  # fmt: skip


def fruit_check(facts, question, items):
    checks.check_names(facts, Asked(question), UserNames(items, [], ["Groceries", "Dining"]), Mentions(FRUIT_TABLE))


def test_a_kind_word_of_her_list_takes_all_of_its_items():  # "fweke" (her ruling, 2026-11-25)
    with pytest.raises(QueryRejected, match=r"all their fruits items, not only some: use item_name IN \('apples', "
                                            r"'bananas'\)"):  # fmt: skip
        fruit_check(items("apples"), "aday sarafet 3al fweke?", ["apples", "bananas"])
    fruit_check(items("apples", "bananas"), "aday sarafet 3al fweke?", ["apples", "bananas"])


def test_a_follow_up_keeps_the_earlier_querys_items_of_a_kind():  # "w ghayro?" after "fweke"
    checks.check_names(items("apples"), Asked("w ghayro?", (Exchange("aday sarafet 3al fweke?", SQL),)),
                       UserNames(["apples", "bananas"], [], ["Groceries"]), Mentions(FRUIT_TABLE))  # fmt: skip


def test_a_word_that_names_one_of_the_users_items_may_take_it_alone():  # "ahwe" is their coffee (2026-11-25)
    fruit_check(items("coffee"), "aday sarafet 3al ahwe?", ["coffee", "latte", "iced coffee"])


def test_a_kind_word_with_no_item_of_its_name_takes_all_of_the_kind():
    with pytest.raises(QueryRejected, match="all their coffee items"):
        fruit_check(items("latte"), "aday sarafet 3al ahwe?", ["latte", "iced coffee"])


PROTEIN = UserNames(["protein bars", "protein powder", "rice"], [], ["Groceries"])


def test_a_word_several_names_share_takes_all_of_them():  # "protein": bars and powder (whole-kind ruling)
    with pytest.raises(QueryRejected, match="all their 'protein' items, not only some"):
        checks.check_names(items("protein powder"), Asked("aday sarafet 3al protein?"), PROTEIN, MENTIONS)
    checks.check_names(items("protein powder", "protein bars"), Asked("aday sarafet 3al protein?"), PROTEIN, MENTIONS)
    checks.check_names(items("protein powder"), Asked("aday sarafet 3al protein powder?"), PROTEIN, MENTIONS)


def test_a_shared_word_that_is_one_of_the_users_items_needs_no_more():
    names = UserNames(["coffee", "iced coffee", "coffee beans"], [], ["Groceries"])
    checks.check_names(items("iced coffee"), Asked("how much did I spend on coffee?"), names, MENTIONS)


def test_a_kinds_category_comes_from_the_receipts_of_its_items():  # painkillers bought as Shopping
    facts = QueryFacts(names=(NameFilter("category", "Shopping"),))
    with pytest.raises(NotMentioned):
        names_check(facts, "how much did I spend on adwiye?")
    checks.check_names(facts, Asked("how much did I spend on adwiye?"), NAMES, MENTIONS, {"painkillers": "Shopping"})


def test_a_bought_item_names_the_category_its_receipts_give_it():  # receipts first (2026-11-25)
    facts = QueryFacts(names=(NameFilter("category", "Health"),))
    with pytest.raises(NotMentioned):
        names_check(facts, "aday dafa3et 3al javel?")  # never bought as Health: the table says Household
    checks.check_names(facts, Asked("aday dafa3et 3al javel?"), NAMES, MENTIONS, {"bleach": "Health"})


# The words saved with the user's items (the reader's search words), shaped like hers of 2026-12-02.
OWN = {
    "argileh two apples": ("argileh two apples", "tfe7tein", "nargileh"),
    "chicken sandwich": ("chicken sandwich", "marquq", "aoun", "farrouj", "djej"),
    "basmati rice": ("basmati rice", "aoun"),
    "chicken box": ("chicken box", "box", "tandif"),
    "pepsi": ("pepsi", "spinneys", "mirinda"),  # her line is printed "PEPSI 7UP MIRNDA"
    "cleaning spray": ("cleaning spray", "clorox"),  # the table's word for bleach, which this user never bought
    "pasta sauce": ("pasta sauce", "barilla"),
}
OWN_NAMES = UserNames([*OWN, "whole chicken"], NAMES.vendors, NAMES.categories, ["barilla", "aoun"])


@pytest.mark.parametrize("item, question", [
    ("argileh two apples", "aday sarafet 3al tfe7tein?"),
    ("argileh two apples", "how much on nargileh this month"),
    ("chicken sandwich", "kam marra jebet marquq?"),
    ("pepsi", "aday sarafet 3al mirinda?"),  # on the everyday list, still her item's word
    ("cleaning spray", "aday sarafet 3al clorox?"),
    ("chicken box", "kam marra jebet box?"),  # printed "box qarsha 3 mini dragon twister"
    ("chicken sandwich", "aday sarafet 3al farrouj?"),  # saved on its line, though the table gives it whole chicken
])  # fmt: skip
def test_a_specific_word_saved_with_the_users_item_names_it(item, question):
    with pytest.raises(NotMentioned):
        checks.check_names(items(item), Asked(question), OWN_NAMES, MENTIONS)
    checks.check_names(items(item), Asked(question), OWN_NAMES, MENTIONS, None, OWN)


@pytest.mark.parametrize("item, question", [
    ("chicken sandwich", "aday sarafet 3al aoun?"),  # one of the user's brands, on two of their items
    ("pepsi", "aday sarafet bi spinneys?"),  # a shop
    ("pasta sauce", "aday sarafet 3al barilla?"),  # one of the user's brands
    ("chicken box", "aday sarafet 3al tandif?"),  # a kind word
])  # fmt: skip
def test_a_general_word_saved_with_the_users_item_does_not_name_it(item, question):
    with pytest.raises(NotMentioned):
        checks.check_names(items(item), Asked(question), OWN_NAMES, MENTIONS, None, OWN)


def test_the_tables_word_for_an_item_the_user_never_bought_asks_for_all_their_items_named_with_it():
    every = ("chicken sandwich", "chicken box", "whole chicken")  # "djej" is the table's chicken; she has no "chicken"
    checks.check_names(items(*every), Asked("aday sarafet 3al djej?"), OWN_NAMES, MENTIONS, None, OWN)
    with pytest.raises(QueryRejected, match="all their 'chicken' items"):
        checks.check_names(items("chicken sandwich"), Asked("aday sarafet 3al djej?"), OWN_NAMES, MENTIONS, None, OWN)


def test_a_word_saved_on_two_of_the_users_items_names_both():  # her "PEPSI 7UP MIRNDA" line and her 7up
    own = {**OWN, "7up": ("7up",), "pepsi": ("pepsi", "7up", "mirinda")}
    names = UserNames([*OWN_NAMES.items, "7up"], NAMES.vendors, NAMES.categories, [*OWN_NAMES.brands, "7up"])
    checks.check_names(items("7up", "pepsi"), Asked("aday sarafet 3al 7up?"), names, MENTIONS, None, own)


def test_an_item_of_another_kind_is_sent_back():
    with pytest.raises(NotMentioned, match="'lipstick'"):
        names_check(items("lip balm", "lipstick"), "bi ab sarafet aktar 3al skincare?")


def test_names_left_out_are_not_checked():
    names_check(QueryFacts(), "where did my money go?")  # NOT IN ('Utilities', ...) is never in the facts


def test_a_follow_up_keeps_the_earlier_questions_item():
    names_check(items("rice"), "and last month?", [Exchange("how much did I spend on rice?", SQL)])


def test_the_assistants_own_question_back_counts_as_typed():
    history = [Exchange("adesh dafa3et bel saydaliye?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?")]
    names_check(QueryFacts(names=(NameFilter("vendor", "Pharmacie Mazloum"), NameFilter("vendor", "Pharmacie Nassar"))),
                "el tnen", history)  # fmt: skip


@pytest.mark.parametrize("question, expected", [
    ("aday dafa3et 3al djej hal shaher?", "ma la2ayt wala fatoura fiya djej. shu heda bel zabt?"),
    ("aday sarafet 3al zawrate?", "7a2 shu bel zabt? fi tafasil aktar?"),
    ("How much did I spend on djej?", "I can't find any receipts with djej. Which item do you mean?"),
    ("How much did I spend on zawrate?", "I can't find that on your receipts. Which item, shop or category do you mean?"),
])  # fmt: skip
def test_the_app_asks_in_the_language_of_the_question(question, expected):
    with pytest.raises(NotMentioned) as found:
        names_check(items("bread"), question)
    assert found.value.question == expected


# --- 2: the category of a word, for the old "not one of your names" rule ---


def test_a_missing_item_gets_its_category():
    assert checks.fallback_for("fuel", NAMES, TABLE) == (
        "the user has no 'fuel' item; fuel belongs to the category Transport: use category = 'Transport'")


def test_a_missing_item_of_a_kind_gets_its_category():
    assert "category = 'Health'" in checks.fallback_for("painkillers", NAMES, TABLE)


def test_a_missing_category_is_asked_about():  # rent with no rent receipts: CLARIFY (her ruling, 2026-11-25)
    assert checks.fallback_for("Rent", NAMES, TABLE) == "the user has no 'Rent' category: reply CLARIFY that you cannot find Rent"


def test_a_name_the_table_does_not_know_gets_no_category():
    assert checks.fallback_for("zawrate", NAMES, TABLE) is None


# --- 3: pharmacies ---

BOTH = (NameFilter("vendor", "Pharmacie Mazloum"), NameFilter("vendor", "Pharmacie Nassar"))
MAZLOUM = (NameFilter("vendor", "Pharmacie Mazloum"),)


def pharmacy_check(names_used, question, names=NAMES, history=()):
    checks.check_pharmacies(QueryFacts(names=names_used), Asked(question, tuple(history)), names)


def question_back(text, question, names=NAMES, history=()):
    checks.check_pharmacy_question(text, Asked(question, tuple(history)), names)


@pytest.mark.parametrize("used", [BOTH, MAZLOUM])
def test_the_pharmacy_with_two_pharmacies_asks_which(used):  # adding them up or picking one (2026-11-25)
    with pytest.raises(QueryRejected, match=r"reply CLARIFY asking which, naming them \('Pharmacie Mazloum', "
                                            r"'Pharmacie Nassar'\)"):  # fmt: skip
        pharmacy_check(used, "adesh dafa3et bel saydaliye el sene el madye?")


@pytest.mark.parametrize("question, names, expected", [
    ("adesh dafa3et bel saydaliye el sene el madye?", NAMES,
     "2ayya saydaliye bel zabt: Pharmacie Mazloum aw Pharmacie Nassar?"),
    ("how much did I spend at the pharmacy last year?", NAMES,
     "Which pharmacy do you mean: Pharmacie Mazloum or Pharmacie Nassar?"),
    ("adesh dafa3et bel saydaliye el sene el madye?", THREE_PHARMACIES,
     "2ayya saydaliye bel zabt: Pharmacie Mazloum, Pharmacie Nassar aw Pharmacie Abdallah?"),
])  # fmt: skip
def test_the_app_asks_which_pharmacy_itself_after_the_repair(question, names, expected):  # lead's decision, 2026-11-25
    with pytest.raises(checks.PharmacyUnclear) as found:
        pharmacy_check(BOTH, question, names)
    assert found.value.question == expected
    with pytest.raises(checks.PharmacyUnclear) as found:
        question_back("aya saydaliye?", question, names)
    assert found.value.question == expected


def test_only_an_unclear_pharmacy_makes_the_app_ask():  # "el saydaliyet" means all of them: nothing to ask
    with pytest.raises(QueryRejected) as found:
        question_back("Pharmacie Mazloum aw Pharmacie Nassar?", "kam mara rehet aal saydaliyet?")
    assert not isinstance(found.value, checks.AppAsks)


def test_asking_which_pharmacy_naming_them_passes():
    question_back("aya wa7de, Pharmacie Mazloum aw Pharmacie Nassar?", "adesh dafa3et bel saydaliye?")


def test_asking_which_pharmacy_without_naming_them_is_sent_back():
    with pytest.raises(QueryRejected, match="naming each of them: Pharmacie Mazloum or Pharmacie Nassar"):
        question_back("aya saydaliye?", "adesh dafa3et bel saydaliye?")


def test_the_pharmacy_with_one_pharmacy_is_that_one():
    with pytest.raises(QueryRejected, match="The user has one pharmacy, Pharmacie Mazloum: answer for it"):
        question_back("aya saydaliye?", "shu jebet mn el saydaliye el sene el madye?", ONE_PHARMACY)
    pharmacy_check(MAZLOUM, "shu jebet mn el saydaliye el sene el madye?", ONE_PHARMACY)


@pytest.mark.parametrize("question", ["kam mara rehet aal saydaliyet el sene el madye?",
                                      "aday def3a bel saydaliyet kelon hal sene?",
                                      "how many times did I go to pharmacies last year?",
                                      "did I go to a pharmacy last week?"])  # fmt: skip
def test_all_pharmacies_need_no_question_back(question):
    with pytest.raises(QueryRejected, match="means all of the user's pharmacies, so there is nothing to ask"):
        question_back("Pharmacie Mazloum aw Pharmacie Nassar?", question)
    pharmacy_check(BOTH, question)


def test_all_pharmacies_leave_none_out():  # three pharmacies, one left out (2026-11-25)
    with pytest.raises(QueryRejected, match="means all of the user's pharmacies: use vendor IN"):
        pharmacy_check(BOTH, "aday sarafet bel saydaliyet hal sene?", THREE_PHARMACIES)


def test_a_named_pharmacy_is_that_shop():
    pharmacy_check(MAZLOUM, "aday sarafet bel saydaliyet Mazloum?")


def test_after_the_user_said_which_the_pharmacy_is_settled():
    history = [Exchange("adesh dafa3et bel saydaliye?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?"),
               Exchange("el tnen", "SELECT ... WHERE vendor IN ('Pharmacie Mazloum', 'Pharmacie Nassar')")]
    pharmacy_check(BOTH, "w kam mara rehet aal pharmacie?", history=history)
    with pytest.raises(QueryRejected, match="already said which pharmacy"):
        question_back("Pharmacie Mazloum aw Pharmacie Nassar?", "w kam mara rehet aal pharmacie?", history=history)


def test_no_pharmacy_word_no_pharmacy_check():
    pharmacy_check(MAZLOUM, "aday sarafet hal shaher?")


# --- 4: filters kept in a chat ---


def kept(facts: QueryFacts, previous: QueryFacts, question: str, earlier: str = "aday sarafet 3and Spinneys hal shaher?"):
    checks.check_kept_filters(facts, previous, Asked(question, (Exchange(earlier, SQL),)))


PREVIOUS = QueryFacts(dated=True, period=THIS_MONTH, money=Money.BOTH)


@pytest.mark.parametrize("question", ["w shu jebet?", "what did I get there?", "w sho tole3 majmou3 fwatire?"])
def test_a_follow_up_that_drops_the_period_is_sent_back(question):
    with pytest.raises(QueryRejected, match="Keep the period from the previous question \\(2026-11-01 to 2026-11-30\\)"):
        kept(QueryFacts(dated=False), PREVIOUS, question)


def test_a_follow_up_that_keeps_the_period_passes():
    kept(QueryFacts(dated=True, period=THIS_MONTH), PREVIOUS, "w shu jebet?")


def test_a_follow_up_that_changes_the_period_on_its_own_is_sent_back():
    with pytest.raises(QueryRejected, match="not 2026-10-01 to 2026-10-31"):
        kept(QueryFacts(dated=True, period=LAST_MONTH), PREVIOUS, "w shu jebet?")


@pytest.mark.parametrize("question", ["w el shaher el madi?", "and in October?", "w men awal ma sajalet?",
                                      "w kel shi?", "w aadatan aday bedfa3 honik?"])  # fmt: skip
def test_a_follow_up_with_its_own_period_passes(question):
    kept(QueryFacts(dated=False), PREVIOUS, question)


def test_a_new_question_that_changes_subject_passes():
    kept(QueryFacts(dated=False), PREVIOUS, "kam marra rehet 3a Spinneys men awal el sene la hala2 bel majmou3?")


def test_after_the_latest_purchase_which_shop_is_about_that_purchase():
    kept(QueryFacts(dated=False), QueryFacts(dated=True, period=THIS_MONTH, latest=True), "which shop was it from?")


LBP_ONLY = QueryFacts(dated=True, period=THIS_MONTH, money=Money.LBP)


@pytest.mark.parametrize("money", [Money.BOTH, Money.USD])  # dropped or switched (her ruling, 2026-11-25)
def test_a_follow_up_keeps_only_lbp(money):
    with pytest.raises(QueryRejected, match="Keep only the LBP value"):
        kept(QueryFacts(dated=True, period=THIS_MONTH, money=money), LBP_ONLY, "w Happy?", "aday sarafet bel lira hal shaher?")


def test_a_follow_up_that_keeps_only_lbp_passes():
    kept(QueryFacts(dated=True, period=THIS_MONTH, money=Money.LBP), LBP_ONLY, "w Happy?", "aday sarafet bel lira hal shaher?")


def test_a_follow_up_keeps_only_usd_into_a_new_month():
    with pytest.raises(QueryRejected, match="Keep only the USD value"):
        kept(QueryFacts(dated=True, period=LAST_MONTH, money=Money.BOTH),
             QueryFacts(dated=True, period=THIS_MONTH, money=Money.USD), "and last month?",
             "how much did I spend this month bel dollar bs?")  # fmt: skip


def test_a_usd_figure_the_user_did_not_ask_for_is_not_kept():  # a share is in USD by the rules, not by the user
    kept(QueryFacts(dated=True, period=THIS_MONTH, money=Money.BOTH), QueryFacts(dated=True, period=THIS_MONTH,
         money=Money.USD), "w 3and Spinneys?", "shu nesbet el akel men masroufe hal shaher?")  # fmt: skip


def test_a_follow_up_naming_a_currency_passes():
    kept(QueryFacts(dated=True, period=THIS_MONTH, money=Money.BOTH), LBP_ONLY, "w bel dollar?", "aday sarafet bel lira?")


def test_after_a_question_back_the_follow_up_answers_it():
    checks.check_kept_filters(QueryFacts(dated=False), PREVIOUS, Asked("el tnen", (
        Exchange("aday sarafet hal shaher?", SQL), Exchange("w bel saydaliye?", "CLARIFY: Mazloum aw Nassar?"))))


# --- added after the examiner's blind cases (2026-11-25): the same approved behaviours, more of their shapes ---

SHADOW_TABLE = WordTable.from_dict({
    "items": {"oil": {"category": "Groceries", "words": ["zeit", "zayt"]},
              "olive oil": {"category": "Groceries", "words": ["zeit zaytoun", "zayt zaytoun"]},
              "laban": {"category": "Groceries", "words": ["laban"]},
              "labneh": {"category": "Groceries", "words": ["labne"]}},
    "categories": {"Rent": ["ajar", "ijar"]}, "kinds": {}, "words": [], "shops": {}, "shop_kinds": {},
})  # fmt: skip


@pytest.mark.parametrize("item, question", [
    ("oil", "aday dafa3et 3al zeit zaytoun hal sene?"),  # the longer spelling is olive oil
    ("laban", "adesh dafa3et 3al labne hal shaher?"),  # labne is written exactly: labneh, not a close laban
])  # fmt: skip
def test_another_item_written_exactly_wins(item, question):
    assert Mentions(SHADOW_TABLE).item(item, Asked(question).typed) is None


def test_the_item_written_exactly_is_found():
    assert Mentions(SHADOW_TABLE).item("olive oil", Asked("aday dafa3et 3al zeit zaytoun?").typed) == "name"
    assert Mentions(SHADOW_TABLE).item("oil", Asked("aday dafa3et 3al zeit?").typed) == "name"


def test_a_name_left_out_must_be_mentioned_too():  # "a NOT IN filter is still a filter"
    left = QueryFacts(left_out=(NameFilter("category", "Utilities"), NameFilter("vendor", "Netflix"),
                                NameFilter("vendor", "Spinneys")))  # fmt: skip
    with pytest.raises(NotMentioned, match=r"'Spinneys' \(shop\)"):
        names_check(left, "3a aya ma7al rehet aktar shi hal shaher?")
    names_check(QueryFacts(left_out=left.left_out[:2]), "3a aya ma7al rehet aktar shi hal shaher?")  # the rules' own
    names_check(QueryFacts(left_out=(NameFilter("item_name", "rice"),)), "w ghayro?", [Exchange("aday 3al roz?", SQL)])


def test_a_kind_word_finds_its_category():
    names_check(QueryFacts(names=(NameFilter("category", "Health"),)), "how much did I spend on dawa this year?")


def test_a_kind_the_user_has_no_items_of_points_to_its_category():
    with pytest.raises(NotMentioned, match=r"the user has no 'medicine' item; dawa \(medicine\) belongs to the "
                                           "category Health"):  # fmt: skip
        names_check(items("bread"), "how much did I spend on dawa this year?")


HOUSING = UserNames(NAMES.items, NAMES.vendors, [*NAMES.categories, "Housing", "Kids"])


def test_a_category_the_user_made_may_hold_a_category_they_do_not_have():  # "ajar" with Housing and no Rent
    names_check(QueryFacts(names=(NameFilter("category", "Housing"),)), "aday def3a ajar el beyt hal sene?", (), HOUSING)


def test_a_category_the_user_made_is_not_any_word():
    with pytest.raises(NotMentioned, match=r"'Kids' \(category\)"):
        names_check(QueryFacts(names=(NameFilter("category", "Kids"),)), "aday sarafet 3al benzine?", (), HOUSING)


def test_the_hint_names_the_categories_the_user_made():
    assert checks.fallback_for("Rent", HOUSING, TABLE).endswith(
        "reply CLARIFY that you cannot find Rent, or use one of their own categories (Housing, Kids) if it holds it")


def test_a_named_pharmacy_takes_no_other():
    with pytest.raises(QueryRejected, match="The user named Pharmacie Nassar, one shop: leave out Pharmacie Mazloum"):
        pharmacy_check(BOTH, "aday def3a 3and saydaliyet Nassar hal shaher?")


def test_the_pharmacy_as_the_health_category_adds_them_up_too():
    with pytest.raises(QueryRejected, match="reply CLARIFY asking which"):
        pharmacy_check((NameFilter("category", "Health"),), "aday def3a 3al saydaliye hal shaher?")


def test_after_the_user_chose_one_pharmacy_both_is_wrong():
    history = [Exchange("adesh dafa3et bel saydaliye?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?"),
               Exchange("Nassar", "SELECT ... WHERE vendor = 'Pharmacie Nassar'")]
    with pytest.raises(QueryRejected, match="the user chose Pharmacie Nassar"):
        pharmacy_check(BOTH, "w kam mara rehet aal saydaliye?", history=history)
    pharmacy_check((NameFilter("vendor", "Pharmacie Nassar"),), "w kam mara rehet aal saydaliye?", history=history)


AFTER_QUESTION_BACK = (Exchange("adesh dafa3et bel saydaliye hal sene?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?"),)


def test_the_answer_to_a_question_back_keeps_the_period_of_the_question():
    with pytest.raises(QueryRejected, match="Keep the period of the question before the question back"):
        checks.check_kept_filters(QueryFacts(dated=False), None, Asked("Nassar", AFTER_QUESTION_BACK))
    checks.check_kept_filters(QueryFacts(dated=True, period=THIS_MONTH), None, Asked("Nassar", AFTER_QUESTION_BACK))


@pytest.mark.parametrize("question", ["aya brand t7ine arkhasle?", "zed se3r el falafel?"])
def test_a_new_question_after_a_question_back_is_not_an_answer(question):
    checks.check_kept_filters(QueryFacts(dated=False), None, Asked(question, AFTER_QUESTION_BACK))


def test_the_last_time_is_not_a_period_to_keep():
    history = (Exchange("emta ekher marra rehet 3al pharmacie?", "CLARIFY: Pharmacie Mazloum aw Pharmacie Nassar?"),)
    checks.check_kept_filters(QueryFacts(dated=False), None, Asked("Nassar", history))


@pytest.mark.parametrize("asked", ["badi fawit fatoura", "badi Pantene", "hayda bass, yala bye", "fatoura Spinneys?",
                                   "baddi Pantene bs"])  # 2026-11-26: read as English before  # fmt: skip
def test_more_arabizi_words(asked):
    from app.domain.assistant.checks import is_arabizi

    assert is_arabizi(asked)


# Batch 3's gaps (2026-11-26): her "tyb" (okay) joins a follow-up, and "bel lebnene" names the lira.
def test_tyb_starts_a_short_follow_up():
    from app.domain.assistant.checks import is_short_follow_up

    assert is_short_follow_up("tyb w mn Toters?")


def test_bel_lebnene_names_a_currency():
    from app.domain.assistant.checks import names_a_currency

    assert names_a_currency("w bel lebnene?") and names_a_currency("bel lebneni please")


@pytest.mark.parametrize("question", [
    "w l ablo?", "w li ablo?", "tab b oct?", "w bi august?", "mn sept la hala2", "w b dec?", "w jan?", "w bi kanun el awal?",
    "w lyum?", "w lyawm?", "w lyoum?", "tab w ekher 3 ayam?", "w hal seneh?", "w hal esbou3?", "w hal jom3a?",
    "w tishreen el tene?", "w bi azar?", "w nissan?", "w hzairan?", "w tamuz?", "w eyloul?", "w bi 2ab?", "w techrin el awal?",
])  # fmt: skip
def test_the_month_before_and_the_months_as_people_write_them_name_a_period(question):
    """ "w l ablo?" named no period (2026-11-28, her own test line): a right answer for the month before was sent back
    as "keep the period". The months too, as her chats write them: English names, short forms, her Arabic spellings."""
    from app.domain.assistant.checks import names_a_period

    assert names_a_period(question)


@pytest.mark.parametrize("question", ["w Bou Khalil?", "w el laban?", "tab w kam mara?", "w 3and Spinneys?"])
def test_a_follow_up_that_names_no_period_still_names_none(question):
    from app.domain.assistant.checks import names_a_period

    assert not names_a_period(question)


@pytest.mark.parametrize("text", ["wer", "wayr", "ayr", "w er", "w ayr 3anjad?"])
def test_the_shock_word_is_read_as_arabizi(text):
    from app.domain.assistant.checks import is_arabizi

    assert is_arabizi(text)


@pytest.mark.parametrize("text", ["akbar 10 fwetir mn this year", "tene aktar mat3am akalt eendo hayda shaher",
                                  "ley masrufe halaed aali heda shaher", "awlak lezem badil the phone",
                                  "shu meshtere products a2al mn 1$"])
def test_her_lazy_mixed_lines_are_read_as_arabizi(text):
    from app.domain.assistant.checks import is_arabizi

    assert is_arabizi(text)


@pytest.mark.parametrize("text", ["receipts over 20$ from this month", "top 4 items this month", "r u sure",
                                  "can u show me the top 3 receipts this year"])
def test_lazy_english_stays_english(text):
    from app.domain.assistant.checks import is_arabizi

    assert not is_arabizi(text)


@pytest.mark.parametrize("text", ["sar waet", "ma fi waet", "wa2et"])
def test_the_word_for_time_is_read_as_arabizi(text):
    from app.domain.assistant.checks import is_arabizi

    assert is_arabizi(text)


@pytest.mark.parametrize("text", ["Hello", "thanks a lot", "error", "where is it"])
def test_english_stays_english_next_to_the_shock_word(text):
    from app.domain.assistant.checks import is_arabizi

    assert not is_arabizi(text)


@pytest.mark.parametrize("word", [
    "ar5as", "arkhas", "dafa3t", "dafa3et", "def3a", "defe3", "saraft", "sarafet", "jebt", "jebet", "shtrit", "shtarayt",
    "shteret", "adde", "aday", "adey", "adesh", "addesh", "2adesh", "adaysh", "addeh", "ade"])
def test_her_short_forms_of_the_measure_verbs_and_how_much_ask_for_a_measure(word):
    assert checks.asks_a_measure(f"w {word} el sene?")
