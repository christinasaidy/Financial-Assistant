"""The full audit's SQL fixes (research/dataset/audit_sql_fixes.py); expected SQL written by hand."""

from research.dataset import audit_sql_fixes as a


def _row(spec, question, gold, history=""):
    prompt = f"You answer questions...\n\n{history}Question: {question}\nReply:"
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"spec": spec, "kind": "sql"}}


PER_100 = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / quantity) / "
           "size_amount * 100), 2) AS average_price_per_100 FROM purchases WHERE item_name = 'cat litter' AND size_unit "
           "IN ('g', 'ml') GROUP BY vendor, currency ORDER BY average_price_per_100, vendor")  # fmt: skip


def test_a_price_per_100_is_grouped_by_its_unit_once():
    assert a.per_unit(PER_100) == PER_100.replace("GROUP BY vendor, currency ORDER", "GROUP BY vendor, currency, size_unit ORDER")
    assert a.per_unit(a.per_unit(PER_100)) == a.per_unit(PER_100)
    plain = "SELECT vendor, SUM(total_usd) AS spent FROM receipts GROUP BY vendor ORDER BY spent DESC"
    assert a.per_unit(plain) == plain


def test_a_shop_price_column_is_named_after_its_own_shop():
    sql = ("SELECT item_name, ROUND(AVG(price) FILTER (WHERE vendor = 'Supermarché Akl'), 2) AS price_at_o_c, "
           "ROUND(AVG(price) FILTER (WHERE vendor = 'O&C'), 2) AS price_at_charcutier_aoun FROM purchases")
    assert a.realiased(sql) == sql.replace("price_at_o_c", "price_at_supermarche_akl").replace(
        "price_at_charcutier_aoun", "price_at_o_c")


def test_the_most_expensive_shop_comes_first():
    old = PER_100
    rows, used, _ = a.fixed([_row("b3-35-2", "Where was cat litter most expensive?", old)])
    new = rows[0]["messages"][-1]["content"]
    assert "ORDER BY average_price_per_100 DESC, vendor" in new and "size_unit ORDER" in new
    assert used == {("b3-35-2", "Where was cat litter most expensive?")}


def test_a_follow_up_and_its_earlier_turn_keep_the_shop():
    month = a._MONTH
    history = f"Earlier in this chat:\nQuestion: How much did I spend at Spinneys this month?\nReply: {a._TOTAL}{month} GROUP BY currency\n\n"
    gold = a._TOTAL + "receipt_date > CURRENT_DATE - INTERVAL '3 months' AND receipt_date <= CURRENT_DATE GROUP BY currency"
    rows, _, _ = a.fixed([_row("15-17", "And for the last 3 months?", gold, history)])
    prompt, new = rows[0]["messages"][0]["content"], rows[0]["messages"][-1]["content"]
    assert "at Hibou this month?\nReply: " + a._TOTAL + "vendor = 'Hibou' AND " in prompt and "Spinneys" not in prompt
    assert new.startswith(a._TOTAL + "vendor = 'Hibou' AND receipt_date > CURRENT_DATE - INTERVAL '3 months'")


def test_a_basmati_question_back_becomes_the_rice_count_and_its_kind_follows():
    rows, _, _ = a.fixed([_row("ft6-jd-c02_2", "kam mara jebt rezz basmati hay el sene?",
                               "CLARIFY: ma edert le2e fatura fiya roz basmati, 2asdik roz?")])
    assert rows[0]["messages"][-1]["content"] == a._RICE and rows[0]["labels"]["kind"] == "sql"


def test_a_copy_without_the_old_text_is_left_alone_and_not_counted():
    gold = "SELECT 1"
    rows, used, counts = a.fixed([_row("27-9", "Check my receipts for total spent on Rexona deo since january", gold)])
    assert rows[0]["messages"][-1]["content"] == gold and not used and counts["fixed"] == 0


def test_the_builders_fixed_at_their_source(ft6_restored):
    import research.dataset.ft10_chats  # noqa: F401  (registers the builders; conftest puts ft6_chats back)

    c = ft6_restored

    risers = c.BUILDERS["risers"]("", "", "", None)
    assert ("SELECT f.item_name, f.currency, f.unit, f.first_date, ROUND(f.first_price, 2) AS first_price, l.last_date, "
            "ROUND(l.last_price, 2) AS last_price, ROUND(100.0 * (l.last_price - f.first_price) / f.first_price, 1) AS "
            "percent_change FROM f JOIN l") in risers  # A4: the answer can say how much
    assert c.BUILDERS["subscheap"]("", "", "", None).endswith("FROM subscriptions ORDER BY amount LIMIT 1")  # A11
    assert c.BUILDERS["subsbyprice"]("", "", "", None).endswith("FROM subscriptions ORDER BY amount DESC")
    assert c.period_sql("mon:11", __import__("datetime").date(2027, 8, 24)) == (
        "receipt_date >= '2026-11-01' AND receipt_date < '2026-12-01'")  # A5: "be november" in August


