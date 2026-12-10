"""The full audit's SQL fixes (research/dataset/audit_sql_fixes.py); expected SQL written by hand."""

from research.dataset import audit_sql_fixes as a


def _row(spec, question, gold, history=""):
    prompt = f"You answer questions...\n\n{history}Question: {question}\nReply:"
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": gold}],
            "labels": {"spec": spec, "kind": "sql"}}


P = "COALESCE(unit_price, line_total / quantity)"
AVG = f"ROUND(AVG({P}), 2)"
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
    assert "ORDER BY average_price_per_100_usd DESC, vendor" in new and "size_unit ORDER" in new  # in dollars (12-10)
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
    assert rows[0]["messages"][-1]["content"] == (  # and, a price, each item of the brand apart, in dollars (12-10)
        "SELECT vendor, item_name, size_amount, size_unit, COUNT(*) AS purchase_count, ROUND(AVG(line_total_usd / "
        "quantity), 2) AS average_price_usd FROM purchases WHERE brand = 'milka' AND vendor IN ('Happy', 'Rizk Market') "
        "GROUP BY vendor, item_name, size_amount, size_unit ORDER BY item_name, average_price_usd, vendor")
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


# Her decision of 2026-12-10: a brand named alone in a price question shows each item of the brand apart, by item and
# size, so the model never needs to know which items or sizes a brand covers (the prompt lists the brands only).
COLGATE = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / quantity)), "
           "2) AS average_price, ROUND(AVG(COALESCE(unit_price, line_total / quantity)) - MIN(AVG(COALESCE(unit_price, "
           "line_total / quantity))) OVER (PARTITION BY currency), 2) AS more_than_cheapest FROM purchases WHERE brand = "
           "'colgate' AND size_amount IS NULL GROUP BY vendor, currency ORDER BY currency, average_price, vendor")


def test_a_brand_alone_price_gap_between_shops_is_per_item_and_size():
    assert a.per_item(COLGATE, "byefro2 se3r el colgate bayn supermarket w supermarket") == (
        "SELECT vendor, item_name, currency, size_amount, size_unit, COUNT(*) AS purchase_count, "
        f"{AVG} AS average_price, ROUND(AVG({P}) - MIN(AVG({P})) OVER (PARTITION BY item_name, currency, size_amount, "
        "size_unit), 2) AS more_than_cheapest FROM purchases WHERE brand = 'colgate' GROUP BY vendor, item_name, "
        "currency, size_amount, size_unit ORDER BY item_name, currency, average_price, vendor")


def test_a_brand_alone_price_history_shows_the_item_and_size_and_leaves_its_subquery_alone():
    old = (f"SELECT receipt_date, vendor, currency, {P} / size_amount * 1000 AS price_per_kilo FROM purchases WHERE "
           "brand = 'cheerios' AND size_unit = 'g' AND currency = (SELECT currency FROM purchases WHERE brand = "
           "'cheerios' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1) ORDER BY receipt_date")
    assert a.per_item(old, "how has the price of cheerios changed?") == (
        f"SELECT receipt_date, vendor, item_name, currency, {P} AS price, size_amount, size_unit FROM purchases WHERE "
        "brand = 'cheerios' AND currency = (SELECT currency FROM purchases WHERE brand = 'cheerios' ORDER BY "
        "receipt_date DESC, receipt_id DESC LIMIT 1) ORDER BY receipt_date")


def test_a_question_per_kilo_keeps_its_measure_with_the_item_added():
    old = (f"SELECT currency, COUNT(*) AS purchase_count, ROUND(AVG({P} / size_amount * 1000), 2) AS "
           "average_price_per_kilo FROM purchases WHERE brand = 'nutella' AND size_unit = 'g' GROUP BY currency")
    assert a.per_item(old, "shu average se3er el kilo el nutella li shtarayta") == (
        f"SELECT item_name, currency, COUNT(*) AS purchase_count, ROUND(AVG({P} / size_amount * 1000), 2) AS "
        "average_price_per_kilo FROM purchases WHERE brand = 'nutella' AND size_unit = 'g' GROUP BY item_name, "
        "currency ORDER BY item_name")


