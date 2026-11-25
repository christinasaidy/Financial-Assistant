"""Follow-ups the app answers from the chat itself (C1, approved by the user on 2026-11-25).

"w ghayro? / what else?" straight after a query: the app runs that query again, without its LIMIT, and keeps the rows
its earlier answers have not shown yet. With none left it says so; otherwise the answer step writes them. The model
had no training example of it (0 of 14,788 training questions), and in her chat it showed the same rows again or
took the next row of a full list.
"""

import re
from collections.abc import Sequence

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

# ⚠ for her review: "hayda bass" is her word list's "That's all" (word_list.md); no "you", since the gender is not given.
ARABIZI_NOTHING_ELSE = "Hayda bass."
ENGLISH_NOTHING_ELSE = "That's everything."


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
