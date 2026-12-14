"""The app's own fixed messages, in the language of the question (C1, approved by the user on 2026-11-25: in her chat
they came in English after Arabizi questions, and the refusal spoke about budgets when nothing was about budgets).

The English ones are answer.py's, unchanged. ⚠ Every Arabizi line here is for her review (built from her approved
pieces: "jaweb", "ma la2ayt wala fatoura", "msajal", "ghrad", "fwatir"); none says "you", since the user's gender is
not given.
"""

import re
from dataclasses import dataclass

from app.domain.assistant import answer as english
from app.domain.assistant.checks import is_arabizi
from app.domain.assistant.mentions import fold


@dataclass(frozen=True)
class Messages:
    unsupported: str
    budgets: str  # added to the refusal only when the question is about a budget
    scan: str  # ... about adding or scanning a receipt (2026-11-26)
    receipts: str  # ... about changing or deleting one (2026-11-26)
    no_matches: str
    no_subscriptions: str  # nothing matched in the subscriptions (her call, 2026-12-10: ishtirak, not fatoura)
    no_budgets: str  # ... in the budgets
    failure: str
    not_available: str
    table_intro: str
    one_waiting: str
    many_waiting: str  # with {count}


ENGLISH = Messages(
    unsupported=("I can answer questions about your confirmed receipts: what you spent, on what, where and when, and "
                 "what you paid for items."),
    budgets="For budgets, see the Budgets screen.",
    scan="To add a receipt, see the Scan screen.",
    receipts="To change or delete a receipt, see the Receipts screen.",
    no_matches=english.NO_MATCHES,
    no_subscriptions="I couldn't find any subscriptions matching that.",
    no_budgets="I couldn't find any budgets matching that.",
    failure=english.FAILURE,
    not_available=english.NOT_AVAILABLE,
    table_intro=english.TABLE_INTRO,
    one_waiting="1 receipt is still waiting for your review and isn't included.",
    many_waiting="{count} receipts are still waiting for your review and aren't included.",
)  # fmt: skip
ARABIZI = Messages(
    unsupported="Fiye jaweb bas 3an el fwatir el msajale: adesh el masruf, 3a shu, wen w emta, w se3r el ghrad.",
    budgets="Lal budget, fi safhet el Budgets.",
    scan="Lal fwatir el jdide, fi safhet el Scan.",  # approved 2026-11-26
    receipts="Lal ta3dil aw el ma7e, fi safhet el Receipts.",  # ⚠ for her review
    no_matches="Ma la2ayt wala fatoura.",
    no_subscriptions="Ma la2ayt wala ishtirak.",  # her word, 2026-12-10
    no_budgets="Ma la2ayt wala budget.",  # her word, 2026-12-10
    failure="Sorry, ma 2deret jeweb 3a hal su2al.",
    not_available="El assistant msh shaghal halla2.",
    table_intro="Hayde el natije:",
    one_waiting="Fi fatoura wa7de ba3da nateret el review, w msh m7soube.",
    many_waiting="Fi {count} fwatir ba3don naterin el review, w msh ma7soubin.",
)

def _words(*words: str) -> re.Pattern:
    return re.compile(rf"(?<![a-z0-9])({'|'.join(words)})(?![a-z0-9])")


_BUDGET = _words("budget", "budgets", "mizaniye", "mizeniye", "limit")
# Adding, changing or deleting a receipt (her call and examples, 2026-11-26; verbs from her word list: zid / zidle /
# zedle, 7ot / 7otele, shil, ma7e, ghayyer, "7ot hal fatoura", "shil hal fatoura"). A verb counts only next to a
# receipt word, so "tab zid kanoun el awal kamen" or "shil el Netflix mn el total" point nowhere.
_RECEIPT = _words("fatoura", "fatoure", "fatura", "fetura", "fatourti", "fatourte", "fwatir", "fwetir", "fwatire", "fawatir",
                  "fawetir", "fawatire", "receipt", "receipts", "facture", "factures", "fetoura", "fatourit",
                  "fetourit")  # fmt: skip
