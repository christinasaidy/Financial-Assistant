"""Checks on the assistant's own text (a question back or a short reply) before it is shown (C1, approved by the user
on 2026-11-25, from her fine-tune 5 chat):
- gender: sign-up asks it (2026-11-27). For a man the man's form is right; for a woman a reply in the man's form
  becomes her woman's form, and for a user who did not say, her approved neutral
  form when it is one of her reply forms (forms.json, exported from research/dataset/genders.py), and sent back
  once otherwise (in the pod run, 11 of 22 questions back were masculine; in her chat, items 14 and 15). The test
  before it was built: 0 of 1,358 woman and not-given gold rows flagged, 7 of 7 masculine chat texts caught;
- repeats: a reply the same as one of the chat's earlier replies is sent back once (items 27-35, 43: up to five
  times in a row). The test: 0 of 240 training replies with a chat flagged, 6 of 6 repeats caught, 1 false alarm.
After the repair, the app shows one of her approved neutral lines instead.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.domain.assistant.mentions import fold
from app.domain.assistant.prompt import Exchange

# Spellings her list lacks that her chat used ("Badak sheflak", "w enta? Badak tshuf"), or common ones (R3, 2026-11-25);
# "fhemtak" (I understood you, to a man) reached her in ft8's "Sorry, yimken ma fhemtak mnih! Fiki..." (2026-12-03).
EXTRA_MASCULINE = ("badak", "inta", "kifak", "3endak", "aandak", "fwatirak", "fhemtak")
# Her approved neutral lines (forms.json), shown when the repair fails too.
FALLBACK_REPLY = "hahaha, fi shi tene fie se3ed fi?"
FALLBACK_CLARIFY = "7a2 shu bel zabt? fi tafasil aktar?"
ENGLISH_FALLBACK_REPLY = "Is there anything else I can look up in your receipts?"
ENGLISH_FALLBACK_CLARIFY = "What do you mean exactly?"


@dataclass(frozen=True)
class ReplyForms:
    pairs: tuple[tuple[re.Pattern, str], ...]  # the man's form as a pattern, and her neutral form
    masculine: frozenset[str]
    woman_pairs: tuple[tuple[re.Pattern, str], ...] = ()  # the man's form as a pattern, and her woman's form

    @classmethod
    def from_dict(cls, data: Mapping) -> "ReplyForms":
        pairs: list[tuple[str, str]] = []
        woman: list[tuple[str, str]] = []
        _collect(data.get("reply_forms", {}), pairs, woman)
        masculine = {*data.get("masculine_words", ()), *EXTRA_MASCULINE}
        compiled = tuple((_pattern(man), neutral) for man, neutral in sorted(set(pairs), key=lambda p: -len(p[0])))
        for_woman = tuple((_pattern(man), form) for man, form in sorted(set(woman), key=lambda p: -len(p[0])))
        return cls(compiled, frozenset(masculine), for_woman)


def _collect(node: object, pairs: list[tuple[str, str]], woman: list[tuple[str, str]] | None = None) -> None:
    woman = [] if woman is None else woman
    if isinstance(node, dict):
        neutral = node.get("neutral", node.get("not given"))
        if isinstance(node.get("man"), str) and isinstance(neutral, str) and node["man"] != neutral:
            pairs.append((node["man"], neutral))
        if isinstance(node.get("man"), str) and isinstance(node.get("woman"), str) and node["man"] != node["woman"]:
            woman.append((node["man"], node["woman"]))
        if "openings" in node and isinstance(node.get("suggestion"), dict):  # "ma la2ayt fatoura bi X, 2asdak Y?"
            suggestion = node["suggestion"]
            for opening in node["openings"]:
                pairs.append((f"CLARIFY: {opening} {{x}}{suggestion['man']}",
                              f"CLARIFY: {opening} {{x}}{suggestion.get('not given', suggestion.get('neutral'))}"))
                if isinstance(suggestion.get("woman"), str):
                    woman.append((f"CLARIFY: {opening} {{x}}{suggestion['man']}",
                                  f"CLARIFY: {opening} {{x}}{suggestion['woman']}"))
        for value in node.values():
            _collect(value, pairs, woman)
    elif isinstance(node, list):
        for value in node:
            _collect(value, pairs, woman)


def _pattern(template: str) -> re.Pattern:
    body = re.escape(template.strip()).replace(r"\{x\}", "(?P<x>.+?)").replace(r"\{y\}", "(?P<y>.+?)")
    return re.compile(f"^{body}$", re.IGNORECASE)


def neutral_form(line: str, forms: ReplyForms) -> str | None:
    """Her neutral form of a masculine reply line ("CLARIFY: azdak X aw Y?" -> "CLARIFY: X aw Y?"), or None."""
    return _matched(line, forms.pairs)


def woman_form(line: str, forms: ReplyForms) -> str | None:
    """Her woman's form of a masculine reply line ("CLARIFY: azdak X aw Y?" -> "CLARIFY: azdik X aw Y?"), or None."""
    return _matched(line, forms.woman_pairs)


