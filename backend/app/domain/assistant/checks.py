"""The checks on what the SQL step meant (fine-tune 5, approved by the user on 2026-11-25; her rulings of the same day
on the examiner's questions are noted where they apply).

They work like the date and size checks: a reply that breaks one is sent back to the model with a reason it can act
on (the one repair), and the reason is written for the model, in English. They read only what the query filters on
(`QueryFacts`, read from the SQL by the infrastructure), what the user typed and the user's names:
1. Names the user mentioned: every item, category and shop the query filters on must come from what the user typed
   (mentions.py), and so must a name it leaves out ("NOT IN ('Carrefour')"), apart from what the prompt's rules leave
   out themselves (bills, subscriptions, the rounding line). A kind word ("mawed el tandif", "fweke", "mkassarat")
   must take all of the user's items of that kind; a word that names one of their items ("ahwe": their coffee) may
   take that item alone (her ruling, 2026-11-25). A bought item's category is the one its receipts give it. A category the user made (Housing) may stand for one the word table knows but they do
   not have ("ajar" with no Rent category). After the repair, the app asks the user itself (`NotMentioned.question`).
2. The category of a word (check 2): the reason says which category a word belongs to when the user has no item for
   it ("the user has no 'fuel' item; fuel belongs to the category Transport"), from the word table. Only categories
   that stand for the thing itself count; a broad one (Groceries, Household, Shopping, Dining) would answer a
   different question ("djej" with no chicken item is not all their groceries: the app asks).
3. Pharmacies: "el saydaliye" / "the pharmacy" with no name is one shop: with two or more, ask which, naming them (a
   query that adds them up, by name or as the Health category, or picks one is sent back), unless the user already
   chose earlier in the chat (then that choice); with one, that one (a question back is sent back).
   "el saydaliyet" / "pharmacies" / "a pharmacy" is all of them: a question back, or a query that leaves one out,
   is sent back. "saydaliyet Nassar" is that one shop: a query that adds another is sent back. When the repair
   still does not ask which pharmacy, the app asks itself, naming them (`PharmacyUnclear.question`); with one
   pharmacy, a repair that asks again goes through as it is (`OnePharmacy`).
4. Filters kept in a chat: a short follow-up that names no period or currency of its own keeps the previous turn's
   period and its "only USD / only LBP" choice; a query that drops or changes them is sent back. It does not apply
   when the follow-up names a period, a currency or all time ("kel shi", "men awal ma sajalet"), or sets its own
   ("the last time", "when", "usually"). A short answer to a question back ("Nassar") keeps the period the question
   before it named ("... hal sene?").
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.domain.assistant.errors import QueryRejected
from app.domain.assistant.mentions import (
    COMMON_WORDS,
    NAME_WORD,
    Mentions,
    Typed,
    WordTable,
    fold,
    places,
    same_word_loosely,
    spelling_words,
    words_of,
    written,
)
from app.domain.assistant.prompt import Exchange, UserNames

# --- what a query filters on (read from the SQL by the infrastructure) ---


@dataclass(frozen=True)
class NameFilter:
    column: str  # item_name, category or vendor
    value: str


class Money(StrEnum):
    """Which amounts a query returns."""

    NONE = "none"  # no amounts (a count, a date)
    BOTH = "both"  # each currency, or the paid amount
    USD = "usd"  # only the USD values ("bel dollar")
    LBP = "lbp"  # only the LBP values ("bel lira")


@dataclass(frozen=True)
class QueryFacts:
    names: tuple[NameFilter, ...] = ()  # the names it keeps (=, IN)
    left_out: tuple[NameFilter, ...] = ()  # the names it leaves out (<>, NOT IN): "w ghayro?" names them too
    dated: bool = False  # it has a condition on receipt_date
    period: tuple[date | None, date | None] | None = None  # its first and last day, when they can be read
    money: Money = Money.NONE
    currency: str | None = None  # currency = 'LBP' (the receipts paid in lira)
    latest: bool = False  # the latest rows only (ORDER BY receipt_date DESC with a LIMIT)
    shape: str = "other"  # "list" (purchase lines, no sums) or "total" (sums or counts with no item column)

    def values(self, column: str) -> list[str]:
        return [name.value for name in self.names if name.column == column]


# --- what the user typed ---


@dataclass(frozen=True)
class Asked:
    question: str
    history: Sequence[Exchange] = ()

    @property
    def typed(self) -> Typed:
        """The question, the earlier questions and the assistant's own questions back (a reply naming two
        pharmacies lets the user answer "el tnen")."""
        texts = [self.question]
        for exchange in self.history:
            texts.append(exchange.question)
            if exchange.reply.startswith(("CLARIFY:", "REPLY:")):
                texts.append(exchange.reply.split(":", 1)[1])
        return Typed.of(texts)

    @property
    def shown(self) -> Typed:
        """What the app showed in this chat (its answers), for the names a "w ghayro?" leaves out."""
        return Typed.of([exchange.shown for exchange in self.history if exchange.shown])


class AppAsks(QueryRejected):
    """A reply sent back with the question the app asks the user itself when the repair fails the same way."""

    def __init__(self, message: str, question: str) -> None:
        super().__init__(message)
        self.question = question


class AppReplies(AppAsks):
    """A short reply sent back (a masculine form, a repeat): after the repair the app shows `question` as a REPLY."""


class AppRefuses(AppAsks):
    """A reply sent back for claiming it did something (added a receipt): after the repair the app refuses itself."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "")


class NotMentioned(AppAsks):
    """A name the user never mentioned (check 1). `name` is that name (check_query lets the query run and returns it)."""

    def __init__(self, message: str, question: str, name: str = "") -> None:
        super().__init__(message, question)
        self.name = name


