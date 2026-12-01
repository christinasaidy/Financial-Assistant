"""Which catalogue merchant a shop is (D078), for its logo. Pure: no I/O.

A receipt prints the shop its own way ("SPINNEYS ACHRAFIEH", "Zaatar W Zeit - Hamra", "McDonalds Dbayeh"), so a name
is compared as words: lower case, accents and apostrophes dropped ("mcdonald's" and "mcdonalds" are one word), "&" read
as "and" and "+" as "plus" ("Pull&Bear" is "Pull and Bear", "Disney+" is "Disney Plus"), everything else a space.
- A catalogue name of two words or more matches when its words appear together anywhere in the shop's name.
- A one-word name ("Spinneys", "Zara") matches only as the first word of the shop's name, or of a part of it after
  " - ", "|", "/" or ",", so "Cafe Babel Tower" does not borrow a logo by chance, while "Spinneys Achrafieh", "Zara ABC"
  and "Jnah - Dunkin" (the place first) still match.
- A one-word name that is also an ordinary word or a person's name (Happy, Enab, Mounir...: EVERYDAY_WORDS) matches
  only the whole shop name, so "Happy Burger" keeps its initials while "Claude Max" finds Claude.
- A catalogue name ending in "Lebanon" also matches without it ("Spinneys Lebanon" for "Spinneys Achrafieh").
- The longest match wins ("Em Sherif Café" over "Em Sherif"), and an exact match beats both.
None when nothing matches: the shop keeps its initial tile.
"""

import re
import unicodedata
from functools import cache

from app.domain.merchants.catalog import MERCHANTS

_SYMBOLS = {"&": " and ", "+": " plus "}
_NOT_WORD = re.compile(r"[^0-9a-z]+")
_DROPPED = re.compile(r"[’'`.]")  # McDonald's -> mcdonalds, Booking.com -> bookingcom
_COUNTRY = ("lebanon",)
# Where a receipt splits its name into parts, as in "Jnah - Dunkin" or "Zaatar W Zeit | Hamra". A hyphen counts only
# with spaces around it, so "Baskin-Robbins" stays one part.
_PARTS = re.compile(r"\s+[-–—]\s+|\s*[|/,·]\s*")
# One-word catalogue names that are also everyday words: they match only the whole shop name.
# Kept short (Christina, 2026-12-01: "Claude Max" must find Claude): only ordinary words and people's names, which
# often start other shops' names.
EVERYDAY_WORDS = frozenset({"happy", "enab", "babel", "mounir", "loris", "reserved"})


def words(name: str) -> tuple[str, ...]:
    """A name as the words it is compared by."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    plain = _DROPPED.sub("", plain)
    for symbol, word in _SYMBOLS.items():
        plain = plain.replace(symbol, word)
    return tuple(word for word in _NOT_WORD.split(plain) if word)


@cache
def _keys() -> tuple[tuple[tuple[str, ...], str], ...]:
    """Every catalogue name's words (and its words without a trailing "Lebanon"), longest first."""
    keys: list[tuple[tuple[str, ...], str]] = []
    for merchant in MERCHANTS:
        key = words(merchant)
        keys.append((key, merchant))
        if len(key) > 1 and key[-1] in _COUNTRY:
            keys.append((key[:-1], merchant))
    return tuple(sorted(keys, key=lambda item: -len(item[0])))


def _contains(shop: tuple[str, ...], key: tuple[str, ...]) -> bool:
    return any(shop[at : at + len(key)] == key for at in range(len(shop) - len(key) + 1))


def merchant_for(shop_name: str | None) -> str | None:
    """The catalogue merchant this shop is, by the rules above, or None."""
    if not shop_name:
        return None
    shop = words(shop_name)
    if not shop:
        return None
    parts = [part for part in (words(piece) for piece in _PARTS.split(shop_name)) if part]
    for key, merchant in _keys():
        if key == shop or key in parts:
            return merchant
    for key, merchant in _keys():
        if len(key) == 1:
            if key[0] not in EVERYDAY_WORDS and any(part[0] == key[0] for part in parts):
                return merchant
        elif _contains(shop, key):
            return merchant
    return None
