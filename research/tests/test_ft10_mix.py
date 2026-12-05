"""The fine-tune 10 mix (research/dataset/ft10_mix.py): the audit's conflicts answered one way (2026-12-04)."""

import pytest

from research.dataset import ft10_mix as m

KADRI_SUM = ("SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE vendor = "
             "'{}' AND receipt_date >= date_trunc('month', CURRENT_DATE) GROUP BY currency")  # fmt: skip


def row(spec, prompt="Question: q\nReply:", gold="CLARIFY: Which months exactly?", user=35):
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"spec": spec, "kind": "clarify", "template": "T", "language": "english", "user": user}}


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
        old = row("ft6-ch-cd-js1", "Question: yiii hal2ad?\nReply:", "REPLY: Eh, ktir!")
        old["labels"]["gender"] = gender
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
