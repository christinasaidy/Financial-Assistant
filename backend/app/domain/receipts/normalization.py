import re
from collections.abc import Sequence
from decimal import Decimal

# Sizes are stored in a base unit so prices can be compared per size (scope section 5.1).
BASE_UNITS = ("ml", "g", "pcs")

_UNIT_FACTORS: dict[str, tuple[str, int]] = {
    "ml": ("ml", 1),
    "cl": ("ml", 10),
    "l": ("ml", 1000),
    "g": ("g", 1),
    "kg": ("g", 1000),
    "pcs": ("pcs", 1),
    "pc": ("pcs", 1),
    "piece": ("pcs", 1),
    "pieces": ("pcs", 1),
}


def normalize_product_name(raw: str | None) -> str | None:
    """Lower-case and collapse spaces. Used only for item lookups and category memory."""
    if raw is None:
        return None
    name = " ".join(raw.lower().split())
    return name or None


# --- Stable item names (feature/better-item-names, approved by the user 2026-10-16) ---
# Since 2026-11-30 (Christina's decision) the name is specific ("diet pepsi", "argileh two apples"), the generic
# group is the line's `kind` ("soda", "tobacco"), and `search_words` are what a user may type for it. Size and
# small/large are still not part of a name. The code below enforces what it can and makes matching stable.

MAX_NAME_WORDS = 3  # only names this short are offered to the model for reuse
_SIZE_WORDS = frozenset({"small", "medium", "large", "big"})
# A number glued to a size unit: "1l", "1.5L", "500g", "7pc", "6pcs". A number alone ("7 up") is not a size.
_SIZE_TOKEN = re.compile(r"\d+(?:[.,]\d+)?(?:" + "|".join(sorted(_UNIT_FACTORS, key=len, reverse=True)) + ")")


def clean_extracted_name(raw: str | None) -> str | None:
    """The model's name, normalised, without size words or size tokens. None if nothing is left."""
    name = normalize_product_name(raw)
    if name is None:
        return None
    words = [word for word in name.split() if word not in _SIZE_WORDS and not _SIZE_TOKEN.fullmatch(word)]
    return " ".join(words) or None


def name_key(name: str) -> str:
    """What two names must share to be the same product: the same words, in any order. Never a part of a name:
    "water" and "water heater" have different keys."""
    return " ".join(sorted(name.lower().split()))


def match_known_name(name: str | None, known_names: Sequence[str]) -> str | None:
    """The user's existing spelling of the same name (same words, any order), else the name itself."""
    if name is None:
        return None
    key = name_key(name)
    return next((known for known in known_names if name_key(known) == key), name)


def names_for_prompt(names: Sequence[str], limit: int) -> list[str]:
    """The user's names to offer the model for reuse: in the given order (most recently used first), skipping
    names longer than MAX_NAME_WORDS (older, less generic ones), at most `limit`."""
    return [name for name in names if len(name.split()) <= MAX_NAME_WORDS][:limit]


def normalize_brand(raw: str | None) -> str | None:
    """Brands are compared ignoring case and spacing, like names."""
    return normalize_product_name(raw)


def normalize_kind(raw: str | None) -> str | None:
    """A kind ("soda") is compared like a name."""
    return clean_extracted_name(raw)


MAX_SEARCH_WORDS = 10  # as the database allows (migration 0013)
MAX_SEARCH_WORD_LENGTH = 40
# Latin letters and digits (Arabizi writes sounds with 2, 3, 5, 7, 8, 9), with inner spaces, hyphens, apostrophes.
_SEARCH_WORD = re.compile(r"[a-z0-9](?:[a-z0-9' -]*[a-z0-9])?")


def normalize_search_words(raw: Sequence[str] | None) -> tuple[str, ...]:
    """The words a user may type for an item: lower case, each once, in Latin letters only (anything else, such as
    Arabic letters, is dropped: the printed text already has it), at most MAX_SEARCH_WORDS."""
    words: list[str] = []
    for word in raw or ():
        cleaned = " ".join(str(word).lower().split())
        if _SEARCH_WORD.fullmatch(cleaned) and len(cleaned) <= MAX_SEARCH_WORD_LENGTH and cleaned not in words:
            words.append(cleaned)
    return tuple(words[:MAX_SEARCH_WORDS])


MAX_PRINTED_LATIN_LENGTH = 200
_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_NOT_PRINTED_LATIN = re.compile(r"[^a-z0-9' ]+")


def has_arabic(text: str | None) -> bool:
    return bool(text and _ARABIC.search(text))


def normalize_printed_latin(raw: str | None, description: str) -> str | None:
    """The printed text in Latin letters, as people type it ("tfe7tein argile" for "تفاحتين ارغيلة"), for finding
    the line by spelling: lower case, Latin letters, digits and apostrophes only. Only for a line printed in Arabic
    letters: a line printed in Latin letters is its own Latin form, so anything else returns None."""
    if raw is None or not has_arabic(description):
        return None
    cleaned = " ".join(_NOT_PRINTED_LATIN.sub(" ", str(raw).lower()).split())[:MAX_PRINTED_LATIN_LENGTH].strip()
    return cleaned or None


# Words only joining two things in a name: dropped first when the reader's name is too long.
_JOINING_WORDS = frozenset({"and", "with", "w", "of", "&", "+"})


def shorten_name(name: str | None) -> str | None:
    """A name the reader made longer than MAX_NAME_WORDS words (it is told not to): without joining words
    ("chicken kaizer and markouk" is "chicken kaizer markouk"), then its first MAX_NAME_WORDS words. Names the
    user types are never shortened."""
    if name is None or len(name.split()) <= MAX_NAME_WORDS:
        return name
    words = [word for word in name.split() if word not in _JOINING_WORDS] or name.split()
    return " ".join(words[:MAX_NAME_WORDS])


def normalize_size(amount: Decimal | None, unit: str | None) -> tuple[Decimal | None, str | None]:
    """Convert a size to its base unit. Anything missing or unrecognised becomes (None, None)."""
    if amount is None or unit is None or amount <= 0:
        return None, None
    try:
        base_unit, factor = _UNIT_FACTORS[unit.strip().lower()]
    except KeyError:
        return None, None
    return amount * factor, base_unit
