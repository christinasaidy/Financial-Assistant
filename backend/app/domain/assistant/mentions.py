"""What the user typed, and whether a name a query uses comes from it (fine-tune 5's check 1, approved by the user
on 2026-11-25 after the offline measurement of Phase A).

The fine-tuned model sometimes fills a filter with a random name from the user's list when it does not know a word
("roz" -> bread, "benzine" -> dish soap). A name a query filters on must be found in what the user typed (this
question, the earlier questions of the chat, and the text of the assistant's own questions back), written:
- as the name itself, or one word of a several-word item name ("taxi" for "taxi ride");
- as one of its spellings in the word table (the catalogue's and her word list's: "roz" for rice), or a brand of
  the item (brand -> item: "clorox" for bleach);
- for a category: its own words ("akel barra" for Dining) or a word of any item that belongs to it (benzine ->
  fuel -> Transport); for a shop: its name or a distinctive word of it ("Mazloum"), a nickname, a word for its kind
  ("saydaliye" for every Pharmacie), or an item only it sells ("moteur" for the generator subscription);
- for an item: also a word for its kind ("tandif" for every cleaning item; "fweke" for her fruit rows).
An item the user has bought belongs to the category their own receipts give it (`bought`: item -> category, her
decision of 2026-11-25, "receipts first"); the word table's category is used only for an item they never bought.
Spellings are compared loosely: lower case, no accents, Arabizi digits (2, 3, 5, 7, 8, 9), doubled letters, plural
and final -e / -eh, an article or preposition glued on ("elroz", "bel7amod"), one wrong letter in a long word, and
Arabizi vowels (the same consonants in the same order: "3elak" and "3elke").

Known limits, measured on 2026-11-25 (agent_documentation/PROGRESS.md): a wrong name the user typed in an unrelated
earlier turn is found too (her ruling: earlier turns count as typed), and a category is found by any of its items'
words, so a swapped category is caught less often (about 85%) than a swapped item or shop (about 98%).
"""

import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

_DIGITS = {"2": "", "3": "a", "5": "kh", "7": "h", "8": "gh", "9": "q"}
_PREFIXES = ("wel", "bel", "lel", "lal", "aal", "fel", "mnel", "el", "al", "bl", "b", "w", "l")
_SUFFIXES = ("ies", "es", "s", "eh", "e", "a", "i", "et", "at", "ye", "iye", "yet", "iyet")
_ARTICLES = ("el", "al", "l", "il")
# Words of a several-word item name that do not stand for it on their own ("bill" is not "electricity bill").
_GENERIC = frozenset({
    "of", "and", "the", "with", "for", "bill", "liquid", "subscription", "set", "pack", "ride", "ticket", "paper",
    "powder", "drink", "drinks", "oil", "food", "bag", "card", "fee", "box", "piece", "mix", "sauce", "juice",
    "cream", "water", "bar", "stick", "sticks", "tablets", "pods", "spray", "el", "al",
})  # fmt: skip
# Words of a shop's name that do not pick out that shop ("Pharmacie", "Supermarket", "Abou").
_SHOP_GENERIC = frozenset({
    "pharmacie", "pharmacy", "supermarket", "supermarche", "market", "mini", "cafe", "restaurant", "el", "al", "de",
    "la", "le", "les", "the", "and", "boucherie", "librairie", "boutique", "salon", "station", "co", "home", "sports",
    "house", "shop", "store", "center", "centre", "car", "wash", "gym", "abou", "abu", "bou", "chez", "beauty",
    "cinema", "cinemas", "furn", "hay", "ishtirak", "tabac", "snack", "epicerie",
})  # fmt: skip
# Before an item word, these make it the item, not a shop named after it ("3al tawouk" is tawouk, not Malak el
# Tawouk: her ruling of 2026-11-25; "3and / aand Tawouk" is the shop).
_ITEM_MARKERS = frozenset({"aal", "al", "el", "l", "il", "on", "for", "of", "bel", "bl"})
PHARMACY_SHOP_WORDS = ("pharmacie", "pharmacy")
NAME_WORD = "word:"  # what `Mentions.item` returns for an item found only by one word of its name
# The words of nearly every question: they match a spelling only exactly, never loosely ("shaher" is the month, not
# "sha7en", a charger).
COMMON_WORDS = frozenset({
    "aday", "ade", "adesh", "adeysh", "shu", "sho", "chou", "kam", "el", "hal", "bel", "bl", "aal", "aand", "mn",
    "men", "ekher", "sarafet", "sarfet", "dafaet", "defaet", "jebet", "jebt", "mara", "marat", "shaher", "chaher",
    "shahr", "sene", "sana", "jema", "osbua", "lyom", "lyawm", "lyum", "yom", "ken", "kenet", "kent", "fi", "ma", "la", "aa", "eza",
    "kif", "lesh", "mbereh", "honik", "shtaret", "shtarayt", "how", "much", "what", "did", "spend", "spent", "many",
    "times", "this", "last", "month", "week", "year", "where", "which", "when", "there", "with", "from", "money",
    "masari", "masrouf", "fatoura", "fwatir", "fwatire", "total", "majmoua", "aktar", "shi", "kel", "ana", "ena",
    "baden", "hala", "halae", "abel", "abla", "bas", "kamen", "about", "and", "the", "for", "show", "list", "buy",
    "bought", "paid", "pay", "price", "cheapest", "most", "receipt", "receipts", "shop", "shops", "time",
})  # fmt: skip