class SomeOfAKind(QueryRejected):
    """Some of the user's items of a kind word in the question, not all of them ("sader djej" answered with chicken
    breast only). Like NotMentioned, check_query lets the query run and returns `name`, the item it picked, for the
    answer to say (her decision, 2026-12-08: on the exam it refused 8 right answers, 7 of them a specific item she
    named, and in her real chats it never helped)."""

    def __init__(self, message: str, name: str) -> None:
        super().__init__(message)
        self.name = name


class OnePharmacy(QueryRejected):
    """A question back about "el saydaliye" when the user has only one pharmacy (check 3). If the repair asks again,
    that question goes through as it is: the app never writes the query itself (the lead's decision, 2026-11-25)."""


class PharmacyUnclear(AppAsks):
    """"el saydaliye" with no name when the user has two or more pharmacies (check 3): the app asks which, naming
    them (the lead's decision for her, 2026-11-25)."""


# --- 1 and 2: names the user mentioned, and the category of a word ---

BROAD_CATEGORIES = frozenset({"Groceries", "Household", "Shopping", "Dining"})
# Every user's categories (backend/migrations/versions/0001_initial_schema.py).
DEFAULT_CATEGORIES = frozenset({"Groceries", "Dining", "Transport", "Utilities", "Health", "Shopping", "Entertainment",
                                "Household"})  # fmt: skip
_NOT_MENTIONED = "is not something the user mentioned"
_DEFAULT_WAY = ("if their word is not one of their items, use the category it belongs to, or reply CLARIFY that you "
                "cannot find it")  # fmt: skip


def check_names(facts: QueryFacts, asked: Asked, names: UserNames, mentions: Mentions,
                bought: Mapping[str, str] | None = None, own: Mapping[str, Sequence[str]] | None = None) -> None:  # fmt: skip
    """`bought`: the category the user's receipts give each item they bought (receipts first). `own`: the words saved
    with each of the user's items (see `_own_word_written`)."""
    typed = asked.typed
    missing: list[NameFilter] = []
    kinds: dict[str, set[str]] = {}
    left_out = [name for name in facts.left_out
                if not _left_out_by_rule(name, mentions.table) and not _was_shown(name, asked, mentions)]  # fmt: skip
    for name in (*facts.names, *left_out):
        if name.column == "item_name":
            found = mentions.item(name.value, typed)
            if found is None and own and _own_word_written(name.value, own, names, mentions, typed):
                found = "name"
            if found is None:
                found = _table_word_in_name(name.value, names, mentions, typed)
            if found is None:
                missing.append(name)
            elif found != "name":
                kinds.setdefault(found, set()).add(name.value)
        elif name.column == "category" and not mentions.category(name.value, typed, bought) and not (
                name.value in own_categories(names, mentions.table) and _missing_category_named(typed, names, mentions)):
            missing.append(name)
        elif name.column == "vendor" and not mentions.vendor(name.value, typed):
            missing.append(name)
    chosen = set(facts.values("item_name"))
    if missing:
        first = missing[0]
        word, way = _the_way(first, asked, names, mentions, bought, chosen)
        label = {"item_name": "item", "category": "category", "vendor": "shop"}[first.column]
        raise NotMentioned(f"'{first.value}' ({label}) {_NOT_MENTIONED}; {way}", app_question(asked.question, word),
                           first.value)
    _check_kind_not_category(facts, asked, names, mentions, bought, chosen)
    for kind in sorted(kinds):
        if kind.startswith(NAME_WORD):  # one word several of the user's names share ("protein") is like a kind
            word = kind[len(NAME_WORD):]
            all_of_kind = mentions.sharing(word, names.items)
            if len(all_of_kind) < 2 or mentions.word_names_an_item(word, names.items):
                continue
            kind = f"'{word}'"
        elif not mentions.kind_word_names_no_item(kind, Typed.of([asked.question]), names.items):
            continue  # no kind word in this question (a follow-up keeps the earlier query's items), or the word is
            # one of the user's items ("ahwe"): that item alone is an answer
        else:
            all_of_kind = [item for item in names.items if _of_kind(mentions.table, item, kind)]
        left_out = [item for item in all_of_kind if item not in chosen]
        if left_out:
            listed = ", ".join(f"'{item}'" for item in all_of_kind)
            picked = next((item for item in all_of_kind if item in chosen), min(chosen) if chosen else "")
            raise SomeOfAKind(f"The user asked about all their {kind} items, not only some: use item_name IN "
                              f"({listed})", picked)  # fmt: skip


def _own_word_written(item: str, own: Mapping[str, Sequence[str]], names: UserNames, mentions: Mentions,
                      typed: Typed) -> bool:  # fmt: skip
    """Whether the user typed a word saved with this item on their receipts (the reader's search words, the printed
    text in Latin letters), unless `_specific` leaves it out: "tfe7tein" for argileh two apples, "7up" for her pepsi
    line printed "PEPSI 7UP MIRNDA" as well as for her 7up (her receipts, 2026-12-02)."""
    return written([word for word in own.get(item, ()) if _specific(word, names, mentions)], typed)


def _specific(word: str, names: UserNames, mentions: Mentions) -> bool:
    """Left out: question words ("price", "total") and one- and two-letter words (a size); a brand or shop of hers
    (a brand or shop filter answers it: "aoun" on her rice and beans), unless it is also one of her items' names
    ("7up"); a kind or a category word; and the table's word for an item she never bought whose name is in several of
    her items' names ("djej", the table's chicken, in four of hers: `_table_word_in_name` asks for all of them)."""
    plain = words_of(word)
    if not plain or all(len(part) < 3 or part in COMMON_WORDS for part in plain):
        return False
    if any(words_of(brand) == plain for brand in names.brands) and not any(words_of(item) == plain
                                                                          for item in names.items):  # fmt: skip
        return False
    alone = Typed.of([word])
    if any(mentions.vendor(shop, alone) for shop in {*mentions.table.shops, *names.vendors}):
        return False
    if any(_in_several(other, names) for _, other in mentions.typed_items(alone) if other not in names.items):
        return False
    return not (mentions.typed_kinds(alone) or mentions.typed_category_words(alone, mentions.table.categories))


