"""Close spellings: which of the user's own words they may mean when they type one differently (2026-11-30).

Lebanese users type the same word many ways ("argeele", "argile", "arguileh"; "terrea" for "terea"), so a word
that is not found as typed is compared, by spelling, with the user's own words. The method was chosen by
measurement (the search comparison, 2026-11-30): a weighted edit distance in which letters written for the same
sound are nearly equal (a/e, o/u/ou, ch/sh, k/q/2), together with shared three-letter pieces, found 98% of
one-letter typos (the earlier matcher 78%) and about 95% of loanwords. Meaning-based search (embeddings) was
rejected: it ranked the right item first only 25% of the time on Arabizi words, and matched most questions that
named no item at all.

Added here beyond the measured pairs, checked only by tests/domain/shared/test_spelling.py: e/i/y, z/s, 3/a and
7/h are near too, a doubled letter or a silent h costs little, and the three-letter pieces are compared on a
"sound" spelling (argeele and argile both become "argala"), without which argeele / argile scored below typos.

A close spelling is only a candidate for the user to confirm, never used in place of what they typed. A word
shorter than MIN_FUZZY_LENGTH letters is only ever found as typed: too many short words are one letter apart
("salt" and "salad" are not, but "rice" and "price" or "tea" and "pea" are).
"""

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache

MIN_FUZZY_LENGTH = 5  # letters in what was typed
# From this similarity a spelling is a candidate. In the tests, the spellings of one word score 0.66 and more
# (nargile / argileh) and different words at most 0.58 (bottle / battle, water / wafer). Known limits: a vowel
# added or left out between consonants passes (bacon / beacon, a candidate the user turns down), and a dropped
# syllable fails (frouj / farrouj).
CLOSE = 0.62
NEAR_COST = 0.2  # replacing a letter with one written for the same sound, or leaving out a doubled letter
_NOT_LATIN = re.compile(r"[^a-z0-9]+")
# Letters written for the same sound in Lebanese typing: a/e/i/y (argile, argeele), o/u (frouj, frooj),
# c/s (ch and sh: chawarma, shawarma), z/s (kaizer, kaiser), k/q/2 (qahwe, 2ahwe, kahwe), 3/a (za3tar, zaatar),
# 7/h (ma7al, mahal).
_NEAR = frozenset({frozenset(pair) for pair in ("ae", "ei", "iy", "ou", "cs", "zs", "kq", "k2", "q2", "a3", "h7")})


def fold(text: str) -> str:
    """Lower case Latin letters and digits without accents (nescafé is nescafe), words separated by one space."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(_NOT_LATIN.sub(" ", plain).split())


def similarity(typed: str, written: str) -> float:
    """How close two spellings are, from 0 to 1 (1: the same letters): the mean of the weighted edit distance (as
    a share of the longer spelling) and the share of three-letter pieces of their sound spellings in common."""
    a, b = fold(typed), fold(written)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    edits = 1 - _distance(a, b) / max(len(a), len(b))
    return (max(edits, 0.0) + _trigrams(_sound(a), _sound(b))) / 2


def score(typed: str, spellings: Iterable[str]) -> float:
    """How close what the user typed is to the closest of `spellings`: to a whole spelling, to any run of as many
    words in it ("argeele" against "tfe7tein argile" is its word "argile"), in any word order ("pepsi diet").
    1 when it is one of their words as typed; 0 when it is not and is shorter than MIN_FUZZY_LENGTH letters."""
    a = fold(typed)
    if not a:
        return 0.0
    size = len(a.split())
    best = 0.0
    for spelling in spellings:
        words = fold(spelling).split()
        if not words:
            continue
        runs = {" ".join(words[start : start + size]) for start in range(max(len(words) - size + 1, 1))}
        runs.add(" ".join(words))
        if a in runs:
            return 1.0
        if len(a.replace(" ", "")) < MIN_FUZZY_LENGTH:
            continue
        for run in runs:
            best = max(best, similarity(a, run), similarity(_sorted(a), _sorted(run)) if size > 1 else 0.0)
    return best


def is_close(typed: str, spellings: Iterable[str]) -> bool:
    """Whether one of `spellings` is a candidate for what the user typed."""
    return score(typed, spellings) >= CLOSE


def _sorted(words: str) -> str:
    return " ".join(sorted(words.split()))


def _cost(x: str, y: str) -> float:
    if x == y:
        return 0.0
    return NEAR_COST if frozenset((x, y)) in _NEAR else 1.0


def _drop_cost(word: str, at: int) -> float:
    """Leaving out one letter: cheap for a doubled letter (terrea, terea) and for the u of ou (frouj, froj)."""
    letter = word[at]
    before = word[at - 1] if at > 0 else ""
    after = word[at + 1] if at + 1 < len(word) else ""
    if letter in (before, after) or (letter == "u" and before == "o") or (letter == "o" and after == "u") or (
        letter == "h" and at > 0
    ):
        return NEAR_COST
    return 1.0


@lru_cache(maxsize=4096)
def _distance(a: str, b: str) -> float:
    previous = [0.0]
    for j in range(len(b)):
        previous.append(previous[-1] + _drop_cost(b, j))
    for i in range(len(a)):
        current = [previous[0] + _drop_cost(a, i)]
        for j in range(len(b)):
            current.append(
                min(
                    previous[j + 1] + _drop_cost(a, i),
                    current[j] + _drop_cost(b, j),
                    previous[j] + _cost(a[i], b[j]),
                )
            )
        previous = current
    return previous[-1]


# Spellings of one sound, written the same way before three-letter pieces are compared.
_DIGRAPHS = (("ch", "s"), ("sh", "s"), ("ck", "k"), ("ou", "o"), ("gh", "g"))
_SOUND = str.maketrans({"e": "a", "i": "a", "y": "a", "u": "o", "q": "k", "2": "k", "z": "s", "c": "k", "3": "a",
                        "7": "h"})  # fmt: skip
_DOUBLED = re.compile(r"(.)\1+")


def _sound(word: str) -> str:
    for spelled, sound in _DIGRAPHS:
        word = word.replace(spelled, sound)
    word = word.translate(_SOUND)
    word = word[:1] + word[1:].replace("h", "")  # a silent h: labneh / labne, arghile / argile
    return _DOUBLED.sub(r"\1", word)  # doubled letters: terrea / terea


def _trigrams(a: str, b: str) -> float:
    left, right = _pieces(a), _pieces(b)
    return len(left & right) / len(left | right)


def _pieces(word: str) -> frozenset[str]:
    padded = f"  {word} "
    return frozenset(padded[i : i + 3] for i in range(len(padded) - 2))
