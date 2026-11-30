"""Scoring fine-tune 5 with the prompt it was trained on (2026-11-30).

Fine-tune 5 was trained (2026-11-24/25) on the prompt without the user's brands line, with the brand rule as it read
before ("... only when the user names a brand.") and with the advice rule as it read before 2026-11-26 ("... if that
part names no period, CLARIFY the period."; the later wording is in rerender.CHANGED_RULES). The app's prompt now has
the line and the two newer rules, which fine-tune 6 is trained on. To score both on the same tests, run fine-tune 5
with `--prompt ft5`: the app builds the prompt as today (every check and name list is the same) and this wrapper puts
the three older texts back in what the model is sent, so the text is the one fine-tune 5 saw (checked byte for byte
against the prompt.py of commit bb452bd, the last before the advice rule changed). Fine-tune 6 runs with the default
`--prompt current` and gets the app's prompt as is.

    ... -m research.evaluation.ft5_run --model NAME --base-url URL --yes --prompt ft5      # fine-tune 5
    ... -m research.evaluation.ft5_run --model NAME --base-url URL --yes                   # fine-tune 6 (current)
"""

import re

from research.dataset.rerender import CHANGED_RULES

CURRENT_RULE = "- Filter on brand = '<brand>' only when the user names a brand, using a brand exactly as listed below."
FT5_RULE = "- Filter on brand = '<brand>' only when the user names a brand."
_BRANDS_LINE = re.compile(r"\nThe user's brands: [^\n]*(?=\n)")
# The advice rule as fine-tune 5 was trained on it, and as it reads now (her decision of 2026-11-26).
ADVICE_BEFORE, ADVICE_NOW = next((before, now) for before, now in CHANGED_RULES if "lezem khafef" in now)


class NotTheCurrentPrompt(ValueError):
    """The text is not an SQL-step prompt of the current app, so it cannot be turned into fine-tune 5's."""


def ft5_prompt(prompt: str) -> str:
    """The SQL-step prompt as fine-tune 5 was trained on it: no brands line, the old brand and advice rules."""
    if CURRENT_RULE not in prompt or ADVICE_NOW not in prompt or len(_BRANDS_LINE.findall(prompt)) != 1:
        raise NotTheCurrentPrompt("the prompt has no brand rule, no advice rule or no single brands line")
    return _BRANDS_LINE.sub("", prompt, count=1).replace(CURRENT_RULE, FT5_RULE, 1).replace(ADVICE_NOW, ADVICE_BEFORE, 1)


class Ft5PromptModel:
    """A model that is sent fine-tune 5's form of every SQL-step prompt; the answer step and the rest pass through."""

    def __init__(self, model) -> None:
        self._model = model

    def write_sql(self, prompt: str) -> str:
        return self._model.write_sql(ft5_prompt(prompt))

    def __getattr__(self, name: str):
        return getattr(self._model, name)