def _in_several(other: str, names: UserNames) -> bool:
    words = set(words_of(other))
    return sum(words <= set(words_of(mine)) for mine in names.items) >= 2


def _table_word_in_name(item: str, names: UserNames, mentions: Mentions, typed: Typed) -> str | None:
    """The user typed the table's word for an item they never bought, and that item's name is a word of this item's
    name: "djej" (the table's chicken) for chicken box. Like the word "chicken" itself, it then stands for all of the
    user's items with that word in their name (check_names asks for all of them)."""
    for _, other in mentions.typed_items(typed):
        other_words = words_of(other)
        if other not in names.items and len(other_words) == 1 and other_words[0] in mentions.table.name_words(item):
            return NAME_WORD + other_words[0]
    return None


# What the prompt's rules leave out on their own (bills, subscriptions and rides are not visits; the rounding line).
# Her call of 2026-12-05: the Subscriptions category (D065) and ride apps are not places; delivery apps are.
_RULE_CATEGORIES = frozenset({"Utilities", "Subscriptions", "Tax, discounts & rounding"})
_RULE_VENDORS = frozenset({"Netflix", "Shahid", "Anghami", "Spotify", "Uber", "Bolt", "Allo Taxi"})
_RULE_SHOP_KINDS = frozenset({"subscription", "utility", "taxi"})


def _left_out_by_rule(name: NameFilter, table: WordTable) -> bool:
    if name.column == "category":
        return name.value in _RULE_CATEGORIES
    if name.column == "vendor":
        return name.value in _RULE_VENDORS or table.shop_kind(name.value) in _RULE_SHOP_KINDS
    return False


def _of_kind(table: WordTable, item: str, kind: str) -> bool:
    entry = table.items.get(item)
    return entry is not None and entry.of_kind(kind)


def _kinds_owned(question: str, names: UserNames, mentions: Mentions,
                 bought: Mapping[str, str] | None = None) -> list[tuple[str, str, list[str]]]:  # fmt: skip
    """(the user's word, the kind, the user's items of that kind) for each kind word in the question that the user
    has items of ("tyeb": their shoes and socks)."""
    found = []
    for word, kind, _ in mentions.typed_kinds(Typed.of([question]), bought):
        own = [item for item in names.items if _of_kind(mentions.table, item, kind)]
        if own and all(word != w for w, _, _ in found):
            found.append((word, kind, own))
    return found


def _use_kind(word: str, kind: str, own: Sequence[str]) -> str:
    listed = ", ".join(f"'{item}'" for item in own)
    return f"the user's word '{word}' is their {kind}: use item_name IN ({listed})"


def _the_way(name: NameFilter, asked: Asked, names: UserNames, mentions: Mentions,
             bought: Mapping[str, str] | None = None, chosen: set[str] | frozenset[str] = frozenset(),
             ) -> tuple[str | None, str]:  # fmt: skip
    """The user's word the query should have used (for the app's question back) and what to do instead, from the
    new question's own words only (an earlier turn's word may be about something else).

    A kind word the user has items of comes first, and is never "not found": "tyeb" is their shoes and socks, not the
    Shopping category (which also holds their perfume) and not "no clothes" (C1, 2026-11-25). The app's own question
    then names no word, since it has found something."""
    words = Typed.of([asked.question])
    owned = _kinds_owned(asked.question, names, mentions, bought)
    for word, kind, own in owned:
        if not set(own) <= set(chosen):
            return None, _use_kind(word, kind, own)
    owned_words = {word for word, _, _ in owned}
    for word, category in mentions.typed_category_words(words, names.categories):
        if word in owned_words:
            continue
        if name.column != "category" or name.value != category:
            return word, f"the user's words '{word}' are the category {category}: use category = '{category}'"
    for word, item in mentions.typed_items(words):
        if item in names.items and item != name.value:
            return word, f"the user's word '{word}' is their item '{item}': use item_name = '{item}'"
        if item not in names.items:
            return word, _fallback(word, item, mentions.table.category_of(item), names, mentions.table)
    for word, kind, category in mentions.typed_kinds(words, bought):
        has_one = any(_of_kind(mentions.table, item, kind) for item in names.items)
        if not has_one:
            return word, _fallback(word, kind, category, names, mentions.table)
    for word, row in mentions.typed_loose_words(words):
        if word in owned_words:
            continue
        return word, _fallback(word, row.means.lower(), row.category, names, mentions.table)
    return None, _DEFAULT_WAY


def _check_kind_not_category(facts: QueryFacts, asked: Asked, names: UserNames, mentions: Mentions,
                             bought: Mapping[str, str] | None, chosen: set[str]) -> None:  # fmt: skip
    """A category the query keeps only because of a kind word the user has items of ("tyeb" -> Shopping, which also
    holds their perfume) is sent back: the kind word takes the user's items of that kind (C1, 2026-11-25)."""
    categories = facts.values("category")
    if not categories:
        return
    for word, kind, own in _kinds_owned(asked.question, names, mentions, bought):
        if set(own) <= chosen:
            continue
        without = _blanked(asked.typed, mentions.table.kinds.get(kind, ()))
        for category in categories:
            if not mentions.category(category, without, bought):
                way = _use_kind(word, kind, own)
                raise QueryRejected(f"{way[0].upper()}{way[1:]}, not the whole {category} category")