# The words of everyday speech (her list of everyday Arabizi, the English words of the questions; generated by
# research/dataset/everyday_words.py): they never match a name loosely, only a spelling written exactly as the word is
# ("shouf" is not "sfouf", "than" is not Tahan or tahini, "lay" is not Lay's, "madi" is not Groceries). HAMZA_ONLY: the
# words the table has only through a spelling with a hamza digit ("ma2adi"): typed without the 2 they name nothing.
_EVERYDAY_FILE = Path(__file__).resolve().parents[2] / "assistant_assets" / "names" / "everyday_words.json"


def _load_everyday() -> tuple[frozenset[str], frozenset[str], frozenset[str]]:
    data = json.loads(_EVERYDAY_FILE.read_text(encoding="utf-8"))
    return frozenset(data["words"]), frozenset(data["table_words"]), frozenset(data["hamza_only"])


EVERYDAY, TABLE_WORDS, HAMZA_ONLY = _load_everyday()  # TABLE_WORDS: everyday words that are also a spelling of the table


# --- spelling ---


def _plain_words(words: Iterable[str]) -> frozenset[str]:
    return frozenset(plain for word in words for plain in words_of(word))


def fold(text: str) -> str:
    """Lower case, without accents or apostrophes."""
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("'", "").replace("’", "")


def _plain(token: str) -> str:
    if any(c.isalpha() for c in token):  # digits inside a word are Arabizi letters; a number stays a number
        token = "".join(_DIGITS.get(c, c) for c in token)
    return re.sub(r"(.)\1+", r"\1", token)


def _typed_words(text: str) -> tuple[str, ...]:
    """What the user typed as plain words: as words_of, except that a word the table only has with a hamza digit
    ("ma2adi"), typed without the 2, is no word of any name ("madi" is "last", not Groceries)."""
    return tuple(word + "+" if "2" not in token and any(found in HAMZA_ONLY for found in _suffixless(word)) else word
                 for token, word in zip(re.findall(r"[a-z0-9]+", fold(text)), words_of(text)))


@lru_cache(maxsize=65536)
def words_of(text: str) -> tuple[str, ...]:
    """The text as plain words: 'Aday sarafet 3al ROZZ?' -> ('aday', 'sarafet', 'aal', 'roz')."""
    return tuple(_plain(token) for token in re.findall(r"[a-z0-9]+", fold(text)))


def _suffixless(token: str) -> set[str]:
    found = {token}
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= (2 if suffix == "s" else 4):
            found.add(token[: -len(suffix)] + ("y" if suffix == "ies" else ""))
    return found


def _vowels(words: set[str]) -> frozenset[str]:
    return frozenset(words | {w.replace("ou", "u").replace("ei", "e").replace("ay", "e").replace("ai", "e")
                              for w in words})  # fmt: skip


@lru_cache(maxsize=65536)
def _spelling_variants(token: str) -> frozenset[str]:
    return _vowels(_suffixless(token))


