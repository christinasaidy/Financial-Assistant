"""The fine-tune 7 mix (research/dataset/ft7_mix.py): the "where" retarget, the brand column and the sample."""

from collections import namedtuple

from research.dataset import ft7_mix as m

Exchange = namedtuple("Exchange", "question reply shown")
LATEST = ("SELECT receipt_date, vendor FROM purchases WHERE item_name = 'shawarma' "
          "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
MONTH = "receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'"
TOTAL = (f"SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases "
         f"WHERE item_name = 'shawarma' AND {MONTH} GROUP BY currency")
LAST_PRICE = ("SELECT receipt_date, line_total FROM purchases WHERE item_name = 'shawarma' "
              "ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")


def test_where_after_a_monthly_total_lists_every_shop_of_that_month():
    target = m.where_target("Mn aya mahal?", LATEST, (Exchange("adde sarafet 3l shawarma hal shaher?", TOTAL, ""),))
    assert target == (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'shawarma' "
                      f"AND {MONTH} GROUP BY vendor ORDER BY times DESC, vendor")


def test_where_after_a_total_with_no_period_lists_every_shop():
    total = ("SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases "
             "WHERE item_name = 'shawarma' GROUP BY currency")
    assert m.where_target("men aya shop?", LATEST, (Exchange("sho el total 3al shawarma?", total, ""),)).endswith(
        "WHERE item_name = 'shawarma' GROUP BY vendor ORDER BY times DESC, vendor")


def test_the_last_time_keeps_the_latest_shop():
    earlier = (Exchange("adde sarafet 3l shawarma hal shaher?", TOTAL, ""),)
    assert m.where_target("which shop was it from last time?", LATEST, earlier) is None
    assert m.where_target("men aya mahal jebto ekher marra?", LATEST, earlier) is None
    # after a last-time price the earlier turn is not a total
    assert m.where_target("Mn aya mahal?", LATEST, (Exchange("adde dafa3et 3al shawarma ekher marra?", LAST_PRICE, ""),)) is None
    # "ekher shaher" in the earlier total names its period, not the last time
    last_month = TOTAL.replace(MONTH, "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'")
    assert m.where_target("Mn aya mahal?", LATEST, (Exchange("adde sarafet 3l shawarma ekher shaher?", last_month, ""),))


def test_where_for_another_item_than_the_total_stays():
    other = TOTAL.replace("'shawarma'", "'falafel'")
    assert m.where_target("Mn aya mahal?", LATEST, (Exchange("adde sarafet 3al falafel hal shaher?", other, ""),)) is None


def test_lists_of_lines_get_the_brand_after_the_item():
    assert m.with_brand("SELECT receipt_date, vendor, item_name, currency, line_total FROM purchases WHERE x ORDER BY receipt_date") == (
        "SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases WHERE x ORDER BY receipt_date")
    for unchanged in (TOTAL, LATEST,
                      "SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases",
                      "SELECT item_name, SUM(line_total) FROM purchases GROUP BY item_name",
                      "SELECT receipt_date, vendor, total FROM receipts"):
        assert m.with_brand(unchanged) == unchanged


def test_the_brand_goes_into_the_chats_earlier_sql_too():
    listed = "SELECT receipt_date, item_name, currency, line_total FROM purchases WHERE item_name = 'chips'"
    row = {"messages": [{"role": "user", "content": f"Earlier in this chat:\nQuestion: shu jebet?\nReply: {listed}\n\nQuestion: w adde?\nReply:"},
                        {"role": "assistant", "content": TOTAL}],
           "labels": {"kind": "sql"}}
    out = m.brand_row(row)
    assert "Reply: SELECT receipt_date, item_name, brand, currency, line_total FROM" in out["messages"][0]["content"]
    assert out["messages"][1]["content"] == TOTAL and out["labels"]["brand_column"]
    answer = {**row, "labels": {"kind": "answer"}}
    assert m.brand_row(answer) is answer


def _row(kind, template, n):
    return {"labels": {"kind": kind, "template": template, "spec": f"{template}-{n}"}}


def test_the_sample_keeps_every_kind_and_the_forced_lines_and_is_the_same_each_time():
    rows = [_row("sql", "T1", n) for n in range(500)] + [_row("sql", "T2", n) for n in range(5)] + [_row("reply", "R1", 0)]
    forced = [rows[3]]
    first = m.sample(rows, 50, forced, "seed")
    assert len(first) == 50 and rows[3] in first
    assert {m.stratum(r) for r in first} == {("sql", "T1"), ("sql", "T2"), ("reply", "R1")}
    assert [r["labels"]["spec"] for r in first] == [r["labels"]["spec"] for r in m.sample(rows, 50, forced, "seed")]


def test_the_leak_check_finds_kept_out_items_and_test_copies():
    row = {"messages": [{"role": "user", "content": "Question: how much did I spend on okra this month?\nReply:"},
                        {"role": "assistant", "content": "SELECT SUM(line_total) FROM purchases WHERE item_name = 'okra'"}],
           "labels": {"kind": "sql", "spec": "x"}}
    found = m.leaks([row], lambda q: q.startswith("how much did I spend on okra"))
    assert any("kept-out item" in p for p in found["x"]) and any("copies a test question" in p for p in found["x"])
