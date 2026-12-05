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
    assert set(m.RELABEL) >= {"b5-talk-t-130", "b5-talk-t-131", "b5-talk-t-126", "b5-talk-t-305", "ft6-ch-cd-f28"}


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


def test_w_er_hal2ad_dafa3et_after_a_total_is_the_breakdown():
    assert m.RELABEL["ft6-ch-cd-f27"] == ("bycat", "", "tw")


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