def _blanked(typed: Typed, spellings: Sequence[str]) -> Typed:
    """The typed words with every spelling of a word blanked out."""
    chunks = []
    for chunk in typed.chunks:
        words = list(chunk)
        for spelling in spellings:
            size = len(spelling_words(spelling))
            for start in places(spelling, chunk):
                words[start:start + size] = [""] * size
        chunks.append(tuple(words))
    return Typed(tuple(chunks))


def _was_shown(name: NameFilter, asked: Asked, mentions: Mentions) -> bool:
    """A name the app's earlier answer in this chat showed ("pizza" in "aktar shi kenet pizza ($39.15)")."""
    shown = asked.shown
    if not shown.chunks:
        return False
    spellings = {name.value}
    if name.column == "item_name":
        spellings |= mentions.table.item_spellings(name.value)
    return written(spellings, shown)


def _fallback(word: str, thing: str, category: str | None, names: UserNames, table: WordTable) -> str:
    category = table.category_fallback.get(category, category) if category not in names.categories else category
    if category and category in names.categories and category not in BROAD_CATEGORIES:
        called = word if word == thing else f"{word} ({thing})"
        return f"the user has no '{thing}' item; {called} belongs to the category {category}: use category = '{category}'"
    return f"the user has no '{thing}' item: reply CLARIFY that you cannot find {word}{_or_own(names, table)}"


def own_categories(names: UserNames, table: WordTable) -> list[str]:
    """The categories the user made (Housing, Kids): the word table cannot know what they hold."""
    known = set(table.categories) | {entry.category for entry in table.items.values()} | set(table.category_fallback)
    known |= DEFAULT_CATEGORIES | {"Uncategorized", "Tax, discounts & rounding"}
    return [category for category in names.categories if category not in known]


def _or_own(names: UserNames, table: WordTable) -> str:
    own = own_categories(names, table)
    return f", or use one of their own categories ({', '.join(own)}) if it holds it" if own else ""


def _missing_category_named(typed: Typed, names: UserNames, mentions: Mentions) -> bool:
    """The user named a category they do not have by its own words ("ajar" with no Rent category): one they made
    may hold it."""
    missing = [c for c in mentions.table.categories if c not in names.categories]
    return bool(mentions.typed_category_words(typed, missing))


def fallback_for(value: str, names: UserNames, table: WordTable) -> str | None:
    """For a name the user does not have (the old name rule): the category to use instead, when the word table
    knows one ("fuel" -> Transport), or None."""
    if value in table.items:
        return _fallback(value, value, table.items[value].category, names, table)
    for row in table.words:
        if fold(value) in (fold(row.means), *map(fold, row.words)):
            return _fallback(value, value, row.category, names, table)
    if value in table.categories or fold(value) in map(fold, table.categories):
        return f"the user has no '{value}' category: reply CLARIFY that you cannot find {value}{_or_own(names, table)}"
    return None


# --- the app's own question back (after the repair failed check 1) ---

