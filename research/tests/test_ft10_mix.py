"""The fine-tune 10 mix (research/dataset/ft10_mix.py): the audit's conflicts answered one way (2026-12-04)."""

import pytest

from research.dataset import ft10_mix as m

KADRI_SUM = ("SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE vendor = "
             "'{}' AND receipt_date >= date_trunc('month', CURRENT_DATE) GROUP BY currency")  # fmt: skip


def row(spec, prompt="Question: q\nReply:", gold="CLARIFY: Which months exactly?", user=35):
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"spec": spec, "kind": "clarify", "template": "T", "language": "english", "user": user}}


def said(gender, prompt):
    """A prompt with the user's gender line, as every real line states it."""
    line = {"woman": "The user is a woman.", "man": "The user is a man.", "not given": "The user's gender is not given."}
    return f"{line[gender]}\n\n{prompt}"


def test_compare_month_to_month_is_the_trend_query_as_its_twins_ask_it():
    new = m.relabelled(row("b5-talk-t-319"))
    assert new["messages"][-1]["content"] == m.TREND and new["labels"]["kind"] == "sql"
    assert m.relabelled(row("b5-talk-t-316")) is None


def test_the_three_batch5_reactions_are_still_relabelled():
    assert set(m.RELABEL) >= {"b5-talk-t-130", "b5-talk-t-131", "b5-talk-t-126", "b5-talk-t-305"}


def test_kam_mara_rehet_3a_kadri_and_the_other_one_after_it_are_visits():
    old = row("b5-rare-c-6.3", "Question: kam mara rehet 3a Kadri this month?\nReply: " + KADRI_SUM.format("Kadri")
              + "\n\nQuestion: and 3nd el tene?\nReply:", KADRI_SUM.format("Carrefour"))  # fmt: skip
    new = m.visits_fixed(old)
    assert ("Reply: SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'Kadri' AND receipt_date >="
            " date_trunc('month', CURRENT_DATE)\n") in new["messages"][0]["content"]  # fmt: skip
    assert new["messages"][1]["content"] == ("SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = "
                                             "'Carrefour' AND receipt_date >= date_trunc('month', CURRENT_DATE)")  # fmt: skip
    assert m.visits_fixed(row("ft6-ch-e07")) is None  # "la2, baddi kam mara msh adde" corrects a sum on purpose


def test_the_visits_fix_refuses_a_line_it_no_longer_matches():
    with pytest.raises(ValueError, match="no longer applies"):
        m.visits_fixed(row("b5-rare-c-6.9"))


def test_a_bare_reaction_gets_one_of_her_neutral_offers_in_the_users_form():  # her call, 2026-12-05
    for gender in ("man", "woman", "not given"):
        old = row("ft6-ch-cd-js1", said(gender, "Question: yiii hal2ad?\nReply:"), "REPLY: Eh, ktir!")
        new = m.neutral_reaction(old)["messages"][-1]["content"]
        assert new in {offer[gender] for offer in m.NEUTRAL} and "ktir" not in new
    assert m.neutral_reaction(row("x", gold="REPLY: Ahla w sahla!")) is None


def test_w_er_hal2ad_dafa3et_after_a_total_gets_her_offer_not_the_breakdown():  # her decision, 2026-12-09
    assert not {"ft6-ch-cd-f27", "ft6-ch-cd-f28"} & set(m.RELABEL)
    total = "SELECT currency, SUM(total) AS total_spent FROM receipts GROUP BY currency"
    prompt = f"Question: shu sarafet?\nReply: {total}\n\nQuestion: w er hal2ad dafa3et?\nReply:"
    old = row("ft6-ch-cd-f27", said("man", prompt), "REPLY: Eh, ktir!")
    assert m.relabelled(old) is None
    assert m.neutral_reaction(old)["messages"][-1]["content"] in {offer["man"] for offer in m.NEUTRAL}