@lru_cache(maxsize=65536)
def _typed_variants(token: str) -> frozenset[str]:
    """As for a spelling, and also without an Arabizi article or preposition glued on (only the user's words have
    those: a spelling such as 'almarai' must not lose its 'al')."""
    found = _suffixless(token)
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 3:
            found |= _suffixless(token[len(prefix):])
    return _vowels(found)


@lru_cache(maxsize=65536)
def is_everyday(typed: str) -> bool:
    """A word of everyday speech, or its plural / final-vowel form ("mahalet" for "mahal")."""
    return any(found in EVERYDAY or found in TABLE_WORDS for found in _suffixless(typed))


@lru_cache(maxsize=262144)
def same_word(typed: str, spelling: str) -> bool:
    """Whether a typed plain word is a way of writing a spelling's plain word. An everyday word is the spelling
    written as it is (a plural or a glued article too, from five letters: "lay" is not "lays"), and is never close
    enough to a name: not one letter off, not the same consonants ("than" is not "tahan", "shouf" is not "sfouf") unless
    the spelling's word is itself an everyday word ("akalet" for "akel"), another form of the same word."""
    if is_everyday(typed):
        if typed == spelling:
            return True
        ours, theirs = _typed_variants(typed), _spelling_variants(spelling)
        if len(typed) >= 5 and ours & theirs:
            return True
        return typed not in TABLE_WORDS and spelling in EVERYDAY and _close(typed, spelling)
    return same_word_loosely(typed, spelling)


@lru_cache(maxsize=262144)
def same_word_loosely(typed: str, spelling: str) -> bool:
    """As same_word, with no everyday-word guard: the period words ("shhour" is "months") are everyday words too."""
    ours, theirs = _typed_variants(typed), _spelling_variants(spelling)
    if ours & theirs:
        return True
    if typed in COMMON_WORDS:
        return False
    return any(_one_letter_off(a, b) or _same_consonants(a, b) for a in ours for b in theirs)


def _close(typed: str, spelling: str) -> bool:
    ours, theirs = _typed_variants(typed), _spelling_variants(spelling)
    return any(_one_letter_off(a, b) or _same_consonants(a, b) for a in ours for b in theirs)


def _one_letter_off(a: str, b: str) -> bool:
    if len(a) < 5 or len(b) < 5 or a[0] != b[0] or abs(len(a) - len(b)) > 1:
        return False
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1] <= 1


def _same_consonants(a: str, b: str) -> bool:
    if min(len(a), len(b)) < 4 or a[0] != b[0]:
        return False
    consonants_a, consonants_b = re.sub(r"[aeiouy]", "", a), re.sub(r"[aeiouy]", "", b)
    needed = 2 if min(len(a), len(b)) >= 5 else 3  # "bara" is not "bira": two consonants only in longer words
    return len(consonants_a) >= needed and consonants_a == consonants_b


COMMON_WORDS = _plain_words(COMMON_WORDS)  # as the user's words are compared ("3and" is "and")
_ITEM_MARKERS = _plain_words(_ITEM_MARKERS)


@lru_cache(maxsize=65536)
def spelling_words(spelling: str) -> tuple[str, ...]:
    words = words_of(spelling)
    while len(words) > 1 and words[0] in _ARTICLES:  # 'el moteur' is found in '3al moteur'
        words = words[1:]
    return words


def places(spelling: str, typed: Sequence[str]) -> list[int]:
    """Where a spelling starts in typed plain words (empty when it is not there)."""
    wanted = spelling_words(spelling)
    if not wanted:
        return []
    size = len(wanted)
    return [start for start in range(len(typed) - size + 1)
            if all(same_word(typed[start + k], wanted[k]) for k in range(size))]  # fmt: skip


def written(spellings: Iterable[str], typed: "Typed") -> bool:
    return any(places(spelling, chunk) for chunk in typed.chunks for spelling in spellings)


# --- the word table ---


@dataclass(frozen=True)
class ItemWords:
    category: str
    words: tuple[str, ...]
    kind: str | None = None  # the catalogue's group (cleaning, clothes, ...)
    kinds: tuple[str, ...] = ()  # kinds from her list (fruits, vegetables, dairy, nuts, ...)

    def of_kind(self, kind: str) -> bool:
        return kind == self.kind or kind in self.kinds
    sold_only_at: tuple[str, ...] = ()