# Her approved forms (lebanese-arabizi-grammar-notes 2026-11-21: "ma la2ayt wala fatoura bi X", for an item "fiya X"
# (her fix of 2026-11-25); "shu heda bel zabt?";
# neutral "7a2 shu bel zabt? fi tafasil aktar?"). The user's gender is not given, so none says "you". ⚠ still to be
# confirmed by her as one sentence.
ARABIZI_NOT_FOUND = "ma la2ayt wala fatoura fiya {word}. shu heda bel zabt?"
ARABIZI_WHICH = "7a2 shu bel zabt? fi tafasil aktar?"
ENGLISH_NOT_FOUND = "I can't find any receipts with {word}. Which item do you mean?"
ENGLISH_WHICH = "I can't find that on your receipts. Which item, shop or category do you mean?"
_ENGLISH = frozenset({
    "how", "much", "what", "did", "i", "my", "the", "on", "in", "at", "spend", "spent", "many", "times", "this",
    "last", "month", "week", "year", "was", "is", "of", "for", "and", "from", "to", "do", "does", "show", "me",
    "buy", "bought", "list", "pay", "paid", "when", "where", "which", "go", "went", "get", "got", "with", "there",
    # 2026-11-28: "thanks a lot" read as Arabizi, because "a" is also how "aa" / "3a" folds.
    "thanks", "thank", "you", "hello", "hey", "please", "lot", "can", "are", "that", "it", "not", "have", "tell",
    "give", "any", "all",
})  # fmt: skip
_ARABIZI = frozenset({
    "aday", "ade", "adesh", "adeysh", "shu", "sho", "chou", "kam", "w", "el", "hal", "bel", "bl", "aal", "aand",
    "mn", "men", "ekher", "sarafet", "sarfet", "dafaet", "jebet", "mara", "shaher", "sene", "jema", "lyom", "lyawm", "lyum", "ken",
    "kenet", "fi", "ma", "la", "aa", "ala", "eza", "baden", "kif", "lesh", "mbereh", "honik", "jebt", "shtaret",
    # 2026-11-26 ("badi fawit fatoura" read as English): 6 more of 12,143 training questions right, 0 wrong. Not
    # "hay": it is in the shop name "Ishtirak el Hay".
    "badi", "badde", "bade", "baddi", "bede", "fatoura", "fatura", "fetura", "fwatir", "fwetir", "fawatir", "hayda", "hayde",
    "heda", "hede", "fie", "fiye", "fini", "zid", "zidle", "zedle", "fawit", "fawet", "shil", "ma7e", "ghayyer",
    "ghayer", "eendak",
    # 2026-11-26, ft6 batch 2's requests ("fik tshil fatourit Dunkin?" read as English): 5 more of 15,657 training
    # questions right, 0 wrong.
    "fik", "fike", "tshil", "tshile", "fatourit", "fetoura", "fetourit", "tzidle", "tzid", "hotele", "hotle", "sajel",
    "sajjel", "3adelle", "dfa3le", "7jezle", "hjezle", "zakerne", "b3atle", "eb3atle", "7awelle", "7awele",
    "tetloble", "totlobli",
    # 2026-11-28, everyday words: the list above only knew receipt words, so "tamem merci", "Eh", "bas Panadol" and
    # "enta robot?" read as English and the app's own messages came out in English. Every word is in at least 15
    # Arabizi training questions and in no English one, and is no shop, item or category name. Measured on the
    # fine-tune 6 mix's distinct questions, with the English words added above: Arabizi read as English 163 -> 48 of
    # 7,406 (training) and 40 -> 11 of 1,092 (validation, not used to pick the words); English read as Arabizi
    # 10 -> 4 of 4,088 and 1 -> 0 of 671; 1,602 public Lebanese tweets read as English 419 -> 329. Left out on purpose: "helo" (it folds to "Hello"), and words that are also
    # English ("he", "ha", "ab", "tab", "min", "zed", "kent").
    "merci", "bas", "bs", "eh", "khalas", "ktir", "kifak", "kifik", "aya", "enta", "ente", "yala", "hek", "shi",
    "arkhas", "aw", "wala", "tayeb", "ahsan", "kel", "aghla", "lezem", "khaberne", "masroufe", "masrouf", "masarife",
    "masari", "aktar", "wen", "wayn", "wain", "shtarayt", "shtrit", "aref", "msh", "mish", "mesh", "shefle", "sar",
    "eshtri", "hala2", "rehet", "ro7t", "nhar", "fwatire", "ma7al", "madi", "shouf", "shuf", "jebto", "yom", "tene",
    "7abe", "jib", "ruh", "wa7ad", "marat", "aymta", "emta", "mat3am", "ghrad", "kamen", "yali", "sarle", "azde",
    "eno", "bayn", "sert", "tamem", "yeslamo", "yislamo", "marhaba", "hon", "tnayn",
    # the shock word in the forms that stand alone (her ruling, 2026-11-28): read as English, the app's reply to
    # them came out in English. Not "er": it is an English filler too, and "w er" is already Arabizi by its "w".
    "wer", "wayr", "ayr",
    "waet",  # time (her word, 2026-11-28); "wa2et" is Arabizi by its "2"
    # her lines of 2026-11-29 (limits, the second and third, lazy mixed lines): "akbar 10 fwetir mn this year" read
    # as English, so its answer would have come in English
    "akbar", "asghar", "eendi", "eendo", "masrufe", "meshtriye", "meshtere", "meshtriyeton", "jeybe", "jeyeb", "tahet",
    "telet", "khames", "khamis", "awlak", "badil", "badelon", "ley", "aali", "halaed", "ghayri", "ghair", "ghayr",
    "aalam", "shakhes", "shakhs", "hayala", "osas", "mataam", "ekli", "akalt", "saraft", "shtarayto", "besrof",
    "esrof", "staamalt", "aaml", "khafif", "nes", "akl", "kafele",
    # her friend's chat (2026-12-06): "keef feye ..." read as English, so the app's refusal came out in English.
    # "keef" folds to "kef"; neither is in an English question of the fine-tune 10 mix
    "keef", "feye",
})  # fmt: skip


_ENGLISH, _ARABIZI = (frozenset(p for w in words for p in words_of(w)) for words in (_ENGLISH, _ARABIZI))


def is_arabizi(text: str) -> bool:
    words = words_of(text)
    raw = re.findall(r"[a-z0-9]+", fold(text))
    arabizi = sum(word in _ARABIZI for word in words) + sum(bool(re.search(r"[a-z][2357]|[2357][a-z]", t)) for t in raw)
    return arabizi > sum(word in _ENGLISH for word in words)


def app_question(question: str, word: str | None) -> str:
    if is_arabizi(question):
        return ARABIZI_NOT_FOUND.format(word=word) if word else ARABIZI_WHICH
    return ENGLISH_NOT_FOUND.format(word=word) if word else ENGLISH_WHICH


# --- 3: pharmacies ---

_ONE_PHARMACY = frozenset({"saydaliye", "saydaliyeh", "saydalie", "saydaleye", "saydliye", "saydalye", "saydelye",
                           "saydaliyi", "pharmacy", "pharmacie", "farmacie"})  # fmt: skip
_ALL_PHARMACIES = frozenset({"saydaliyet", "saydaliyat", "saydalyet", "saydeliyet", "saydaliet", "pharmacies"})
_EVERY = frozenset({"a", "any", "every", "all", "kel", "kell"})
_PREFIXES = ("wel", "bel", "lal", "aal", "fel", "el", "al", "bl", "b", "l", "w")


def pharmacies_of(names: UserNames) -> list[str]:
    """The user's shops whose name says Pharmacie."""
    return [vendor for vendor in names.vendors if any(w in ("pharmacie", "pharmacy") for w in words_of(vendor))]


def _own_word(pharmacy: str) -> list[str]:
    return [w for w in words_of(pharmacy) if w not in ("pharmacie", "pharmacy", "el", "al", "de") and len(w) >= 3]


def _pharmacy_word(word: str) -> str | None:
    candidates = {word} | {word[len(p):] for p in _PREFIXES if word.startswith(p) and len(word) - len(p) >= 6}
    if candidates & _ALL_PHARMACIES:
        return "all"
    if candidates & _ONE_PHARMACY:
        return "one"
    return None