def test_def3a_ktir_aal_tyeb_hal_jemaa_is_this_week():
    new = m.gold_fixed(row("ft6-ch-cd-n10_10", gold=f"SELECT 1 FROM purchases WHERE {m.TM} GROUP BY currency"))
    assert m.TW in new["messages"][-1]["content"] and m.TM not in new["messages"][-1]["content"]
    with pytest.raises(ValueError, match="no longer applies"):
        m.gold_fixed(row("ft6-ch-cd-n10_10", gold="SELECT 1"))


def test_her_audit_drops_lines_she_cannot_read_wherever_the_question_is():  # her review, 2026-12-05
    assert m.audit_dropped(row("a", "Question: adde saraft 3and Rizk Market el sab3a ayyam el shaher li mara2\nReply:"))
    assert m.audit_dropped(row("b", "Question: ok w hayda bas li jebton mn Burger House?\nReply: SELECT 1\n\n"
                                    "Question: merci\nReply:"))  # fmt: skip
    assert not m.audit_dropped(row("c", "Question: 2arenle hal shaher 3an el nafs el ayyam el shaher li mara2\nReply:"))
    assert not m.audit_dropped(row("d", "Question: farjine masroufe hal sene m2assam 7asab el category\nReply:"))


def test_her_audit_spellings_apply_to_every_question_and_nothing_else():
    old = row("e", "Rules: eh hek tamam\n\nQuestion: eh hek tamam, merci\nReply: REPLY: x\n\n"
                   "Question: shu howe el majmou3 li sarafto? aya shaher ba3za2et fi aktar, july aw 2ayar\nReply:")  # fmt: skip
    new = m.audit_fixed(old)["messages"][0]["content"]
    assert "Rules: eh hek tamam" in new and "Question: eh hek tamem, merci" in new
    assert "shu howe majmou3 li sarafto? aya shaher ba3za2et fi aktar shi, july aw 2ayar" in new
    assert m.audit_fixed(row("f", "Question: aya shaher ba3za2et fi aktar shi?\nReply:")) is None


ANSWER_PROMPT = ("Rules: say it in 2ellak form\nToday: 2027-01-13\nThe user is a man.\n"
                 "Earlier questions in this chat (the question below may follow on from them; name what it is about):\n"
                 "- how much spent 3al Spotify?\n- shu howe el majmou3 li sarafto?\nQuestion: Eh\nPeriod: all receipts\n\n"
                 "Answer:")  # fmt: skip


def test_her_question_fixes_reach_an_answer_prompts_list_of_earlier_questions():  # 2026-12-08
    new = m.audit_fixed(row("g", ANSWER_PROMPT, "Dafa3et $84.50."))["messages"][0]["content"]
    assert "- how much spent 3a Spotify?\n- shu howe majmou3 li sarafto?\nQuestion: Eh" in new
    assert "Rules: say it in 2ellak form" in new  # the instructions are not hers to respell
    listed = ANSWER_PROMPT.replace("how much spent 3al Spotify?", "ok w hayda bas li jebton mn Burger House?")
    assert m.audit_dropped(row("h", listed, "x"))  # a line she cannot read is dropped from the list too


def test_a_subscription_takes_3a_but_a_category_or_a_ride_keeps_3al():  # her ruling, 2026-12-08
    fixed = m.audit_fixed(row("i", "Question: adde dafa3et aal Netflix w 3al anghami?\nReply:"))
    assert "Question: adde dafa3et aa Netflix w 3a anghami?" in fixed["messages"][0]["content"]
    assert m.audit_fixed(row("j", "Question: adesh sarafet 3al subscriptions w 3al Uber?\nReply:")) is None


def test_her_rulings_on_the_assistants_words_reach_the_target_and_earlier_replies_but_never_a_query():  # 2026-12-08
    prompt = "Question: hi\nReply: REPLY: Hahaha merci, ente ktir hboube!\n\nQuestion: shu baddak?\nReply:"
    new = m.audit_fixed(row("k", prompt, "REPLY: Fiye 2ellik adesh sarafte, men fwatirik."))
    assert "Reply: REPLY: Hahaha merci, ente ktir haboube!" in new["messages"][0]["content"]
    assert new["messages"][-1]["content"] == "REPLY: Fiye 2elik adesh sarafte, men fwatirik."
    answer = m.audit_fixed(row("l", "Question: w Bolt?\nReply:", "El shaher el madi rehet aa Bolt martein."))
    assert answer["messages"][-1]["content"] == "El shaher el madi sta3malt Bolt martein."
    query = "SELECT vendor FROM receipts WHERE vendor = 'Cafe ella'"
    assert m.audit_fixed(row("m", "Question: q\nReply:", query)) is None


