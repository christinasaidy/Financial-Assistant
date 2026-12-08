"""The re-render of training prompts' totals (research/dataset/answer_totals.py, 2026-12-08, E1)."""

from research.dataset.answer_totals import rerender

# Her chat of 7 December, 20:13 ("aday fara2 masrufe bi hal shaher aan l shaher el madi"), as the old prompt showed it.
OLD = "\n".join([
    "Question: aday fara2 masrufe bi hal shaher aan l shaher el madi",
    "Result columns: month | currency | total_spent | total_spent_usd",
    "Row: 2026-11-01T00:00:00+02:00 | LBP | 9276000.00 | 103.64",
    "Row: 2026-11-01T00:00:00+02:00 | USD | 172.57 | 172.57",
    "Row: 2026-12-01T00:00:00+02:00 | LBP | 10500094.00 | 117.32",
    "Row: 2026-12-01T00:00:00+02:00 | USD | 43.83 | 43.83",
    "Column totals: total_spent_usd = 437.36",
    "",
    "Answer:",
])


def test_a_period_split_gets_each_total_and_the_difference_not_the_sum():
    new = rerender(OLD)
    assert "437.36" not in new  # the two months added
    # each month: 103.64 + 172.57 = 276.21 and 117.32 + 43.83 = 161.15; difference 115.06 (by hand)
    assert ("Column totals: total_spent_usd (November 2026) = 276.21, total_spent_usd (December 2026) = 161.15, "
            "total_spent_usd (difference between November 2026 and December 2026) = 115.06") in new


def test_a_result_with_no_period_keeps_its_totals_untouched():
    by_category = OLD.replace("month | currency", "category | currency").replace("2026-11-01T00:00:00+02:00", "Dining")
    by_category = by_category.replace("2026-12-01T00:00:00+02:00", "Groceries")
    assert rerender(by_category) == by_category  # its total was rendered from exact values: never re-summed
