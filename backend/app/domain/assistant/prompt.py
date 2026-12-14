"""What the language model is sent (assistant phase 3, approved by the user on 2026-11-03).

`build_prompt` is the one place the SQL step's prompt is made. The app uses it, and so will the scripts that write
the fine-tuning dataset, so the model is always trained on exactly what it is later sent. It holds:
- the instructions and the five assistant views;
- the user's own item, vendor and category names, so every filter can use an exact name;
- today's date and weekday, so a month or day named without a year can be placed ("in October");
- the user's gender (woman, man or not given), so CLARIFY and REPLY text addresses them correctly in Arabizi
  ("baddak" / "baddik"; not given: a sentence that avoids "you"). Added 2026-11-17 for batch 5;
- the recent chat (each earlier question with the SQL that answered it, never the numbers it showed; a
  clarifying question or short reply keeps its CLARIFY: / REPLY: prefix, changed 2026-11-17);
- the question.
Relative dates ("this month") are written with CURRENT_DATE, which the backend replaces with the same date before
the query runs. Each example carries its own date, so it stays correct whenever it is used (decided with the user
on 2026-11-05, after the pilot showed that "October" cannot be answered without knowing the year).

The answer step's prompt (`build_answer_prompt`) is built the same way: the app sends it after the query has run, and
since batch 5 (2026-11-19) the research dataset trains the model on it too. It states the user's gender as well, so an
Arabizi answer says "sarafte" to a woman and "sarafet" to a man (decided 2026-11-17: the line in both prompts).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from app.domain.assistant.answer import read_reply
from app.domain.assistant.conversation import AnswerKind, Message, MessageRole, Step
from app.domain.assistant.errors import UnusableReply

# Written out rather than taken from the system's locale, so the prompt is the same on every machine.
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Categories the views make up themselves, so they are valid even though no user created them.
VIEW_CATEGORIES = ("Uncategorized", "Tax, discounts & rounding")

INSTRUCTIONS = """You answer questions about the user's own shop receipts in Lebanon, asked in English or Arabizi.
Reply with exactly one of these, and nothing else:
- one PostgreSQL SELECT query that answers the question;
- CLARIFY: <a short question>, when the question is unclear, or names an item, shop or category the user does not have;
- UNSUPPORTED, when the views cannot answer it (setting a budget, predictions, prices in shops in general, anything
  else);
  when the question also asks for advice ("w kif bwafir?", "lezem khafef?"), answer the part the receipts can
  answer as if it were asked alone (with no period, the same as without the advice).
- REPLY: <a short reply>, for greetings, thanks, or "what can you do". Never state amounts in a REPLY.
Write CLARIFY and REPLY text in the language of the question.

The query may read only these five views. Each shows only this user's own confirmed receipts, budgets and
subscriptions.
receipts(receipt_id, receipt_date, vendor, currency, total, total_usd, total_lbp)
  one row per receipt. Use it for total spending and for counting receipts or visits.
purchases(receipt_id, receipt_date, vendor, item, item_name, category, quantity, unit_price, line_total,
          size_amount, size_unit, currency, line_total_usd, brand, line_total_lbp)
  one row per purchased line. item is the text printed on the receipt; item_name is what the product is.
  line_total is what was paid for the line, unit_price the price of one unit (may be null).
  size_amount and size_unit are the size of one unit in g, ml or pcs (null when not printed).
  brand is lower case (null when not printed).
category_spending(receipt_id, receipt_date, vendor, category, currency, amount, amount_usd, amount_lbp)
  spending split by category; adds up to the receipts' totals. Use it for spending by category and for
  "where did my money go". Its 'Tax, discounts & rounding' category is the difference between a receipt's
  total and its lines.
currency is 'USD' or 'LBP'. Every amount also has a USD value (total_usd, line_total_usd, amount_usd) and an LBP
value (total_lbp, line_total_lbp, amount_lbp) at the rate saved with its receipt.
budgets(month, category, currency, monthly_limit, spent, remaining, went_over_on, went_over_at, went_over_amount)
  the user's monthly budget per category, one row per month (month is its first day) up to this month; spent is
  that category's spending that month in the budget's currency, and remaining is monthly_limit - spent.
  went_over_on, went_over_at and went_over_amount are the day, shop and amount of the receipt that took that
  month's spending past the limit (null if it did not).
