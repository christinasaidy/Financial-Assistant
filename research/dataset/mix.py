"""The training mix and its coverage check (approved by the user on 2026-11-15).

    python -m research.dataset.mix          # builds data/mix/{train,validation}.jsonl, or refuses with what is missing

The batch-2 mix kept only batch 1's English, so batch 1's Arabizi (and its "li ata3", "sarle", "bel miyye", "bala ma"
and most clarifying questions) never reached training. Now every batch is taken whole, and the mix is refused unless
the Arabizi and mixed questions of the training split meet the approved thresholds:

- CLARIFY + UNSUPPORTED are at least 15% of them;
- each approved expression appears at least 20 times;
- totals, shop totals, top shop and receipt counts each have at least 5 for this month, last month and yesterday;
- at least 40% of the per-100 g/ml shop comparisons do not say "100" (batch 2: all 75 did, a wording shortcut).

Since batch 5 (2026-11-18) every line is first rebuilt with today's prompt (research/dataset/rerender.py): the user's
gender, the new chat rule, and the assistant's replies in the form for that gender. A reply with no approved forms or
a prompt that cannot be read back refuses the whole mix. Then earlier exchanges are put in front of some questions
(research/dataset/history.py), and the mix is refused unless 65-75% of the chats ignore their history.

Since 2026-11-20 the mix also holds batch 5's answer sentences, as written (their prompt is the answer prompt: never
rebuilt, no history, not counted among the questions), and part 5's everyday words, which must keep at least 20
day-before-yesterday questions (abel/abl/2abel/awalt mbereh) and 15 matra7 ones.
Part 2's small talk (batch5/smalltalk_*.jsonl) replaces the stored small-talk examples (R1-R5): each rebuilt with a
reply of its kind, plus the new small-talk questions.
"""

import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

from app.domain.assistant.prompt import build_prompt

from research.dataset.copies import capped
from research.dataset.ft6_answers import contradicts_every_row
from research.dataset.audit_fixes import dropped_copies, excluded, retargeted
from research.dataset.fixes import LETTER_FOR_LETTER, answer_place_words, capitalised, fixed_question, history_problem, spelled, wrong_gold
from research.dataset.shop_names import Swapper
from research.dataset.genders import UnformedReply
from research.dataset.history import HistoryError, add_history, history_report
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender, with_brands
from research.dataset.users import gender_of