def test_3a_shu_ra7o_only_when_the_user_speaks_of_the_money():  # her ruling, 2026-12-05
    plain = row("p", said("woman", "Question: aanjad!\nReply:"), "REPLY: Eh, ktir!")
    assert m.neutral_reaction(plain)["messages"][-1]["content"] == "REPLY: Badik nshuf el tafasil sawa?"
    money = row("q", said("woman", "Question: wer kel hal masari?\nReply:"), "REPLY: Eh, ktir!")
    assert m.neutral_reaction(money)["messages"][-1]["content"] == "REPLY: Baddik tshoufe 3a shu ra7o?"


def _reaction(spec, prompt, gold, gender="woman"):
    return m.reaction_offer(row(spec, said(gender, prompt), gold))


def test_venting_right_after_a_total_gets_sympathy_alone():  # her answer, 2026-12-05
    new = _reaction("c48", "Question: adesh sarafet bel majmou3 el shaher li mara2?\nReply: SELECT 1\n\n"
                           "Question: ana t3ebet men kel hal dafe3\nReply:",
                    "REPLY: Ouf, ajedik! Badik farjike aa shu sarafti aktar shi?")  # fmt: skip
    assert new["messages"][-1]["content"] == "REPLY: Ouf, ajedik!"  # venting after a total: sympathy alone


def test_a_first_message_complaint_keeps_its_invitation():
    assert _reaction("y", "Question: ya wayle 3a hal masrouf\nReply:",
                     "REPLY: Ma3ik 7a2, kel shi sar ghale! Badik farjike aa shu sarafti aktar shi?") is None


def test_a_plain_surprise_gets_hers_or_nshuf_and_no_gender_keeps_fina():
    for spec in ("a", "b", "c", "d", "e"):
        new = _reaction(spec, "Question: aday saraft?\nReply: SELECT 1\n\nQuestion: wow\nReply:",
                        "REPLY: Baddik tshoufe 3a shu ra7o?")  # fmt: skip
        assert new["messages"][-1]["content"] in ("REPLY: Fie farjike kif tole3 hal2ad?",
                                                  "REPLY: Be2dar farjike kif tole3 hal2ad?",
                                                  "REPLY: Badik nshuf el tafasil sawa?")
    none = _reaction("f", "Question: aanjad!\nReply:", "REPLY: Badak nshuf el tafasil sawa?", gender="not given")
    assert none["messages"][-1]["content"] == "REPLY: Fina nshuf el tafasil sawa."


def test_subscriptions_and_rides_are_not_places_but_delivery_is():  # her call, 2026-12-05 (Duolingo among "ma7alet")
    from app.domain.assistant.prompt import INSTRUCTIONS

    old_rules = INSTRUCTIONS
    for old, new in m.PLACES_PROMPT:
        old_rules = old_rules.replace(new, old)
    prompt = (f"{old_rules}\nThe user's vendors: \"Spinneys\", \"Bolt\", \"Toters\", \"Anghami\", \"Uber\"\n\n"
              "Question: aya ma7alet rehet 3layon hal shaher?\nReply:")
    gold = ("SELECT vendor, SUM(amount_usd) AS total_usd FROM category_spending WHERE category NOT IN ('Utilities', "
            "'Tax, discounts & rounding') AND vendor NOT IN ('Anghami') GROUP BY vendor")
    new = m.places_rule(row("p-1", prompt, gold))
    assert INSTRUCTIONS in new["messages"][0]["content"] and new["labels"]["places_rule"]
    assert new["messages"][-1]["content"] == (
        "SELECT vendor, SUM(amount_usd) AS total_usd FROM category_spending WHERE category NOT IN ('Utilities', "
        "'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN ('Anghami', 'Uber', 'Bolt') GROUP BY vendor")
    # a user with no subscription or ride: the categories alone
    assert m.not_visits_clause(["Spinneys", "Toters"]) == (
        "category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding')")
    assert m.places_rule(row("p-2")) is None  # an answer-step prompt has no query rules