def test_a_year_comparison_of_a_brand_alone_is_per_item_and_size():
    old = ("SELECT date_trunc('year', receipt_date) AS year, currency, COUNT(*) AS purchase_count, ROUND(AVG("
           f"{P}), 2) AS average_price FROM purchases WHERE brand = 'lipton' AND receipt_date >= date_trunc('year', "
           "CURRENT_DATE) - INTERVAL '1 year' GROUP BY year, currency ORDER BY year, currency")
    assert a.per_item(old, "aday ken se3r el lipton el sene el madye w aday hal sene?") == (
        "SELECT date_trunc('year', receipt_date) AS year, item_name, currency, size_amount, size_unit, COUNT(*) AS "
        f"purchase_count, {AVG} AS average_price FROM purchases WHERE brand = 'lipton' AND receipt_date >= "
        "date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' GROUP BY year, item_name, currency, size_amount, "
        "size_unit ORDER BY item_name, year, currency")


def test_an_item_said_a_total_or_no_brand_is_left_alone():
    said = PER_100.replace("item_name = 'cat litter'", "item_name = 'toothpaste' AND brand = 'colgate'")
    total = "SELECT currency, SUM(line_total) AS total_spent FROM purchases WHERE brand = 'colgate' GROUP BY currency"
    for sql in (said, total, PER_100):
        assert a.per_item(sql, "wen arkhas") == sql


def test_an_earlier_brand_alone_price_in_a_chat_is_judged_by_its_own_question():
    latest = (f"SELECT receipt_date, vendor, currency, {P} AS price, size_amount, size_unit FROM purchases WHERE brand = "
              "'fine' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")
    earlier = f"Earlier in this chat:\nQuestion: adesh ken se3r Fine ekher mara?\nReply: {latest}\n\n"
    rows, _, counts = a.fixed([_row("x-1", "w el kleenex?", "UNSUPPORTED", earlier)])
    assert ("Reply: SELECT receipt_date, vendor, item_name, currency, " in rows[0]["messages"][0]["content"]
            and counts["per item in history"] == 1)


U = "line_total_usd / quantity"


def test_prices_set_side_by_side_are_compared_in_dollars():  # her decision of 2026-12-10
    old = (f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({P} / size_amount * 100), 2) AS "
           f"average_price_per_100, ROUND(AVG({P} / size_amount * 100) - MIN(AVG({P} / size_amount * 100)) OVER "
           "(PARTITION BY currency), 2) AS more_than_cheapest FROM purchases WHERE item_name = 'chocolate' AND vendor IN "
           "('Happy', 'Rizk Market') AND brand = 'milka' AND size_unit IN ('g', 'ml') GROUP BY vendor, currency ORDER BY "
           "currency, average_price_per_100, vendor")
    assert a.in_dollars(old) == (
        f"SELECT vendor, COUNT(*) AS purchase_count, ROUND(AVG({U} / size_amount * 100), 2) AS average_price_per_100_usd, "
        f"ROUND(AVG({U} / size_amount * 100) - MIN(AVG({U} / size_amount * 100)) OVER (), 2) AS more_than_cheapest_usd "
        "FROM purchases WHERE item_name = 'chocolate' AND vendor IN ('Happy', 'Rizk Market') AND brand = 'milka' AND "
        "size_unit IN ('g', 'ml') GROUP BY vendor ORDER BY average_price_per_100_usd, vendor")


def test_a_brand_alone_in_dollars_keeps_each_item_and_size_apart():
    shopdiff = a.per_item(f"SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({P}), 2) AS average_price, "
                          f"ROUND(AVG({P}) - MIN(AVG({P})) OVER (PARTITION BY currency), 2) AS more_than_cheapest FROM "
                          "purchases WHERE brand = 'dove' GROUP BY vendor, currency ORDER BY currency, average_price, vendor")
    assert a.in_dollars(shopdiff) == (
        f"SELECT vendor, item_name, size_amount, size_unit, COUNT(*) AS purchase_count, ROUND(AVG({U}), 2) AS "
        f"average_price_usd, ROUND(AVG({U}) - MIN(AVG({U})) OVER (PARTITION BY item_name, size_amount, size_unit), 2) AS "
        "more_than_cheapest_usd FROM purchases WHERE brand = 'dove' GROUP BY vendor, item_name, size_amount, size_unit "
        "ORDER BY item_name, average_price_usd, vendor")