@dataclass(frozen=True)
class ShopWords:
    kind: str
    category: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class LooseWord:
    """A row of her list that names no item: the category it belongs to."""

    words: tuple[str, ...]
    means: str
    category: str


@dataclass(frozen=True)
class WordTable:
    items: Mapping[str, ItemWords]
    categories: Mapping[str, tuple[str, ...]]
    category_fallback: Mapping[str, str]
    kinds: Mapping[str, tuple[str, ...]]
    words: tuple[LooseWord, ...]
    shops: Mapping[str, ShopWords]
    shop_kinds: Mapping[str, tuple[str, ...]]
    _category_spellings: dict[str, frozenset[str]] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def from_dict(cls, data: Mapping) -> "WordTable":
        """From the asset (assistant_assets/names/word_table.json). Rows marked doubtful are left out until she
        settles them."""
        return cls(
            items={name: ItemWords(entry["category"], tuple(entry["words"]), entry.get("kind"),
                                   tuple(entry.get("kinds", ())), tuple(entry.get("sold_only_at", ())))
                   for name, entry in data["items"].items()},
            categories={name: tuple(words) for name, words in data["categories"].items()},
            category_fallback=dict(data.get("category_fallback", {})),
            kinds={name: tuple(words) for name, words in data["kinds"].items()},
            words=tuple(LooseWord(tuple(row["words"]), row["means"], row["category"])
                        for row in data.get("words", ()) if not row.get("doubtful")),
            shops={name: ShopWords(entry["kind"], entry["category"], tuple(entry["words"]))
                   for name, entry in data.get("shops", {}).items()},
            shop_kinds={name: tuple(words) for name, words in data.get("shop_kinds", {}).items()},
        )  # fmt: skip

    def item_spellings(self, name: str) -> frozenset[str]:
        return self.full_spellings(name) | self.name_words(name)

    def full_spellings(self, name: str) -> frozenset[str]:
        """The item's name and its spellings in the table."""
        entry = self.items.get(name)
        return frozenset({name, *(entry.words if entry else ())})

    def name_words(self, name: str) -> frozenset[str]:
        """The words of a several-word name that stand for it on their own ("taxi" for "taxi ride")."""
        words = words_of(name)
        return frozenset(w for w in words if len(w) >= 3 and w not in _GENERIC) if len(words) > 1 else frozenset()

    def category_of(self, item: str) -> str | None:
        entry = self.items.get(item)
        return entry.category if entry else None

    def category_spellings(self, category: str, bought: Mapping[str, str] | None = None) -> frozenset[str]:
        """The words that name a category: its own, those of the items in it (a bought item by its receipts'
        category, any other by the table's), of her rows that name no item, of its kinds of shop and of item kinds."""
        bought = bought or {}
        found = set(self._fixed_category_spellings(category))
        for name, entry in self.items.items():
            if name in bought:
                if bought[name] == category:
                    found |= self.item_spellings(name)
            elif category in (entry.category, self.category_fallback.get(entry.category)):
                found |= self.item_spellings(name)
        for name, their_category in bought.items():  # the user's own items the table does not know
            if name not in self.items and their_category == category:
                found |= self.item_spellings(name)
        for kind, words in self.kinds.items():
            if self.kind_category(kind, bought) == category:
                found |= set(words)
        return frozenset(found)

    def _fixed_category_spellings(self, category: str) -> frozenset[str]:
        if category not in self._category_spellings:
            found = {category, *self.categories.get(category, ())}
            for row in self.words:
                if category in (row.category, self.category_fallback.get(row.category)):
                    found |= set(row.words)
            for shop in self.shops.values():
                if shop.category == category:
                    found |= set(self.shop_kinds.get(shop.kind, ()))
            self._category_spellings[category] = frozenset(found)
        return self._category_spellings[category]

    def kind_category(self, kind: str, bought: Mapping[str, str] | None = None) -> str | None:
        """The category most of a kind's items belong to (medicine: Health): the user's bought items by their
        receipts, the others as the table has them (with the user's categories' fallback)."""
        bought = bought or {}
        counts: dict[str, int] = {}
        for name, entry in self.items.items():
            if entry.of_kind(kind):
                category = bought.get(name) or self.category_fallback.get(entry.category, entry.category)
                counts[category] = counts.get(category, 0) + 1
        return max(counts, key=lambda c: (counts[c], c)) if counts else None

    def shop_kind(self, vendor: str) -> str | None:
        if vendor in self.shops:
            return self.shops[vendor].kind
        if any(word in words_of(vendor) for word in PHARMACY_SHOP_WORDS):
            return "pharmacy"
        return None

    def item_words(self) -> frozenset[str]:
        """Every spelling of every item (to tell an item word from a shop's name)."""
        return frozenset(spelling for name in self.items for spelling in self.item_spellings(name))