def pharmacy_reading(question: str, pharmacies: Sequence[str]) -> str | None:
    """'one' ("el saydaliye", "the pharmacy" with no name), 'all' ("el saydaliyet", "pharmacies", "a pharmacy"),
    'named' (one of the user's pharmacies is named) or None (no pharmacy word)."""
    words = words_of(question)
    if any(w in words for pharmacy in pharmacies for w in _own_word(pharmacy)):
        return "named"
    reading = None
    for i, word in enumerate(words):
        found = _pharmacy_word(word)
        if found is None:
            continue
        before = words[i - 1] if i > 0 else ""
        if found == "all" or before in _EVERY or (i + 1 < len(words) and words[i + 1] in ("kelon", "kellon")):
            return "all"
        reading = "one"
    return reading


def _resolved_earlier(asked: Asked, pharmacies: Sequence[str]) -> list[str]:
    """The pharmacies the chat's latest query on pharmacies used (the user answered which one, or "both")."""
    for exchange in reversed(asked.history):
        used = [pharmacy for pharmacy in pharmacies if f"'{pharmacy}'" in exchange.reply]
        if used:
            return used
    return []


def _named(question: str, pharmacies: Sequence[str]) -> list[str]:
    words = words_of(question)
    return [pharmacy for pharmacy in pharmacies if any(w in words for w in _own_word(pharmacy))]


def _listed(pharmacies: Sequence[str]) -> str:
    return ", ".join(f"'{p}'" for p in pharmacies)


def check_pharmacies(facts: QueryFacts, asked: Asked, names: UserNames) -> None:
    pharmacies = pharmacies_of(names)
    reading = pharmacy_reading(asked.question, pharmacies)
    if not pharmacies or reading is None:
        return
    used = [vendor for vendor in facts.values("vendor") if vendor in pharmacies]
    if reading == "named":
        named = _named(asked.question, pharmacies)
        others = [p for p in used if p not in named]
        if others:
            raise QueryRejected(f"The user named {' and '.join(named)}, one shop: leave out {', '.join(others)}")
        return
    if reading == "all":
        left_out = [p for p in pharmacies if p not in used]
        if used and left_out:
            raise QueryRejected(f"'{_said(asked.question)}' means all of the user's pharmacies: use vendor IN "
                                f"({_listed(pharmacies)})")  # fmt: skip
        return
    if len(pharmacies) < 2:
        return
    chosen = _resolved_earlier(asked, pharmacies)
    if chosen:
        if used and set(used) != set(chosen):
            raise QueryRejected(f"Earlier in this chat the user chose {' and '.join(chosen)}: use vendor IN "
                                f"({_listed(chosen)})")  # fmt: skip
        return
    if used or "Health" in facts.values("category"):  # adding them up, by name or as the Health category
        raise PharmacyUnclear(f"'{_said(asked.question)}' with no name is one shop, and the user has "
                            f"{len(pharmacies)} pharmacies: reply CLARIFY asking which, naming them "
                            f"({_listed(pharmacies)})", which_pharmacy(asked.question, pharmacies))  # fmt: skip


# The app's own question after the repair (the lead's decision, 2026-11-25): built from her approved "ayya ma7al bel
# zabt?" (2026-11-21) with the pharmacy word; no "you". ⚠ for her review.
ARABIZI_WHICH_PHARMACY = "2ayya saydaliye bel zabt: {names}?"
ENGLISH_WHICH_PHARMACY = "Which pharmacy do you mean: {names}?"


def which_pharmacy(question: str, pharmacies: Sequence[str]) -> str:
    if is_arabizi(question):
        names = ", ".join(pharmacies[:-1]) + " aw " + pharmacies[-1]
        return ARABIZI_WHICH_PHARMACY.format(names=names)
    names = ", ".join(pharmacies[:-1]) + " or " + pharmacies[-1]
    return ENGLISH_WHICH_PHARMACY.format(names=names)


def check_pharmacy_question(text: str, asked: Asked, names: UserNames) -> None:
    """A question back (CLARIFY) about pharmacies."""
    pharmacies = pharmacies_of(names)
    reading = pharmacy_reading(asked.question, pharmacies)
    if not pharmacies or reading in (None, "named"):
        return
    if reading == "all":
        raise QueryRejected(f"'{_said(asked.question)}' means all of the user's pharmacies, so there is nothing to "
                            f"ask: add them all up, with vendor IN ({_listed(pharmacies)})")  # fmt: skip
    if len(pharmacies) == 1:
        raise OnePharmacy(f"The user has one pharmacy, {pharmacies[0]}: answer for it, with vendor = "
                          f"'{pharmacies[0]}'")  # fmt: skip
    if _resolved_earlier(asked, pharmacies):
        raise QueryRejected("Earlier in this chat the user already said which pharmacy: use the pharmacies the "
                            "earlier question used")  # fmt: skip
    asked_words = words_of(text)
    if not all(any(w in asked_words for w in _own_word(p)) for p in pharmacies):
        raise PharmacyUnclear(f"Ask which pharmacy, naming each of them: {' or '.join(pharmacies)}",
                              which_pharmacy(asked.question, pharmacies))  # fmt: skip


def _said(question: str) -> str:
    for word in re.findall(r"[^\s?,.!]+", question):
        if _pharmacy_word(_plain_word(word)):
            return word
    return "the pharmacy"


def _plain_word(word: str) -> str:
    plain = words_of(word)
    return plain[0] if plain else ""


# --- 4: filters kept in a chat ---

_JOINING = frozenset({"w", "wel", "wl", "and", "ok", "okay", "tayeb", "tayb", "tyb", "tab", "bas", "also", "plus",
                      "kamen", "maa", "aw", "or", "baden"})  # fmt: skip
