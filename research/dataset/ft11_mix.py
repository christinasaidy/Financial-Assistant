"""The fine-tune 11 mix (the last repair batch, 2026-12-08): ft10's mix (ft10_mix.build, with every fix she ruled on) plus

- data/ft11: the query chats (ft11_chats --replay), the talk chats (ft11_talk --replay) and the answers
  (ft11_answers --build), all as she reviewed them;
- the 19 "why so much" answers rewritten with the count (why_counts): her approved answers replace the old lines, on
  the prompt the app writes now (the new query's "times" column);
- the answers whose prompt changes with E1's period totals (answer_totals.rerender, 2026-12-08): the new
  "Column totals:" line, and her approved rewrites (raw/ft11/period_redrafts.json, "final") where the old answer added
  the two periods together; the one she dropped is left out.

Every answer line that changes here must still pass the app's number check against its own prompt, or nothing is
written.

    python -m research.dataset.ft11_mix             # -> data/mix11_plain
    python -m research.dataset.ft11_mix --results   # data/mix11_plain -> data/mix11 (needs the database)
"""

import argparse
import json
import re
import sys
from functools import cache
from pathlib import Path

from research.dataset import arabizi_fixes, audit_sql_fixes
from research.dataset import ft9_mix as m9
from research.dataset import ft10_mix as m10
from research.dataset.mix import DATA_DIR

SOURCES = {**m10.SOURCES, "ft11": ("chats", "talk", "answers", "rules")}  # rules: the thin-rule batch (ft11_rules)
PLAIN_DIR = DATA_DIR / "mix11_plain"
OUT_DIR = DATA_DIR / "mix11"
SEED = "fyp-dataset/mix-ft11"
RAW = Path(__file__).parent / "raw" / "ft11"
WHY_INPUTS = RAW / "why_inputs.json"
WHY_ANSWERS = RAW / "why_answers.json"
PERIOD_REDRAFTS = RAW / "period_redrafts.json"
KEPT_PERIOD_ANSWERS = RAW / "kept_period_answers.json"


class MixError(Exception):
    pass


@cache
def why_lines() -> dict[str, dict]:
    """spec -> the app's prompt now and her approved answer."""
    written = json.loads(WHY_ANSWERS.read_text(encoding="utf-8"))
    return {x["spec"]: {**x, "answer": written[x["spec"]]}
            for x in json.loads(WHY_INPUTS.read_text(encoding="utf-8"))}  # fmt: skip


@cache
def period_finals() -> dict[tuple[str, str, str], dict]:
    """(split, spec, the old answer) -> her decision: "final" (and "final_gender"), or no "final" (dropped)."""
    out = {}
    for x in json.loads(PERIOD_REDRAFTS.read_text(encoding="utf-8")):
        key = (x["split"], x["spec"], x["answer"])
        if key in out and out[key].get("final") != x.get("final"):
            raise MixError(f"two decisions for one line: {key[:2]}")
        out[key] = x
    return out


def _with(row: dict, prompt: str, answer: str, **labels) -> dict:
    return {"messages": [{**row["messages"][0], "content": prompt}, *row["messages"][1:-1],
                         {**row["messages"][-1], "content": answer}],
            "labels": {**row["labels"], **labels}}  # fmt: skip


def with_gender(prompt: str, gender: str) -> str:
    from app.domain.assistant.prompt import GENDER_LINES, Gender  # noqa: PLC0415

    lines = set(GENDER_LINES.values())
    out = [GENDER_LINES[Gender(gender)] if line in lines else line for line in prompt.split("\n")]
    if out == prompt.split("\n") and GENDER_LINES[Gender(gender)] not in out:
        raise MixError("no gender line to change")
    return "\n".join(out)


