"""Every stored example, rebuilt with today's prompt (batch 5, 2026-11-18).

Batches 1-4 were written before the prompt stated the user's gender and before the rule that a new question replaces
what it names. The model is trained on exactly what the app sends, so each stored example is read back into its
parts (`read_prompt`) and built again with the app's own `build_prompt`, the user's gender (`gender_of`), the
assistant's replies in the form for that gender (`for_gender`) and the user's own "I" words in their gender's form
(`question_for_gender`, 2026-11-19). Nothing else may change: `rerender` refuses an example whose prompt, rebuilt
from its parts without those swaps and without the two batch-5 lines, is not its old prompt.
"""

import copy
import re
from dataclasses import dataclass, replace
from datetime import date

from app.domain.assistant.prompt import GENDER_LINES, INSTRUCTIONS, Exchange, UserNames, _quoted, build_prompt

from research.dataset.fixes import LETTER_FOR_LETTER, late_rulings, advice_reply, fixed_question, fixed_reply, pharmacy_reply, reply_spellings
from research.dataset.genders import for_gender, question_for_gender, reviewed_form
from research.dataset.brand_filter import fix_turns
from research.dataset.user_brands import brands_of
from research.dataset.users import gender_of

NEW_RULE = ("\n- In a chat, what the new question says replaces the earlier item, shop, period or measure; what it "
            "leaves out\n  comes from the earlier question.")  # fmt: skip