DATA_DIR = Path(__file__).parent / "data"
SPLITS = ("train", "validation")
SOURCES = ("{split}.jsonl", "batch2/{split}.jsonl", "batch2/extras_{split}.jsonl", "batch3/{split}.jsonl",
           "batch4/{split}.jsonl", "batch5/{split}.jsonl",  # batch 5's chats since 2026-11-19
           "batch5/words_{split}.jsonl",  # batch 5 part 5's everyday words (2026-11-20)
           "batch5/smalltalk_{split}.jsonl",  # batch 5 part 2's small talk (2026-11-20)
           "batch5/deciding_{split}.jsonl",  # batch 5 part 3's refusals, questions back and contrasts (2026-11-20)
           "batch5/corrections_{split}.jsonl",  # "not what I meant" + what they meant (2026-11-22)
           "batch5/kinds_{split}.jsonl", "batch5/kinds_chats_{split}.jsonl",  # part 4's new query kinds (2026-11-22)
           "batch5/kinds_more_{split}.jsonl",  # part 4: her added lines and the end of the month (2026-11-22)
           "batch5/months_{split}.jsonl",  # named months that already passed this year (2026-11-22)
           "batch5/shortcuts_{split}.jsonl",  # ekher marra / 3adatan with other meanings than a price (2026-11-22)
           "batch5/until_now_{split}.jsonl",  # her "la hadit hala2" (2026-11-22)
           "batch5/pharmacies_{split}.jsonl",  # "the pharmacy" when the user has two (2026-11-22)
           "batch5/chat_turns_{split}.jsonl",  # all spending after a filter, after a correction, refused (2026-11-23)
           "batch5/lira_{split}.jsonl",  # amounts in lira, and the receipts paid in lira (2026-11-23)
           "batch5/reask_{split}.jsonl",  # the thin new kinds asked again by other users (2026-11-23)
           "ft6/words_{split}.jsonl",  # fine-tune 6 batch 1: words with two meanings, thin words, requests (2026-11-26)
           "ft6/chats_{split}.jsonl",  # fine-tune 6 batch 3: conversations from her chat, her review (2026-11-26)
           "ft6/requests_{split}.jsonl",  # fine-tune 6 batch 2: receipt requests, two questions, prices at one shop
           "ft6/visits_{split}.jsonl",  # fine-tune 6 batch 4: visits by day (her review, 2026-11-26)
           "ft6/talk_{split}.jsonl",  # fine-tune 6: small-talk chains, reactions, replies with no gender (2026-11-26)
           "ft6/ra2em_{split}.jsonl",  # ft6 batch 5: "hayda el ra2em" follow-ups, receipt counts, tax / discount lines (2026-11-27)
           "ft6/chats2_{split}.jsonl",  # ft6 batch 6: "ma fhemet" after a question back, English refused follow-ups (2026-11-27)
           "ft6/kinds_{split}.jsonl",  # fine-tune 6: kinds of product (her review, 2026-11-27)
           "ft6/cards_{split}.jsonl",  # fine-tune 6: the cards, their chats and the openers (her reviews, 2026-11-28)
           "ft6/judgement_{split}.jsonl",  # fine-tune 6: not-in-the-list items, brands, too generic, contrasts, hal2ad (her review, 2026-11-30)
           "ft6/followups_{split}.jsonl",  # fine-tune 6: follow-ups after a not-found question (her review, 2026-11-30)
           "batch5/how_often_{split}.jsonl",  # "how often do I buy X": per month, the last 3 complete months (2026-11-23)
           "batch5/texting_{split}.jsonl",  # approved questions typed as people text: lower case, u / pls / 2day, typos (2026-11-23)
           "batch5/new_kinds_{split}.jsonl",  # the 15 missing question kinds, her review (2026-11-23)
           "batch5/new_kinds_unknown_{split}.jsonl",  # the new kinds' shop questions asked by users without that shop (2026-11-23)
           "batch5/chat_gaps_{split}.jsonl",  # after a comparison, the other shop, back to an older question, that place (2026-11-23)
           "batch5/named_years_{split}.jsonl",  # a named year: bi 2025, senet 2025, mn 2025 (2026-11-23)
           "batch5/talk_{split}.jsonl",  # money talk and detours in a chat (2026-11-24)
           "batch5/acks_{split}.jsonl",  # thanks after a real answer (pre-flight check, 2026-11-24)
           "batch5/no_period_{split}.jsonl",  # no time named, so all receipts (pre-flight check, 2026-11-24)
           "batch5/short_lists_{split}.jsonl",  # new users with a few items and shops (pre-flight check, 2026-11-24)
           "batch5/rare_{split}.jsonl",  # rare behaviours topped up on other users (pre-flight check, 2026-11-24)
           "batch5/followups_{split}.jsonl",  # long follow-ups and short new questions in a chat (2026-11-24)
           "batch5/app_questions_{split}.jsonl")  # how-to (refused), receipt lists, "more than $X?" (2026-11-24)
# Part 2 rebuilds every stored small-talk example (R1-R5) with a reply of its kind, so the stored ones are left out.
SMALLTALK_SOURCE = "batch5/smalltalk_{split}.jsonl"
# New small-talk lines that come after a real answer: kept, like part 2's own, though their templates are R1-R5.
NEW_SMALLTALK_SOURCES = frozenset({SMALLTALK_SOURCE, "batch5/acks_{split}.jsonl"})
SMALLTALK_TEMPLATES = frozenset({"R1", "R2", "R3", "R4", "R5"})
# The answer step's examples (batch 5 part 2, 2026-11-20): their prompt is the answer prompt, already as the app
# builds it, so they are not rebuilt, get no earlier exchanges and are not counted among the questions.
ANSWER_SOURCES = ("batch5/answers_{split}.jsonl", "batch5/new_kinds_answers_{split}.jsonl",  # the new kinds' answers
                  "batch5/chat_answers_{split}.jsonl",  # answers that see the chat's earlier questions (2026-11-23)
                  "batch5/chat_answers2_{split}.jsonl",  # unrelated earlier questions, long and cut-off lists (2026-11-24)
                  "ft6/answers_{split}.jsonl",  # ft6: every row named for 6-29 rows, two-part, follow-ups (2026-11-26)
                  "ft6/cards_answers_{split}.jsonl")  # the answers of the last cards' new kinds (2026-11-29)
