"""Follow-ups the app answers from the chat itself (C1, approved by the user on 2026-11-25).

"w ghayro? / what else?" straight after a query: the app runs that query again, without its LIMIT, and keeps the rows
its earlier answers have not shown yet. With none left it says so; otherwise the answer step writes them. The model
had no training example of it (0 of 14,788 training questions), and in her chat it showed the same rows again or
took the next row of a full list.
"""

import re
from collections.abc import Sequence

from app.domain.assistant.checks import names_a_period
from app.domain.assistant.mentions import fold

# Tested before it was built (T2, 2026-11-25): it fires on her two "w ghayro" and Q125, and on 0 of 14,788 training
# questions and 0 other test questions.
_WHAT_ELSE = re.compile(
    r"^(w |and |tab |tayeb |ok )?(ghayro|ghayra|ghayron|gheyro|ghero|ghayr|shu kamen|sho kamen|shu ghayro|w shu kamen|"
    r"kamen shi|fi shi tene|fi ghayro|what else|anything else|else|more|w ba3d|baed|w ba3den|aktar)"
    r"( shi| kamen| tene)?$"
)  # fmt: skip
# The column whose values an answer names, in the order they are looked for.
_NAME_COLUMNS = ("item_name", "item", "vendor", "category", "brand")

# "Nothing else is left": the model writes it (her decision, 2026-11-25); these are her forms, shown only when its
# sentence fails the checks twice, picked by the question so they vary. No "you": the gender is not given.
ARABIZI_NOTHING_ELSE = ("Hayda bas.", "Heda howe bas.", "Ma fi ghayro.")
ENGLISH_NOTHING_ELSE = ("That's everything.", "That's all.", "There's nothing else.")


def nothing_else(question: str, arabizi: bool) -> str:
    forms = ARABIZI_NOTHING_ELSE if arabizi else ENGLISH_NOTHING_ELSE
    return forms[sum(map(ord, question)) % len(forms)]


def is_what_else(question: str) -> bool:
    return _WHAT_ELSE.match(" ".join(re.findall(r"[a-z0-9']+", fold(question)))) is not None


def rest_of(columns: Sequence[str], rows: Sequence[Sequence[object]], shown: Sequence[str]) -> list | None:
    """The rows whose name no earlier answer showed, or None when the result has no name column (a total: "what
    else" has nothing to go on, and the model answers it as before)."""
    index = next((columns.index(name) for name in _NAME_COLUMNS if name in columns), None)
    if index is None:
        return None
    said = " " + " ".join(" ".join(re.findall(r"[a-z0-9]+", fold(text))) for text in shown) + " "
    return [row for row in rows
            if row[index] is None or f" {' '.join(re.findall(r'[a-z0-9]+', fold(str(row[index]))))} " not in said]  # fmt: skip


# "Explain again" straight after an answer (her chat, item 78: "shra7le aktar" got "Deal!"; her notes of 2026-11-25:
# "sorry?" and "shu ya3ne" also say the user did not understand). Training answers these with a question back ("shu
# el ma2soud bel zabt?"); the app instead runs the answer's query again and asks for the answer more simply (the
# SIMPLER design, researched 2026-11-24). A correction ("ma fhemtne, azdi aday sarafet") is a new question: it goes
# to the model as before.
_EXPLAIN = re.compile(
    r"(?<![a-z0-9])(ma fhemet|ma fhemt|ma fhamet|ma fhimet|ma fhemt shi|ma fhmt|ma fhmet|shra7le|shra7li|shar7le|shrahle|"
    r"shra7 aktar|tshra7|teshra7|teshrahle|wade7le|wadda7le|fasserle|faserle|2ula bi tari2a|"
    # her review of 2026-12-05: "ma fhmt", "faserle", and the vulgar "kes ekht yali fehem shi" say it too
    r"(?:kes|ks|kos) (?:ekht|ekhet|okht) (?:li|yali|elli|illi) (?:fehem|fihem|fhem) shi|"
    r"shu ya3ne|shu yaane|sho ya3ne|sho yaane|shu ya3ni|"
    r"ya3ne shu|yaane shu|what do you mean|what does that mean|i don't understand|i dont understand|"
    r"i didn't get|i didnt get|didn't understand|didnt understand|explain|confusing|huh)(?![a-z0-9])"
)  # fmt: skip
_CORRECTION = re.compile(r"(?<![a-z0-9])(azdi|azde|2asde|badi|baddi|bade|msh hek|mish hek|i meant|not what|la2 )")
_SORRY = re.compile(r"^\s*(sorry|pardon|shu)\s*\?+\s*$")


def is_explain_again(question: str) -> bool:
    text = fold(question)
    if _SORRY.match(text):
        return True
    plain = " ".join(re.findall(r"[a-z0-9']+", text))
    return (bool(_EXPLAIN.search(plain)) and not _CORRECTION.search(plain + " ") and len(plain.split()) <= 14
            and not names_a_period(question, own_time=False))  # "explain my spending this month" is a new question