_TODAY = "\n\nToday: "
# Rules changed in batch 5 (approved by Christina on 2026-11-19): (as batches 1-4 wrote it, as it reads now).
CHANGED_RULES = ((
    '- A price change ("did the price go up, by how much, in percent"): the latest purchase against the one before\n'
    "  it, per kilo or litre when it has a size in g or ml, otherwise by unit price; return both prices, their dates\n"
    "  and the percent change. \"The average price went down\" compares this month's average with last month's.",
    '- A price change ("did the price go up, by how much, in percent"): the latest purchase against the one before\n'
    "  it in the same currency, per kilo or litre when it has a size in g or ml, otherwise by unit price; return the\n"
    "  currency, both prices, their dates and the percent change. \"The average price went down\" compares this month's\n"
    "  average with last month's."), (
    '- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I spent\n'
    '  most at" adds up money.',
    '- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I spent\n'
    "  most at\" adds up money. Bills and subscriptions are not visits: leave out category = 'Utilities' and the\n"
    "  user's Netflix, Shahid, Anghami or Spotify, e.g. FROM category_spending WHERE category <> 'Utilities' AND\n"
    "  vendor NOT IN ('Anghami')."), (
    "  A pharmacy (pharmacie): vendor IN the user's shops whose name says Pharmacie.",  # her pharmacy rulings, 2026-11-22
    '  A pharmacy (pharmacie): "saydaliyet X" / "Pharmacie X" is that one shop; "el saydaliyet", "pharmacies" or "a\n'
    '  pharmacy" is every shop whose name says Pharmacie (vendor IN them); "el saydaliye" / "the pharmacy" with no\n'
    '  name: CLARIFY which, naming them, when the user has more than one, otherwise that one.'), (
    'receipts(receipt_id, receipt_date, vendor, currency, total, total_usd)\n  one row per receipt. Use it for total spending and for counting receipts or visits.\npurchases(receipt_id, receipt_date, vendor, item, item_name, category, quantity, unit_price, line_total,\n          size_amount, size_unit, currency, line_total_usd, brand)\n  one row per purchased line. item is the text printed on the receipt; item_name is what the product is.\n  line_total is what was paid for the line, unit_price the price of one unit (may be null).\n  size_amount and size_unit are the size of one unit in g, ml or pcs (null when not printed).\n  brand is lower case (null when not printed).\ncategory_spending(receipt_id, receipt_date, vendor, category, currency, amount, amount_usd)\n  spending split by category; adds up to the receipts\' totals. Use it for spending by category and for\n  "where did my money go". Its \'Tax, discounts & rounding\' category is the difference between a receipt\'s\n  total and its lines.\ncurrency is \'USD\' or \'LBP\'. Every amount also has a USD value (total_usd, line_total_usd, amount_usd) at the rate\nsaved with its receipt.',  # the LBP columns of migration 0009 (2026-11-23)
    'receipts(receipt_id, receipt_date, vendor, currency, total, total_usd, total_lbp)\n  one row per receipt. Use it for total spending and for counting receipts or visits.\npurchases(receipt_id, receipt_date, vendor, item, item_name, category, quantity, unit_price, line_total,\n          size_amount, size_unit, currency, line_total_usd, brand, line_total_lbp)\n  one row per purchased line. item is the text printed on the receipt; item_name is what the product is.\n  line_total is what was paid for the line, unit_price the price of one unit (may be null).\n  size_amount and size_unit are the size of one unit in g, ml or pcs (null when not printed).\n  brand is lower case (null when not printed).\ncategory_spending(receipt_id, receipt_date, vendor, category, currency, amount, amount_usd, amount_lbp)\n  spending split by category; adds up to the receipts\' totals. Use it for spending by category and for\n  "where did my money go". Its \'Tax, discounts & rounding\' category is the difference between a receipt\'s\n  total and its lines.\ncurrency is \'USD\' or \'LBP\'. Every amount also has a USD value (total_usd, line_total_usd, amount_usd) and an LBP\nvalue (total_lbp, line_total_lbp, amount_lbp) at the rate saved with its receipt.'), (
    '  If the user asks for dollars ("bel dollar"), return only the USD value.',  # lira like dollars (her ruling, 2026-11-23)
    '  If the user asks for dollars ("bel dollar"), return only the USD value. In lira ("bel lira", "bl lira", "bel LBP"),\n  return only the LBP value; for the receipts paid in lira ("li dafa3to bel lira"), use currency = \'LBP\'.'), (
    '  "How often do I go to <shop>" with no period is visits per month: the last 3 complete months\' visits divided by 3.',  # items too (her ruling, 2026-11-23)
    '  "How often do I go to <shop>" or "how often do I buy <item>" with no period is per month: the last 3 complete\n'
    '  months\' visits (or receipts with the item) divided by 3. "How many times did I buy <item>" counts them all.'), (
    '- UNSUPPORTED, when the receipts cannot answer it (budgets, predictions, prices in shops in general, anything else);\n',  # answerable + advice (her ruling, 2026-11-23)
    '- UNSUPPORTED, when the receipts cannot answer it (budgets, predictions, prices in shops in general, anything else);\n'
    '  when the question also asks for advice ("w kif bwafir?"), answer the part the receipts can answer; if that\n'
    '  part names no period, CLARIFY the period.\n')
, (  # a bill's rounding line (2026-11-23): changes the visits rule above; read newest first
    '- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I spent\n  most at" adds up money. Bills and subscriptions are not visits: leave out category = \'Utilities\' and the\n  user\'s Netflix, Shahid, Anghami or Spotify, e.g. FROM category_spending WHERE category <> \'Utilities\' AND\n  vendor NOT IN (\'Anghami\').',
    '- "The shop I went to most" counts visits, COUNT(DISTINCT receipt_id) per vendor, most first; "the shop I spent\n  most at" adds up money. Bills and subscriptions are not visits: leave out the categories \'Utilities\' and\n  \'Tax, discounts & rounding\' (a bill\'s rounding line) and the user\'s Netflix, Shahid, Anghami or Spotify, e.g.\n  FROM category_spending WHERE category NOT IN (\'Utilities\', \'Tax, discounts & rounding\') AND vendor NOT IN\n  (\'Anghami\').')
, (  # the new kinds (her decisions, 2026-11-23)
    "- To compare periods, return each period as the first day of its month: date_trunc('month', receipt_date) AS month,\n  and GROUP BY it.",
    '- To compare periods, return each period as the first day of its month: date_trunc(\'month\', receipt_date) AS month,\n  and GROUP BY it.\n  Weeks the same way: date_trunc(\'week\', receipt_date) AS week. Spending month by month (a trend) is per month;\n  with no period, the last 6 complete months and this one: receipt_date >= date_trunc(\'month\', CURRENT_DATE) -\n  INTERVAL \'6 months\'. "The month / day I spent the most" ranks by the USD total (SUM(total_usd)), top one.'), (  # the new kinds (her decisions, 2026-11-23)
    '- "How much / how many do I usually buy a month": the last 3 complete months added up and divided by 3 (months\n  with none count as 0).',
    '- "How much / how many do I usually buy or spend a month" (on an item, a category or in total): the last 3\n  complete months added up and divided by 3 (months with none count as 0).'), (  # the new kinds (her decisions, 2026-11-23)
    '- "My last receipt from <shop>" (ekher fatoura): the latest receipt from that vendor, with its date and total.',
    '- "My last receipt" (ekher fatoura): the latest receipt (from <shop>, if named), ORDER BY receipt_date DESC,\n  receipt_id DESC, with its date, vendor and total; "what was on it" is its items.'), (  # "teshreen" alone is asked back (her ruling, 2026-11-23)
    '  Friday. "Kanoun el awal" is December and "kanoun el tene" January. Reply CLARIFY for "kanoun" alone, a semester, or\n  "the start of the year" (bi awal el sene) without "since".',
    '  Friday. "Kanoun el awal" is December and "kanoun el tene" January; "teshreen el awal" is October and "teshreen el\n  tene" November. Reply CLARIFY for "kanoun" or "teshreen" alone, a semester, or "the start of the year" (bi awal el\n  sene) without "since".'), (  # "teshreen" alone is asked back (her ruling, 2026-11-23)
    '  (b ekher shaher teshreen) or the one just asked about',
    '  (b ekher teshreen el awal) or the one just asked about'), (  # the trend is one USD total a month (her answer, 2026-11-23)
    '\n  Weeks the same way: date_trunc(\'week\', receipt_date) AS week. Spending month by month (a trend) is per month;\n  with no period, the last 6 complete months and this one: receipt_date >= date_trunc(\'month\', CURRENT_DATE) -\n  INTERVAL \'6 months\'. "The month / day I spent the most" ranks by the USD total (SUM(total_usd)), top one.',
    '\n  Weeks the same way: date_trunc(\'week\', receipt_date) AS week. Spending month by month (a trend) is one USD\n  total a month, SUM(total_usd) per month; with no period, the last 6 complete months and this one:\n  receipt_date >= date_trunc(\'month\', CURRENT_DATE) - INTERVAL \'6 months\'. "The month / day I spent the most"\n  ranks by the USD total (SUM(total_usd)), top one.'), (  # advice with no period: as if asked alone (her decision, 2026-11-26)
    '  when the question also asks for advice ("w kif bwafir?"), answer the part the receipts can answer; if that\n'
    '  part names no period, CLARIFY the period.\n',
    '  when the question also asks for advice ("w kif bwafir?", "lezem khafef?"), answer the part the receipts can\n'
    '  answer as if it were asked alone (with no period, the same as without the advice).\n'), (  # the user's brands are listed (2026-11-30)
    "- Filter on brand = '<brand>' only when the user names a brand.",
    "- Filter on brand = '<brand>' only when the user names a brand, using a brand exactly as listed below.")
)  # fmt: skip