REPAIR_SOURCES = ("ft6/repairs_{split}.jsonl",)  # second attempts after a check sent the reply back (2026-11-27)
_QUESTION_LINE = re.compile(r"^Question: (.*)$", re.MULTILINE)


def with_fixed_question(answer: dict) -> dict:
    """An answer example as written, but its question with the approved question fixes (fixes.fixed_question), as
    every rebuilt question has them (2026-11-22), and "3and <shop>" in its sentence, never "3al / la" (2026-11-25)."""
    prompt = answer["messages"][0]["content"]
    # Fine-tune 6's answers ask her reviewed questions word for word, as their batch lines do (2026-11-27).
    own = answer.get("labels", {}).get("spec", "").startswith("ft6-")
    fixed = prompt if own else _QUESTION_LINE.sub(lambda m: "Question: " + fixed_question(m.group(1)), prompt)
    sentence = answer_place_words(answer["messages"][1]["content"])
    if fixed == prompt and sentence == answer["messages"][1]["content"]:
        return answer
    return {**answer, "messages": [{**answer["messages"][0], "content": fixed},
                                   {**answer["messages"][1], "content": sentence}, *answer["messages"][2:]]}
SEED = "fyp-dataset/mix-batch4"

BOUNDARY_SHARE = 0.15
EXPRESSION_LEAST = 20
COMMON_LEAST = 5
IMPLICIT_SHARE = 0.40
EXPRESSIONS = {
    "last month (li ata3, ekher shaher, el shaher el madi ...)":
        r"li ata3|ekher [sc]haher|[sc]hah(e)?r el madi|el ablo|li mara2|li mar2|el [sc]haher el mara2",
    "sarle (so far)": r"\bsar ?l[ei]\b",
    "la halla2 (until now)": r"\bla ?hall?a2\b|\bla halae\b",
    "percent (bel miyye, nesbe, %)": r"bel miy+e|bil miy+e|bl miy+e|%|\bnesb[ei]",
    "negation (bala ma, ma t2elle)": r"\bbala ma\b|\bma t2el+e\b|\bma t2olle\b",
    "since a weekday (men nhar el tanayn ...)":
        r"\b(men|mn|bayn|beyn) (nhar )?(el )?(tanayn|tanain|taleta|erb3a|khamis|5amis|jem3a|sabet|a7ad)\b",
    "yesterday (mbere7, mberha)": r"\bmber(e7|eh|ha|i7|ih)\b|\bembere7\b|\bmbrh\b",
    "usually (3adatan, bel 3ade)": r"3adatan|aadatan|\bb(e)?l (3|a)ade\b",
}
COMMON = {"T1": "total", "T6": "shop total", "T7": "top shop", "T16": "receipt count"}
COMMON_PERIODS = ("this_month", "last_month", "yesterday")
PER_100 = "IN ('g', 'ml')"

# Batch 4's minimums (approved 2026-11-16): the user's spellings, and the new kinds of question. Each is
# (pattern in the question, least, an optional template the row must have, an optional text its answer must contain).
AS_COUNT = r"\b(aday|adday|adde|adey|adeysh|adaysh|addesh|adesh|2adesh|adech|addech|2adech)\b"  # adey, adeysh: 2026-11-20
BATCH4_MINIMUMS = {
    "jebet": (r"\bjebet\b", 40, None, None),
    "shtrit": (r"\b(?:shtrit|chtrit)\b", 40, None, None),  # chtrit: the same word, the French way (chat_forms)
    "aal": (r"\baal\b", 60, None, None),
    "aa": (r"\baa\b", 40, None, None),
    "shefle": (r"\b(?:shefle|chefle)\b", 30, None, None),
    "aday as a count": (AS_COUNT, 30, "T15", "SUM(quantity)"),
    "bi aday (the price)": (r"\bb(i)? ?(aday|adde|adesh|adech|adaysh)\b", 15, None, None),
    "the last time": (r".", 30, "B11", "MAX(receipt_date)"),
}