def test_a_subquery_and_its_having_are_left_and_the_month_average_stops_mixing_currencies():
    sub = ("brand IN (SELECT brand FROM purchases WHERE item_name = 'labneh' AND vendor IN ('Bou Khalil', 'Happy') GROUP "
           "BY brand HAVING COUNT(DISTINCT vendor) = 2)")
    assert a.in_dollars(f"SELECT brand, vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG({P}), 2) AS average_price "
                        f"FROM purchases WHERE {sub} GROUP BY brand, vendor, currency") == (
        f"SELECT brand, vendor, COUNT(*) AS purchase_count, ROUND(AVG({U}), 2) AS average_price_usd FROM purchases WHERE "
        f"{sub} GROUP BY brand, vendor")
    # an outer HAVING is read too
    assert a.in_dollars(f"SELECT item_name, currency, ROUND(AVG({P}), 2) AS price FROM purchases GROUP BY item_name, "
                        f"currency HAVING AVG({P}) > 1 ORDER BY currency, AVG({P}) DESC") == (
        f"SELECT item_name, ROUND(AVG({U}), 2) AS price_usd FROM purchases GROUP BY item_name HAVING AVG({U}) > 1 ORDER BY "
        f"AVG({U}) DESC")
    assert a.in_dollars(f"SELECT date_trunc('month', receipt_date) AS month, ROUND(AVG({P}), 2) AS average_price FROM "
                        "purchases WHERE item_name = 'tea' GROUP BY month ORDER BY month") == (
        f"SELECT date_trunc('month', receipt_date) AS month, ROUND(AVG({U}), 2) AS average_price_usd FROM purchases WHERE "
        "item_name = 'tea' GROUP BY month ORDER BY month")


def test_one_items_own_prices_keep_the_currency_paid():
    kept = [
        f"SELECT receipt_date, vendor, currency, {P} AS price, size_amount, size_unit FROM purchases WHERE item_name = "
        "'tea' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1",  # the latest price
        f"SELECT currency, size_amount, size_unit, COUNT(*) AS purchase_count, ROUND(AVG({P}), 2) AS average_price FROM "
        "purchases WHERE item_name = 'tea' GROUP BY currency, size_amount, size_unit",  # usually pay
        f"WITH prices AS (SELECT item_name, currency, {P} AS price FROM purchases) SELECT item_name, currency FROM prices",
        "SELECT vendor, currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts GROUP BY "
        "vendor, currency",  # spending, not prices
    ]
    for sql in kept:
        assert a.in_dollars(sql) == sql


def test_the_items_she_bought_most_are_counted_by_times_bought_not_money():  # her app test, 2026-12-10
    gold = ("SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases WHERE receipt_date >= "
            "date_trunc('year', CURRENT_DATE) GROUP BY item_name ORDER BY total_spent_usd DESC LIMIT 1 OFFSET 2")
    rows, used, _ = a.fixed([_row("ft6-cd-vs12", "telet aktar item jebto hal sene", gold)])
    assert rows[0]["messages"][-1]["content"] == (
        "SELECT item_name, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE receipt_date >= "
        "date_trunc('year', CURRENT_DATE) GROUP BY item_name ORDER BY times DESC, item_name LIMIT 1 OFFSET 2")
    assert used == {("ft6-cd-vs12", "telet aktar item jebto hal sene")}