# ft6 batch 2 (2026-11-26) added the forms the first lists missed: hotele, tzidle, sajel, 3adelle, tshil..., and
# her own: sajele, tzedle, 7otoli, hoteli, 3adele, m7i, sahih, lghi, ghayerle.
_ADD = _words("zid", "zeed", "zidle", "zedle", "zidli", "zedli", "zidla", "7ot", "7et", "7ote", "7otle", "7otele",
              "7otli", "7otta", "7ota", "fawit", "fawet", "fawwit", "fawwet", "fawitle", "fawetle", "dakhel",
              "dakhil", "hotele", "hotle", "tzidle", "tzid", "sajel", "sajjel", "sajele", "tzedle", "7otoli", "hoteli")  # fmt: skip
_ADD_ALONE = _words("scan", "scanne", "scanner", "upload", "sajelle", "sajjelle", "sajelli", "sajjelli", "sajele")
_CHANGE = _words("ghayer", "ghayyer", "ghayir", "ghayyir", "ghayera", "ghayyera", "shil", "sheel", "shile", "shille",
                 "shele", "shila", "ma7e", "ma7i", "em7e", "im7e", "3adel", "3addel", "sa7e7", "sa77e7", "3adelle",
                 "tshil", "tshile", "3adele", "m7i", "sahih", "lghi", "ghayerle")  # fmt: skip
# English verbs said in Arabizi ("ta3mel add la hal fatoura", "badi edit la fatourit Toters", "delete hal fatoura"):
# only right before la / hal, and only with a receipt word. "add" and "upload" never join _ADD: "Add up ... receipts".
_LA_ADD = re.compile(r"(?<![a-z0-9])(?:add|upload|scan) (?:la|hal)(?![a-z0-9])")
_LA_CHANGE = re.compile(r"(?<![a-z0-9])(?:delete|edit|remove) (?:la|hal)(?![a-z0-9])")
# English verbs count only with the receipt as their object: "add a receipt", "delete my receipt" (not "add up the
# quantities on my receipts" or "did my shop receipts change", 26 training questions; not "save": save money).
# Up to two small words between ("add a new receipt", "delete my last receipt"); changing may name what changes and
# the shop ("change the total on my Spinneys receipt"), never any five words ("did my spending change on my receipts").
_DETERMINER = r"(?: (?:a|an|my|this|that|the|new|another|one|la|el|l|hal|last|[a-z0-9]+'s))"
_RECEIPT_WORD = r" (?:receipt|receipts|fatoura|fetoura|fatura|fetura|fwatir|fwetir|facture)"
_ADD_ENGLISH = re.compile(rf"(?<![a-z0-9])(?:add|put|enter|record|insert){_DETERMINER}{{0,2}}{_RECEIPT_WORD}(?![a-z0-9])")
_CHANGE_ENGLISH = re.compile(rf"(?<![a-z0-9])(?:delete|remove|edit|change|fix|correct)"
                             rf"(?: the (?:total|amount|date|price|shop|vendor) (?:on|of|in))?{_DETERMINER}{{0,2}}"
                             rf"(?: (?!(?:on|in|across|between|from|of|for|at|by|per|over|to)(?![a-z0-9]))[a-z0-9]+)?"
                             rf"{_RECEIPT_WORD}(?![a-z0-9])")  # fmt: skip
# Asking about the past is a question, not a request: "how many receipts did I add / scan this month?".
_PAST = re.compile(r"(?<![a-z0-9])(did|have|has|had) (i|you|we) (ever )?(add|scan|upload|enter|record|put|delete|remove|"
                   r"edit|change)(?![a-z0-9])")


def for_question(question: str) -> Messages:
    return ARABIZI if is_arabizi(question) else ENGLISH


_READS = re.compile(r"\b(?:from|join)\s+(budgets|subscriptions)\b", re.IGNORECASE)