# The new kinds' rules (her decisions, 2026-11-23), after "My last receipt".
NEW_KINDS_RULES = '\n- A share ("what percent of my spending", bl miyye, nesbit) is in USD: 100.0 * the part / all spending in that\n  period, ROUND(..., 1), e.g. SUM(amount_usd) FILTER (WHERE category = \'Dining\') / SUM(amount_usd).\n- Two or more shops, categories or items named together: filter IN them and return each one on its own row\n  (GROUP BY it); "together" (majmou3) adds them up into one total.\n- A yes / no question ("did I buy X", "did I go to <shop>") counts it in that period: COUNT(DISTINCT receipt_id)\n  AS times (or visits), with MAX(receipt_date) AS last_date.\n- The weekend (Saturday and Sunday: EXTRACT(ISODOW FROM receipt_date) IN (6, 7)) against weekdays, or by day of the\n  week (to_char(receipt_date, \'FMDay\')): in USD, with the days spent on (COUNT(DISTINCT receipt_date)) and the\n  average per day; bills and subscriptions left out, as for visits. With no period, the last 3 complete months.\n- "Where do I usually buy X": the vendors X was bought at, by receipts (COUNT(DISTINCT receipt_id)), most first;\n  with no period, all receipts.\n- An item\'s price history: every purchase with its date, vendor, currency and price (per kilo or litre when it has\n  a size in g or ml), in the latest purchase\'s currency, by date. "What got more expensive": per item, currency\n  and size unit, the first against the latest price in the period, rises only, the biggest percent first, top 3.\n- "When did I first go to <shop>": MIN(receipt_date), and the visits since. "New shops / new things" in a period:\n  those whose first receipt of all is in it (HAVING MIN(receipt_date) in the period), bills and subscriptions left\n  out for shops.\n- "What did I buy only once" (marra wa7de): the items on exactly one receipt in the period, HAVING\n  COUNT(DISTINCT receipt_id) = 1, with its date and vendor; shops visited once the same way.\n- "My average receipt": per currency, the average total and the number of receipts. "The smallest receipt": the\n  lowest total_usd, with its date, vendor and total.'