_JOINING_PHRASES = ("what about", "how about")
_BACK = frozenset({"honik", "hunik", "hnik", "hawnik", "there", "heda", "hayda", "hedek", "haydak", "it", "them", "that",
                   "those", "same", "nafs", "kamen", "also", "3endon", "aendon", "fiya", "fiyon"})  # fmt: skip
_PERIOD_WORDS = frozenset({
    "today", "lyom", "lyawm", "lyum", "elyom", "yom", "yesterday", "yday", "mbereh", "mberih", "mberha", "embereh", "week", "weeks",
    "jema", "osbua", "osbou", "month", "months", "shaher", "shahr", "shhor", "oshhor", "ashhor", "eshor", "year",
    "years", "sene", "sana", "snin", "sentain", "weekend", "summer", "sayfiye", "winter", "since", "until",
    "before", "after", "previous", "abla", "abel", "abl", "bada", "baed", "iyem", "days", "day", "nhar",
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december", "kanoun", "shbat", "adar", "nisan", "ayar", "hzayran", "hziran", "tamouz", "ab", "aylul", "ayloul",
    "teshrin", "teshreen", "tishrin", "janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
    "septembre", "octobre", "novembre", "decembre", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "tanayn", "taleta", "erba", "khamis", "jema", "sabet", "ahad", "madi", "madye", "jeye",
    "chaher", "chahr", "chhor", "chbat", "jemten", "jemeten", "jematen", "shahrain", "shahren", "shahrein",
    "sentain", "senten", "yomen", "yomain", "jmea", "jemaat", "asabia",
    # 2026-11-28. "w l ablo?" (and the one before?) named no period for this list, so a right answer for the month
    # before was sent back: found by her own test line. And the months as people write them (her chats: English
    # names and short forms far more than Arabic ones) with the Arabic spellings she approved.
    "ablo", "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "kanun", "kanoon",
    "kenoun", "shbet", "shebat", "shoubat", "chbet", "azar", "adhar", "nissan", "nisen", "nissen", "iyar", "ayyer",
    "hzairan", "hzeiran", "tamuz", "tammuz", "tamoz", "eyloul",
    # found by an independent review of the fine-tune 6 mix (2026-11-28): spellings the training data uses that this
    # list did not know, so a follow-up naming one was told to keep the earlier period
    "lyoum", "lyum", "lyawm", "ayam", "ayyam", "seneh", "seni", "esbou3", "jom3a", "ailoul", "eylul", "tishreen", "techrin",
})  # fmt: skip
_ALL_TIME = ("kel shi", "kelshi", "men awal ma", "mn awal ma", "awal ma sajal", "all time", "ever", "since i started",
             "kel el waet", "kel el wat", "all my receipts", "kel fwatire", "since the beginning",
             "overall", "overal",  # her "3tini overal abel he l shaher" (2026-12-07): all time, not the last period
             # its own time: the last time, when (a date is the answer, not a filter), back to an older question
             "last time", "ekher mara", "ekher marra", "akher mara", "when", "aymta", "aymata", "emta", "imta",
             "first question", "awal su2al", "su2ale el awal", "su2al el awal",
             # "usually" has its own period (the last 3 complete months, or per visit)
             "3adatan", "aadatan", "adatan", "bel 3ade", "usually", "normally", "on average", "m3adal", "how often")
# "Which shop was it from?" after an item: the latest purchase, as the training examples answer it.
_WHICH_SHOP = ("which shop", "which store", "what shop", "where did i buy", "where did i get", "shop name",
               "aya el shop", "aya shop", "aya mahal", "aya ma7al", "men wayn", "mn wayn", "wayn jebto")  # fmt: skip
_CURRENCY_WORDS = frozenset({"dollar", "dollars", "dolar", "usd", "lira", "lera", "lbp", "leb", "currency",
                             "currencies", "omle", "fresh", "lebnene", "lebneni", "lebnane"})  # fmt: skip


def _plain_set(words) -> frozenset[str]:
    return frozenset(plain for word in words for plain in words_of(word))


_JOINING, _BACK, _PERIOD_WORDS, _CURRENCY_WORDS = map(_plain_set, (_JOINING, _BACK, _PERIOD_WORDS, _CURRENCY_WORDS))


def is_short_follow_up(question: str) -> bool:
    """A follow-up that leans on the turn before: it starts with "w" / "and" / "what about", or points back
    ("honik", "there", "it"), in at most 9 words."""
    words = words_of(question)
    text = " ".join(words)
    joined = bool(words) and (words[0] in _JOINING or any(text.startswith(p) for p in _JOINING_PHRASES))
    return 0 < len(words) <= 9 and (joined or any(w in _BACK for w in words))


_ANSWER_STARTS = frozenset({"la2", "la", "eh", "ah", "aywa", "ok", "okay", "yes", "no", "akid", "mazbout"})
_ANSWER_STARTS = frozenset(p for w in _ANSWER_STARTS for p in words_of(w))


def is_short_answer(question: str) -> bool:
    """An answer to a question back: a name or a few words ("Nassar", "el tnen"), or a short "la2, ..." / "eh, ..."."""
    words = words_of(question)
    return 0 < len(words) <= 3 or (len(words) <= 6 and words[0] in _ANSWER_STARTS)


def names_a_period(question: str, own_time: bool = True) -> bool:
    """A period word, a year or a date; with `own_time`, also all time, "the last time", "when" or "usually" (they
    set their own period, so there is none to keep)."""
    text = " ".join(words_of(question))
    if re.search(r"(?<!\d)(19|20)\d\d(?!\d)", question) or re.search(r"\b\d{1,2}\s*/", question):
        return True
    padded = f" {text} "
    if own_time and any(f" {p} " in padded for p in map(_words, _ALL_TIME)):
        return True
    return any(w in _PERIOD_WORDS or any(same_word_loosely(w, period) for period in _PERIOD_WORDS if len(period) >= 4)
               for w in text.split())  # fmt: skip