# Batch 5 part 5's words (approved 2026-11-20), so a rebuild cannot drop them: (pattern in the question, least).
PART5_MINIMUMS = {
    "the day before yesterday (abel, abl, 2abel, awalt mbereh)": (r"\b(2?abel|abl|awalt) (mber(e7|eh|ih)|mbrh)\b", 20),  # mberih / mbrh: her chats (2026-11-28)
    "place (matra7, matrah, amekin, matare7)": (r"\bmatra[7h]\b|\bamekin\b|\bmatare[7h]\b", 15),
}


class CoverageError(ValueError):
    pass


def _question(row: dict) -> str:
    return row["messages"][0]["content"].rsplit("Question: ", 1)[-1].lower()


def coverage(rows: list[dict]) -> dict:
    """What the Arabizi and mixed questions cover (English is plentiful and is not counted)."""
    arabizi = [r for r in rows if r["labels"]["language"] in ("arabizi", "mixed") and r["labels"]["kind"] != "answer"]
    kinds = Counter(r["labels"]["kind"] for r in arabizi)
    expressions = {name: sum(1 for r in arabizi if re.search(pattern, _question(r)))
                   for name, pattern in EXPRESSIONS.items()}  # fmt: skip
    common = {(t, p): sum(1 for r in arabizi if r["labels"]["template"] == t and r["labels"].get("period") == p)
              for t in COMMON for p in COMMON_PERIODS}  # fmt: skip
    per_100 = [r for r in arabizi if r["labels"]["kind"] == "sql" and PER_100 in r["messages"][1]["content"]
               and "vendor" in r["messages"][1]["content"]]  # fmt: skip
    batch4 = {name: sum(1 for r in arabizi if re.search(pattern, _question(r))
                        and (template is None or r["labels"]["template"] == template)
                        and (answer is None or answer in r["messages"][1]["content"]))
              for name, (pattern, _, template, answer) in BATCH4_MINIMUMS.items()}  # fmt: skip
    part5 = {name: sum(1 for r in arabizi if re.search(pattern, _question(r)))
             for name, (pattern, _) in PART5_MINIMUMS.items()}  # fmt: skip
    return {"arabizi": len(arabizi), "kinds": dict(kinds), "expressions": expressions, "common": common,
            "per_100": len(per_100), "per_100_implicit": sum(1 for r in per_100 if "100" not in _question(r)),
            "batch4": batch4, "part5": part5}


def failures(report: dict) -> list[str]:
    found = []
    boundary = report["kinds"].get("clarify", 0) + report["kinds"].get("unsupported", 0)
    if boundary < BOUNDARY_SHARE * report["arabizi"]:
        found.append(f"CLARIFY + UNSUPPORTED: {boundary / max(1, report['arabizi']):.1%} < {BOUNDARY_SHARE:.0%}")
    found += [f"{name}: {n} < {EXPRESSION_LEAST}" for name, n in report["expressions"].items() if n < EXPRESSION_LEAST]
    found += [f"{t} ({COMMON[t]}) for {p}: {n} < {COMMON_LEAST}" for (t, p), n in report["common"].items()
              if n < COMMON_LEAST]  # fmt: skip
    if report["per_100"] and report["per_100_implicit"] < IMPLICIT_SHARE * report["per_100"]:
        found.append(f"per-100 comparisons that do not say 100: {report['per_100_implicit']}/{report['per_100']} "
                     f"< {IMPLICIT_SHARE:.0%}")
    return found


def batch4_failures(report: dict) -> list[str]:
    return [f"{name}: {n} < {BATCH4_MINIMUMS[name][1]}" for name, n in report["batch4"].items()
            if n < BATCH4_MINIMUMS[name][1]]  # fmt: skip


def part5_failures(report: dict) -> list[str]:
    return [f"{name}: {n} < {PART5_MINIMUMS[name][1]}" for name, n in report["part5"].items()
            if n < PART5_MINIMUMS[name][1]]  # fmt: skip


# Batch 5 part 1's minimums for the training chats (approved by Christina, decision 11, 2026-11-17, plus her
# follow-up-looking topic changes).
PART1_MINIMUMS = {
    "topic changes": 300,  # chats whose new question ignores the history
    "after a CLARIFY, UNSUPPORTED or REPLY": 150,
    "3 or more earlier exchanges": 150,
    "follow-ups after older turns": 150,
    "answered CLARIFYs": 100,
    "thanks or ma fhemet with history": 60,
    "follow-up-looking topic changes": 60,
}