def test_a_line_replayed_with_the_new_rule_text_still_gets_the_new_clause():
    from app.domain.assistant.prompt import INSTRUCTIONS

    prompt = f"{INSTRUCTIONS}\nThe user's vendors: \"Uber\", \"Shahid\"\n\nQuestion: kam ma7al rehet?\nReply:"
    gold = ("SELECT COUNT(DISTINCT vendor) AS shops FROM category_spending WHERE category NOT IN ('Utilities', "
            "'Tax, discounts & rounding') AND vendor NOT IN ('Shahid')")
    assert m.places_rule(row("p-3", prompt, gold))["messages"][-1]["content"].endswith(
        "category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN ('Shahid', 'Uber')")


WHY = ("SELECT receipt_date, vendor, item_name, brand, currency, line_total, line_total_usd FROM purchases WHERE "
       "item_name = 'burger' ORDER BY line_total_usd DESC LIMIT 10")


def test_why_so_much_counts_every_purchase_in_the_gold_and_earlier_replies():  # her ruling, 2026-12-08
    prompt = f"Question: aday 3al burger?\nReply: {WHY}\n\nQuestion: w er?\nReply:"
    new = m.why_counted(row("w", prompt, WHY))
    for text in (new["messages"][0]["content"], new["messages"][-1]["content"]):
        assert "line_total_usd, COUNT(*) OVER () AS times FROM purchases" in text
        assert "ORDER BY line_total_usd DESC, receipt_date DESC LIMIT 10" in text
    assert m.why_counted(new) is None  # once is enough
    other = "SELECT item_name, line_total_usd FROM purchases ORDER BY line_total_usd DESC LIMIT 10"
    assert m.why_counted(row("x", "Question: q\nReply:", other)) is None  # another top-10 query is not "why so much"


def test_a_difference_question_takes_the_difference_query_or_since_e1_a_split_by_period():  # her option A, 2026-12-08
    split = ("SELECT date_trunc('month', receipt_date) AS month, currency, SUM(total) AS total_spent, SUM(total_usd) AS "
             "total_spent_usd FROM receipts GROUP BY month, currency ORDER BY month, currency")
    week = split.replace("'month'", "'week'").replace("AS month", "AS week").replace("BY month", "BY week")
    one_sum = "SELECT currency, SUM(total) AS total_spent FROM receipts GROUP BY currency"
    ask = "Question: adde el fare2 ben masroufe hal shaher w el shaher li ablo\nReply:"
    assert not m.contradicts_a_rule(row("d1", ask, split))
    assert not m.contradicts_a_rule(row("d2", ask, week))
    assert m.contradicts_a_rule(row("d3", ask, one_sum))  # one total cannot say the difference
    by_category = split.replace("date_trunc('month', receipt_date) AS month", "category")
    assert m.contradicts_a_rule(row("d4", ask, by_category))  # not a split by period


def test_a_difference_computed_by_subtracting_aggregates_in_the_query_is_kept():  # R48; r-x15/16 were dropped
    shop_diff = ("SELECT vendor, currency, ROUND(AVG(price), 2) AS avg_price, ROUND(AVG(price) - MIN(AVG(price)) OVER "
                 "(PARTITION BY currency), 2) AS more_than_cheapest FROM purchases GROUP BY vendor, currency")
    ask = "Question: shu el fare2 bi se3r el djej bayn el ma7allet?\nReply:"
    assert not m.contradicts_a_rule(row("s1", ask, shop_diff))
    assert m.contradicts_a_rule(row("s2", ask, shop_diff.split(", ROUND(AVG(price) -")[0] + " FROM purchases"))