def no_matches(question: str, sql: str) -> str:
    """Nothing matched, said about what the query read (her call, 2026-12-10: "Ma la2ayt wala fatoura" came back for a
    subscription and a budget that were not there): a budget when it reads the budgets, a subscription when it reads
    the subscriptions, else a receipt."""
    messages, tables = for_question(question), {table.lower() for table in _READS.findall(sql)}
    if "budgets" in tables:
        return messages.no_budgets
    if "subscriptions" in tables:
        return messages.no_subscriptions
    return messages.no_matches


# Someone else's spending ("w marti?", "shu aam yedfa3 khaye...", "aday def3a ekhti..."): her own refusal (her review of
# 2026-12-05), in the user's form; with no gender given, the general refusal (it says no "you").
# The words are people the user is related to or lives near: a near-finite set of relations, not an open set of
# phrasings (2026-12-08). "jar / jarna" (neighbour) is from her own message "3tini masruf jarna"; English relations were
# added on her yes of 2026-12-08, with her refusal in English and in the no-gender form.
_SOMEONE_ELSE = re.compile(r"(?<![a-z0-9])(marti|mart(?:e|i)|jowze|jawze|zawji|khaye|khayye|khayi|5aye|5ayi|akhi|ekhte|"
                           r"ekhti|okhti|2ekhte|2ekhti|emme|emmi|mama|bayye|bayi|baba|rfi2e|rfi2i|rfi2te|rfi2ti|sa7ebte|"
                           r"sa7be|3amti|3ame|khalte|khale|ahle|ibne|bente|jare|jarna|jarte|jiranna"
                           r"|my (?:mom|mum|mother|dad|father|parents|brother|sister|wife|husband|son|daughter|friend|"
                           r"neighbou?r|boss|colleague|roommate|partner|family|cousin|aunt|uncle))(?![a-z0-9])")  # fmt: skip
_HER_REFUSAL = {"man": ("bas fiye jewbak 3an fwatirak", "bas be2dar jewbak 3an fwatirak"),
                "woman": ("bas fiye jewbik 3an fwatirik", "bas be2dar jewbik 3an fwatirik"),
                # ⚠ a draft for her review (2026-12-08): no "you" form, for a user who did not give a gender
                "not given": ("bas fiye jaweb 3an el fwatir el msajale hon", "bas be2dar jaweb 3an el fwatir el msajale hon")}
_HER_REFUSAL_EN = "I can only answer about your own receipts, not someone else's spending."


def unsupported(question: str, gender: str = "not given") -> str:
    """The refusal, with a pointer to the screen that does what was asked (budgets, adding, changing a receipt).
    `gender`: the user's ("man", "woman" or "not given"), for her own refusal to a question about someone else."""
    messages = for_question(question)
    lines = [messages.unsupported]
    if _SOMEONE_ELSE.search(fold(question)):
        if messages is ENGLISH:
            lines = [_HER_REFUSAL_EN]
        else:
            forms = _HER_REFUSAL.get(gender, _HER_REFUSAL["not given"])  # fiye / be2dar, by the question, so a chat
            lines = [forms[sum(map(ord, question)) % len(forms)]]  # does not repeat one
    if _BUDGET.search(fold(question)):
        lines.append(messages.budgets)
    if (screen := receipt_screen(question)) is not None:
        lines.append(screen)
    return " ".join(lines)


def receipt_screen(question: str) -> str | None:
    """The Receipts line for changing or deleting a receipt, the Scan line for adding one, or None. Also shown under
    an answer when the question asks for both ("zedle hal fatoura w shu jebet mn Spinneys?", 2026-11-26)."""
    messages, text = for_question(question), fold(question)
    if _PAST.search(text):
        return None
    receipt = _RECEIPT.search(text)
    if (receipt and (_CHANGE.search(text) or _LA_CHANGE.search(text))) or _CHANGE_ENGLISH.search(text):
        return messages.receipts
    if (receipt and (_ADD.search(text) or _LA_ADD.search(text))) or _ADD_ENGLISH.search(text) or _ADD_ALONE.search(text):
        return messages.scan
    return None


def review_note(question: str, waiting: int) -> str:
    messages = for_question(question)
    return messages.one_waiting if waiting == 1 else messages.many_waiting.format(count=waiting)