# Part 4's rules (approved by Christina on 2026-11-22), after "List what I bought / spent".
PART4_RULES = """
- "Which shops / restaurants did I go to" (aya mata3em, 3edele el mahalet): every vendor with its total, most first.
  "The most" (aktar shi) is the top one only. "The places I went to most" (top matare7): every vendor by visits.
- "What did I buy at <shop>": that vendor's purchases, with receipt_date, item_name, currency and line_total, by date.
- "Which items did I spend the most on": items by their USD total, most first; 3 when no number is given.
- The priciest or cheapest things I bought (aghla / arkhas osas, ghrad): items by price per unit in USD,
  MAX or MIN(line_total_usd / quantity) per item_name; 1 when one is asked, otherwise the number asked or 3.
- "The biggest receipt" (aghla fatoura): the receipt with the highest total_usd, with its date, vendor and total.
- "How much do I usually pay per visit at <shop>": the average receipt total per currency, with the number of visits.
- "How many different shops / places": COUNT(DISTINCT vendor), leaving out bills and subscriptions as for visits.
- "My last receipt from <shop>" (ekher fatoura): the latest receipt from that vendor, with its date and total."""
SHORTCUT_RULES = """
- "The last time" (ekher marra) is not always a price: "how much did I spend / what did I buy the last time I
  went to <shop>" is that vendor's latest receipt (its total, or its items); "when" is MAX(receipt_date).
- "Usually / on average" (3adatan, m3adal, bel 3ade) is not always a price: usually spent a month, per visit,
  how often I go, or the shop I usually go to (the most visited, bills and subscriptions left out). "What I
  usually buy" (aam jib, 3am jibon) is the items on the most receipts (at <shop>, if named), top 5."""  # the shortcut words (2026-11-22)
CHAT_RULE = '\n- A new question about all spending (a total, spending by category, the top shop, a receipt count, a summary)\n  keeps only the earlier period, never the earlier item, shop or category. A short follow-up about another person,\n  the future, income or a budget ("w marti?", "w el shaher el jeye?") is UNSUPPORTED.'  # whole spending keeps only the period; refused follow-ups (2026-11-23)
CHAT_GAPS_RULES = '\n- "There" (honik, hunik, la 3endon) and "that shop / restaurant" (hedek el ma7al, hedek el mat3am) are the one shop\n  the nearest earlier question filtered on; reply CLARIFY when no shop came earlier, when it named two (naming\n  them), or when "that restaurant" points to a shop that is not one. "The other one" (el tene, 3and el tene) is\n  the other of two shops named earlier.\n- After a comparison ("this month or last month?", "Spinneys or Carrefour?"), a new item, shop or category keeps\n  both sides; a new shop or month ("w ma3 Bou Khalil?", "2aren ma3on ayyar") is added as another side.\n- A follow-up that names something from an older question ("w el laban?") takes what it leaves out from that\n  question; "back to the first question" (berja3 la awal su2al) asks it again. Food alone ("w 3al akel?") asks\n  back: eating out or groceries.'  # the chat gaps: there / that shop / the other one, after a comparison, back to an older question (her review, 2026-11-23)
PART4_PERIOD_RULE = """
  "The end of the month" is its 21st to its last day: this month (bi ekher heda el shaher), a named month
  (b ekher shaher teshreen) or the one just asked about (bi ekher hedek el shaher); reply CLARIFY for
  "bi ekher el shaher" alone."""


class UnreadablePrompt(ValueError):
    """A stored prompt that is not in the form build_prompt writes."""


@dataclass(frozen=True)
class PromptParts:
    question: str
    names: UserNames
    today: date
    history: tuple[Exchange, ...]


