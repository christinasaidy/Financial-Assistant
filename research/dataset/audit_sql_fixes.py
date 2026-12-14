"""The full audit's SQL fixes (reports/full_audit/PROPOSED_CORRECTIONS.md, section A; her call of 2026-12-09: "i dont
have to review these u know sql better than me"), for lines whose own builder no longer runs (batches 1-5, ft6).
Fixes whose builder still runs went into the builder (A4 risers, A5 named months, A11 subscriptions by price).

Two kinds:
- FIXES: one line (its spec and final question) gets text replaced in its target ("gold") or its prompt's history
  ("prompt"). Every replacement must find its old text, and every entry must find a line, or the mix is refused;
- the general rules, applied to every target: a per-100 g price grouped by its unit (A13), and a two-shop price column
  named after its own shop (A12).

Withdrawn after a second look: A2 / A3 ("kel li dafa3to … bel dollar, adde byetla3 el majmou3?" is her approved
dollar total, the T2 lines the lira batch was built from; only "bas li dafa3to bel lira" means the LBP receipts).
A26 (an answer's wording) goes to her as a draft.
"""

import re
import unicodedata

from app.domain.assistant.checks import (
    names_a_period,  # the app's own test of a follow-up's period
)

from research.dataset.ft6_words import PERIODS

TW, L3M, YR = PERIODS["tw"], PERIODS["l3m"], PERIODS["yr"]
_PIECES = ("SELECT SUM(quantity * size_amount) FILTER (WHERE size_unit = 'pcs') AS pieces, COUNT(*) FILTER (WHERE "
           "size_amount IS NULL) AS purchases_without_size FROM purchases WHERE ")  # fmt: skip
_QUANTITY = "SELECT SUM(quantity) AS quantity_bought FROM purchases WHERE "
_DESC = ((" ORDER BY average_price, vendor", " ORDER BY average_price DESC, vendor"),
         (" ORDER BY average_price_per_100, vendor", " ORDER BY average_price_per_100 DESC, vendor"))
_RICE = ("SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'rice' AND receipt_date >= "
         "date_trunc('year', CURRENT_DATE) AND receipt_date < date_trunc('year', CURRENT_DATE) + INTERVAL '1 year'")
_MONTH = ("receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + "
          "INTERVAL '1 month'")  # fmt: skip
_TOTAL = "SELECT currency, SUM(total) AS total_spent, SUM(total_usd) AS total_spent_usd FROM receipts WHERE "
_TAXI = ("SELECT receipt_date, vendor, currency, COALESCE(unit_price, line_total / quantity) AS price, size_amount, "
         "size_unit FROM purchases WHERE item_name = 'taxi ride'")  # fmt: skip
_TOOTHBRUSH = ("SELECT vendor, currency, COUNT(*) AS purchase_count, ROUND(AVG(COALESCE(unit_price, line_total / "
               "quantity)), 2) AS average_price FROM purchases WHERE item_name = 'toothbrush' AND vendor IN ('Pharmacie "
               "Mazloum', 'Foodies') AND size_amount IS NULL AND brand = 'colgate' GROUP BY vendor, currency, size_unit")
_VEG = "item_name IN ('cucumber', 'eggplant', 'lettuce', 'mint', 'onion', 'parsley', 'potatoes')"  # khodra only (D4)


def _all(new: str) -> tuple:
    """The whole target replaced (old text: the target itself, checked by the caller)."""
    return (("gold", None, new),)


def _brand_alone(item: str, brand: str) -> tuple:
    """A24: the item filter the question never said taken out, the brand put in its place (first, as ft6_words'
    brand builders write it)."""
    return (("gold", f" AND brand = '{brand}'", ""), ("gold", f"item_name = '{item}'", f"brand = '{brand}'"))