def part1_report(rows: list[dict]) -> dict[str, int]:
    chats = [r for r in rows if r["labels"].get("history") or r["labels"]["kind"] == "follow_up"]
    earlier = {id(r): read_prompt(r["messages"][0]["content"]).history for r in chats}
    return {
        "topic changes": sum(r["labels"].get("history_role") == "independent" and r["labels"]["kind"] == "sql"
                             for r in chats),
        "after a CLARIFY, UNSUPPORTED or REPLY": sum(
            any(e.reply.startswith(("CLARIFY:", "UNSUPPORTED", "REPLY:")) for e in earlier[id(r)]) for r in chats),
        "3 or more earlier exchanges": sum(r["labels"].get("history", 1) >= 3 for r in chats),
        "follow-ups after older turns": sum(r["labels"].get("history_role") == "dependent"
                                            and r["labels"].get("history", 1) >= 2 for r in chats),
        "answered CLARIFYs": sum(r["labels"]["template"] == "P1B" for r in chats),
        "thanks or ma fhemet with history": sum(r["labels"]["template"] in ("R2", "C6")
                                                or r["labels"].get("carried") == "accepted" for r in chats),
        "follow-up-looking topic changes": sum(r["labels"]["template"] == "P1A" for r in chats),
    }  # fmt: skip


def part1_failures(report: dict[str, int]) -> list[str]:
    return [f"{name}: {report[name]} < {least}" for name, least in PART1_MINIMUMS.items() if report[name] < least]


def _wrong_gold(row: dict) -> bool:
    """A stored gold reply left out (fixes.wrong_gold); answers and unreadable prompts are kept."""
    try:
        question = read_prompt(row["messages"][0]["content"]).question
    except UnreadablePrompt:
        return False
    return wrong_gold(question, row["messages"][1]["content"]) is not None


def _without_bad_history(row: dict, stored: dict) -> dict | None:
    """The row, or its stored version (without the added history) when the history could never come from the app
    (fixes.history_problem); a stored chat whose OWN history has such a problem is left out (2026-11-22). A stored
    chat whose own history is fine keeps it when only the added turns were impossible (the check table, 2026-11-23:
    one written chat version was dropped for an added "Rent" turn)."""
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return row
    if not parts.history or history_problem(parts.history, parts.names) is None:
        return row
    own = read_prompt(stored["messages"][0]["content"])
    return stored if not own.history or history_problem(own.history, own.names) is None else None


def with_capital(row: dict) -> dict:
    """The row's question with a capital first letter about 30% of the time, as an iPhone types it (plan item A4,
    2026-11-23; fixes.capitalised picks); labels gain "capital". Only the question being answered: run with the
    other typing effects (after the shop swap), not by fixed_question, so the stored fixes stay as reviewed."""
    if row["labels"]["kind"] == "answer" or str(row["labels"].get("spec", "")).startswith(LETTER_FOR_LETTER):
        return row
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return row
    question = capitalised(parts.question)
    if question == parts.question:
        return row
    prompt = build_prompt(question, parts.names, parts.today, parts.history, gender=gender_of(row["labels"]["user"]))
    return {**row, "messages": [{**row["messages"][0], "content": prompt}, *row["messages"][1:]],
            "labels": {**row["labels"], "capital": True}}