def read_prompt(prompt: str) -> PromptParts:
    """The parts a prompt was built from (with or without the gender line, and with or without the brands line that
    prompts stored before 2026-11-30 do not have: then `brands` is empty; likewise the subscriptions and budgets
    lines)."""
    if _TODAY not in prompt:
        raise UnreadablePrompt("no Today line")
    lines = prompt.split(_TODAY, 1)[1].split("\n")
    try:
        today = date.fromisoformat(lines.pop(0).split(" ", 1)[0])
        if lines[0] in GENDER_LINES.values():
            lines.pop(0)
        items = _names(lines.pop(0), "items")
        brands = _names(lines.pop(0), "brands") if lines[0].startswith("The user's brands: ") else []
        vendors, categories = _names(lines.pop(0), "vendors"), _names(lines.pop(0), "categories")
        # the subscriptions line (2026-12-10) comes after the categories; prompts stored before it have none
        subscriptions = _names(lines.pop(0), "subscriptions") if lines[0].startswith("The user's subscriptions: ") else []
        # the budgets line (2026-12-11) comes after the subscriptions; prompts stored before it have none
        budgets = (_names(lines.pop(0), "budgets this month") if lines[0].startswith("The user's budgets this month: ")
                   else [])  # fmt: skip
        names = UserNames(items, vendors, categories, brands, subscriptions=subscriptions, budgets=budgets)
        if lines.pop(0) != "":
            raise UnreadablePrompt("no blank line after the names")
        history = []
        if lines[0] == "Earlier in this chat:":
            lines.pop(0)
            while lines[0] != "":
                question, reply = lines.pop(0), lines.pop(0)
                if not question.startswith("Question: ") or not reply.startswith("Reply: "):
                    raise UnreadablePrompt(f"not an exchange: {question!r} / {reply!r}")
                history.append(Exchange(question[len("Question: "):], reply[len("Reply: "):]))
            lines.pop(0)
        question = lines.pop(0)
        if not question.startswith("Question: ") or lines != ["Reply:"]:
            raise UnreadablePrompt("the prompt does not end with the question and Reply:")
    except IndexError as exc:
        raise UnreadablePrompt("the prompt ends early") from exc
    return PromptParts(question[len("Question: "):], names, today, tuple(history))


def _names(line: str, label: str) -> list[str]:
    start = f"The user's {label}: "
    if not line.startswith(start):
        raise UnreadablePrompt(f"no {label} line: {line[:60]!r}")
    listed = line[len(start):]
    if listed == "(none yet)":
        return []
    if not (listed.startswith('"') and listed.endswith('"')):
        raise UnreadablePrompt(f"the {label} are not quoted")
    return listed[1:-1].split('", "')


_BRANDS_LINE = re.compile(r"\nThe user's brands: [^\n]*(?=\n)")


def without_batch5_lines(prompt: str) -> str:
    """The prompt as batches 1-4 wrote it: no gender line, no brands line, no new rules, the changed rules as they were."""
    prompt = _BRANDS_LINE.sub("", prompt, count=1)
    for line in GENDER_LINES.values():
        prompt = prompt.replace(f"\n{line}\n", "\n", 1)
    for before, now in reversed(CHANGED_RULES):  # newest first: a newer pair may change an older one's text
        prompt = prompt.replace(now, before, 1)
    return prompt.replace(NEW_RULE, "", 1).replace(PART4_RULES, "", 1).replace(PART4_PERIOD_RULE, "", 1).replace(SHORTCUT_RULES, "", 1).replace(CHAT_GAPS_RULES, "", 1).replace(CHAT_RULE, "", 1).replace(NEW_KINDS_RULES, "", 1)