def number_problem(prompt: str, answer: str) -> str | None:
    """The app's own check (answer.check_numbers) with what the app allows (assistant_service): the numbers of the
    result, its totals, today, the question and the period, and the number of rows. The prompt does not hold the SQL,
    so a number only the query states (a LIMIT) counts only as the row count; the numbers in its column names come
    from the query too ("average_price_per_100_usd": the app allows the 100 of "* 100" in the SQL)."""
    from decimal import Decimal  # noqa: PLC0415

    from app.domain.assistant.answer import check_numbers, numbers_in  # noqa: PLC0415
    from app.domain.assistant.errors import UnusableReply  # noqa: PLC0415

    given = prompt[prompt.index("\nToday: "):] if "\nToday: " in prompt else prompt
    rows = sum(line.startswith("Row: ") for line in prompt.split("\n"))
    columns = re.search(r"^Result columns: (.*)$", prompt, re.M)
    named = numbers_in(columns.group(1).replace("_", " ")) if columns else []
    try:
        check_numbers(answer.removeprefix("ANSWER: "), [*numbers_in(given), *named, Decimal(rows)], "the prompt")
    except UnusableReply as exc:
        return str(exc)
    return None


# Her option A (2026-12-08): the one rule the app's query prompt changed since the stored lines were written. Retry
# lines (the app's note after the question) cannot be rebuilt from parts, so the rule is swapped and the whole fixed
# part is then checked against the app's own.
OLD_RULE = "- Compute every difference, percentage or average in the query itself.\n"
NEW_RULE = ("- Compute every difference, percentage or average in the query itself. Two months, weeks or years compared "
            "can be\n  one row per period instead: the app gives each period's total and the difference.\n")
# Her decision of 2026-12-10: prices set side by side are compared in USD, so lira and dollar prices compare.
OLD_PRICE_RULE = ("  both without a size) and the same currency; also return how many purchases each figure is based on.\n")
NEW_PRICE_RULE = ("  both without a size), in USD (line_total_usd / quantity, so lira and dollar prices compare); also return how many\n"
                  "  purchases each figure is based on.\n")
# Every change to the app's query rules since the stored lines were written, oldest first.
RULE_CHANGES = ((OLD_RULE, NEW_RULE), (OLD_PRICE_RULE, NEW_PRICE_RULE))


# Her call of 2026-12-08: ft11 trains on the short prompt (research/evaluation/short_prompt.py); the thin rules it
# leaves out are taught by examples (ft11_rules). She approved the before -> after of r-x10 (reports/short_prompt_before_after.md).
SHORT_PROMPT = True


def _fixed_part_now() -> str:
    from datetime import date  # noqa: PLC0415

    from app.domain.assistant.prompt import Gender, UserNames, build_prompt  # noqa: PLC0415

    prompt = build_prompt("q", UserNames(items=(), vendors=(), categories=()), date(2026, 12, 8), (), gender=Gender.WOMAN)
    return prompt[:prompt.index("\nToday: ") + 1]


@cache
def fixed_part() -> str:
    """The query prompt's rules as the app writes them today: everything before "Today:"."""
    return _fixed_part_now()


@cache
def short_fixed_part() -> str:
    """The same part as build_prompt writes it with the short instructions (the prompt the pod test of 12-08 used)."""
    from research.evaluation.short_prompt import short_instructions  # noqa: PLC0415

    with short_instructions():
        return _fixed_part_now()


def short_prompt(prompt: str) -> str:
    """A query-step prompt with the app's rules of today, rewritten with the short rules; the date, names, history
    and question after them stay as they are."""
    if not prompt.startswith(fixed_part()):
        raise MixError("its rules are not the app's")
    return short_fixed_part() + prompt[len(fixed_part()):]


# The app lists the user's subscriptions after their categories (2026-12-10: her Claude Max, entered by hand with no
# receipt, was never in the prompt). The research users' subscriptions are exactly the subscription shops they paid
# (budgets_subs.plan), so a prompt stored before the line takes them from its own vendor list.
_NAME_LINE = r"^The user's {}: (.*)$"


def with_subscriptions(prompt: str) -> str:
    """A stored query-step prompt with its user's subscriptions line, as the app writes it now. A line already there
    stays, unless it says "(none yet)" for a user who paid a subscription shop (a builder that did not pass them)."""
    from app.domain.assistant.prompt import UserNames, _quoted  # noqa: PLC0415

    from research.dataset.budgets_subs import SUBSCRIPTION_SHOPS  # noqa: PLC0415

    vendors = re.search(_NAME_LINE.format("vendors"), prompt, re.M)
    categories = re.search(_NAME_LINE.format("categories"), prompt, re.M)
    if vendors is None or categories is None:
        raise MixError("it has no vendors or categories line")
    paid = sorted((name for name in re.findall(r'"([^"]*)"', vendors.group(1)) if name in SUBSCRIPTION_SHOPS),
                  key=str.lower)  # fmt: skip
    line = "The user's subscriptions: " + _quoted(UserNames((), (), (), (), paid).subscriptions)
    there = re.search(_NAME_LINE.format("subscriptions"), prompt, re.M)
    if there is None:
        return prompt[:categories.end()] + "\n" + line + prompt[categories.end():]
    if there.group(1) == "(none yet)" and paid:
        return prompt[:there.start()] + line + prompt[there.end():]
    return prompt