# Words that ask for an amount, a count or a ranking of their own: after a list, "w aday?" wants a total (C1,
# 2026-11-25; the "keep the list" test: 0 of 5,021 training follow-ups sent back).
_MEASURE = re.compile(
    r"(?<![a-z0-9])(aday|adde|adesh|adeysh|addesh|2adesh|adey|ade|kam|how much|how many|total|majmou3|majmou|"
    r"sarafet|saraft|sarafte|dafa3et|dafaet|def3a|defe3|spent|spend|paid|count|marra|mara|marrat|times|visits|"
    r"average|moyenne|3adatan|aadatan|usually|aghla|arkhas|cheapest|priciest|most|aktar|a2al|least|kallaf|kallafne|"
    r"se3r|se3er|price|cost|"
    # her short forms of the verbs and of "how much" (2026-11-30, found by the gap-word retry)
    r"ar5as|dafa3t|jebt|jebet|shtrit|shtarayt|shteret|adaysh|addeh)(?![a-z0-9])"
)  # fmt: skip


def asks_a_measure(question: str) -> bool:
    return _MEASURE.search(" ".join(re.findall(r"[a-z0-9']+", fold(question)))) is not None


def names_a_currency(question: str) -> bool:
    return "$" in question or any(w in _CURRENCY_WORDS for w in words_of(question))


def _words(phrase: str) -> str:
    return " ".join(words_of(phrase))


def previous_exchange(history: Sequence[Exchange]) -> Exchange | None:
    """The turn just before, when a query answered it (after a question back, the new question answers that
    question, not the earlier query)."""
    if not history or history[-1].reply.startswith(("CLARIFY:", "REPLY:")) or history[-1].reply == "UNSUPPORTED":
        return None
    return history[-1]


def check_kept_filters(facts: QueryFacts, previous: QueryFacts | None, asked: Asked) -> None:
    history = asked.history
    if history and history[-1].reply.startswith("CLARIFY:"):
        asked_first = history[-1].question  # the question the user is now answering
        if (is_short_answer(asked.question) and names_a_period(asked_first, own_time=False)
                and not names_a_period(asked.question) and not facts.dated):  # fmt: skip
            raise QueryRejected("Keep the period of the question before the question back: this answer names no "
                                f"period of its own (the question was: {asked_first})")  # fmt: skip
        return
    earlier = previous_exchange(asked.history)
    if previous is None or earlier is None or previous.latest or not is_short_follow_up(asked.question):
        return  # after "the last time I bought X" (one purchase), "which shop was it from?" is about that purchase
    if previous.shape == "list" and facts.shape == "total" and not asks_a_measure(asked.question):
        raise QueryRejected("Keep the list: the previous question listed the purchases, and this follow-up asks for no "
                            "amount or count of its own, so list the purchases again (the same columns), changing only "
                            "what the follow-up changes")  # fmt: skip
    which_shop = facts.latest and any(f" {_words(p)} " in f" {_words(asked.question)} " for p in _WHICH_SHOP)
    if not names_a_period(asked.question) and previous.dated and previous.period is not None and not which_shop:
        if not facts.dated:
            raise QueryRejected(f"Keep the period from the previous question ({_days(previous.period)}): this "
                                "follow-up names no period of its own")  # fmt: skip
        if facts.period is not None and facts.period != previous.period:
            raise QueryRejected(f"Keep the period from the previous question ({_days(previous.period)}), not "
                                f"{_days(facts.period)}: this follow-up names no period of its own")  # fmt: skip
    if names_a_currency(asked.question) or not names_a_currency(earlier.question):
        return
    chose = previous.currency or (previous.money if previous.money in (Money.USD, Money.LBP) else None)
    if chose is None or facts.money is Money.NONE:
        return
    now = facts.currency or (facts.money if facts.money in (Money.USD, Money.LBP) else None)
    if now != chose:
        if previous.currency:
            keep = f"only the receipts paid in {previous.currency} (currency = '{previous.currency}')"
        else:
            keep = f"only the {previous.money.value.upper()} value ({'_usd' if previous.money is Money.USD else '_lbp'} amounts)"
        raise QueryRejected(f"Keep {keep} from the previous question: this follow-up names no currency of its own")


def _days(period: tuple[date | None, date | None]) -> str:
    start, end = period
    if start and end:
        return f"{start.isoformat()} to {end.isoformat()}"
    return f"from {start.isoformat()}" if start else f"until {end.isoformat()}" if end else "all dates"


# --- all of them, in order ---


def check_query(facts: QueryFacts, previous: QueryFacts | None, asked: Asked, names: UserNames,
                mentions: Mentions, bought: Mapping[str, str] | None = None,
                own: Mapping[str, Sequence[str]] | None = None) -> str | None:  # fmt: skip
    """Raise QueryRejected with the first problem found. `bought`: the category the user's receipts give each item
    they bought.

    A name the user never mentioned (check 1) no longer stops the query (her decision, 2026-12-08): in her real
    chats the repair it asked for never came out right, and it refused right answers whenever her word was not in
    the word table ("cigs"). Its name is returned instead, and the answer has to say it, so a wrong pick shows. The
    same for only some of a kind ("sader djej" as chicken breast: SomeOfAKind)."""
    check_pharmacies(facts, asked, names)
    try:
        check_names(facts, asked, names, mentions, bought, own)
        unconfirmed = None
    except (NotMentioned, SomeOfAKind) as note:
        unconfirmed = note.name
    check_kept_filters(facts, previous, asked)
    return unconfirmed