def rerender(example: dict) -> dict:
    """The example with today's prompt, the user's gender and replies in its form; labels gain "gender"."""
    labels = example["labels"]
    gender = gender_of(labels["user"])
    old_prompt, old_reply = example["messages"][0]["content"], example["messages"][1]["content"]
    parts = read_prompt(old_prompt)
    own = labels.get("spec", "").startswith("ft6-")  # her reviewed chats keep her words in every turn (2026-11-26)
    # The judgement lines and the follow-ups after a not-found question (2026-11-30) keep every letter of every turn,
    # replies included: the fwatirak / fawatirak spread is not applied to them (ft6_judgement.py, ft6_followups.py).
    spread = (lambda reply, question: reply) if labels.get("spec", "").startswith(LETTER_FOR_LETTER) else reply_spellings
    # and their sentences are never put in another gender's form: they are pinned to a user the form is written for
    gendered = (lambda reply, user_gender, question="": reviewed_form(reply, user_gender)) if labels.get(
        "spec", "").startswith(LETTER_FOR_LETTER) else for_gender  # fmt: skip
    history = tuple(Exchange(question_for_gender(late_rulings(e.question) if own else fixed_question(e.question), gender), spread(gendered(advice_reply(fixed_reply(e.reply, parts.names.vendors), e.question), gender, e.question), e.question))
                    for e in parts.history)  # fmt: skip
    # Fine-tune 6's lines are her reviewed wording, spellings spread on purpose ("ma7allet" in both readings): the
    # older spelling spread would undo that (7 of batch 1's ma7allet -> ma7alet), so they keep their words (2026-11-26).
    asked = late_rulings(parts.question) if labels.get("spec", "").startswith("ft6-") else fixed_question(parts.question)
    # The brands are the user's own, from their receipts (user_brands.py), the same for every row of the user.
    names = replace(parts.names, brands=list(brands_of(labels["user"])))
    # A question that names a brand the user has is answered on the brand (brand_filter.py, 2026-11-30): the gold of this
    # turn and the earlier turns' replies get the filter, the questions are untouched.
    replies, brand_gold = fix_turns(labels["user"], parts.names.vendors, [(e.question, e.reply) for e in history],
                                    parts.question, old_reply)  # fmt: skip
    history = tuple(Exchange(e.question, reply, e.shown) for e, reply in zip(history, replies))
    prompt = build_prompt(question_for_gender(asked, gender), names, parts.today, history,
                          gender=gender)  # fmt: skip

    unchanged = build_prompt(parts.question, parts.names, parts.today, parts.history, gender=gender)
    if without_batch5_lines(unchanged) != without_batch5_lines(old_prompt):
        raise UnreadablePrompt(f"rebuilding changed more than the batch-5 lines ({labels.get('spec')})")
    if INSTRUCTIONS not in prompt:
        raise UnreadablePrompt("the new prompt lacks the current instructions")

    rebuilt = copy.deepcopy(example)
    rebuilt["messages"][0]["content"] = prompt
    reply = pharmacy_reply(fixed_reply(brand_gold, parts.names.vendors), parts.question, parts.names.vendors,
                           english=labels.get("language") == "english")  # "the pharmacy" with two: ask which (2026-11-22)
    reply = advice_reply(reply, parts.question)  # answerable + advice with no period: ask the period (2026-11-23)
    rebuilt["messages"][1]["content"] = spread(gendered(reply, gender, parts.question), parts.question)
    if rebuilt["messages"][1]["content"] == "UNSUPPORTED" and labels.get("kind") == "reply":
        rebuilt["labels"]["kind"] = "unsupported"  # how to stop smoking is advice (fixes.advice_reply, 2026-11-26)
    if rebuilt["messages"][1]["content"].startswith("SELECT") and labels.get("kind") in ("clarify", "reply", "unsupported"):
        rebuilt["labels"]["kind"] = "sql"  # a gold that became a query: month by month, answerable + advice (2026-11-27)
    if rebuilt["messages"][1]["content"].startswith("CLARIFY") and labels.get("kind") == "sql":
        rebuilt["labels"]["kind"] = "clarify"  # "the pharmacy" with two: the query became a question back (pre-mortem, 2026-11-30)
    rebuilt["labels"]["gender"] = gender.value
    return rebuilt


def with_brands(row: dict) -> dict:
    """A stored second-attempt row (ft6_repairs: the SQL prompt, the wrong reply and the app's message) with the
    brands line and the brand rule of today's prompt, since its prompt was written before them (2026-11-30). A row
    that has no SQL prompt (an answer repair), or has the line already, is returned as it is."""
    prompt = row["messages"][0]["content"]
    lines = prompt.split("\n")
    at = next((i for i, line in enumerate(lines) if line.startswith("The user's items: ")), None)
    if at is None or lines[at + 1].startswith("The user's brands: "):
        return row
    before, now = CHANGED_RULES[-1]
    if before not in prompt:
        raise UnreadablePrompt(f"a repair row without the brand rule ({row['labels'].get('spec')})")
    lines.insert(at + 1, "The user's brands: " + _quoted(brands_of(row["labels"]["user"])))
    rebuilt = copy.deepcopy(row)
    rebuilt["messages"][0]["content"] = "\n".join(lines).replace(before, now, 1)
    return rebuilt