def test_khodra_lists_leave_out_legumes_and_olives_but_other_lists_keep_them():
    sql = ("SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name IN ('carrots', 'chickpeas', "
           "'eggplant', 'foul', 'garlic', 'lentils', 'olives', 'potatoes') GROUP BY currency")
    expected = ("SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE item_name IN ('carrots', "
                "'eggplant', 'garlic', 'potatoes') GROUP BY currency")
    assert a.khodra("adesh tkalafet 3al khodra hal shaher?", sql) == expected
    assert a.khodra("how much went on vegetables last month?", sql) == expected
    assert a.khodra("aday sarafet 3al mouneh hal shaher?", sql) == sql  # not a khodra question
    only = "SELECT 1 FROM purchases WHERE item_name IN ('foul', 'olives')"
    assert a.khodra("shu el khodra li jebta?", only) == only  # never an empty list
    rows, _, counts = a.fixed([_row("ft6-kp22b", "adesh tkalafet 3al khodra hal shaher?", sql)])
    assert rows[0]["messages"][-1]["content"] == expected and counts["khodra"] == 1


VISITS_OLD = ("SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category NOT IN "
              "('Utilities', 'Tax, discounts & rounding') AND vendor NOT IN ('Anghami') GROUP BY vendor ORDER BY visits "
              "DESC LIMIT 1")  # fmt: skip


def test_an_earlier_reply_counting_visits_leaves_out_this_users_rides_and_subscriptions():
    vendors = 'The user\'s vendors: "Kadri", "Bolt", "Anghami", "Allo Taxi"\n\n'
    history = f"Question: aktar ma7al rehet 3le?\nReply: {VISITS_OLD}\n"
    row = _row("x-1", "w hal shaher?", "SELECT 1", history)
    row["messages"][0]["content"] = row["messages"][0]["content"].replace("\n\n", "\n" + vendors, 1)
    rows, _, counts = a.fixed([row])
    prompt = rows[0]["messages"][0]["content"]
    assert ("WHERE category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN "
            "('Anghami', 'Bolt', 'Allo Taxi') GROUP BY vendor") in prompt
    assert VISITS_OLD not in prompt and counts["visits in history"] == 1
    again, _, counts = a.fixed(rows)
    assert again[0]["messages"][0]["content"] == prompt and counts["visits in history"] == 0
    no_line = _row("x-2", "w hal shaher?", "SELECT 1", history)  # no vendor line: left as it is
    assert a.fixed([no_line])[0][0] == no_line


def test_a_receipt_list_request_lists_and_a_fill_up_count_counts_fuel():
    count = ("SELECT COUNT(*) AS receipt_count FROM receipts WHERE receipt_date >= date_trunc('week', CURRENT_DATE) AND "
             "receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'")
    rows, _, _ = a.fixed([_row("b2-1-1", "3eddele fwatire hal jemaa", count)])
    assert rows[0]["messages"][-1]["content"] == (
        "SELECT receipt_date, vendor, currency, total FROM receipts WHERE receipt_date >= date_trunc('week', "
        "CURRENT_DATE) AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week' ORDER BY receipt_date")
    medco = ("SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'Medco' AND receipt_date >= "
             "'2026-11-18'")
    rows, _, _ = a.fixed([_row("b3-37-8", "Mn nhar el erb3a la hala2 kam mara 3abbet benzine mn Medco?", medco)])
    assert rows[0]["messages"][-1]["content"] == (
        "SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'fuel' AND vendor = 'Medco' AND "
        "receipt_date >= '2026-11-18'")


# Her decision of 2026-12-09: "which shop / category most" after a question about all the spending in a period
MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + "
         "INTERVAL '1 month'")  # fmt: skip