# The app lists the categories with a budget this month after the subscriptions (2026-12-11, her yes: a spending
# question on a budgeted category this month gets the budget answer). A research user's budgets are known from their
# number (budgets_subs.budget_categories: a budget from four months before their today, so this month has it), so the
# line is written from there whatever a stored prompt says: prompts stored before the line have none, and the builders
# that rebuild a prompt from stored names write "(none yet)".
def with_budgets(prompt: str, user: int) -> str:
    """A stored query-step prompt with its user's budgets line, as the app writes it now."""
    from app.domain.assistant.prompt import _quoted  # noqa: PLC0415

    from research.dataset.budgets_subs import budget_categories  # noqa: PLC0415

    line = "The user's budgets this month: " + _quoted(sorted(budget_categories(user), key=str.lower))
    there = re.search(_NAME_LINE.format("budgets this month"), prompt, re.M)
    if there is not None:
        return prompt[:there.start()] + line + prompt[there.end():]
    subscriptions = re.search(_NAME_LINE.format("subscriptions"), prompt, re.M)
    if subscriptions is None:
        raise MixError("it has no subscriptions line")
    return prompt[:subscriptions.end()] + "\n" + line + prompt[subscriptions.end():]


def current_prompt(prompt: str, user: int) -> str:
    """A stored query-step prompt with the app's rules of today, and its user's subscriptions and budgets. Raises if
    its rules are not the app's after that."""
    new = prompt
    for old, now in RULE_CHANGES:
        new = new.replace(old, now, 1) if old in new and now not in new else new
    if not new.startswith(fixed_part()):
        raise MixError("its rules are not the app's")
    return with_budgets(with_subscriptions(new), user)