def test_why_so_much_gives_the_lines_receipts_and_total_for_all_of_them():  # her app test, 2026-12-10 ("9 marrat")
    old = ("SELECT receipt_date, vendor, item_name, brand, currency, line_total, line_total_usd, COUNT(*) OVER () AS times "
           "FROM purchases WHERE vendor = 'Atyab Farooj' AND receipt_date >= '2026-11-01' ORDER BY line_total_usd DESC, "
           "receipt_date DESC LIMIT 10")
    new = ("WITH lines AS (SELECT receipt_id, receipt_date, vendor, item_name, brand, currency, line_total, line_total_usd "
           "FROM purchases WHERE vendor = 'Atyab Farooj' AND receipt_date >= '2026-11-01') SELECT receipt_date, vendor, "
           "item_name, brand, currency, line_total, line_total_usd, (SELECT COUNT(*) FROM lines) AS lines_in_all, (SELECT "
           "COUNT(DISTINCT receipt_id) FROM lines) AS receipts_in_all, (SELECT SUM(line_total_usd) FROM lines) AS "
           "spent_usd_in_all FROM lines ORDER BY line_total_usd DESC, receipt_date DESC LIMIT 10")
    assert a.why_counts(old) == new
    assert a.why_counts(new) == new  # once
    plain = old.replace(", COUNT(*) OVER () AS times", "")
    assert a.why_counts(plain) == plain  # the old top-10 without a count is another kind: left
    rows, _, counts = a.fixed([_row("x-1", "ley hal2ad?", old, history=f"Question: w el ba2e?\nReply: {old}\n")])
    assert rows[0]["messages"][-1]["content"] == new and f"Reply: {new}\n" in rows[0]["messages"][0]["content"]
    assert counts["why counts"] == 1 and counts["why counts in history"] == 1


THIS_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + "
              "INTERVAL '1 month'")
LAST_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 month' AND receipt_date < "
              "date_trunc('month', CURRENT_DATE)")


def _spent(category, period=THIS_MONTH):
    return ("SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM category_spending "
            f"WHERE category = '{category}' AND {period} GROUP BY currency")


def _budget(category):
    return ("SELECT currency, monthly_limit, spent, remaining FROM budgets WHERE month = date_trunc('month', CURRENT_DATE) "
            f"AND category = '{category}'")


def _budgets_row(budgets, question, gold, history=""):
    row = _row("b2-1-1", question, gold, history)
    line = "The user's budgets this month: " + (", ".join(f'"{b}"' for b in budgets) or "(none yet)")
    row["messages"][0]["content"] = row["messages"][0]["content"].replace("\n\n", f"\n{line}\n\n", 1)
    return row


def test_a_category_spent_this_month_with_a_budget_reads_the_budget():  # her yes of 2026-12-11
    rows, _, counts = a.fixed([_budgets_row(("Groceries", "Transport"), "kif masrufe 3al transport hal shaher?",
                                            _spent("Transport"))])
    assert rows[0]["messages"][-1]["content"] == _budget("Transport")
    assert counts["as budget"] == 1


def test_no_budget_last_month_or_shops_stay_on_spending():
    kept = [
        _budgets_row(("Groceries",), "kif masrufe 3al transport hal shaher?", _spent("Transport")),  # no budget
        _budgets_row((), "aday sarafet 3al groceries hal shaher?", _spent("Groceries")),  # none at all
        _budgets_row(("Groceries",), "w el shaher el madi?", _spent("Groceries", LAST_MONTH)),  # last month
        _budgets_row(("Groceries",), "wen sarafet?", _spent("Groceries").replace("SELECT currency", "SELECT vendor, "
                     "currency").replace("GROUP BY currency", "GROUP BY vendor, currency")),  # shops
    ]
    rows, _, counts = a.fixed(kept)
    assert [r["messages"][-1]["content"] for r in rows] == [r["messages"][-1]["content"] for r in kept]
    assert counts["as budget"] == 0


def test_an_earlier_reply_on_a_budgeted_category_reads_the_budget_too():
    history = ("Earlier in this chat:\nQuestion: shu masrufe 3al groceries he shaher?\nReply: " + _spent("Groceries") +
               "\nQuestion: w 3al health?\nReply: " + _spent("Health") + "\n\n")
    row = _budgets_row(("Groceries",), "w el shaher el madi?", _spent("Health", LAST_MONTH), history)
    rows, _, counts = a.fixed([row])
    prompt = rows[0]["messages"][0]["content"]
    assert "Reply: " + _budget("Groceries") + "\n" in prompt
    assert "Reply: " + _spent("Health") + "\n" in prompt  # no budget on Health
    assert rows[0]["messages"][-1]["content"] == _spent("Health", LAST_MONTH)
    assert counts["as budget in history"] == 1