def unaccented(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


ACCENTS_DROPPED = 7  # in 10: a phone keyboard types "supermarche", "cafe", "epicerie" (pre-flight check, 2026-11-24)


def without_accents(row: dict) -> dict:
    """The row's question with its accents dropped about 70% of the time (a stable pick per question): almost every
    training line typed the accented shop names with their accents, which real users rarely do. The lists and the
    gold keep the printed name, so the model learns to match "supermarche" to "Supermarché". Labels gain
    "unaccented". Only the question being answered, like with_capital."""
    if row["labels"]["kind"] == "answer" or str(row["labels"].get("spec", "")).startswith(LETTER_FOR_LETTER):
        return row
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return row
    question = unaccented(parts.question)
    pick = int(hashlib.sha256(f"accents/{parts.question}".encode("utf-8")).hexdigest(), 16) % 10
    if question == parts.question or pick >= ACCENTS_DROPPED:
        return row
    prompt = build_prompt(question, parts.names, parts.today, parts.history, gender=gender_of(row["labels"]["user"]))
    return {**row, "messages": [{**row["messages"][0], "content": prompt}, *row["messages"][1:]],
            "labels": {**row["labels"], "unaccented": True}}


# Training questions close to a fine-tune 5 test question in wording, not only in spelling (pre-flight check,
# 2026-11-24: her call to drop the training lines, so the locked test sets stay as they are). Spelling-only copies are
# found by ft5_leak.skeleton and need no entry here.
PARAPHRASED_TEST_COPIES = frozenset({
    "aya nhar sarafet fi aktar shi heda el shaher", "aday bedfa3 bl 3ade 3and cafe younes",
    "kam marra akalt mn sushi co hal shaher", "tab w bi ekher hedek el shaher bas", "adeysh dafa3et bi ekher el shaher",
})  # fmt: skip
_ANY_QUESTION = re.compile(r"^Question: (.*)$", re.MULTILINE)


def test_copy_check(test_questions: list[str]):
    """Whether one question is a fine-tune 5 test question but for spelling (questions of 4 words or more), or one of
    PARAPHRASED_TEST_COPIES."""
    from research.evaluation.ft5_leak import SHORTEST, normal, skeleton

    tests = {skeleton(q) for q in test_questions if len(normal(q).split()) >= SHORTEST}

    def copied(question: str) -> bool:
        return normal(question) in PARAPHRASED_TEST_COPIES or (
            len(normal(question).split()) >= SHORTEST and skeleton(question) in tests)

    return copied


def without_test_copies(rows: list[dict], test_questions: list[str]) -> list[dict]:
    """The rows none of whose questions (earlier chat turns included) is a fine-tune 5 test question but for spelling
    (questions of 4 words or more), or one of PARAPHRASED_TEST_COPIES."""
    copied = test_copy_check(test_questions)
    return [row for row in rows if not any(copied(q) for q in _ANY_QUESTION.findall(row["messages"][0]["content"]))]


# "this month vs last month" lines of T19 (this month so far against the same days of last month) whose question
# says neither "so far" nor a day number: the same words are T17 (whole months) elsewhere, so the two golds
# contradicted each other. Dropped (pre-flight check, 2026-11-24); T17 keeps its 107 lines, T19 its cued ones.
UNCUED_T19_FILE = Path(__file__).parent / "raw" / "batch5" / "preflight" / "t19_to_t17.json"


def ruled_out(row: dict) -> bool:
    """A line whose own question or answer holds a form she ruled out in any wording (fixes.RULED_OUT: "bekhlas",
    "men jaybte", "sa7abit"), with no approved rewording: left out (found by the wrong-forms test, 2026-11-28)."""
    from research.dataset.fixes import RULED_OUT  # noqa: PLC0415

    prompt, reply = row["messages"][0]["content"], row["messages"][1]["content"]
    asked = re.findall(r"^Question: (.*)$", prompt, re.MULTILINE)
    return bool(RULED_OUT.search(asked[-1] if asked else "") or (
        not reply.startswith(("SELECT", "WITH")) and RULED_OUT.search(reply)))


def uncued_t19() -> frozenset[str]:
    lines = json.loads(UNCUED_T19_FILE.read_text(encoding="utf-8"))["lines"]
    return frozenset(" ".join(line["question"].lower().split()) for line in lines if line["from"] == "T19")


def is_uncued_t19(row: dict, uncued: frozenset[str]) -> bool:
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1].splitlines()[0]
    return row["labels"].get("template") == "T19" and " ".join(question.lower().split()) in uncued