def finish(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    rows, renewed = _renewed(rows)
    rows, decided = _decided(rows, split)
    rows, used, sql_fixes = audit_sql_fixes.fixed(rows)
    SQL_FIXES_USED.update(used)
    rows, report = _answers_finished(rows, split)
    rows, used, language = arabizi_fixes.fixed(rows)  # last: the fixes above find their lines by the old question
    LANGUAGE_FIXES_USED.update(used)
    rows, kept = kept_period_answers(rows, split)  # after the language fixes: keyed by the final wording
    rows, usd = in_dollars_answers(rows, split)  # last: keyed by the line as everything above leaves it
    rows, budget = budget_answers(rows, split)
    return rows, {"query prompts renewed": renewed, "her decisions of 2026-12-09": decided,
                  "the audit's SQL fixes": sql_fixes, **report, "the audit's language fixes": language,
                  "kept period: her answers": kept, "comparison answers in dollars": usd,
                  "spending answers now on the budget": budget}


def in_dollars_answers(rows: list[dict], split: str) -> tuple[list[dict], int]:
    """Her decision of 2026-12-10: prices set side by side are compared in USD. An answer line whose comparison rows
    were split by currency takes the rows the app gives today (usd_answers), with its answer as it was when that still
    holds and redrafted once she has reviewed it; one that matches no line stops the build."""
    from research.dataset import usd_answers  # noqa: PLC0415

    return _replaced_answers(rows, split, usd_answers.replacements(), "comparison answers in dollars",
                             prices_in_dollars=True)  # fmt: skip


def budget_answers(rows: list[dict], split: str) -> tuple[list[dict], int]:
    """Her yes of 2026-12-11: a category's spending this month reads its budget when it has one. An answer line on
    that category's spending rows takes the budget rows the app gives today, with its redrafted answer once she has
    reviewed it (research/dataset/budget_answers)."""
    from research.dataset import budget_answers as b  # noqa: PLC0415

    return _replaced_answers(rows, split, b.replacements(), "spending answers now on the budget", on_budget=True)


def _replaced_answers(rows: list[dict], split: str, finals: dict, what: str, **label) -> tuple[list[dict], int]:
    from research.dataset import usd_answers  # noqa: PLC0415

    used, out = set(), []
    for row in rows:
        prompt, answer = row["messages"][0]["content"], row["messages"][-1]["content"]
        if not usd_answers.is_query_step(prompt):
            question = _LAST_QUESTION.search(prompt)
            key = (split, row["labels"].get("spec"), question and question.group(1), answer)
            if key in finals:
                new_prompt, new_answer = finals[key]
                if problem := number_problem(new_prompt, new_answer):
                    raise MixError(f"{key[1]}: {problem}")
                row = _with(row, new_prompt, new_answer, **label)
                used.add(key)
        out.append(row)
    if lost := [key[1:3] for key in finals if key[0] == split and key not in used]:
        raise MixError(f"{split}: {what} that match no line: {lost}")
    return out, len(used)


_LAST_QUESTION = re.compile(r"\nQuestion: (.*)")


@cache
def kept_period_finals() -> dict[tuple[str, str, str, str], str]:
    """(split, spec, final question, old answer) -> her approved answer."""
    out = {}
    for x in json.loads(KEPT_PERIOD_ANSWERS.read_text(encoding="utf-8")):
        key = (x["split"], x["spec"], x["question"], x["answer"])
        if key in out:
            raise MixError(f"two answers for one line: {key[:3]}")
        out[key] = x["final"]
    return out


def kept_period_answers(rows: list[dict], split: str) -> tuple[list[dict], int]:
    """Her decision of 2026-12-09: a follow-up that keeps the period of the question before it (audit_sql_fixes.
    kept_period) is answered with that period said, so the user knows which period the number covers. Her approved
    answers (reports/ft11_kept_period_answers_review.md) replace the old ones; one that matches no line stops the build."""
    finals, used, out = kept_period_finals(), set(), []
    for row in rows:
        prompt, answer = row["messages"][0]["content"], row["messages"][-1]["content"]
        prefix = "ANSWER: " if answer.startswith("ANSWER: ") else ""
        question = _LAST_QUESTION.search(prompt)
        key = (split, str(row["labels"].get("spec")), question and question.group(1), answer.removeprefix(prefix).strip())
        if key in finals:
            if problem := number_problem(prompt, finals[key]):
                raise MixError(f"{key[1]}: {problem}")
            row = _with(row, prompt, prefix + finals[key], kept_period_said=True)
            used.add(key)
        out.append(row)
    if lost := [key[1:3] for key in finals if key[0] == split and key not in used]:
        raise MixError(f"{split}: her kept-period answers that match no line: {lost}")
    return out, len(used)


# Her decisions of 2026-12-09 on the full audit (reports/full_audit/PROPOSED_CORRECTIONS.md), applied to the lines the
# audit's sweeps found (every final question of the mix, swept on its SQL shape, then read one by one):
# - D1 "aktar shi / what did I spend most on" → the top category only, Tax left out; "which place did I go to most"
#   (singular) → the top one. An advice request keeps the breakdown (her ruling of 2026-11-26), so t05598 "3tine
#   nasi7a" and t18982 "how can I cut back" are not here; nor are questions that name a number or list categories.
# - D2 "how many <items>" → SUM(quantity); the pieces inside a pack only when the question asks for them.
# - D5 a named service (Netflix, Spotify, Anghami, Shahid) → that vendor as well as its item; a user with no receipt
#   from it gets the approved question back with the service they do have.
TAX = "category <> 'Tax, discounts & rounding'"
_PERIOD = re.compile(r" WHERE (.*?) GROUP BY ")
_SELECT = re.compile(r"^SELECT .*? FROM purchases ")


def top_category(sql: str) -> str:
    where = _PERIOD.search(sql)
    conditions = [] if where is None else [c for c in where.group(1).split(" AND ") if c != TAX]
    period = " AND ".join(conditions)
    return (f"SELECT category, SUM(amount_usd) AS total_spent_usd FROM category_spending WHERE {TAX}"
            f"{' AND ' + period if period else ''} GROUP BY category ORDER BY total_spent_usd DESC LIMIT 1")  # fmt: skip


def top_one(sql: str) -> str:
    if not sql.endswith("ORDER BY visits DESC"):
        raise MixError(f"not a visits ranking: {sql[-60:]}")
    return sql + " LIMIT 1"


def sum_quantity(sql: str) -> str:
    if not _SELECT.match(sql):
        raise MixError(f"not a purchases count: {sql[:60]}")
    return _SELECT.sub("SELECT SUM(quantity) AS quantity_bought FROM purchases ", sql, count=1)


def with_vendor(vendor: str):
    def fix(sql: str) -> str:
        found = re.search(r"item_name = '[^']+'", sql)
        if found is None:
            raise MixError(f"no item to add {vendor} to: {sql[:60]}")
        return sql[:found.end()] + f" AND vendor = '{vendor}'" + sql[found.end():]
    return fix


def ask_back(text: str):
    return lambda sql: text


_D1 = {("b5-talk-t-109", "aabele 2a3ref wain 3am esrof aktar shi hal jem3a"), ("ft6-cd-m27", "3am jareb to save shwe, 2ele 3a shu sarafet aktar shi hal shaher"),
       ("ft6-cd-n3_2", "tar el ma3ash abel ma yekhlas el shaher, 3a shu sarafet aktar shi hal shaher?"),
       ("her-A-S7k", "aa shu defe3 aktar shi last week"), ("b5-talk-t-178", "Never mind. What did I spend on the most this week?"),
       ("ft6-cd-jn3", "akhadet arar eno sir dob mn ma3ashe kel shaher, 3a shu sarafet aktar shi hal shaher?"),
       ("ft6-cd-w10", "sar wa2et n2asim ma3ashe, 2ele 3a shu sarafet aktar shi hal shaher"), ("ft6-cd-xw26", "3a shu sarafna aktar shi hal shaher?"),
       ("ft6-cd-m27c", "Im trying to save aktar, 2ele 3a shu sarafet aktar shi hal shaher"),
       ("b5-talk-t-115", "3abele 2a3ref 3a shu sarafet aktar shi el shaher li mara2"),
       ("ft6-cd-jn8", "7a balesh khafif masroufe, 3a shu sarafet aktar shi hal jem3a?"),
       ("ft6-cd-h6", "bas eno kif sarafet hal2ad hal shaher? farjine 3a shu sarafet aktar shi"),
       ("ft6-cd-n3_5", "I feel like I'm always broke. Where did most of my money go last month?"),
       ("ft6-cd-m27b", "aam hawil to save aktar, 2ele 3a shu sarafet aktar shi hal shaher"),
       ("ft6-cd-o13", "Li2an badi wafir, 2ele 3a shu sarafet aktar shi hal shaher"),
       ("b5-talk-v-208", "leh ana dayman mfalles? hal shaher 3a shu ra7 aktar shi masroufe?"),
       ("ft6-cd-n6_1", "badi wafir hal shaher, 2ele 3a shu sarafet aktar shi el shaher el madi"),
       ("b3-34-13", "3a shu sarafet aktar shi bi ekher khamse shhour? 😭")}  # fmt: skip
_D1_PLACES = {("ft7-wft7w-vs01", "Which place did I go to the most this month?"),
              ("ft7-wft7w-vs05", "Which place did I go to the most this month?")}
_D2 = {("18-1", "Total toilet paper bought last six months"), ("19-22", "7seble kam 3ala2at jebt hal sene"),
       ("19-22", "How many hangers did I buy this year"), ("19-22", "jame3le 3adad el hangers li shtarayton hal sene"),
       ("19-22", "total hangers purchased this year"), ("19-22", "Kam hangers shtarayt hal sene"),
       ("b2-1-7", "akyes zebbele li jebton ekher 3 shhour, kam kis bel majmou3?"),
       ("b2-2-4", "kam kebbeye shtarayt mbere7 bel majmou3?")}  # fmt: skip
_D5 = {("b2-1-21", "hal jemaa 3eddele eshtiraket Netflix li dafa3et 7a2on"): with_vendor("Netflix"),
       ("b2-1-21", "badi 3adad eshtiraket Netflix li dafa3et 7a2on hal osbou3, mish kam mara dafa3et"): with_vendor("Netflix"),
       ("b2-1-21", "kam eshtirak Netflix dafa3et 7a2on hal jem3a bel majmou3?"): with_vendor("Netflix"),
       ("26-7", "Count the total units of anghami I bought yesterday."): with_vendor("Anghami"),
       ("k-t-49", "2arenle aday dafa3et 3a Netflix hal shaher 3an ekher shaher"): with_vendor("Netflix"),
       ("b2-30-17", "Bi oct, shu moyenne li dafa3to 3a spotify ma3 arkhas w aghla marra?"): with_vendor("Spotify"),
       ("28-5", "Show me the total for my shahid subscription in september"): with_vendor("Shahid"),
       # users 20 and 30 have no receipt from the service they name (20 has Netflix; 30 has Spotify and Shahid)
       ("20-1", "Count how many times I bought a shahid sub during the summer."):
           ask_back("CLARIFY: I couldn't find any receipts from Shahid. Did you mean Netflix?"),
       ("b2-30-17", "bi teshreen awal, el anghami aday kn ykalefne 3adatan?"):
           ask_back("CLARIFY: ma la2ayt fatoura bi Anghami, 2asdak Spotify?")}  # fmt: skip
LANGUAGE_FIXES_USED: set = set()  # the audit's language fixes (arabizi_fixes.FIXES) that found their line
SQL_FIXES_USED: set = set()  # the audit's SQL fixes (audit_sql_fixes.FIXES) that found their line, over both splits
DECIDED_USED: set = set()  # filled by _decided over both splits; build() checks every decision found its line
DECIDED = {**{key: top_category for key in _D1}, **{key: top_one for key in _D1_PLACES},
           **{key: sum_quantity for key in _D2}, **_D5}


def _final_question(prompt: str) -> str:
    return prompt.rsplit("\nQuestion: ", 1)[-1].removesuffix("\nReply:").strip()


def _decided(rows: list[dict], split: str) -> tuple[list[dict], int]:
    out, used = [], set()
    for row in rows:
        gold = row["messages"][-1]["content"]
        key = (str(row["labels"].get("spec")), _final_question(row["messages"][0]["content"]))
        fix = DECIDED.get(key)
        if fix is None or not gold.startswith(("SELECT", "WITH")):
            out.append(row)
            continue
        new = fix(gold)
        used.add(key)
        DECIDED_USED.add(key)
        labels = {**row["labels"], "decided_2026_12_09": True}
        if new.startswith("CLARIFY"):
            labels["kind"] = "clarify"
        out.append({"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}], "labels": labels})
    return out, len(used)



def _renewed(rows: list[dict]) -> tuple[list[dict], int]:
    out, renewed, unreadable = [], 0, []
    for row in rows:
        prompt = row["messages"][0]["content"]
        if prompt.startswith("You answer questions"):
            try:
                new = current_prompt(prompt, row["labels"]["user"])
                new = short_prompt(new) if SHORT_PROMPT else new
            except MixError as exc:
                unreadable.append(f"{row['labels'].get('spec')}: {exc}")
                continue
            if new != prompt:
                renewed += 1
                row = {**row, "messages": [{**row["messages"][0], "content": new}, *row["messages"][1:]]}
        out.append(row)
    if unreadable:
        raise MixError(f"{len(unreadable)} query prompts cannot be rebuilt: " + "; ".join(unreadable[:5]))
    return out, renewed


def _answers_finished(rows: list[dict], split: str) -> tuple[list[dict], dict]:
    from research.dataset.answer_periods import is_answer  # noqa: PLC0415
    from research.dataset.answer_totals import rerender, without_totals_that_do_not_add_up  # noqa: PLC0415

    why, finals = why_lines(), period_finals()
    out, problems, used_why, used_final = [], [], [], set()
    rerendered = dropped = totals_cut = 0
    for row in rows:
        spec = str(row["labels"].get("spec"))
        if not is_answer(row):
            out.append(row)
            continue
        prompt, answer = row["messages"][0]["content"], row["messages"][-1]["content"]
        if spec in why:
            x = why[spec]
            if x["split"] != split:
                raise MixError(f"{spec}: in {split}, its rewrite is for {x['split']}")
            prefix = "ANSWER: " if answer.startswith("ANSWER: ") else ""
            row = _with(row, x["prompt"], prefix + x["answer"], why_rewritten=True, gender=x["gender"])
            used_why.append(spec)
        else:
            # ft11's answers were recorded from the app after E1 (its own totals, from the exact values): only the
            # older prompts are re-rendered
            new = prompt if row["labels"].get("app_prompt") else rerender(prompt)
            if new != prompt:
                rerendered += 1
                decision = finals.get((split, spec, answer))
                if decision is not None:
                    used_final.add((split, spec, answer))
                    if "final" not in decision:
                        dropped += 1
                        continue
                    answer = decision["final"]
                    if decision.get("final_gender"):
                        new = with_gender(new, decision["final_gender"])
                row = _with(row, new, answer, period_totals=True,
                            **({"gender": decision["final_gender"]} if decision and decision.get("final_gender") else {}))
        if (cut := without_totals_that_do_not_add_up(row["messages"][0]["content"])) != row["messages"][0]["content"]:
            row = _with(row, cut, row["messages"][-1]["content"], totals_cut=True)
            totals_cut += 1
        if (row["labels"].get("why_rewritten") or row["labels"].get("period_totals")
                or row["labels"].get("totals_cut")) and \
                (problem := number_problem(row["messages"][0]["content"], row["messages"][-1]["content"])):
            problems.append(f"{spec}: {problem}")
        out.append(row)
    expected_why = sorted(s for s, x in why.items() if x["split"] == split)
    if sorted(used_why) != expected_why:
        raise MixError(f"{split}: why rewrites found {len(used_why)} lines for {len(expected_why)} "
                       f"(missing {sorted(set(expected_why) - set(used_why))}, twice "
                       f"{sorted({s for s in used_why if used_why.count(s) > 1})})")  # fmt: skip
    unused = [key for key in finals if key[0] == split and key not in used_final]
    # a drop can find its line gone already: her ruling on #29 is also an audit drop of its question (ft10_mix)
    if lost := [key[1] for key in unused if "final" in finals[key]]:
        raise MixError(f"{split}: her period rewrites that match no line: {lost}")
    if problems:
        raise MixError(f"{split}: numbers not in the prompt: " + "; ".join(problems[:10]))
    return out, {"why so much: her rewrites": len(used_why), "period totals re-rendered": rerendered,
                 "period totals: her rewrites": len(used_final) - dropped,
                 "period totals: dropped by her": dropped + len(unused),
                 "totals that do not add up, taken out": totals_cut}


def build(out_dir: Path = PLAIN_DIR, sources: dict | None = None, then=None) -> dict:
    """The mix with every fix; a later mix (ft12_mix) passes its own sources, finished the same way. `then`
    (rows, split) -> (rows, report) runs after this finish (ft13_mix: her before -> after edits)."""
    DECIDED_USED.clear()
    SQL_FIXES_USED.clear()
    LANGUAGE_FIXES_USED.clear()

    def finish_all(rows: list[dict], split: str) -> tuple[list[dict], dict]:
        rows, report = finish(rows, split)
        if then is None:
            return rows, report
        rows, more = then(rows, split)
        return rows, {**report, **more}

    report = m10.build(out_dir=out_dir, sources=SOURCES if sources is None else sources, seed=SEED, finish=finish_all)
    if lost := sorted(set(DECIDED) - DECIDED_USED):
        raise MixError(f"her decisions of 2026-12-09 that match no line: {lost}")
    if lost := sorted(set(audit_sql_fixes.FIXES) - SQL_FIXES_USED):
        raise MixError(f"the audit's SQL fixes that no longer apply: {lost}")
    if lost := sorted((set(arabizi_fixes.FIXES) | set(arabizi_fixes.TARGETS) | arabizi_fixes.ANSWER_KEYS)
                      - LANGUAGE_FIXES_USED, key=str):
        raise MixError(f"the audit's language fixes that match no line: {lost}")
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", action="store_true")
    parser.add_argument("--out", type=Path, default=None, help="write the plain mix here instead (a scratch build)")
    args = parser.parse_args(argv)
    try:
        report = m10.with_results(PLAIN_DIR, OUT_DIR) if args.results else build(args.out or PLAIN_DIR)
    except (m9.LeakError, MixError) as exc:
        print("REFUSED:", *str(exc).split("; "), sep="\n  ")
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
