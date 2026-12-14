"""The old answers on a category's spending this month whose query now reads the budget (budget_answers, 2026-12-11)."""

import json

from research.dataset import budget_answers as b

THIS_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + "
              "INTERVAL '1 month'")


def _spent(category, period=THIS_MONTH):
    return ("SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending "
            f"WHERE category = '{category}' AND {period} GROUP BY currency")


def _line(prompt, target, user, spec="s1"):
    return json.dumps({"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": target}],
                       "labels": {"user": user, "spec": spec, "gender": "man"}})


def _answer_prompt(question):
    return (f"Write the answer to the user's question.\n\nToday: 2026-12-11\nQuestion: {question}\n"
            f"{b.SPENT_COLUMNS}\nRow: USD | 10.00 | 10.00\n")


def test_only_answers_whose_query_now_reads_a_budget_are_taken(tmp_path):
    rows = [
        _line("You answer questions\n\nQuestion: adey sarafet 3al groceries hal shaher?\nReply:", _spent("Groceries"), 3),
        _line(_answer_prompt("adey sarafet 3al groceries hal shaher?"), "Sarafet $10.00.", 3),
        _line("You answer questions\n\nQuestion: adey sarafet 3al health hal shaher?\nReply:", _spent("Health"), 3),
        _line(_answer_prompt("adey sarafet 3al health hal shaher?"), "Sarafet $10.00.", 3),  # no Health budget
        _line("You answer questions\n\nQuestion: adey sarafet 3al groceries hal shaher?\nReply:", _spent("Groceries"), 70),
        _line(_answer_prompt("adey sarafet 3al groceries hal shaher?"), "Sarafet $10.00.", 70),  # 70 has no budget
    ]
    (tmp_path / "train.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (tmp_path / "validation.jsonl").write_text("", encoding="utf-8")
    found = b.stale_lines(tmp_path)
    assert [(x["user"], x["question"]) for x in found] == [(3, "adey sarafet 3al groceries hal shaher?")]
    assert "FROM budgets" in found[0]["sql"] and "category = 'Groceries'" in found[0]["sql"]


def test_nothing_replaces_a_line_before_her_review(monkeypatch):
    monkeypatch.setattr(b, "REVIEWED_BY_HER", False)
    assert b.replacements() == {}