MONTH_TOTAL = f"SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE {MONTH} GROUP BY currency"
TOP_SHOP = "SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts GROUP BY vendor ORDER BY total_spent_usd DESC LIMIT 1"
TOP_CATEGORY = ("SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category <> 'Tax, "
                "discounts & rounding' GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip


def test_a_top_shop_or_category_follow_up_keeps_the_period():
    assert a.kept_period(MONTH_TOTAL, "aktar mahal def3a eendo?", TOP_SHOP) == (
        f"SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE {MONTH} GROUP BY vendor ORDER BY "
        "total_spent_usd DESC LIMIT 1")  # fmt: skip
    day = "SELECT SUM(total_usd) AS total_spent_usd FROM receipts WHERE receipt_date = CURRENT_DATE - 2"
    assert a.kept_period(day, "aa shu rah akbar part mn masroufe", TOP_CATEGORY) == (
        "SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category <> 'Tax, discounts "
        "& rounding' AND receipt_date = CURRENT_DATE - 2 GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip


def test_the_period_is_not_kept_when_there_is_none_to_keep_or_the_question_has_its_own():
    for question in ("aktar mahal def3a eendo bel majmou3?", "Top shop overall?", "3adatan aktar mahal bedfa3 3endo?",
                     "aktar mahal def3a eendo hal sene?", "aktar mahal def3a eendo men awal ma sajalet?"):
        assert a.kept_period(MONTH_TOTAL, question, TOP_SHOP) == TOP_SHOP, question
    one_item = MONTH_TOTAL.replace("FROM receipts WHERE", "FROM purchases WHERE item_name = 'cake' AND")
    two_months = ("SELECT SUM(total_usd) FILTER (WHERE receipt_date >= date_trunc('month', CURRENT_DATE)) AS this_month "
                  "FROM receipts WHERE receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month'")  # fmt: skip
    by_month = ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts "
                "WHERE receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP BY month")  # fmt: skip
    latest = "SELECT receipt_date, vendor, total FROM receipts ORDER BY receipt_date DESC LIMIT 1"
    for before in (one_item, two_months, by_month, latest):
        assert a.kept_period(before, "aktar mahal def3a eendo?", TOP_SHOP) == TOP_SHOP, before
    cheapest = ("SELECT vendor, currency, ROUND(AVG(line_total), 2) AS average_price FROM purchases WHERE item_name = "
                "'garlic' GROUP BY vendor, currency ORDER BY average_price, vendor")  # fmt: skip
    assert a.kept_period(MONTH_TOTAL, "wen arkhas el toum?", cheapest) == cheapest


def test_the_period_is_kept_in_the_target_and_in_the_chat_s_history():
    history = (f"Earlier in this chat:\nQuestion: adesh sarafet hal shaher?\nReply: {MONTH_TOTAL}\n"
               f"Question: aktar mahal def3a eendo?\nReply: {TOP_SHOP}\n\n")
    rows, _, counts = a.fixed([_row("s1", "w aktar category?", TOP_CATEGORY, history)])
    prompt, gold = rows[0]["messages"][0]["content"], rows[0]["messages"][-1]["content"]
    assert f"Reply: SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE {MONTH} GROUP BY" in prompt
    # the third question keeps the month too: its last reply, the top shop, is judged as fixed
    assert counts == {**counts, "kept period in history": 1, "kept period": 1}
    assert gold == TOP_CATEGORY.replace(" GROUP BY", f" AND {MONTH} GROUP BY") and rows[0]["labels"]["audit_sql_fix"]
    chain = (f"Earlier in this chat:\nQuestion: adesh sarafet hal shaher?\nReply: {MONTH_TOTAL}\nQuestion: aktar mahal "
             f"def3a eendo?\nReply: {TOP_SHOP}\nQuestion: w aktar category?\nReply: {TOP_CATEGORY}\n\n")  # fmt: skip
    assert a.kept_period_in_history(f"x\n\n{chain}Question: merci\nReply:").count(MONTH) == 3
    rows, _, counts = a.fixed([_row("s2", "aktar mahal def3a eendo?", TOP_SHOP,
                                    f"Earlier in this chat:\nQuestion: adesh sarafet hal shaher?\nReply: {MONTH_TOTAL}\n\n")])
    assert counts["kept period"] == 1 and MONTH in rows[0]["messages"][-1]["content"]


def test_a_brand_named_alone_filters_on_the_brand_only():  # A24, her ruling of 2026-11-29
    old = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / quantity) / "
           "size_amount * 100), 2) AS average_price_per_100 FROM purchases WHERE item_name = 'chocolate' AND vendor IN "
           "('Happy', 'Rizk Market') AND size_unit IN ('g', 'ml') AND brand = 'milka' GROUP BY vendor, currency, size_unit")
    question = "el milka 3am jeeba arkhas bi Happy aw Rizk Market"
    rows, used, _ = a.fixed([_row("ft6-ch-r-x03", question, old)])
    assert rows[0]["messages"][-1]["content"] == (
        "SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / quantity) / "
        "size_amount * 100), 2) AS average_price_per_100 FROM purchases WHERE brand = 'milka' AND vendor IN "
        "('Happy', 'Rizk Market') AND size_unit IN ('g', 'ml') GROUP BY vendor, currency, size_unit")
    assert used == {("ft6-ch-r-x03", question)}
    total = ("SELECT currency, SUM(line_total) AS total_spent, SUM(line_total_usd) AS total_spent_usd FROM purchases "
             "WHERE item_name = 'painkillers' AND brand = 'panadol' AND receipt_date = '2025-12-16' GROUP BY currency")
    earlier = f"Earlier in this chat:\nQuestion: nhar el tleta el Panadol la7alo, shu tole3 masroufe 3le?\nReply: {total}\n\n"
    rows, _, _ = a.fixed([_row("ch4-t-3", "w khayye?", "UNSUPPORTED", earlier)])
    assert "WHERE brand = 'panadol' AND receipt_date" in rows[0]["messages"][0]["content"]
    assert "item_name" not in rows[0]["messages"][0]["content"]
    # a brand question that names its item keeps it ("Nutella chocolate spread": both said)
    said = "how much did I spend on Nutella chocolate spread this weekend"
    keep = total.replace("painkillers", "chocolate spread").replace("panadol", "nutella")
    rows, used, _ = a.fixed([_row("19-4", said, keep)])
    assert rows[0]["messages"][-1]["content"] == keep and not used