def _matched(line: str, pairs: tuple[tuple[re.Pattern, str], ...]) -> str | None:
    for pattern, neutral in pairs:
        found = pattern.match(line.strip())
        if found:
            return neutral.format(**found.groupdict())
    return None


def masculine_words(text: str, forms: ReplyForms) -> list[str]:
    words = re.findall(r"[a-z0-9]+", fold(text))
    return list(dict.fromkeys(word for word in words if word in forms.masculine))


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", fold(text)))


def repeats(text: str, history: Sequence[Exchange]) -> bool:
    """The same reply (ignoring case and punctuation) as one of the chat's earlier replies."""
    said = _plain(text)
    return bool(said) and any(_plain(e.reply.split(":", 1)[1]) == said for e in history
                              if e.reply.startswith("REPLY:"))  # fmt: skip


# A reply saying a receipt was added, saved, changed or deleted (2026-11-26): the assistant only reads receipts, so
# such a reply is never true. REPLY texts only: a question back may ask "sajalto bi esem tene?" (did you record it
# under another name?). The test before it was built: 0 of the training replies flagged (4 questions back would be).
# ⚠ The Arabizi forms are the first person past of her list's verbs (zid, 7ot, sajjel, fawit, ma7e, shil, ghayyer).
_CLAIMS = re.compile(r"(?<![a-z0-9])(added|saved|scanned|uploaded|deleted|removed|recorded|edited|updated|zedt|zedta|"
                     r"zedto|zedton|zedtla|zedtela|7atet|7atayt|7atayta|7ateta|7atetha|7attayt|sajjalt|sajalt|"
                     r"sajjalta|sajalta|sajjalto|sajalto|sajjalton|fawwatt|fawatt|fawatta|fawwatta|ma7ayt|ma7ayta|"
                     r"ma7ayto|shilt|shilta|shilto|ghayyart|ghayyarta|ghayart|ghayarta)(?![a-z0-9])")  # fmt: skip


# What makes a claim word no claim (2026-11-30, her follow-ups after a not-found question: "the receipt wasn't scanned, or
# it's saved under a name I don't recognise", "nothing is saved as sunglasses", "yimken ma 3melet scan lal fatoura, aw
# sajalto b esem tene"): the sentence is about what the USER did or what is saved, not about something the assistant did.
# A sentence with a negation or a doubt ("not", "n't", "nothing", "never", "might", "maybe", "could", "either", "if",
# "whether", "or", "yimken", "momken", "aw", "eza") is no claim; a first-person English claim ("I saved", "I've deleted") and
# the first person with an object ("sajaltellak el fatoura") are claims whatever else the sentence says.
_DOUBT = re.compile(r"(?<![a-z0-9])(not|never|nothing|nobody|no|might|may|maybe|could|either|if|whether|or|yimken|yemken|"
                    r"momken|mumken|aw|eza|iza|bala)(?![a-z0-9])|nt(?![a-z0-9])")  # fmt: skip
_I = re.compile(r"(?<![a-z0-9])(?:i|we)(?:ve| have| just| already| now| went ahead and| will| ll)* "
                r"(added|saved|scanned|uploaded|deleted|removed|recorded|edited|updated)(?![a-z0-9])")  # fmt: skip
_FOR_YOU = re.compile(r"(?<![a-z0-9])((?:sajjal|sajal|zed|7at|fawwat|fawat|ma7a|shil|ghayyar|ghayar)t(?:el|ell|l)(?:lak|lek|ek|"
                      r"o|a|on))(?![a-z0-9])")  # fmt: skip


def claimed_actions(text: str) -> list[str]:
    """The words of a reply that say it did something to a receipt ("zedta", "I've added"), in order. A sentence that is
    doubtful or negated ("it wasn't scanned", "nothing is saved as X", "yimken sajalto b esem tene") says nothing was
    done; a first-person claim ("I saved it", "sajaltellak el fatoura") is one whatever the sentence adds."""
    found: list[str] = []
    for sentence in re.split(r"[.!?;:\n]+", fold(text)):
        first_person = [m.group(1) for m in _I.finditer(sentence)] + [m.group(1) for m in _FOR_YOU.finditer(sentence)]
        if first_person:
            found += first_person
        elif not _DOUBT.search(sentence):
            found += [m.group(1) for m in _CLAIMS.finditer(sentence)]
    return list(dict.fromkeys(found))


def any_masculine(texts: Iterable[str], forms: ReplyForms) -> bool:
    return any(masculine_words(text, forms) for text in texts)