FIXES: dict[tuple[str, str], tuple] = {
    # A1 "the pieces inside each pack" (diapers): the pieces, as b2-18-4 does
    **{("b2-18-17", q): (("gold", _QUANTITY, _PIECES),) for q in (
        "kam individual diapers jebt hal shaher, counting the pieces inside each pack?",
        "El packs li shtarayton hal chaher, kam 7abe 7affadat fiyon bel majmou3?",
        "Total the diapers I purchased this month in pieces, not packs.",
        "How many individual diapers did I buy this month, counting the diapers inside the packs?",
        "Kam 7abbe 7afadat jebt hal shaher bel majmou3, mesh kam pack?",
        "jame3le 3adad el couches li jebton hal shahr, 3al 7abbe mesh 3al pack")},
    # A6 "since january": from this year's first day
    ("27-9", "Check my receipts for total spent on Rexona deo since january"):
        (("gold", "AND brand = 'rexona' GROUP BY", f"AND brand = 'rexona' AND {YR} GROUP BY"),),
    # A7 "in June" / "fawatir june": June only
    ("28-21", "how much did I spend on Nivea deodorant in June"):
        (("gold", "receipt_date >= '2027-06-01' GROUP BY", "receipt_date >= '2027-06-01' AND receipt_date < '2027-07-01' GROUP BY"),),
    ("27-2", "Fawatir june, kam wahde 3nde"):
        (("gold", "receipt_date >= '2027-06-01'", "receipt_date >= '2027-06-01' AND receipt_date < '2027-07-01'"),),
    # A8 the period the question names
    ("28-23", "check my total dining expenses for the week"):
        (("gold", "category = 'Dining' GROUP BY", f"category = 'Dining' AND {TW} GROUP BY"),),
    ("30-12", "check my total beauty expenses for the last 3 months"):
        (("gold", "category = 'Beauty' GROUP BY", f"category = 'Beauty' AND {L3M} GROUP BY"),),
    # A9 "men awal el osbou3 el madi": from last week's first day up to today
    ("25-6", "adde sarafet 3a dollarat lal khatt men awal el osbou3 el madi"):
        (("gold", " AND receipt_date < date_trunc('week', CURRENT_DATE) GROUP BY", " GROUP BY"),),
    # A10 "the last couple of weeks": 14 days
    **{key: (("gold", "CURRENT_DATE - 21", "CURRENT_DATE - 14"),) for key in (
        ("b4-42-12", "What's my total spending over the last couple of weeks?"),
        ("b4-49-16", "What's my total spending for the last couple of weeks?"),
        ("b4-43-14", "Which store took most of my money over the last couple of weeks?"))},
    # A14 "back to my first question": the chat's real first question (with the period the user gives now)
    ("b5-cg-t-33.2", "rja3 ma3e la su2ale el awal"): _all(_TOOTHBRUSH),
    ("b5-cg-v-53.1", "Rja3 ma3e la su2ale el awal, bas el jemaa li mar2it 🤣"):
        _all("SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
             f"category_spending WHERE {PERIODS['lw']} GROUP BY category, currency ORDER BY total_spent_usd DESC"),
    ("b5-cg-v-53.3", "Berja3 la awal su2al, bas last week"):
        _all(f"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'Medco' AND {PERIODS['lw']}"),
    ("b5-cg-v-53.4", "Going back to my first question: last week instead."):
        _all("SELECT date_trunc('week', receipt_date) AS week, currency, SUM(total) AS total_spent, SUM(total_usd) AS "
             "total_spent_usd FROM receipts WHERE receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '2 weeks' "
             "AND receipt_date < date_trunc('week', CURRENT_DATE) GROUP BY week, currency ORDER BY week, currency"),
    # A15 basmati rice IS rice (her ruling of 2026-12-03)
    **{key: _all(_RICE) for key in (
        ("ft6-jd-c02_1", "kam marra jebet roz basmati hal sene?"), ("ft6-jd-c02_2", "kam mara jebt rezz basmati hay el sene?"),
        ("ft6-jd-c02_3", "kam mara shtrit rez basmati hay l sene?"), ("ft6-jd-c02_4", "kam mara jibt rozz basmati hl sene?"))},
    # A16 a budget spelled "mizaneye" / "budjet" is a budget; "el akel" is her food question back
    ("ft6-ch-jd-gap_g_177", "tkhatayt mizaneye el shopping hal shaher?"): _all(
        "SELECT currency, monthly_limit, spent, remaining FROM budgets WHERE month = date_trunc('month', CURRENT_DATE) "
        "AND category = 'Shopping'"),
    ("ft6-jd-gap_g_179", "2ele adeysh el mizaneye taba3 el shopping hayda lshaher"): _all(
        "SELECT currency, monthly_limit, spent, remaining FROM budgets WHERE month = date_trunc('month', CURRENT_DATE) "
        "AND category = 'Shopping'"),
    ("ft6-ch-jd-gap_g_178", "tkhatayt mizaneye el akel?"): _all("CLARIFY: akel barra aw ghrad el supermarket?"),
    ("tx-99", "Have I gone over my budjet for eating out?"): _all(
        "SELECT currency, monthly_limit, spent, remaining FROM budgets WHERE month = date_trunc('month', CURRENT_DATE) "
        "AND category = 'Dining'"),
    # A17 the earlier turn dropped the shop / the category, and the follow-up repeated it. User 15 has no Spinneys
    # receipt at all: the earlier question names her most used supermarket instead (the shop swap's own way)
    ("15-17", "And for the last 3 months?"): (
        ("prompt", "Question: How much did I spend at Spinneys this month?\nReply: " + _TOTAL + _MONTH,
         "Question: How much did I spend at Hibou this month?\nReply: " + _TOTAL + "vendor = 'Hibou' AND " + _MONTH),
        ("gold", _TOTAL, _TOTAL + "vendor = 'Hibou' AND ")),
    ("15-17", "Can you show me that for the previous 3 months instead?"): (
        ("prompt", "Question: What was my total grocery bill this month?\nReply: " + _TOTAL + _MONTH,
         "Question: What was my total grocery bill this month?\nReply: SELECT currency, SUM(amount) AS total_spent, "
         "SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category = 'Groceries' AND " + _MONTH),
        ("gold", _TOTAL, "SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
                         "category_spending WHERE category = 'Groceries' AND ")),
    # A18 "the price last month" / "the month before": that month's latest price
    ("26-15", "And the month before?"): (
        ("prompt", "Reply: " + _TAXI + " ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1\n",
         "Reply: " + _TAXI + f" AND {PERIODS['lm']} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1\n"),
        ("gold", "WHERE item_name = 'taxi ride' ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1 OFFSET 1",
         f"WHERE item_name = 'taxi ride' AND {PERIODS['m2']} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1")),
    # A19 "adesh sarafet honik": the money at that shop, not the visits
    ("b5-fu-t-21", "ok w adesh sarafet honik el shaher el madi kamen? 😭😭"):
        _all(_TOTAL + f"vendor = 'Burger House' AND {PERIODS['lm']} GROUP BY currency"),
    # A20 "arkhas mara": the lowest price compared in dollars, as the other "arkhas mara" lines
    ("her-A-S7d", "arkhas mara shtarayt el shawarma"):
        (("gold", "ORDER BY price ASC, receipt_date DESC LIMIT 1", "ORDER BY line_total_usd / quantity, receipt_date DESC LIMIT 1"),),
    # A21 "mn aya pharmacie … aktar shi": the one pharmacy, as its sibling t12445
    ("ft6-kp11b", "mn aya pharmacie 3am jeeb aktar shi dawa"): (("gold", "ORDER BY times DESC, vendor", "ORDER BY times DESC, vendor LIMIT 1"),),
    # A22 "where was X most expensive": dearest first
    **{key: (("gold", *_DESC[0]),) for key in (
        ("b3-36-1", "wen aam eshtri french fries aghla?"), ("b3-36-1", "Where were fries most expensive? 😭"),
        ("b3-36-1", "fries, wein kn aghla shi?"), ("b3-36-1", "aya ma7al bi bi3ne el batata me2liye aghla shi?"),
        ("b3-36-1", "Which place had the most expensive fries?"))},
    **{key: (("gold", *_DESC[1]),) for key in (
        ("b3-35-2", "cat litter, wein ken aghla shi?"), ("b3-35-2", "Aya ma7al bi bi3ne raml el bese aghla shi?"),
        ("b3-35-2", "wen aam eshtri raml el bese aghla?"), ("b3-35-2", "Which shop had the most expensive cat litter?"),
        ("b3-35-2", "Where was cat litter most expensive?"), ("b3-35-2", "wayn kenit aghla shi el litiere?"))},
    # A23 "the last vegetables" (plural): every vegetable line of the last day they were bought
    ("ft6-kp26", "What were the last vegetables I bought?"): _all(
        f"SELECT receipt_date, vendor, item_name, brand, currency, line_total FROM purchases WHERE {_VEG} AND "
        f"receipt_date = (SELECT MAX(receipt_date) FROM purchases WHERE {_VEG}) ORDER BY receipt_id"),
    # A24 the two brands she names, not every rice brand
    ("ft6-k13", "aya naw3 roz arkhas, dolly aw uncle ben's?"):
        (("gold", "AND brand IS NOT NULL", "AND brand IN ('dolly', 'uncle ben''s')"),),
    # A25 "mn sene 2025": since (her ruling: mn = since)
    ("y-52", "Kam fatoura 3nde mn sene 2025?"): (("gold", " AND receipt_date < '2026-01-01'", ""),),
    # A27 "kam fatoura … 3edele yehon": the count and the receipts
    ("b4-47-8", "kam fatoura 3nde mn ekher jemaa? 3edele yehon"): _all(
        "SELECT receipt_date, vendor, currency, total, COUNT(*) OVER () AS receipt_count FROM receipts WHERE "
        f"{PERIODS['lw']} ORDER BY receipt_date"),
    # 3edele = list (her ruling of 2026-11-15): "3eddele fwatire <period>" with no "kam" lists the receipts
    **{key: _all(f"SELECT receipt_date, vendor, currency, total FROM receipts WHERE {where} ORDER BY receipt_date")
       for key, where in (
        (("b2-23-26", "3eddele fwatire ben 4 w 13 kanoun l tene"), "receipt_date >= '2027-01-04' AND receipt_date < '2027-01-14'"),
        (("y-58", "3eddele fwatire mn 2024"), "receipt_date >= '2024-01-01'"),
        (("m-25", "3eddele fawatire bi nov."), "receipt_date >= '2025-11-01' AND receipt_date < '2025-12-01'"),
        (("b2-11-27", "3eddele fawatire bi nov."), "receipt_date >= '2025-11-01' AND receipt_date < '2025-12-01'"),
        (("ch1-t-70", "3eddele fwatire hal jemaa"), TW),
        (("b2-1-1", "3eddele fwatire hal jemaa"), TW),
        (("b2-7-27", "3eddele fwatire mn awal el sene"), YR))},
    ("b2-8-17", "3eddele fawatir mberih li dafa3et fiya ojret el delivery"): _all(
        "SELECT receipt_date, vendor, currency, line_total FROM purchases WHERE item_name = 'delivery fee' AND "
        "receipt_date = CURRENT_DATE - 1 ORDER BY receipt_date"),
    ("b2-25-9", "3eddele fwatir li dafa3et fiya 3al kahraba men 12 la 23 oct"): _all(
        "SELECT receipt_date, vendor, currency, line_total FROM purchases WHERE item_name = 'electricity bill' AND "
        "receipt_date >= '2026-10-12' AND receipt_date < '2026-10-24' ORDER BY receipt_date"),
    # D16 "kam mara 3abbet benzine men Medco": the fuel purchases there, not every Medco receipt
    **{key: (("gold", "SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE vendor = 'Medco'",
              "SELECT COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE item_name = 'fuel' AND vendor = 'Medco'"),)
       for key in (("b3-32-9", "Bala ma t2elle adde dafa3et, kam mara 3abbet benzine men Medco hal shaher?"),
                   ("b3-37-8", "Mn nhar el erb3a la hala2 kam mara 3abbet benzine mn Medco?"),
                   ("b5-50-0", "Tab w 3edele kam mara 3abbet benzine mn Medco hay el jem3a"))},
    # A24 a brand named alone (her ruling of 2026-11-29: "a brand that is the product, by its brand alone"): the
    # brand only, never an item the question does not say. Each user's brand is that one item, so the rows are the
    # same; the price questions (ft11_rules' r-x lines) and b2's wordings that drop the item word had taught the
    # model to add an item beside every brand (ft11's exam, 2026-12-10: Ajax read as 'chocolate spread')
    **{key: _brand_alone(item, brand) for (item, brand), keys in {
        ('toothpaste', 'signal'): (
            ('ft6-ch-r-x24', "se3r el signal byekhtelef men ma7al la ma7al?"),
        ),
        ('painkillers', 'panadol'): (
            ('b2-9-12', "Aday sarafet 3a Panadol nhar el taleta?"),
            ('b2-9-12', "nhar el tleta el Panadol la7alo, shu tole3 masroufe 3le?"),
        ),
        ('deodorant', 'dove'): (
            ('ft6-ch-r-x16', "shu el fare2 bl dove between Bou Khalil w Happy"),
        ),
        ('chocolate', 'milka'): (
            ('ft6-ch-r-x29', "shefle iza fara2 se3r el milka hay el sene w el abla"),
            ('ft6-ch-r-x03', "el milka 3am jeeba arkhas bi Happy aw Rizk Market"),
            ('ft6-ch-r-x12', "fare2 el se3r tab3 el milka bayn Happy w Rizk Market"),
        ),
        ('laban', 'candia'): (
            ('ft6-ch-r-x08', "wain arkhas el candia bi Bou Khalil aw Carrefour"),
            ('ft6-ch-r-x15', "shu el fare2 bl candia between Bou Khalil w Carrefour"),
        ),
        ('chocolate', 'cadbury'): (
            ('ft6-ch-r-x06', "el cadbury arkhas bi Carrefour aw Hibou"),
        ),
        ('noodles', 'indomie'): (
            ('b2-10-24', "7seble kel li dafa3to 3al Indomie men awal el sene"),
        ),
        ('labneh', 'taanayel'): (
            ('ft6-ch-r-x13', "fare2 el se3r tab3 el taanayel bain Bou Khalil w Happy"),
            ('ft6-ch-r-x04', "el taanayel 3am jeeba arkhas bi Bou Khalil aw Happy"),
        ),
        ('cheese', 'kiri'): (
            ('ft6-ch-r-x14', "fare2 el se3r tab3 el kiri beyn Happy w O&C"),
            ('ft6-ch-r-x07', "wain arkhas el kiri bi Happy aw O&C"),
        ),
        ('chocolate spread', 'nutella'): (
            ('b2-4-15', "Jame3le masroufe 3a Nutella el shaher li mara2"),
            ('b2-4-15', "Baddi aaref aday dafa3et 3l Nutella el shaher li mara2 la7alo"),
            ('19-4', "7seble aday sarafet 3a nutella hal wikend"),
            ('b2-4-15', "el shaher li mara2 adde kalafetne el Nutella bel majmou3?"),
        ),
        ('chewing gum', 'trident'): (
            ('ft6-ch-r-x05', "el trident arkhas bi Carrefour aw Hibou"),
        ),
        ('juice', 'tropicana'): (
            ('ft6-ch-r-x18', "tropicana nafs el se3r bi Carrefour w Spinneys"),
        ),
        ('ketchup', 'heinz'): (
            ('ft6-ch-r-x17', "heinz nafs el se3r bi Carrefour w Rizk Market"),
        ),
        ('cheese', 'picon'): (
            ('ft6-ch-r-x30', "el picon zed se3ro aw no2is 3an el sene el madye?"),
        ),
        ('shampoo', 'head & shoulders'): (
            ('ft6-ch-r-x20', "adesh 3am edfa3 3al head & shoulders bi kel ma7al?"),
        ),
        ('soda', 'pepsi'): (
            ('ft6-ch-r-x22', "fi fare2 bi se3r el pepsi bayn el mahalet?"),
        ),
    }.items() for key in keys},
    # ... and t14114's Panadol question kept in the history of the chat after it
    ("ch4-t-3", "w khayye?"): (("prompt", "WHERE item_name = 'painkillers' AND brand = 'panadol' AND ",
                                 "WHERE brand = 'panadol' AND "),),
    # Her app test of 2026-12-10: the items she *bought* most are counted by times bought (receipts), not by money;
    # "spent most on" stays money. These three said bought (jebto, i got, meshtriyeton) and were taught money.
    **{key: (("gold", "SUM(line_total_usd) AS total_spent_usd", "COUNT(DISTINCT receipt_id) AS times"),
             ("gold", "ORDER BY total_spent_usd DESC", "ORDER BY times DESC, item_name")) for key in (
        ("ft6-cd-vs12", "telet aktar item jebto hal sene"),
        ("ft6-cd-vn3", "aktar 3 items i got this month"),
        ("ft6-cd-vn4", "Top 7 items meshtriyeton over the months"))},
    # "w ghayro?" after an answer that showed the top one is the same ranking from the second on (her app test of
    # 2026-12-10, #113: every row again, the one already shown first). The next 5, as ft13_batch.GHAYRO.
    **{key: _all(earlier.replace(" LIMIT 1", " LIMIT 5 OFFSET 1")) for key, earlier in (
        (("ft6-ch-f10-frd-36", "fe she ghayro?"),
         "SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE category <> 'Tax, discounts & "
         "rounding' AND receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', "
         "CURRENT_DATE) + INTERVAL '1 month' GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1"),
        (("ft6-ch-f10-frd-37", "fi shi ghayro?"),
         "SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts WHERE receipt_date >= date_trunc('month', "
         "CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month' GROUP BY vendor ORDER "
         "BY total_spent_usd DESC LIMIT 1"),
        (("ft6-ch-f10-gh-04", "fi ghayra?"),
         "SELECT name, amount, currency, next_payment FROM subscriptions ORDER BY amount DESC LIMIT 1"),
        *((("ft6-ch-f10-" + spec, question),
           "SELECT category, currency, monthly_limit, spent, remaining, ROUND(100.0 * spent / monthly_limit, 1) AS "
           "percent_used FROM budgets WHERE month = date_trunc('month', CURRENT_DATE) AND remaining > 0 ORDER BY "
           "percent_used DESC LIMIT 1") for spec, question in (("gh-05", "ghayro?"), ("gh-05b", "ghayra?"))))},
}  # fmt: skip