def build_mix(data_dir: Path = DATA_DIR, out_dir: Path | None = None, swap_shops: bool = True) -> dict[str, int]:
    """Every batch, whole, shuffled with a fixed seed. Refuses (CoverageError) before writing anything if the
    training split misses a threshold. `swap_shops` (on in the real mix): made-up shop names and padded lists
    (shop_names.py, 2026-11-22) and capitals (with_capital, 2026-11-23); tests of the batches themselves turn it off.
    Fine-tune 6's item swap and item-list padding (item_names.py) are not part of the mix (2026-11-30, see its notes)."""
    out_dir = out_dir or data_dir / "mix"
    from research.dataset.ft6_words import test_questions as held_out_questions

    # Every test set, not only fine-tune 5's: ft5_extra, checks_cases, her chat and the C3 sets too (2026-11-26).
    test_questions = list(held_out_questions())
    uncued = uncued_t19()
    splits = {}
    for split in SPLITS:
        lines = []
        for source in SOURCES:
            path = data_dir / source.format(split=split)
            lines += [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and (
                source in NEW_SMALLTALK_SOURCES or json.loads(line)["labels"]["template"] not in SMALLTALK_TEMPLATES)]
        random.Random(f"{SEED}/{split}").shuffle(lines)
        before = [row for row in (rerender(json.loads(line)) for line in lines)
                  if not _wrong_gold(row) and not is_uncued_t19(row, uncued) and not ruled_out(row)]
        if split == "train":  # no question more than twice (plan B2, 2026-11-26), before history is given, so that
            before = capped(before)  # each question keeps the versions with no history that history.py counts on
        rebuilt, _ = add_history(before, split)
        rebuilt = [row for row in (_without_bad_history(new, old) for new, old in zip(rebuilt, before)) if row]
        swapper = Swapper(split)  # made-up shop names and padded lists (2026-11-22)
        if swap_shops:
            rebuilt = [swapper.swapped(row, index) for index, row in enumerate(rebuilt)]
            rebuilt =[without_accents(with_capital(row)) for row in rebuilt]
        # Older answers that summarise a 6-29 row list contradict "every row named" (her ft6 rule): left out.
        answers = [with_fixed_question(row) for source in ANSWER_SOURCES
                   for line in (data_dir / source.format(split=split)).read_text(encoding="utf-8").splitlines()
                   if line.strip() and not contradicts_every_row(row := json.loads(line)) and not ruled_out(row)]  # fmt: skip
        repairs = [with_brands(json.loads(line)) for source in REPAIR_SOURCES
                   for line in (data_dir / source.format(split=split)).read_text(encoding="utf-8").splitlines()
                   if line.strip()]  # fmt: skip
        rows = without_test_copies(rebuilt + answers + repairs, test_questions)
        rows = [spelled(row) for row in rows]  # single letters as often as double, ma7allet in both answer types, her by-category words (2026-11-26)
        # the audit of 2026-11-30 (audit_fixes.py): three golds the app's own checks send back are left out, two get a corrected target, and a row
        # whose prompt and gold equal an earlier row's is dropped
        rows = dropped_copies([retargeted(row) for row in rows if not excluded(row)])
        random.Random(f"{SEED}/{split}/answers").shuffle(rows)
        splits[split] = [json.dumps(row, ensure_ascii=False) for row in rows]
    report = coverage([json.loads(line) for line in splits["train"]])
    missing = failures(report) + batch4_failures(report) + part5_failures(report)
    if any(r.get("labels", {}).get("template", "").startswith("P1") for r in map(json.loads, splits["train"])):
        missing += part1_failures(part1_report([json.loads(line) for line in splits["train"]]))
    if missing:
        raise CoverageError("; ".join(missing))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, lines in splits.items():
        (out_dir / f"{split}.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return {split: len(lines) for split, lines in splits.items()}


def main() -> int:
    try:
        counts = build_mix()
    except CoverageError as exc:
        print("REFUSED, the training mix misses:", *str(exc).split("; "), sep="\n  ")
        return 1
    except (UnformedReply, UnreadablePrompt) as exc:
        print("REFUSED, a line cannot be rebuilt with today's prompt:", exc)
        return 1
    except HistoryError as exc:
        print("REFUSED, the chats are not balanced:", exc)
        return 1
    train = [json.loads(line) for line in (DATA_DIR / "mix" / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    report = coverage(train)
    print("mix:", counts, "| languages:", dict(Counter(r["labels"]["language"] for r in train)))
    print(f"Arabizi + mixed: {report['arabizi']}, kinds {report['kinds']}")
    for name, n in report["expressions"].items():
        print(f"  {n:5d}  {name}")
    print(f"  per-100 comparisons not saying 100: {report['per_100_implicit']}/{report['per_100']}")
    print("  common questions x periods:", {f"{t}/{p}": n for (t, p), n in report["common"].items()})
    print("  batch 4:", report["batch4"])
    print("  part 5:", report["part5"], "| answers:", sum(r["labels"]["kind"] == "answer" for r in train))
    print("  part 1:", part1_report(train))
    for split in SPLITS:
        rows = [json.loads(line) for line in (DATA_DIR / "mix" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
        print(f"  history ({split}):", history_report([r for r in rows if r["labels"]["kind"] != "answer"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
