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
    no_matches: str
    failure: str
    not_available: str
    table_intro: str
    one_waiting: str
    many_waiting: str  # with {count}


ENGLISH = Messages(
    unsupported=("I can answer questions about your confirmed receipts: what you spent, on what, where and when, and "
                 "what you paid for items."),
    budgets="For budgets, see the Budgets screen.",
    no_matches=english.NO_MATCHES,
    failure=english.FAILURE,
    not_available=english.NOT_AVAILABLE,
    table_intro=english.TABLE_INTRO,
    one_waiting="1 receipt is still waiting for your review and isn't included.",
    many_waiting="{count} receipts are still waiting for your review and aren't included.",
)  # fmt: skip
ARABIZI = Messages(
    unsupported="Fiye jaweb bas 3an el fwatir el msajale: adesh el masruf, 3a shu, wen w emta, w se3r el ghrad.",
    budgets="Lal budget, fi safhet el Budgets.",
    no_matches="Ma la2ayt wala fatoura.",
    failure="Sorry, ma 2deret jaweb 3a hal su2al.",
    not_available="El assistant msh shaghal halla2.",
    table_intro="Hayde el natije:",
    one_waiting="Fi fatoura wa7de ba3da nateret el review, w msh m7soube.",
    many_waiting="Fi {count} fwatir ba3don naterin el review, w msh ma7soubin.",
)

_BUDGET = re.compile(r"(?<![a-z0-9])(budget|budgets|mizaniye|mizeniye|limit)(?![a-z0-9])")


def for_question(question: str) -> Messages:
    return ARABIZI if is_arabizi(question) else ENGLISH


def unsupported(question: str) -> str:
    messages = for_question(question)
    if _BUDGET.search(fold(question)):
        return f"{messages.unsupported} {messages.budgets}"
    return messages.unsupported


def review_note(question: str, waiting: int) -> str:
    messages = for_question(question)
    return messages.one_waiting if waiting == 1 else messages.many_waiting.format(count=waiting)