class FixError(Exception):
    pass


def _slug(vendor: str) -> str:
    plain = unicodedata.normalize("NFKD", vendor.replace("''", "'")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


_PRICE_AT = re.compile(r"(FILTER \(WHERE vendor = '((?:[^']|'')+)'\), 2\) AS )price_at_\w+")
_PER_100 = re.compile(r"( GROUP BY )([^()]*?)( ORDER BY | LIMIT |$)")


def realiased(sql: str) -> str:
    """A12: each two-shop price column named after the shop it filters (a shop swap renamed the filters only)."""
    return _PRICE_AT.sub(lambda m: f"{m.group(1)}price_at_{_slug(m.group(2))}", sql)


def per_unit(sql: str) -> str:
    """A13: a price per 100 g / ml grouped by its unit too, as 320 of the 382 such targets are (g and ml apart)."""
    if "AS average_price_per_100" not in sql or "size_unit IN ('g', 'ml')" not in sql:
        return sql
    found = _PER_100.search(sql)
    if found is None or "size_unit" in found.group(2).split(", "):
        return sql
    return sql[:found.end(2)] + ", size_unit" + sql[found.end(2):]


_PRICE_EXPR = "COALESCE(unit_price, line_total / quantity)"
_BY_WEIGHT = re.compile(r"(?<![a-z0-9])(kilo|kilu|kg|kgs|kilogram|kilograms|litre|liter|litr|litres|liters)(?![a-z0-9])",
                        re.IGNORECASE)
_SIZE_BASIS = re.compile(r"^(size_unit IN \('g', 'ml'\)|size_unit = '(g|ml|pcs)'|size_amount IS NULL)$")
_KEYWORDS = ("SELECT ", " FROM ", " WHERE ", " GROUP BY ", " ORDER BY ", " LIMIT ")


def _mask(sql: str) -> str:
    """sql with everything inside parentheses or quotes blanked, so the outer query's keywords and commas stand out."""
    out, depth, quoted = [], 0, False
    for ch in sql:
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
            out.append("_")
            continue
        out.append("_" if quoted or depth or ch == "'" else ch)
    return "".join(out)


def _outer(sql: str) -> dict[str, str]:
    """The outer query's clauses by keyword (a subquery's WHERE or ORDER BY stays inside its clause)."""
    masked = _mask(sql)
    found = sorted((masked.find(k), k) for k in _KEYWORDS if masked.find(k) >= 0)
    return {k.strip(): sql[at + len(k):(found[n + 1][0] if n + 1 < len(found) else len(sql))]
            for n, (at, k) in enumerate(found)}


def _split(text: str, sep: str) -> list[str]:
    masked, out, start = _mask(text), [], 0
    while (at := masked.find(sep, start)) >= 0:
        out.append(text[start:at])
        start = at + len(sep)
    return [*out, text[start:]]


def _with_item(parts: list[str]) -> list[str]:
    """item_name after vendor, else after the year, else first (the column order every per-item query keeps)."""
    for anchor in ("vendor", "year"):
        for n, part in enumerate(parts):
            if part == anchor or part.endswith(f" AS {anchor}"):
                return [*parts[:n + 1], "item_name", *parts[n + 1:]]
    return ["item_name", *parts]


def brand_alone_price(sql: str) -> bool:
    """A price question that names a brand alone: a brand filter, no item, a unit price."""
    return "brand = '" in sql and "item_name" not in sql and _PRICE_EXPR in sql


def per_item(sql: str, question: str = "") -> str:
    """Her decision of 2026-12-10: a brand named alone in a price question is filtered on the brand only (her ruling of
    2026-11-29) and shows each item of the brand apart, so the model never needs to know which items, or which sizes, a
    brand covers (the prompt lists brands, not their items). The unit price per item and size: a comparison between
    shops per vendor, item and size, a 'more than the cheapest' within the item and size, a year or an average per item
    and size, a price history or the latest price with the item and size on each row. Her Colgate (toothpaste in ml, a
    toothbrush with no size) and Lipton (iced tea in ml, tea in pieces) come out as each product's own price. A question
    that asks per kilo or litre keeps that measure, with the item added."""
    if not brand_alone_price(sql):
        return sql
    parts = _outer(sql)
    columns = _split(parts["SELECT"], ", ")
    conditions = _split(parts["WHERE"], " AND ") if "WHERE" in parts else []
    group = _split(parts["GROUP BY"], ", ") if "GROUP BY" in parts else []
    order = _split(parts["ORDER BY"], ", ") if "ORDER BY" in parts else []
    renamed: dict[str, str] = {}
    if _BY_WEIGHT.search(question):
        columns = [c.replace("OVER (PARTITION BY currency)", "OVER (PARTITION BY item_name, currency)") for c in columns]
        columns = _with_item(columns)
        group = _with_item(group) if group else group
    else:
        conditions = [c for c in conditions if not _SIZE_BASIS.match(c)]
        kept = []
        for column in columns:
            if _PRICE_EXPR not in column:
                if column not in ("size_amount", "size_unit"):
                    kept.append(column)
                continue
            alias = column.rsplit(" AS ", 1)[1]
            if " OVER (" in column:
                new_alias = "more_than_cheapest"
                kept.append(f"ROUND(AVG({_PRICE_EXPR}) - MIN(AVG({_PRICE_EXPR})) OVER (PARTITION BY item_name, currency, "
                            f"size_amount, size_unit), 2) AS {new_alias}")
            elif group:
                function = "MIN" if column.startswith("ROUND(MIN(") else "MAX" if column.startswith("ROUND(MAX(") else "AVG"
                new_alias = {"MIN": "lowest_price", "MAX": "highest_price", "AVG": "average_price"}[function]
                kept.append(f"ROUND({function}({_PRICE_EXPR}), 2) AS {new_alias}")
            else:
                new_alias = "price"
                kept.append(f"{_PRICE_EXPR} AS {new_alias}")
            renamed[alias] = new_alias
        columns = _with_item(kept)
        if group:
            at = columns.index("currency") + 1
            columns[at:at] = ["size_amount", "size_unit"]
            group = _with_item([g for g in group if g not in ("size_amount", "size_unit")])
            at = group.index("currency") + 1
            group[at:at] = ["size_amount", "size_unit"]
        else:
            columns += ["size_amount", "size_unit"]
    if group and not order and "vendor" in group and "average_price" in renamed.values():
        order = ["average_price", "vendor"]  # a comparison between shops: the cheapest first
    if group:  # each item's rows together
        order = ["item_name", *[" ".join([renamed.get(o.split(" ")[0], o.split(" ")[0]), *o.split(" ")[1:]]) for o in order]]
    out = f"SELECT {', '.join(columns)} FROM {parts['FROM']}"
    out += f" WHERE {' AND '.join(conditions)}" if conditions else ""
    out += f" GROUP BY {', '.join(group)}" if group else ""
    out += f" ORDER BY {', '.join(order)}" if order else ""
    return out + (f" LIMIT {parts['LIMIT']}" if "LIMIT" in parts else "")


_USD_PRICE = "line_total_usd / quantity"
_COMPARED = ("vendor", "brand", "item_name", "year", "month")  # what a price comparison sets side by side


def in_dollars(sql: str) -> str:
    """Her decision of 2026-12-10: prices set side by side (between shops, brands or items, or year against year, or
    month against month) are compared in USD. Every line has its USD value at the rate saved with its receipt
    (line_total_usd), so a shop paid in lira and one paid in dollars can still be compared, instead of the answer saying
    it cannot; the month shape, which grouped no currency, averaged lira and dollars together. The unit price becomes
    line_total_usd / quantity (the app's Standard skill does the same), the currency leaves the columns, the grouping,
    the order and the windows, and each price column says _usd. One item's own prices (the latest, a history, the
    average and range) keep the currency paid; so do the queries that keep to one currency (a price change, what got
    more expensive)."""
    if _PRICE_EXPR not in sql or sql.startswith("WITH"):
        return sql
    parts = _outer(sql)
    grouping, having = parts.get("GROUP BY", ""), ""
    if (at := _mask(grouping).find(" HAVING ")) >= 0:
        grouping, having = grouping[:at], grouping[at + len(" HAVING "):]
    group = [g.strip() for g in _split(grouping, ", ")] if grouping else []
    if not any(g in _COMPARED for g in group) or ("currency" not in group and "month" not in group):
        return sql
    renamed: dict[str, str] = {}
    columns = []
    for column in _split(parts["SELECT"], ", "):
        if column == "currency":
            continue
        if _PRICE_EXPR in column:
            body, alias = column.rsplit(" AS ", 1)
            column = f"{body.replace(_PRICE_EXPR, _USD_PRICE)} AS {renamed.setdefault(alias, alias + '_usd')}"
            column = re.sub(r"PARTITION BY ([^)]*)", lambda m: "PARTITION BY " + ", ".join(
                p for p in m.group(1).split(", ") if p != "currency"), column).replace("OVER (PARTITION BY )", "OVER ()")
        columns.append(column)
    group = [g for g in group if g != "currency"]
    order = []
    for term in _split(parts["ORDER BY"], ", ") if "ORDER BY" in parts else []:
        name, _, rest = term.partition(" ")
        if name == "currency":
            continue
        term = (renamed.get(name, name) + (" " + rest if rest else "")).replace(_PRICE_EXPR, _USD_PRICE)
        order.append(re.sub(r"\bcurrency, ", "", term))
    out = f"SELECT {', '.join(columns)} FROM {parts['FROM']}"
    out += f" WHERE {parts['WHERE']}" if "WHERE" in parts else ""
    out += f" GROUP BY {', '.join(group)}"
    out += f" HAVING {having.replace(_PRICE_EXPR, _USD_PRICE)}" if having else ""
    out += f" ORDER BY {', '.join(order)}" if order else ""
    return out + (f" LIMIT {parts['LIMIT']}" if "LIMIT" in parts else "")


_WHY = re.compile(r"^SELECT (?P<columns>receipt_date, vendor, item_name, (?:brand, )?currency, line_total, line_total_usd), "
                  r"COUNT\(\*\) OVER \(\) AS times FROM purchases(?P<where> WHERE .*?)? "
                  r"(?P<order>ORDER BY line_total_usd DESC, receipt_date DESC LIMIT \d+)$")


def why_counts(sql: str) -> str:
    """ "Why so much" (her app test of ft12, 2026-12-10): the 10 biggest lines came with COUNT(*) OVER () AS times,
    the lines in all, so 9 lines of one receipt became "9 marrat", and with no total the answer gave one line's amount
    as the total. The lines are taken once (WITH lines), and three figures for all of them ride on every row: how many
    lines, how many receipts (the visits, the "marrat") and what they cost in USD. "_in_all" columns are one figure
    repeated, never added up (answer.adds_up)."""
    found = _WHY.match(sql)
    if found is None:
        return sql
    columns = found["columns"]
    return (f"WITH lines AS (SELECT receipt_id, {columns} FROM purchases{found['where'] or ''}) SELECT {columns}, "
            "(SELECT COUNT(*) FROM lines) AS lines_in_all, (SELECT COUNT(DISTINCT receipt_id) FROM lines) AS "
            "receipts_in_all, (SELECT SUM(line_total_usd) FROM lines) AS spent_usd_in_all FROM lines "
            f"{found['order']}")


def why_counts_in_history(prompt: str) -> str:
    return re.sub(r"^(Reply: )(.*)$", lambda m: m.group(1) + why_counts(m.group(2)), prompt, flags=re.M)


def in_dollars_in_history(prompt: str) -> str:
    """in_dollars for each earlier reply of a chat's history."""
    return _REPLY_SQL.sub(lambda m: m.group(1) + in_dollars(m.group(2)), prompt)


# Her yes of 2026-12-11: a question on what the user spent in one category this month, when that category has a budget
# this month (the prompt's budgets line, ft11_mix.with_budgets), reads the budget, which says what is spent along with
# the limit and what remains. A category with no budget, last month, two months side by side, shops, counts and shares
# stay on category_spending.
_THIS_MONTH_SPENT = re.compile(
    r"^SELECT currency, SUM\(amount\) AS total_spent, SUM\(amount_usd\) AS total_spent_usd FROM category_spending "
    r"WHERE category = '((?:[^']|'')+)' AND " + re.escape(_MONTH) + r" GROUP BY currency$")  # fmt: skip
_BUDGETS_LINE = re.compile(r"^The user's budgets this month: (.*)$", re.M)


def budgeted(prompt: str) -> frozenset[str]:
    """The categories the prompt's budgets line names (none when it has no line)."""
    line = _BUDGETS_LINE.search(prompt)
    return frozenset(re.findall(r'"([^"]*)"', line.group(1))) if line else frozenset()


def as_budget(sql: str, budgets: frozenset[str]) -> str:
    from research.dataset.budgets_subs import budget_sql  # noqa: PLC0415

    found = _THIS_MONTH_SPENT.match(sql)
    if found is None or found.group(1).replace("''", "'") not in budgets:
        return sql
    return budget_sql(found.group(1))


def as_budget_in_history(prompt: str) -> str:
    """as_budget for each earlier reply of a chat's history, with the prompt's own budgets."""
    budgets = budgeted(prompt)
    return _REPLY_SQL.sub(lambda m: m.group(1) + as_budget(m.group(2), budgets), prompt)


def per_item_in_history(prompt: str) -> str:
    """per_item for each earlier reply of a chat's history, judged by the question just above it."""
    out, question = [], ""
    for line in prompt.split("\n"):
        if line.startswith("Question: "):
            question = line[len("Question: "):]
        elif (found := _REPLY_SQL.match(line)) is not None:
            line = found.group(1) + per_item(found.group(2), question)
        out.append(line)
    return "\n".join(out)


_KHODRA_WORDS = re.compile(r"\b(khodra|khodar|khodr|vegetables?|veggies)\b", re.I)
_NOT_KHODRA = ("chickpeas", "foul", "lentils", "olives")  # D4: canned or dry legumes and olives are not khodra
_IN_LIST = re.compile(r"item_name IN \(([^)]*)\)")


def khodra(question: str, sql: str) -> str:
    """D4: a khodra / vegetables list is fresh vegetables and herbs, without chickpeas, foul, lentils or olives."""
    if not _KHODRA_WORDS.search(question):
        return sql

    def kept(m: re.Match) -> str:
        left = [i.strip() for i in m.group(1).split(",") if i.strip().strip("'") not in _NOT_KHODRA]
        return f"item_name IN ({', '.join(left)})" if left else m.group(0)

    return _IN_LIST.sub(kept, sql)


_VENDOR_LINE = re.compile(r"^The user's vendors: (.*)$", re.M)
_REPLY_SQL = re.compile(r"^(Reply: )((?:SELECT|WITH) .*)$", re.M)


def visits_in_history(prompt: str) -> str:
    """D7: an earlier reply's visits clause leaves out bills, subscriptions and rides, as the targets' does (ft10_mix's
    places rule fixed the targets only, so 283 chats kept the old clause, rides counted as visits, in their history)."""
    from research.dataset.ft10_mix import _OLD_CLAUSE, not_visits_clause  # noqa: PLC0415 (ft10_mix imports this module's users)

    found = _VENDOR_LINE.search(prompt)
    if found is None:
        return prompt
    vendors = re.findall(r'"([^"]*)"', found.group(1))
    return _REPLY_SQL.sub(lambda m: m.group(1) + _OLD_CLAUSE.sub(lambda _: not_visits_clause(vendors), m.group(2)),
                          prompt)


# Her decision of 2026-12-09 (her 7 December chat, H010): "which shop / which category most" right after a question
# about all her spending in one period keeps that period. Her phrasings 17 and 18 of 2026-11-24 ("aktar mahal def3a
# eendo?", "aktar category def3a aalaya?") were built as "overall": 7 training lines dropped the period, 48 kept it.
# "bel majmou3 / overall" still mean all receipts (her set 13's own rule), as do all time, "the last time", "when"
# and "usually" (checks.names_a_period).
_OVERALL = re.compile(r"(?<![a-z0-9])(bel majmou3|bl majmou3|bel majmou|overall|overal|in total|all my receipts|"
                      r"bi my receipts|kel fwatire|kel el fwatir)(?![a-z0-9])", re.IGNORECASE)  # fmt: skip
_TOP = re.compile(r"GROUP BY (vendor|category) ORDER BY \w+ DESC")
_ONE_SUBJECT = re.compile(r"(item_name|brand|vendor|category)\s*(=|IN\b)\s*\(?'", re.IGNORECASE)
_CLAUSES = re.compile(r" WHERE (.*?)(?= GROUP BY | ORDER BY | LIMIT |$)", re.DOTALL)


def _period_of(sql: str) -> str | None:
    """The receipt_date conditions of a query about all the spending in one period, or None (a filter on an item, a
    shop, a brand or a category; no period; or several periods side by side)."""
    if (_ONE_SUBJECT.search(sql) or "FILTER (WHERE receipt_date" in sql or ", receipt_date)" in sql.split(" FROM ")[0]
            or sql.count(" WHERE ") != 1 or not (where := _CLAUSES.search(sql))):  # fmt: skip
        return None
    dated = [c for c in where.group(1).split(" AND ") if c.startswith("receipt_date")]
    if not dated or any(c.count("(") != c.count(")") for c in dated):
        return None
    return " AND ".join(dated)


def kept_period(previous_sql: str, question: str, sql: str) -> str:
    """`sql` with the period of `previous_sql` when it answers "which shop / category most" with no period of its own
    after a question about all the spending in one period; otherwise `sql` unchanged."""
    if (not sql.startswith("SELECT") or "receipt_date" in sql or not _TOP.search(sql) or _ONE_SUBJECT.search(sql)
            or names_a_period(question) or _OVERALL.search(question) or (period := _period_of(previous_sql)) is None):  # fmt: skip
        return sql
    head, sep, tail = sql.partition(" GROUP BY ")
    return f"{head} AND {period}{sep}{tail}" if " WHERE " in head else f"{head} WHERE {period}{sep}{tail}"


_EXCHANGE = re.compile(r"^Question: (.*)\nReply: (.*)$", re.MULTILINE)


def kept_period_in_history(prompt: str) -> str:
    """The same rule on each earlier reply of the chat, judged by the reply before it as fixed (a period kept twice in
    a row: "adesh sarafet hal shaher?", "aktar mahal def3a eendo?", "w aktar category?")."""
    exchanges = list(_EXCHANGE.finditer(prompt.split("\n\nQuestion: ")[0] if "Earlier in this chat:" in prompt else ""))
    out, end, previous = [], 0, exchanges[0].group(2) if exchanges else ""
    for this in exchanges[1:]:
        new = kept_period(previous, this.group(1), this.group(2))
        if new != this.group(2):
            out += [prompt[end:this.start(2)], new]
            end = this.end(2)
        previous = new
    return "".join(out) + prompt[end:] if out else prompt


def _last_reply(prompt: str) -> str:
    replies = [m.group(2) for m in _EXCHANGE.finditer(prompt.split("\n\nQuestion: ")[0])] if "Earlier in this chat:" in prompt else []
    return replies[-1] if replies else ""


def _final_question(prompt: str) -> str:
    return prompt.rsplit("\nQuestion: ", 1)[-1].removesuffix("\nReply:").strip()


def fixed(rows: list[dict]) -> tuple[list[dict], set, dict]:
    """(rows, the FIXES keys used, counts). A row whose key is in FIXES but lacks an old text is left as it is (a
    copy of the question in another chat); a key used by no row is the caller's to refuse."""
    out, used, counts = [], set(), {"fixed": 0, "realiased": 0, "per unit": 0, "khodra": 0, "visits in history": 0,
                           "kept period": 0, "kept period in history": 0, "per item": 0, "per item in history": 0,
                           "in dollars": 0, "in dollars in history": 0, "why counts": 0, "why counts in history": 0,
                           "as budget": 0, "as budget in history": 0}
    for row in rows:
        prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
        key = (str(row["labels"].get("spec")), _final_question(prompt))
        changes = FIXES.get(key, ())
        if changes and all(old is None or old in (gold if where == "gold" else prompt) for where, old, _ in changes):
            for where, old, new in changes:
                if where == "gold":
                    gold = new if old is None else gold.replace(old, new, 1)
                else:
                    prompt = prompt.replace(old, new, 1)
            used.add(key)
            counts["fixed"] += 1
        if (new := kept_period_in_history(prompt)) != prompt:  # first: the target is judged by its fixed last reply
            prompt = new
            counts["kept period in history"] += 1
        if gold.startswith(("SELECT", "WITH")):
            for name, rule in (("realiased", realiased), ("per unit", per_unit)):
                if (new := rule(gold)) != gold:
                    gold = new
                    counts[name] += 1
            if (new := per_item(gold, key[1])) != gold:
                gold = new
                counts["per item"] += 1
            if (new := in_dollars(gold)) != gold:
                gold = new
                counts["in dollars"] += 1
            if (new := why_counts(gold)) != gold:
                gold = new
                counts["why counts"] += 1
            if (new := khodra(key[1], gold)) != gold:
                gold = new
                counts["khodra"] += 1
            if (new := kept_period(_last_reply(prompt), key[1], gold)) != gold:
                gold = new
                counts["kept period"] += 1
            if (new := as_budget(gold, budgeted(prompt))) != gold:  # last: after the period is settled
                gold = new
                counts["as budget"] += 1
        if (new := visits_in_history(prompt)) != prompt:
            prompt = new
            counts["visits in history"] += 1
        if (new := per_item_in_history(prompt)) != prompt:
            prompt = new
            counts["per item in history"] += 1
        if (new := in_dollars_in_history(prompt)) != prompt:
            prompt = new
            counts["in dollars in history"] += 1
        if (new := why_counts_in_history(prompt)) != prompt:
            prompt = new
            counts["why counts in history"] += 1
        if (new := as_budget_in_history(prompt)) != prompt:
            prompt = new
            counts["as budget in history"] += 1
        if (prompt, gold) != (row["messages"][0]["content"], row["messages"][-1]["content"]):
            labels = {**row["labels"], "audit_sql_fix": True}
            if not gold.startswith(("SELECT", "WITH")):
                labels["kind"] = gold.split(":", 1)[0].lower()
            elif labels.get("kind") in ("clarify", "unsupported"):
                labels["kind"] = "sql"
            row = {"messages": [{**row["messages"][0], "content": prompt}, *row["messages"][1:-1],
                                {**row["messages"][-1], "content": gold}], "labels": labels}
        out.append(row)
    return out, used, counts