# --- what the user typed ---


@dataclass(frozen=True)
class Typed:
    """The question and the earlier questions (and the assistant's own questions back), as plain words."""

    chunks: tuple[tuple[str, ...], ...]
    raw: tuple[tuple[str, ...], ...] = ()  # the same words as the user wrote them (lower case), to quote them

    @classmethod
    def of(cls, texts: Iterable[str]) -> "Typed":
        texts = [text for text in texts if text]
        return cls(tuple(_typed_words(text) for text in texts),
                   tuple(tuple(re.findall(r"[a-z0-9]+", fold(text))) for text in texts))  # fmt: skip

    def quoted(self, chunk: int, start: int, size: int) -> str:
        source = self.raw[chunk] if self.raw else self.chunks[chunk]
        return " ".join(source[start:start + size])


# --- finding a name ---


class Mentions:
    """Whether each name a query filters on is found in what the user typed."""

    def __init__(self, table: WordTable) -> None:
        self._table = table
        self._item_words = table.item_words()
        self._by_first_word: dict[str, list[tuple[tuple[str, ...], str]]] = {}
        for item, entry in table.items.items():
            for spelling in {item, *entry.words}:
                wanted = spelling_words(spelling)
                if wanted:
                    for variant in _spelling_variants(wanted[0]):
                        self._by_first_word.setdefault(variant, []).append((wanted, item))

    @property
    def table(self) -> WordTable:
        return self._table

    def item(self, name: str, typed: Typed) -> str | None:
        """'name' when the item itself is written, its kind when only a word for its kind is, otherwise None.
        A place where another item is written exactly and longer ("zeit zaytoun" is olive oil, not oil), or exactly
        where this one is only close ("labne" is labneh, not laban), does not count."""
        if self._written_unshadowed(name, typed, self._table.full_spellings(name)):
            return "name"
        for word in sorted(self._table.name_words(name)):
            if self._written_unshadowed(name, typed, {word}):
                return NAME_WORD + word  # "protein" for "protein bars": like a kind, when several names share it
        entry = self._table.items.get(name)
        if entry is None:
            return None
        for kind in (entry.kind, *entry.kinds):
            if kind and written(self._table.kinds.get(kind, ()), typed):
                return kind
        return None

    def sharing(self, word: str, items: Sequence[str]) -> list[str]:
        """The items whose several-word name has this word ("protein": protein bars and protein powder)."""
        return [item for item in items if word in self._table.name_words(item)]

    def word_names_an_item(self, word: str, items: Sequence[str]) -> bool:
        named = {spelling_words(spelling) for item in items for spelling in self._table.full_spellings(item)}
        return spelling_words(word) in named

    def kind_word_names_no_item(self, kind: str, typed: Typed, items: Sequence[str]) -> bool:
        """A word for the kind is written that is not also a spelling of one of `items` ("fweke" is no item;
        "ahwe" is the user's coffee): then the kind means all their items of it (her ruling, 2026-11-25)."""
        named = {spelling_words(spelling) for item in items for spelling in self._table.item_spellings(item)}
        return any(spelling_words(word) not in named for word in self._table.kinds.get(kind, ())
                   if any(places(word, chunk) for chunk in typed.chunks))  # fmt: skip

    def _written_unshadowed(self, name: str, typed: Typed, spellings: Iterable[str]) -> bool:
        exact_spans = None
        for number, chunk in enumerate(typed.chunks):
            for spelling in spellings:
                wanted = spelling_words(spelling)
                for start in places(spelling, chunk):
                    end = start + len(wanted)
                    exact = all(_typed_variants(a) & _spelling_variants(b) for a, b in zip(chunk[start:end], wanted))
                    if exact_spans is None:
                        exact_spans = self._exact_spans(typed)
                    shadowed = any(other != name and n == number and s <= start and end <= e
                                   and (e - s > end - start or not exact) for n, s, e, other in exact_spans)
                    if not shadowed:
                        return True
        return False

    def _exact_spans(self, typed: Typed) -> list[tuple[int, int, int, str]]:
        """(chunk, start, end, item) for every item spelling written exactly in the typed text."""
        found = []
        for number, chunk in enumerate(typed.chunks):
            for start, word in enumerate(chunk):
                for variant in _typed_variants(word):
                    for wanted, item in self._by_first_word.get(variant, ()):
                        end = start + len(wanted)
                        if end <= len(chunk) and all(_typed_variants(a) & _spelling_variants(b)
                                                     for a, b in zip(chunk[start:end], wanted)):  # fmt: skip
                            found.append((number, start, end, item))
        return found

    def category(self, name: str, typed: Typed, bought: Mapping[str, str] | None = None) -> bool:
        return written(self._table.category_spellings(name, bought), typed)

    def vendor(self, name: str, typed: Typed) -> bool:
        whole = {name, *(self._table.shops[name].words if name in self._table.shops else ())}
        if written(whole, typed):
            return True
        kind = self._table.shop_kind(name)
        if kind and written(self._table.shop_kinds.get(kind, ()), typed):
            return True
        if any(name in entry.sold_only_at and written(self._table.item_spellings(item), typed)
               for item, entry in self._table.items.items()):  # fmt: skip
            return True
        distinctive = [word for word in words_of(name) if len(word) >= 3 and word not in _SHOP_GENERIC]
        return any(self._shop_word(word, chunk) for chunk in typed.chunks for word in distinctive)

    def _shop_word(self, word: str, chunk: Sequence[str]) -> bool:
        """A distinctive word of a shop's name, unless it is an item word written as the item ('3al tawouk')."""
        for start in places(word, chunk):
            is_item = any(same_word(chunk[start], spelling) for spelling in self._item_words
                          if len(spelling_words(spelling)) == 1)  # fmt: skip
            if not (is_item and start > 0 and chunk[start - 1] in _ITEM_MARKERS):
                return True
        return False

    def typed_items(self, typed: Typed) -> list[tuple[str, str]]:
        """(the user's word, the item it stands for) for each item word in the typed text spelled as listed (up to
        plural, final vowel and a glued article; a loose match is not sure enough to name), longer words first."""
        found: list[tuple[bool, int, str, str]] = []
        for name in self._table.items:
            for spelling in self._table.items[name].words:
                wanted = spelling_words(spelling)
                for number, chunk in enumerate(typed.chunks):
                    for start in places(spelling, chunk):
                        words = chunk[start:start + len(wanted)]
                        if all(word in COMMON_WORDS for word in words):
                            continue
                        if all(_typed_variants(a) & _spelling_variants(b) for a, b in zip(words, wanted)):
                            said = typed.quoted(number, start, len(wanted))
                            found.append((False, -len(said), said, name))
        return [(word, name) for _, _, word, name in sorted(found)]

    def typed_category_words(self, typed: Typed, categories: Iterable[str]) -> list[tuple[str, str]]:
        """(the user's words, the category) for each category's own words in the typed text ("akel barra")."""
        found = []
        for category in categories:
            for spelling in (category, *self._table.categories.get(category, ())):
                for number, chunk in enumerate(typed.chunks):
                    for start in places(spelling, chunk):
                        found.append((typed.quoted(number, start, len(spelling_words(spelling))), category))
        return found

    def typed_kinds(self, typed: Typed, bought: Mapping[str, str] | None = None) -> list[tuple[str, str, str | None]]:
        """(the user's word, the kind, its category) for each kind word in the typed text."""
        return [(typed.quoted(number, start, len(spelling_words(word))), kind, self._table.kind_category(kind, bought))
                for kind, words in self._table.kinds.items() for word in words
                for number, chunk in enumerate(typed.chunks) for start in places(word, chunk)]  # fmt: skip

    def typed_loose_words(self, typed: Typed) -> list[tuple[str, LooseWord]]:
        return [(typed.quoted(number, start, len(spelling_words(spelling))), row) for row in self._table.words
                for spelling in row.words for number, chunk in enumerate(typed.chunks)
                for start in places(spelling, chunk)]  # fmt: skip