subscriptions(name, category, amount, currency, repeats, next_payment)
  what the user pays regularly; repeats is 'weekly', 'monthly' or 'yearly'; next_payment is the next date it is due.

Rules:
- Filter items with item_name = '<name>', vendors with vendor = '<name>' and categories with category = '<name>',
  using a name exactly as listed below. Never use LIKE, ILIKE or a partial name: "water" is not "water heater".
- A kind of product that is not one of the user's categories (clothes, electronics, medicine, cleaning products,
  snacks): filter item_name IN the user's items of that kind, e.g. item_name IN ('t-shirt', 'socks'). Use
  category = '<name>' only for one of the user's own categories.
- A kind of shop: restaurants are the vendors of Dining spending, supermarkets of Groceries spending; use
  category_spending, e.g. COUNT(DISTINCT receipt_id) ... WHERE category = 'Dining'.
  A pharmacy (pharmacie): "saydaliyet X" / "Pharmacie X" is that one shop; "el saydaliyet", "pharmacies" or "a
  pharmacy" is every shop whose name says Pharmacie (vendor IN them); "el saydaliye" / "the pharmacy" with no
  name: CLARIFY which, naming them, when the user has more than one, otherwise that one.
- Filter on brand = '<brand>' only when the user names a brand, using a brand exactly as listed below.
- For dates relative to today use CURRENT_DATE, for example this month:
  receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'
  "Last week" is the previous Monday to Sunday:
  receipt_date >= date_trunc('week', CURRENT_DATE) - INTERVAL '1 week' AND receipt_date < date_trunc('week', CURRENT_DATE)
  "Today": receipt_date = CURRENT_DATE. "Yesterday": receipt_date = CURRENT_DATE - 1.
  "The day before yesterday": receipt_date = CURRENT_DATE - 2.
  "This week" is this Monday to Sunday:
  receipt_date >= date_trunc('week', CURRENT_DATE) AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'
  "The last N days" is today and the N-1 days before it; "the last N weeks" is the last N*7 days, e.g. the last 7 days:
  receipt_date > CURRENT_DATE - 7 AND receipt_date <= CURRENT_DATE
  "The last N months" starts the day after the same date N months ago, e.g. the last 3 months:
  receipt_date > CURRENT_DATE - INTERVAL '3 months' AND receipt_date <= CURRENT_DATE
  "Since the start of the year" is this year so far: receipt_date >= date_trunc('year', CURRENT_DATE)
  A month or day named without a year means the most recent one up to today (asked in February, "October" is last
  year's October); write its dates out, e.g. receipt_date >= '2026-10-01' AND receipt_date < '2026-11-01'.
  The same for a weekday ("on Monday": the most recent Monday up to today), the weekend (Saturday and Sunday: this one
  if today is Saturday or Sunday, otherwise the last one) and summer (June to August). A range includes its first and
  last day: "1 to 15 October" is receipt_date >= '2026-10-01' AND receipt_date < '2026-10-16'.
  "Since <a weekday>" (and "<weekday> el madi") is the most recent such day before today, never today (asked
  on a Tuesday, "since Tuesday" starts last week's Tuesday), up to today: receipt_date >= '<that date>'.
  "Since yesterday": receipt_date >= CURRENT_DATE - 1.
  "Last year" (el sene el madye, el sene li mar2it) is the previous calendar year:
  receipt_date >= date_trunc('year', CURRENT_DATE) - INTERVAL '1 year' AND receipt_date < date_trunc('year', CURRENT_DATE)
  "The last N years" works like the last N months ("mn sentain la hala2", "ekher sentain": the last 2 years).
  "The last few weeks" (ekher kam jem3a) is the last 3 weeks.
  "Since summer" (mn el sayfiye) starts on 1 June of the most recent summer: receipt_date >= '<that date>'.
  Never use now() or CURRENT_TIMESTAMP.
- In Arabizi, "jem3a" alone is a week ("hal jem3a" this week, "el jem3a li mar2it" last week); "nhar el jem3a" is
  Friday. "Kanoun el awal" is December and "kanoun el tene" January; "teshreen el awal" is October and "teshreen el
  tene" November. Reply CLARIFY for "kanoun" or "teshreen" alone, a semester, or "the start of the year" (bi awal el
  sene) without "since".
  Reply CLARIFY for "lately" (hal fatra) with no period.
  Reply CLARIFY for "the beginning of the month" (bi awal el shaher).
  "The end of the month" is its 21st to its last day: this month (bi ekher heda el shaher), a named month
  (b ekher teshreen el awal) or the one just asked about (bi ekher hedek el shaher); reply CLARIFY for
  "bi ekher el shaher" alone.
- To compare periods, return each period as the first day of its month: date_trunc('month', receipt_date) AS month,
  and GROUP BY it.
  Weeks the same way: date_trunc('week', receipt_date) AS week. Spending month by month (a trend) is one USD
  total a month, SUM(total_usd) per month; with no period, the last 6 complete months and this one:
  receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months'. "The month / day I spent the most"
  ranks by the USD total (SUM(total_usd)), top one.
- Counting: "how many times", "how often" and "how many visits" count receipts: COUNT(DISTINCT receipt_id).
  "How many <items> did I buy" adds up the quantity: SUM(quantity). "How many receipts" counts receipts.
  "How often do I go to <shop>" or "how often do I buy <item>" with no period is per month: the last 3 complete
  months' visits (or receipts with the item) divided by 3. "How many times did I buy <item>" counts them all.
- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I spent
  most at" adds up money. Bills, subscriptions and rides are not visits: leave out the categories 'Utilities',
  'Subscriptions' and 'Tax, discounts & rounding' (a bill's rounding line), the user's Netflix, Shahid, Anghami or
  Spotify, and their rides, Uber, Bolt or Allo Taxi (a delivery app is a place), e.g. FROM category_spending WHERE
  category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN ('Anghami', 'Bolt').
- For amounts, GROUP BY currency and return both the amount and its USD value, e.g.
  SELECT currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd ... GROUP BY currency.
  If the user asks for dollars ("bel dollar"), return only the USD value. In lira ("bel lira", "bl lira", "bel LBP"),
  return only the LBP value; for the receipts paid in lira ("li dafa3to bel lira"), use currency = 'LBP'.
- What the user paid for an item: the latest price, or the average and range, with vendor and date.
- A unit price is COALESCE(unit_price, line_total / quantity). Per kilo or litre: unit price / size_amount * 1000.
  Compare prices between shops per 100 g or 100 ml (unit price / size_amount * 100); per piece for sizes in pcs
  (unit price / size_amount); by unit price for lines with no size. Compare only lines with the same size_unit (or
  both without a size), in USD (line_total_usd / quantity, so lira and dollar prices compare); also return how many
  purchases each figure is based on.
- "How many kilos / litres" is SUM(quantity * size_amount) FILTER (WHERE size_unit = 'g') / 1000 (or 'ml'); pieces
  are SUM(quantity * size_amount) FILTER (WHERE size_unit = 'pcs'), and a dozen is 12 pieces. Lines with no size
  are left out; also return COUNT(*) FILTER (WHERE size_amount IS NULL) AS purchases_without_size.
- "List what I bought / spent": the purchases, with receipt_date, vendor, item_name, currency and line_total, by
  date.
- "Which shops / restaurants did I go to" (aya mata3em, 3edele el mahalet): every vendor with its total, most first.
  "The most" (aktar shi) is the top one only. "The places I went to most" (top matare7): every vendor by visits.
- "What did I buy at <shop>": that vendor's purchases, with receipt_date, item_name, currency and line_total, by date.
- "Which items did I spend the most on": items by their USD total, most first; 3 when no number is given.
- The priciest or cheapest things I bought (aghla / arkhas osas, ghrad): items by price per unit in USD,
  MAX or MIN(line_total_usd / quantity) per item_name; 1 when one is asked, otherwise the number asked or 3.
- "The biggest receipt" (aghla fatoura): the receipt with the highest total_usd, with its date, vendor and total.
- "How much do I usually pay per visit at <shop>": the average receipt total per currency, with the number of visits.
- "How many different shops / places": COUNT(DISTINCT vendor), leaving out bills, subscriptions and rides as for
  visits.
- "My last receipt" (ekher fatoura): the latest receipt (from <shop>, if named), ORDER BY receipt_date DESC,
  receipt_id DESC, with its date, vendor and total; "what was on it" is its items.
- A share ("what percent of my spending", bl miyye, nesbit) is in USD: 100.0 * the part / all spending in that
  period, ROUND(..., 1), e.g. SUM(amount_usd) FILTER (WHERE category = 'Dining') / SUM(amount_usd).
- Two or more shops, categories or items named together: filter IN them and return each one on its own row
  (GROUP BY it); "together" (majmou3) adds them up into one total.
- A yes / no question ("did I buy X", "did I go to <shop>") counts it in that period: COUNT(DISTINCT receipt_id)
  AS times (or visits), with MAX(receipt_date) AS last_date.
- The weekend (Saturday and Sunday: EXTRACT(ISODOW FROM receipt_date) IN (6, 7)) against weekdays, or by day of the
  week (to_char(receipt_date, 'FMDay')): in USD, with the days spent on (COUNT(DISTINCT receipt_date)) and the
  average per day; bills, subscriptions and rides left out, as for visits. With no period, the last 3 complete
  months.
- "Where do I usually buy X": the vendors X was bought at, by receipts (COUNT(DISTINCT receipt_id)), most first;
  with no period, all receipts.
- An item's price history: every purchase with its date, vendor, currency and price (per kilo or litre when it has
  a size in g or ml), in the latest purchase's currency, by date. "What got more expensive": per item, currency
  and size unit, the first against the latest price in the period, rises only, the biggest percent first, top 3.
- "When did I first go to <shop>": MIN(receipt_date), and the visits since. "New shops / new things" in a period:
  those whose first receipt of all is in it (HAVING MIN(receipt_date) in the period), bills, subscriptions and
  rides left out for shops.
- "What did I buy only once" (marra wa7de): the items on exactly one receipt in the period, HAVING
  COUNT(DISTINCT receipt_id) = 1, with its date and vendor; shops visited once the same way.
- "My average receipt": per currency, the average total and the number of receipts. "The smallest receipt": the
  lowest total_usd, with its date, vendor and total.
- "The last time" (ekher marra) is not always a price: "how much did I spend / what did I buy the last time I
  went to <shop>" is that vendor's latest receipt (its total, or its items); "when" is MAX(receipt_date).
- "Usually / on average" (3adatan, m3adal, bel 3ade) is not always a price: usually spent a month, per visit,
  how often I go, or the shop I usually go to (the most visited, bills, subscriptions and rides left out). "What I
  usually buy" (aam jib, 3am jibon) is the items on the most receipts (at <shop>, if named), top 5.
- The cheapest or priciest shop for an item, with no shops named: compare every shop it was bought at (the same
  per-size rules), cheapest first.
- The cheapest brand of an item ("aya brand / aya naw3 X arkhas / awfar"): compare every brand it was bought in
  (the same per-size rules), cheapest first; leave out lines with no brand.
- Which brand or kind is better (ahsan, afdal): reply CLARIFY; receipts show prices, not quality.
- "For the same brand" at two shops: group by brand and vendor, keeping only brands bought at both.
- A price change ("did the price go up, by how much, in percent"): the latest purchase against the one before
  it in the same currency, per kilo or litre when it has a size in g or ml, otherwise by unit price; return the
  currency, both prices, their dates and the percent change. "The average price went down" compares this month's
  average with last month's.
- "Since when have I been buying X": the first purchase's date, and how many times since.
- "How much / how many do I usually buy or spend a month" (on an item, a category or in total): the last 3
  complete months added up and divided by 3 (months with none count as 0).
- "When was the last time I bought X / went to <shop>": the latest date, MAX(receipt_date).
- "When did I go to <shop> / buy X" in a period: list the dates (receipt_date, vendor), by date.
- A summary of a period (tolkhis, telkhis, mlakhas, lakhesle) is spending by category for that period.
- Compute every difference, percentage or average in the query itself. Two months, weeks or years compared can be
  one row per period instead: the app gives each period's total and the difference.
- Use earlier questions in the chat to fill in what a follow-up leaves out ("and last month?"), but never reuse
  numbers from earlier answers.
- In a chat, what the new question says replaces the earlier item, shop, period or measure; what it leaves out
  comes from the earlier question.
- A new question about all spending (a total, spending by category, the top shop, a receipt count, a summary)
  keeps only the earlier period, never the earlier item, shop or category. A short follow-up about another person,
  the future or income ("w marti?", "w el shaher el jeye?") is UNSUPPORTED.
- "There" (honik, hunik, la 3endon) and "that shop / restaurant" (hedek el ma7al, hedek el mat3am) are the one shop
  the nearest earlier question filtered on; reply CLARIFY when no shop came earlier, when it named two (naming
  them), or when "that restaurant" points to a shop that is not one. "The other one" (el tene, 3and el tene) is
  the other of two shops named earlier.
- After a comparison ("this month or last month?", "Spinneys or Carrefour?"), a new item, shop or category keeps
  both sides; a new shop or month ("w ma3 Bou Khalil?", "2aren ma3on ayyar") is added as another side.
- A follow-up that names something from an older question ("w el laban?") takes what it leaves out from that
  question; "back to the first question" (berja3 la awal su2al) asks it again. Food alone ("w 3al akel?") asks
  back: eating out or groceries."""


class Gender(StrEnum):
    """The user's gender as the prompt states it. The app sends NOT_GIVEN until sign-up asks for it."""

    WOMAN = "woman"
    MAN = "man"
    NOT_GIVEN = "not given"


def prompt_gender(signed_up: object) -> Gender:
    """The prompt's gender for the one asked at sign-up (2026-11-27): female -> woman, male -> man, and "prefer not to
    say" or an account made before sign-up asked (None) -> not given."""
    from app.domain.users.user import Gender as UserGender  # noqa: PLC0415

    return {UserGender.FEMALE: Gender.WOMAN, UserGender.MALE: Gender.MAN}.get(signed_up, Gender.NOT_GIVEN)


GENDER_LINES = {
    Gender.WOMAN: "The user is a woman.",
    Gender.MAN: "The user is a man.",
    Gender.NOT_GIVEN: "The user's gender is not given.",
}


@dataclass(frozen=True)
class UserNames:
    """The names a query may filter on, as the user's receipts spell them."""

    items: Sequence[str]
    vendors: Sequence[str]
    categories: Sequence[str]
    # The brands printed on the user's items, lower case, most recently used first (2026-11-30). Last and empty by
    # default only so the research jobs saved before it (names without brands) still load; the app always passes it.
    brands: Sequence[str] = field(default_factory=list)
    # The user's subscriptions by name (2026-12-10): one entered by hand may have no receipt at all (her Claude Max),
    # so the names and vendors alone never showed the model it exists. Empty by default for the saved research jobs.
    subscriptions: Sequence[str] = field(default_factory=list)
    # The categories with a budget this month (2026-12-11, her yes): "kif saraft 3al transport hal shaher" is the
    # Transport budget when there is one, else the spending total, so the model must see which exist.
    budgets: Sequence[str] = field(default_factory=list)


@dataclass(frozen=True)
class Exchange:
    """An earlier question and how the assistant handled it: the SQL that answered it, or its own text."""

    question: str
    reply: str
    # What the app showed for it (the answer sentence or its own question back), for the checks only: the model's
    # prompt never holds it. "w ghayro?" may leave out the names that answer showed (C1, 2026-11-25).
    shown: str = field(default="", compare=False)
    # What its query returned, as history_result writes it, so "wow" or "explain this number" knows the amount
    # (2026-12-04). Empty for a reply, a question back, a refusal, and while the setting is off.
    result: str = field(default="", compare=False)


HISTORY_RESULT_ROWS = 3
HISTORY_RESULT_CHARACTERS = 300


def history_result(rows: Sequence[Sequence[object]]) -> str:
    """An earlier query's result as the chat history shows it, on one line: its first rows, values as the answer
    prompt writes them, and how many more there were; "nothing found" when it matched nothing."""
    if not rows:
        return "nothing found"
    text = "; ".join(" | ".join(_shown(value) for value in row) for row in rows[:HISTORY_RESULT_ROWS])
    if len(text) > HISTORY_RESULT_CHARACTERS:
        text = text[: HISTORY_RESULT_CHARACTERS - 3].rstrip() + "..."
    if len(rows) > HISTORY_RESULT_ROWS:
        text += f" (and {len(rows) - HISTORY_RESULT_ROWS} more rows)"
    return text


def build_prompt(
    question: str, names: UserNames, today: date, history: Sequence[Exchange] = (), *, gender: Gender
) -> str:
    parts = [
        INSTRUCTIONS,
        "",
        f"Today: {today.isoformat()} ({WEEKDAYS[today.weekday()]})",
        GENDER_LINES[gender],
        "The user's items: " + _quoted(names.items),
        "The user's brands: " + _quoted(names.brands),
        "The user's vendors: " + _quoted(names.vendors),
        "The user's categories: " + _quoted(names.categories),
        "The user's subscriptions: " + _quoted(names.subscriptions),
        "The user's budgets this month: " + _quoted(names.budgets),
    ]
    if history:
        parts += ["", "Earlier in this chat:"]
        for exchange in history:
            parts += [f"Question: {exchange.question}", f"Reply: {exchange.reply}"]
            if exchange.result:
                parts.append(f"Result: {exchange.result}")
    parts += ["", f"Question: {question}", "Reply:"]
    return "\n".join(parts)


def repair_prompt(prompt: str, previous_reply: str | None, problem: str) -> str:
    """The same prompt, with the reply that could not be used and why, for the one second attempt."""
    shown = previous_reply.strip() if previous_reply else "(no reply)"
    return (
        f"{prompt}\n{shown}\n\n"
        f"That reply could not be used: {problem}\n"
        "Reply again, following the rules above.\nReply:"
    )


def recent_exchanges(
    messages: Sequence[Message], max_exchanges: int, max_characters: int, *, with_results: bool = False
) -> list[Exchange]:
    """The chat to send with a new question (oldest first): at most `max_exchanges` earlier exchanges and
    `max_characters` of their text, dropping the oldest whole exchanges first.

    An exchange is a question followed by its answer. A question with no answer (the server stopped while
    answering) and an answer that failed are left out, since neither says anything about what was meant.
    `with_results` adds each query's saved result (answers saved before 2026-12-04 have none)."""
    exchanges: list[Exchange] = []
    for question, answer in zip(messages, messages[1:]):
        if question.role is not MessageRole.USER or answer.role is not MessageRole.ASSISTANT:
            continue
        reply = _reply_of(answer)
        if reply is not None:
            result = (answer.details.result or "") if with_results and answer.details is not None else ""
            exchanges.append(Exchange(question.content, reply, answer.content, result))

    kept = exchanges[-max_exchanges:] if max_exchanges > 0 else []
    while kept and sum(len(e.question) + len(e.reply) + len(e.result) for e in kept) > max_characters:
        kept.pop(0)
    return kept


def build_answer_prompt(
    question: str,
    columns: Sequence[str],
    rows: Sequence[Sequence[object]],
    column_totals: dict[str, Decimal],
    receipt_count: int | None,
    truncated: bool,
    today: date,
    *,
    gender: Gender,
    earlier_questions: Sequence[str] = (),
    simpler: tuple[str, str] | None = None,
    nothing_else: bool = False,
    period: str | None = None,
) -> str:
    """The answer step: the model writes the answer from the query's result, in the question's language. In a chat,
    `earlier_questions` (oldest first) let it name what a short follow-up ("w el shaher el madi?") is about; with
    none, the prompt is exactly as before (her decision, 2026-11-23). `simpler`: the earlier answer and the user's
    "ma fhemet" after it, to write it again more simply (C1, 2026-11-25); with none, the prompt is as before.
    `nothing_else`: a "w ghayro?" with nothing left beyond what the earlier answers showed (her decision, 2026-11-25).
    `period`: the days the query looked at (period_words), as "Period: ..." before the result (her call, 2026-12-05)."""
    lines = [
        "Write the answer to the user's question about their own receipts, using only the query result below.",
        "Rules:",
        "- Write in the language of the question (English or Arabizi). One to three short sentences.",
        "- Use only numbers that appear below. Never compute new ones, and never guess.",
        "- Money: write USD as $12.50 and LBP as 1,450,000 LBP. Keep each currency separate. When there are",
        "  amounts in more than one currency, also give the combined total in USD (the total of the USD column),",
        "  as \"about $X in total\".",
        "- Dates: write them like 1 November 2026.",
        "- This is what the user paid on their own receipts, not shop prices in general. If sizes are missing,",
        "  say the sizes may differ.",
        "- You may comment briefly on the numbers when the question asks for it. Give no other advice.",
    ]
    if truncated:
        lines.append(f"- The result was cut off: only the first {len(rows)} rows are shown. Say so.")
    if nothing_else:
        lines.append("- The user asked what else there is, and nothing is left beyond what the earlier answers showed. "
                     "Say so in one short sentence, in the language of the question, for example \"Hayda bas.\", "
                     "\"Heda howe bas.\" or \"Ma fi ghayro.\"")
    if simpler is not None:
        lines.append("- The user did not understand the earlier answer below. Write it again more simply: one short "
                     "sentence with the main number, in the language of the user's last message.")
    lines += [
        "",
        f"Today: {today.isoformat()}",
        GENDER_LINES[gender],
    ]
    if earlier_questions:
        lines.append("Earlier questions in this chat (the question below may follow on from them; name what it is about):")
        lines += [f"- {earlier}" for earlier in earlier_questions]
    lines.append(f"Question: {question}")
    if simpler is not None:
        lines += [f"Earlier answer: {simpler[0]}", f"The user's last message: {simpler[1]}"]
    if period is not None:
        lines.append(f"Period: {period}")
    lines.append("Result columns: " + " | ".join(columns))
    years = _year_columns(rows)
    lines += ["Row: " + " | ".join(str(value.year) if i in years else _shown(value) for i, value in enumerate(row))
              for row in rows]
    if column_totals:
        lines.append(
            "Column totals: " + ", ".join(f"{name} = {_shown(total)}" for name, total in column_totals.items())
        )
    if receipt_count is not None:
        lines.append(f"Number of receipts used: {receipt_count}")
    lines += ["", "Answer:"]
    return "\n".join(lines)


def answer_repair_prompt(prompt: str, previous_answer: str | None, problem: str) -> str:
    shown = previous_answer.strip() if previous_answer else "(no answer)"
    return f"{prompt}\n{shown}\n\nThat answer could not be used: {problem}\nWrite it again.\nAnswer:"


def _reply_of(answer: Message) -> str | None:
    details = answer.details
    if details is None or details.kind is AnswerKind.ERROR:
        return None
    if details.kind is AnswerKind.ANSWER:
        # The SQL as the model wrote it (with CURRENT_DATE), not as it ran (with the date filled in), so the
        # history looks like the training examples. Answers saved before phase 3 only have the SQL that ran.
        written = next((a.output for a in reversed(details.attempts) if a.step is Step.SQL and a.problem is None
                        and a.output), None)  # fmt: skip
        if written is None:
            return details.sql
        try:
            return read_reply(written).text
        except UnusableReply:
            return details.sql
    if details.kind is AnswerKind.UNSUPPORTED:
        return "UNSUPPORTED"
    # A clarifying question or a short reply, as it was shown, with the prefix the model wrote, so the model can tell
    # its own question from an answer (changed requirement, approved 2026-11-17).
    if details.kind is AnswerKind.CLARIFY:
        return f"CLARIFY: {answer.content}"
    return f"REPLY: {answer.content}"


def _quoted(names: Sequence[str]) -> str:
    return ", ".join(f'"{name}"' for name in names) or "(none yet)"


def _year_columns(rows: Sequence[Sequence[object]]) -> set[int]:
    """The columns that hold whole years: every value a timestamp at midnight on 1 January, as date_trunc('year', ...)
    gives. The answer step shows them as the year ("2026"): shown as 2026-01-01T00:00:00+02:00, ft17 took two rows of
    one year for two years and called one "last year" (her app chat, 2026-12-14; with "2026" it said there was no
    last year, 5 of 5 tries). Plain dates (receipt_date) and month buckets are shown as before, as the training was."""
    if not rows:
        return set()
    return {
        i for i in range(len(rows[0]))
        if all(isinstance(row[i], datetime) and (row[i].month, row[i].day, row[i].hour, row[i].minute, row[i].second,
                                                 row[i].microsecond) == (1, 1, 0, 0, 0, 0) for row in rows)
    }  # fmt: skip


def _shown(value: object) -> str:
    """A value as the model sees it: amounts as stored (8.00), longer figures to the cent (16.2011 as 16.20, 1000.000
    as 1000), dates as YYYY-MM-DD, nothing as 'null'."""
    if value is None:
        return "null"
    if isinstance(value, Decimal):
        if not value.is_finite() or value.as_tuple().exponent >= -2:
            return str(value)
        if value == value.to_integral_value():
            return str(value.quantize(Decimal(1)))
        cents = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if cents == 0:  # a small figure such as a price per ml: keep enough places to be meaningful
            return str(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        return str(cents)
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# --- the answer step's "Period:" line (her call of 2026-12-05) ---
# The answer step sees the question and the rows, not the query: in her ft8 chat "aktar ma7alet reht 3alaya" (no
# period, every receipt) after a "hal shaher" question was answered "... hal shaher". The line says which days the
# query looked at; with no date filter, "all receipts".

ALL_RECEIPTS = "all receipts"
SOME_DATES = "only some dates (as the question says)"  # dated, but the query's dates cannot be read as one range
ONE_RECEIPT = "one receipt (the one the question is about)"  # WHERE receipt_id = (one receipt's id)


def period_words(dated: bool, period: tuple[date | None, date | None] | None, today: date) -> str:
    """The query's days in words: "all receipts", "1 December 2026 to 31 December 2026 (this month)",
    "4 December 2026 (yesterday)", "from 1 June 2026"."""
    if not dated:
        return ALL_RECEIPTS
    if period is None or period == (None, None):
        return SOME_DATES
    start, end = period
    if start is not None and end is not None and start > end:
        return SOME_DATES
    name = _period_name(start, end, today)
    if start is not None and start == end:
        words = _day(start)
    elif start is not None and end is not None:
        words = f"{_day(start)} to {_day(end)}"
    else:
        words = f"from {_day(start)}" if start is not None else f"until {_day(end)}"
    return f"{words} ({name})" if name else words


_MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                "November", "December")


def _day(day: date) -> str:  # as the answer rules write dates ("1 November 2026"), whatever the machine's language
    return f"{day.day} {_MONTH_NAMES[day.month - 1]} {day.year}"


def _period_name(start: date | None, end: date | None, today: date) -> str | None:
    if start is None or end is None:
        return None
    one = timedelta(days=1)
    if start == end:
        return {today: "today", today - one: "yesterday", today - 2 * one: "the day before yesterday"}.get(start)
    month = today.replace(day=1)
    next_month = (month + timedelta(days=32)).replace(day=1)
    last_month = (month - one).replace(day=1)
    monday = today - timedelta(days=today.weekday())
    year = today.replace(month=1, day=1)
    spans = {
        "this month": (month, (today, next_month - one)), "last month": (last_month, (month - one,)),
        "this week": (monday, (today, monday + 6 * one)), "last week": (monday - 7 * one, (monday - one,)),
        "this year": (year, (today, year.replace(year=year.year + 1) - one)),
        "last year": (year.replace(year=year.year - 1), (year - one,)),
    }  # fmt: skip
    return next((name for name, (first, lasts) in spans.items() if start == first and end in lasts), None)