def test_yes_no_and_once_bought_lines_take_the_forms_the_new_batch_teaches():  # her yes, 2026-12-08
    yes_no = "SELECT COUNT(*) AS times FROM purchases WHERE item_name ILIKE '%sushi%'"
    fixed = m.gold_fixed(row("ft6-ch-x-db05", gold=yes_no))
    assert fixed["messages"][-1]["content"].startswith("SELECT COUNT(*) AS times, MAX(receipt_date) AS last_date FROM")
    once = ("SELECT item_name, MIN(receipt_date) AS bought_on FROM purchases GROUP BY item_name HAVING "
            "COUNT(DISTINCT receipt_id) = 1 ORDER BY bought_on DESC")
    fixed = m.gold_fixed(row("ft6-cd-vo2", gold=once))["messages"][-1]["content"]
    assert "MIN(vendor) AS vendor" in fixed and fixed.endswith("ORDER BY receipt_date") and "bought_on" not in fixed


def test_a_reaction_right_after_the_details_never_gets_the_offer_again():  # her rule, 2026-12-09
    lines = "SELECT category, currency, SUM(amount) AS total_spent FROM category_spending GROUP BY category, currency"
    total = "SELECT currency, SUM(total) AS total_spent FROM receipts GROUP BY currency"
    after_details = f"Question: farjine 3a shu\nReply: {lines}\n\nQuestion: w er hal2ad dafa3et?\nReply:"
    after_total = f"Question: shu sarafet?\nReply: {total}\n\nQuestion: w er hal2ad dafa3et?\nReply:"
    assert m.details_shown(after_details) and not m.details_shown(after_total)
    budget = "SELECT category, currency, monthly_limit, spent, remaining FROM budgets"
    assert not m.details_shown(f"Question: budget?\nReply: {budget}\n\nQuestion: shu?!\nReply:")  # status, not details
    # an offer drawn after the details: her confirmation in the user's form instead, or the sympathy alone
    for gender, expected in (("man", "REPLY: Eh hal2ad dafa3et!"), ("woman", "REPLY: Eh hal2ad dafa3ti!"),
                             ("not given", "REPLY: Eh hal2ad, ktir fi ghala!")):
        new = _reaction("s1", after_details, "REPLY: Badak nshuf el tafasil sawa?", gender=gender)
        assert new["messages"][-1]["content"] == expected
        guess = m.neutral_reaction(row("s2", said(gender, after_details), "REPLY: Eh, ktir!"))
        assert guess["messages"][-1]["content"] == expected
    vent = _reaction("s3", after_details, "REPLY: Ouf, ajedik! Badik farjike aa shu sarafti aktar shi?")
    assert vent["messages"][-1]["content"] == "REPLY: Ouf, ajedik!"
    # after a total the offer stays: one of her offers, in the user's form
    kept = _reaction("s4", after_total, "REPLY: Badik nshuf el tafasil sawa?")
    reply = (kept or {"messages": [{"content": "REPLY: Badik nshuf el tafasil sawa?"}]})["messages"][-1]["content"]
    assert reply in ("REPLY: Badik nshuf el tafasil sawa?", "REPLY: Fie farjike kif tole3 hal2ad?",
                     "REPLY: Be2dar farjike kif tole3 hal2ad?")


def test_venting_after_a_query_loses_a_sheflak_offer_too():  # her rules of 2026-12-05 and 2026-12-09; v00736
    lines = "SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending GROUP BY category"
    prompt = said("man", f"Question: top 3 categories\nReply: {lines}\n\nQuestion: ma ba2a ma3e shi mn el ma3ash\nReply:")
    new = m.reaction_offer(row("b5-talk-v-201", prompt, "REPLY: Ouf say2a! badak sheflak 3a shu sarafet aktar shi?"))
    assert new["messages"][-1]["content"] == "REPLY: Ouf say2a!"
    # a complaint as the first message keeps it (nothing was shown yet)
    first = row("b5-talk-t-42", said("woman", "Question: El ma3ash tar\nReply:"),
                "REPLY: Ouf say2a! badik sheflik 3a shu sarafte aktar shi?")
    assert m.reaction_offer(first) is None
