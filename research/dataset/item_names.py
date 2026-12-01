"""NOT PART OF THE FINE-TUNE 6 MIX (decided 2026-11-30, approved by her): `swaps` and `padded` below are no longer
called by mix.build_mix. A hard exam of fine-tune 5 showed it already handles item names it never saw and 200-name
item lists at 97%, so neither the item swap nor the list padding is worth the change to the training data in this run.
What stays in use: the 100 new items (word table, data/catalogue_batch5.json, the catalogue extension), HELD_OUT_ITEMS
(never to be in training, for the unseen-item test) and the helpers the unseen-item test reads. The module and its
tests are kept so the swap and the padding can be switched back on by calling them in build_mix; nothing calls them now.

What the two functions did (approved by her on 2026-11-29: reports/ft6_new_items_review.md):

Three gaps were measured: only 205 different items ever appeared in a training prompt, no item list was longer than 98
names although the app sends up to 200, and no test asked about an item the model never saw. Her 100 new items are in
data/catalogue_batch5.json. No user is made from it, so no stored, reviewed line and no receipt changes; instead, when
the mix is built (the stored batches stay as reviewed), this module, beside the shop swap (shop_names.py):

1. keeps 40 of the 100 out of training (HELD_OUT_ITEMS), for the unseen-item test: never in a list, a question or a
   gold of any training or validation row;
2. swaps, in some rows whose gold filters on ONE catalogue item, that item for one of the 60 others of the same
   category and the same way of being sold (weighed, by volume, a piece, a service, a bill): in the user's list (at
   the same place), in every question of the chat and in the assistant's own questions back (the word the user
   typed: the item's English name becomes the new item's English name, any other spelling one of her words for it,
   or its English name when it has none), and in every query (`swaps`). A row is left as it is when the item is
   written in a way the swap cannot replace cleanly (an inflected form, a brand, a word another item shares, a kind
   word such as "khodra"), when its gold depends on the item's unit (per kilo, litres, pieces) and the new item has
   another, when a shop the gold names does not sell the new item, when the gold uses a brand, or when the new
   question would copy a test question. Each new item is asked about up to TARGET times, about as often as a
   typical existing item before the swap (the scarce ones less: few rows can take a new Shopping piece or a Health
   service), and no existing item is left with fewer than KEEP_SHARE of its rows (or KEEP_LEAST);
3. pads the user's item list (`padded`): about 25% keep their own list, 45% are padded to 100-180 names and 30% to
   185-200, with catalogue items and the 60 training items at random places, never a held-out item, an item the user
   has, an item the question, the earlier turns or the replies name or nearly name (any of its spellings, loosely,
   and whatever the app itself reads as written), an item sharing a word with one they name, or an item of a kind or
   category they name or the gold filters on; names stop before the prompt and its gold pass MAX_CHARACTERS.
Labels: "item_swap" {old: new} and "item_swap_word" (the word the questions now type), "item_padded" (names added),
"item_list_before" (the list's length before), "item_pad_names" and, when the list could not reach its length,
"item_pad_skipped" (why). Answer rows and rows with no item list are never touched. Every draw has its own seeded
stream, so no other draw of the mix moves.
"""

import math
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from functools import lru_cache

from app.domain.assistant.mentions import _GENERIC, Mentions, Typed, WordTable, same_word, words_of, _typed_variants
from app.domain.assistant.prompt import Exchange, UserNames, build_prompt

from research.dataset import templates as t
from research.dataset.catalogue import ALL_EXTENSIONS, BATCH5_EXTENSION, Item, load_catalogue
from research.dataset.copies import copy_key
from research.dataset.rerender import UnreadablePrompt, read_prompt
from research.dataset.users import gender_of

SEED = "fyp-dataset/ft6-items"

# The 40 held-out items (her review's "H" column): a seeded random draw inside each category, not by hand (the previous
# agent's an6.py, 2026-11-29). Method: the 100 new items grouped by category; 40 shared out in proportion to each
# category's size (the whole part of each share, then one more to the largest remainders, ties by category name);
# in sorted category order, random.Random("fyp-heldout-40/2026-11-29/new40").sample(sorted names of the category,
# its share). `held_out_draw()` repeats it; a test checks the two agree.
HELD_OUT_SEED = "fyp-heldout-40/2026-11-29/new40"
HELD_OUT_ITEMS = frozenset({
    "foundation", "beard trim", "soup", "knafeh", "hot chocolate", "day pass", "pomegranate molasses", "sumac", "mango",
    "peppers", "tomato paste", "makanek", "cumin", "vinegar", "cashews", "freekeh", "melon", "candy", "okra", "dates",
    "hand sanitizer", "eye drops", "antihistamine", "cling film", "aluminum foil", "dental floss", "screwdriver",
    "shaving cream", "vet visit", "earrings", "hoodie", "skirt", "coat", "watch", "smartphone", "gaming subscription",
    "hookah tobacco", "diesel", "car maintenance", "water bill",
})  # fmt: skip

# Rows per new item and split: an existing item is asked about in a median 32.5 training rows (quartiles 25 / 42) and
# 7 validation rows of the mix before the swap (2026-11-29); the brief asked for 33 to 38.
TARGET = {"train": 35, "validation": 5}
KEEP_SHARE, KEEP_LEAST = 0.6, 15  # an existing item keeps at least this share of its rows, and this many
KEEP_SHARE_OF_LISTS = 0.25  # rows keeping the user's own item list
MIDDLE_SHARE = 0.45  # padded to MIDDLE; the rest to LONG
MIDDLE, LONG = (100, 180), (185, 200)
MAX_CHARACTERS = 24000  # prompt + gold: no more names past it
APP_LIMIT = 200  # the app sends at most 200 items (assistant_service.ITEM_NAMES_LIMIT)

# How an item is sold. A piece is anything bought as one (packaged with a size or not); services and bills are named.
SERVICES = frozenset({
    "taxi ride", "parking", "car wash", "cinema ticket", "gym membership", "pool entry", "haircut", "delivery fee",
    "doctor visit", "lab test", "manicure", "beard trim", "massage", "car insurance", "car maintenance", "day pass",
    "yoga class", "vet visit",
})  # fmt: skip
_ITEM_FILTER = re.compile(r"item_name\s*(?:=|<>|!=|NOT IN|IN)\s*(\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')")
_VENDOR_FILTER = re.compile(r"vendor\s*(?:=|<>|!=|NOT IN|IN)\s*(\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')")
_CATEGORY_FILTER = re.compile(r"category\s*(?:=|<>|!=|NOT IN|IN)\s*(\((?:\s*'(?:[^']|'')*'\s*,?)+\)|'(?:[^']|'')*')")
_QUOTED = re.compile(r"'((?:[^']|'')*)'")
# A gold that depends on the item's unit: per kilo / litre / 100 g / piece, litres, how many.
_UNIT_GOLD = re.compile(r"size_amount|size_unit|per_kilo|per_litre|per_100|per_piece|SUM\(quantity\)", re.IGNORECASE)
_UNIT_QUESTION = re.compile(r"\b(kilo|kilos|kg|kilogram|litre|liter|litres|liters|gram|grams|100|7abbe|habbe|piece|"
                            r"pieces|el wa7de|lal wa7de)\b", re.IGNORECASE)  # fmt: skip
_TEXT_REPLY = ("CLARIFY:", "REPLY:")


def _words_re(pattern: str) -> re.Pattern:
    return re.compile(rf"(?i)(?<![\w'])(?:{pattern})(?![\w'])")


# Verbs tied to what the old item is, in English and Arabizi (read with the old item's own spellings blanked): a row
# that eats may get another food; one that drinks, rides, fills up, cuts, smokes or watches is never swapped ("kam
# marra rkebet taxi" -> a car insurance; "shu hdoret" after a cinema ticket -> a yoga class).
VERB_FAMILIES = {
    "eat": _words_re(r"akal\w*|akel\w*|kalt\w*|kalet\w*|ekel\w*|eat\w*|ate"),
    "drink": _words_re(r"sh?rebt\w*|sherb\w*|shreb\w*|drank|drink\w*"),
    "ride": _words_re(r"r[e]?k[e]?b\w*|ride\w*|rode|took|take\w*|a5ad\w*|akhad\w*|e5od\w*|ekhod\w*|mnekhod\w*|nekhod\w*"),
    "fill": _words_re(r"3ab+a\w*|3ab+e\w*|fill\w*"),
    "cut": _words_re(r"2as+a?s\w*|2as+et\w*|cut\w*"),
    "smoke": _words_re(r"smok\w*|d[e]?5an\w*|d[e]?khan\w*|dakhan\w*"),
    "watch": _words_re(r"watch\w*|see|saw|seen|hd[eo]?r[e]?t\w*|7d[eo]?r[e]?t\w*|shefet|shefto|shifet"),
}  # fmt: skip
# Buying words: a piece's question that buys it never becomes a service's ("How often do I buy massage?").
_BUY = _words_re(r"buy\w*|bought|purchas\w*|jeb\w*|jib\w*|shtar\w*|shetr\w*|eshtr\w*|beshter\w*|meshtar\w*")
NOT_EATEN = frozenset({"baby formula"})  # Groceries or Dining, but not eaten


def _sql(text: str) -> bool:
    return text.startswith(("SELECT", "WITH"))


def _filtered(pattern: re.Pattern, sql: str) -> list[str]:
    return [q.replace("''", "'") for m in pattern.finditer(sql) for q in _QUOTED.findall(m.group(1))]


# --- the catalogue and the word table ---


@lru_cache(maxsize=1)
def catalogue():
    return load_catalogue(extension=ALL_EXTENSIONS)


@lru_cache(maxsize=1)
def new_item_names() -> tuple[str, ...]:
    import json

    return tuple(entry["name"] for entry in json.loads(BATCH5_EXTENSION.read_text(encoding="utf-8"))["items"])


def training_new_items() -> tuple[str, ...]:
    return tuple(name for name in new_item_names() if name not in HELD_OUT_ITEMS)


def held_out_draw() -> list[str]:
    """The held-out draw, repeated (see HELD_OUT_ITEMS)."""
    by: dict[str, list[str]] = defaultdict(list)
    for name in new_item_names():
        by[catalogue().item(name).category].append(name)
    sizes = {k: len(v) for k, v in by.items()}
    exact = {k: v * 40 / sum(sizes.values()) for k, v in sizes.items()}
    share = {k: int(math.floor(v)) for k, v in exact.items()}
    for k in sorted(exact, key=lambda k: (-(exact[k] - share[k]), k))[: 40 - sum(share.values())]:
        share[k] += 1
    rng = random.Random(HELD_OUT_SEED)
    found: list[str] = []
    for k in sorted(by):
        found += rng.sample(sorted(by[k]), share[k])
    return found


def padding_pool() -> tuple[str, ...]:
    """Every name a list may be padded with: the catalogue's items and the 60 new training items."""
    return tuple(item.name for item in catalogue().items if item.name not in HELD_OUT_ITEMS)


def way_sold(item: Item) -> str:
    if item.weight_g:
        return "weighed"
    if item.litres:
        return "volume"
    if item.name in SERVICES:
        return "service"
    if item.price is not None and (item.vendors or item.category in ("Utilities", "Subscriptions")):
        return "bill"  # the water tanker and the gas cylinder too: the household's utility payments
    return "piece"


def unit_class(item: Item) -> str | None:
    if item.weight_g:
        return "g"
    if item.litres:
        return "ml"
    units = {size.unit for size in item.sizes}
    return units.pop() if len(units) == 1 else ("mixed" if units else None)


@lru_cache(maxsize=1)
def _table() -> WordTable:
    """The word table WITH the 100 new items, built in memory: the app's own table leaves them out (2026-11-30, their
    words collide with everyday words in the matcher: word_table.APP_EXTENSIONS), but this module's swap, padding and
    the unseen-item test need to read them as written."""
    import json  # noqa: PLC0415

    from research.dataset import word_table  # noqa: PLC0415

    return WordTable.from_dict(json.loads(word_table._rendered(word_table.build_table(ALL_EXTENSIONS))))


@lru_cache(maxsize=1)
def _mentions() -> Mentions:
    return Mentions(_table())


def _spelling_words(item: str) -> frozenset[str]:
    """The plain words of an item's name and spellings that could stand for it (3 letters or more, not generic)."""
    return _item_words(item)


@lru_cache(maxsize=None)
def _item_words(item: str) -> frozenset[str]:
    spellings = _table().full_spellings(item) | {item}
    return frozenset(w for s in spellings for w in words_of(s) if len(w) >= 3 and w not in _GENERIC
                     and w not in ("the", "and", "lal", "bel"))  # fmt: skip


# --- what a row names ---


def _texts(parts) -> list[str]:
    """What the user typed and the app's own questions back, as the app's checks read them (checks.Asked.typed)."""
    found = [parts.question]
    for e in parts.history:
        found.append(e.question)
        if e.reply.startswith(_TEXT_REPLY):
            found.append(e.reply.split(":", 1)[1])
    return found


def _replies(row: dict, parts) -> list[str]:
    return [row["messages"][1]["content"], *(e.reply for e in parts.history)]


def _made_up_kinds() -> dict[str, str]:
    from research.dataset import shop_names  # noqa: PLC0415

    found = {name: kind for kind, names in shop_names.POOLS.items() for name in names}
    found.update({name: shop["kind"] for name, shop in shop_names.SHOPS.items()})
    return found


@lru_cache(maxsize=1)
def _shop_kinds() -> dict[str, str]:
    found = _made_up_kinds()
    found.update({shop.name: shop.kind for shop in catalogue().shops})
    return found


# --- 2. the swap ---


@lru_cache(maxsize=None)
def _replaceable(item: str) -> tuple[str, ...]:
    """The spellings of an item the swap replaces: its name and the word table's spellings, not its brands; longest
    first so "zeit zaytoun" goes before "zaytoun"."""
    entry = catalogue().item(item)
    brands = {b.lower() for b in entry.brands} | {w.lower() for ws in entry.brand_words.values() for w in ws}
    found = {s for s in _table().full_spellings(item) if s.lower() not in brands} | {item}
    return tuple(sorted(found, key=lambda s: (-len(s), s)))


def _pattern(spelling: str) -> re.Pattern:
    return re.compile(rf"(?<![\w']){re.escape(spelling)}(?![\w'])", re.IGNORECASE)


def _shared_spelling(item: str) -> bool:
    """Whether a spelling of the item is also a spelling of another item (then a question writing it may mean either)."""
    return any(_shared(item, s) for s in _replaceable(item))


@lru_cache(maxsize=None)
def _shared(item: str, spelling: str) -> bool:
    key = words_of(spelling)
    return any(key in {words_of(s) for s in _table().full_spellings(other) | {other}}
               for other in _table().items if other != item)  # fmt: skip


def _candidate(row: dict) -> dict | None:
    """What a row offers the swap: its one item and what a new item must match, or None."""
    labels = row["labels"]
    if labels["kind"] == "answer" or labels.get("repair"):
        return None
    gold = row["messages"][1]["content"]
    if not _sql(gold):
        return None
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return None
    named = set(_filtered(_ITEM_FILTER, gold))
    if len(named) != 1:
        return None
    (old,) = named
    if old in new_item_names() or old not in parts.names.items:
        return None
    try:
        item = catalogue().item(old)
    except StopIteration:
        return None
    replies = _replies(row, parts)
    naming = [r for r in replies if t.quoted(old) in r]
    for reply in naming:
        if not _sql(reply) or reply.count(t.quoted(old)) != _filtered(_ITEM_FILTER, reply).count(old):
            return None  # the name is quoted somewhere else than an item filter, or in a text reply
        if re.search(r"\bbrand\b", reply):
            return None
    vendors = {v for r in naming for v in _filtered(_VENDOR_FILTER, r)}
    kinds = {_shop_kinds().get(v) for v in vendors}
    if None in kinds:
        return None
    texts = _texts(parts)
    for spelling in _replaceable(old):  # its own words are no verbs ("dekhan" is the cigarettes)
        texts = [_pattern(spelling).sub(" ", text) for text in texts]
    return {"old": old, "way": way_sold(item), "category": item.category, "unit": unit_class(item),
            "unit_bound": any(_UNIT_GOLD.search(r) for r in naming) or bool(_UNIT_QUESTION.search(parts.question)),
            "kinds": kinds, "vendors": vendors,
            "verbs": {family for family, verb in VERB_FAMILIES.items() if any(verb.search(x) for x in texts)},
            "buys": any(_BUY.search(x) for x in texts)}


def eligible(candidate: dict, new: str, tier: int = 1) -> bool:
    """Tier 1: the same category and way of being sold. Tier 2, only for a new item no tier-1 row exists for (a
    doctor visit: the only Health service is the haircut, sold at a salon): the same category, sold another way (no
    bill). Either way, a verb tied to the old item keeps the row (VERB_FAMILIES; eating only to another food), and a
    question that buys a piece never becomes a service's."""
    item = catalogue().item(new)
    if new in HELD_OUT_ITEMS or new == candidate["old"] or item.category != candidate["category"]:
        return False
    if tier == 1 and way_sold(item) != candidate["way"]:
        return False
    if tier == 2 and "bill" in (way_sold(item), candidate["way"]):
        return False
    verbs = candidate["verbs"]
    if verbs - {"eat"} or ("eat" in verbs and (item.category not in ("Dining", "Groceries") or new in NOT_EATEN)):
        return False
    if candidate["buys"] and way_sold(item) == "service" and candidate["way"] != "service":
        return False
    if candidate["unit_bound"] and (unit_class(item) is None or unit_class(item) != candidate["unit"]):
        return False
    if not candidate["kinds"] <= set(item.at):
        return False
    return not (item.vendors and not candidate["vendors"] <= set(item.vendors))


def _her_words(new: str) -> tuple[str, ...]:
    return catalogue().item(new).words


def _others(mentions: Mentions, typed: Typed, me: str, common: bool = True) -> set[tuple[int, str]]:
    """The other items written exactly in the text, by chunk, leaving out those written inside `me` ("towels" in
    "paper towels"); with common=False, also those written only with everyday words ("hala2" is now, not earrings;
    "may" the month, not water)."""
    spans = mentions._exact_spans(typed)
    mine = [(n, s, e) for n, s, e, item in spans if item == me]
    return {(n, item) for n, s, e, item in spans
            if item != me and not any(n == n2 and s2 <= s and e <= e2 for n2, s2, e2 in mine)
            and (common or not all(w in _everyday() for w in typed.chunks[n][s:e]))}  # fmt: skip


@lru_cache(maxsize=1)
def _everyday() -> frozenset[str]:
    from app.domain.assistant import checks  # noqa: PLC0415
    from app.domain.assistant.mentions import COMMON_WORDS  # noqa: PLC0415

    return frozenset(checks._ARABIZI | checks._ENGLISH | COMMON_WORDS | checks._PERIOD_WORDS)


REASONS: Counter = Counter()  # why swaps were refused (for the report)


def _no(reason: str) -> None:
    REASONS[reason] += 1
    return None


def swapped(row: dict, new: str, rng: random.Random, copied: Callable[[str], bool], tier: int = 1) -> dict | None:
    """The row with its one item swapped for `new` everywhere, or None when it cannot be done cleanly."""
    candidate = _candidate(row)
    if candidate is None or not eligible(candidate, new, tier):
        return _no("not eligible")
    old = candidate["old"]
    parts = read_prompt(row["messages"][0]["content"])
    if new in parts.names.items or old not in parts.names.items:
        return _no("in the list")
    mentions = _mentions()
    before = Typed.of(_texts(parts))
    if mentions.item(old, before) != "name" or mentions.item(new, before) is not None:
        return _no("not named by its name")  # named only by a kind word, or the new item is already written
    if any(item not in parts.names.items for _, item in _others(mentions, before, old, common=False)):
        return _no("names an item the user does not have")  # "recharge lal telephone": a word about the old item
    english = row["labels"].get("language") == "english"
    words = _her_words(new)
    arabizi_word = rng.choice(words) if words else new
    used: set[str] = set()

    def in_text(text: str) -> str | None:
        """The text with every spelling of the old item replaced, or None when a place cannot be replaced."""
        for spelling in _replaceable(old):
            found = list(_pattern(spelling).finditer(text))
            if not found:
                continue
            if _shared(old, spelling):
                return _no("a shared spelling")
            by_name = spelling.lower() == old.lower()
            word = new if (english or by_name) else arabizi_word
            pieces, last = [], 0
            for m in found:
                if english and re.search(r"(?i)\b(an?)\s+$", text[: m.start()]):
                    return _no("after a / an")  # "a bag" -> "a jeans"
                said = m.group(0)
                pieces += [text[last: m.start()], word[0].upper() + word[1:] if said[0].isupper() else word]
                last = m.end()
                used.add(word)
            text = "".join(pieces) + text[last:]
        return text

    question = in_text(parts.question)
    history = []
    for e in parts.history:
        asked = in_text(e.question)
        reply = e.reply.replace(t.quoted(old), t.quoted(new))
        if e.reply.startswith(_TEXT_REPLY):
            reply = in_text(e.reply)
        if asked is None or reply is None:
            return None
        history.append(Exchange(asked, reply))
    if question is None:
        return None
    if not used:
        return _no("no spelling to replace")
    new_parts_texts = [question]
    for e in history:
        new_parts_texts.append(e.question)
        if e.reply.startswith(_TEXT_REPLY):
            new_parts_texts.append(e.reply.split(":", 1)[1])
    after = Typed.of(new_parts_texts)
    if mentions.item(old, after) is not None or mentions.item(new, after) != "name":
        return _no("still named after")  # the old item is still written (an inflected form, a word of its name), or the new one is not
    if _others(mentions, before, old) != _others(mentions, after, new):
        return _no("other items changed")  # another item's words were broken ("olive oil") or made
    if any(copied(text) for text in [question, *(e.question for e in history)]):
        return _no("a test copy")
    items = [new if name == old else name for name in parts.names.items]
    names = UserNames(items=items, vendors=parts.names.vendors, categories=parts.names.categories,
                     brands=parts.names.brands)
    prompt = build_prompt(question, names, parts.today, tuple(history), gender=gender_of(row["labels"]["user"]))
    gold = row["messages"][1]["content"].replace(t.quoted(old), t.quoted(new))
    return {**row, "messages": [{**row["messages"][0], "content": prompt}, {**row["messages"][1], "content": gold},
                                *row["messages"][2:]],
            "labels": {**row["labels"], "item_swap": {old: new}, "item_swap_word": sorted(used),
                       "item_swap_tier": tier}}  # fmt: skip


def gold_items(row: dict) -> list[str]:
    gold = row["messages"][1]["content"]
    return sorted(set(_filtered(_ITEM_FILTER, gold))) if _sql(gold) else []


def swaps(rows: list[dict], split: str, copied: Callable[[str], bool]) -> tuple[list[dict], Counter]:
    """The rows with some items swapped for new ones (see the module's notes), and how many rows each new item got."""
    target = TARGET[split]
    candidates = {index: c for index, row in enumerate(rows) if (c := _candidate(row)) is not None}
    rows_of = Counter(name for row in rows for name in gold_items(row))
    floor = {name: max(KEEP_LEAST, math.ceil(KEEP_SHARE * n)) for name, n in rows_of.items()}
    by_new = {new: [i for i, c in candidates.items() if eligible(c, new)] for new in training_new_items()}
    tiers = {new: 1 if by_new[new] else 2 for new in by_new}
    by_new = {new: found or [i for i, c in candidates.items() if eligible(c, new, 2)] for new, found in by_new.items()}
    keys = Counter(key for row in rows if (key := copy_key(row)) is not None)
    rng = random.Random(f"{SEED}/swap/{split}")
    got: Counter = Counter()
    taken: set[int] = set()
    out = list(rows)
    queues = {}
    for new in sorted(by_new):
        order = list(by_new[new])
        rng.shuffle(order)
        queues[new] = order
    # One row per new item per round, the scarcest first, so items that compete for the same rows (nine new
    # Shopping pieces, one pool of Shopping rows) share them instead of the first ones taking all.
    waiting = sorted(queues, key=lambda n: (len(queues[n]), n))
    while waiting:
        for new in list(waiting):
            queue = queues[new]
            while queue:
                index = queue.pop(0)
                old = candidates[index]["old"]
                if index in taken:
                    continue
                if rows_of[old] <= floor[old]:
                    REASONS["the old item would drop below its floor"] += 1
                    continue
                result = swapped(rows[index], new, random.Random(f"{SEED}/swap/{split}/{index}"), copied, tiers[new])
                if result is None:
                    continue
                key = copy_key(result)
                if keys[key] >= 2:  # the copy cap (copies.capped): no question more than twice
                    REASONS["the copy cap"] += 1
                    continue
                keys[key] += 1
                out[index] = result
                taken.add(index)
                got[new] += 1
                rows_of[old] -= 1
                rows_of[new] += 1
                break
            if not queue or got[new] >= target:
                waiting.remove(new)
    return out, got


# --- 3. long item lists ---


@lru_cache(maxsize=1)
def _word_index() -> dict[str, list[tuple[str, str]]]:
    """Each plain spelling word of every item (the held-out ones too), by its first letter."""
    index: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for item in _table().items:
        for word in _item_words(item):
            index[word[0]].append((word, item))
    return index


@lru_cache(maxsize=200000)
def _near_items(typed_word: str) -> frozenset[str]:
    """The items one of whose spelling words this typed word could be, loosely as the app reads them."""
    found = set()
    for variant in _typed_variants(typed_word):
        for word, item in _word_index().get(variant[:1], ()):
            if item not in found and same_word(typed_word, word):
                found.add(item)
    return frozenset(found)


def _of_kind(item: str, kinds: set[str]) -> bool:
    entry = _table().items.get(item)
    return entry is not None and any(entry.of_kind(kind) for kind in kinds)


def _category_of(item: str, categories: Sequence[str]) -> str | None:
    category = _table().category_of(item)
    if category is None:
        return None
    return category if category in categories else _table().category_fallback.get(category, category)


def blocked(row: dict, parts) -> set[str]:
    """Every pool name this row may not be padded with (besides the user's own items)."""
    texts = _texts(parts)
    replies = _replies(row, parts)
    for reply in replies:
        if _sql(reply):
            texts.append(" ".join(_QUOTED.findall(reply)))
        elif not reply.startswith(_TEXT_REPLY):
            texts.append(reply)
    texts.append(row["messages"][1]["content"] if not _sql(row["messages"][1]["content"]) else "")
    typed = Typed.of(texts)
    named = set()
    for chunk in typed.chunks:
        for word in chunk:
            if len(word) >= 3:
                named |= _near_items(word)
    for reply in replies:
        if _sql(reply):
            named |= set(_filtered(_ITEM_FILTER, reply))
    shared = {w for item in named for w in _item_words(item)}
    kinds = {kind for _, kind, _ in _mentions().typed_kinds(typed)}
    gold_named = {i for r in replies if _sql(r) for i in _filtered(_ITEM_FILTER, r)}
    for item in gold_named:
        entry = _table().items.get(item)
        if entry is not None and len(gold_named) > 1:
            kinds |= {k for k in (entry.kind, *entry.kinds) if k}
    categories = {c for r in replies if _sql(r) for c in _filtered(_CATEGORY_FILTER, r)}
    every_category = list(_table().categories) + list(parts.names.categories)
    categories |= {c for _, c in _mentions().typed_category_words(typed, every_category)}
    out = set()
    for name in padding_pool():
        if (name in named or _item_words(name) & shared or (kinds and _of_kind(name, kinds))
                or (categories and _category_of(name, parts.names.categories) in categories)):  # fmt: skip
            out.add(name)
    # And whatever the app itself reads as written, which the loose reading above misses: two-letter words ("my"
    # is water's "mai"), "stock" for the tobacco sticks, "fetura" for the mushrooms' "fotor" (temporary build,
    # 2026-11-30: 238 of 13,348 padded rows).
    for text in _texts(parts):
        out |= _app_reads(text)
    return out


@lru_cache(maxsize=100000)
def _app_reads(text: str) -> frozenset[str]:
    """The pool names the app reads as written in one text (by name, a word of the name, or its kind), one text at
    a time so the many questions that come back in other rows' chats are read once."""
    mentions = _mentions()
    typed = Typed.of([text])
    return frozenset(name for name in padding_pool() if mentions.item(name, typed) is not None)


def padded(row: dict, split: str, index: int) -> dict:
    """The row with its item list padded (see the module's notes), or the row as it was."""
    if row["labels"]["kind"] == "answer" or row["labels"].get("repair"):
        return row
    try:
        parts = read_prompt(row["messages"][0]["content"])
    except UnreadablePrompt:
        return row
    rng = random.Random(f"{SEED}/pad/{split}/{index}")
    roll, middle, long = rng.random(), rng.randint(*MIDDLE), rng.randint(*LONG)
    items = list(parts.names.items)
    labels = {"item_padded": 0, "item_list_before": len(items), "item_pad_names": []}
    if not items:
        return {**row, "labels": {**row["labels"], **labels, "item_pad_skipped": "no item list"}}
    if roll < KEEP_SHARE_OF_LISTS:
        return {**row, "labels": {**row["labels"], **labels}}
    target = min(APP_LIMIT, middle if roll < KEEP_SHARE_OF_LISTS + MIDDLE_SHARE else long)
    if len(items) >= target:
        return {**row, "labels": {**row["labels"], **labels}}
    pool = [name for name in padding_pool() if name not in set(items)]
    no = blocked(row, parts)
    pool = [name for name in pool if name not in no]
    rng.shuffle(pool)
    gold = row["messages"][1]["content"]
    length = len(row["messages"][0]["content"]) + len(gold)
    added, skipped = [], None
    for name in pool:
        if len(items) >= target:
            break
        if length + len(name) + 4 > MAX_CHARACTERS:
            skipped = "character limit"
            break
        items.insert(rng.randint(0, len(items)), name)
        added.append(name)
        length += len(name) + 4
    if len(items) < target and skipped is None:
        skipped = "no more names"
    names = UserNames(items=items, vendors=parts.names.vendors, categories=parts.names.categories,
                     brands=parts.names.brands)
    prompt = build_prompt(parts.question, names, parts.today, parts.history, gender=gender_of(row["labels"]["user"]))
    labels.update({"item_padded": len(added), "item_pad_names": added})
    if skipped:
        labels["item_pad_skipped"] = skipped
    return {**row, "messages": [{**row["messages"][0], "content": prompt}, *row["messages"][1:]],
            "labels": {**row["labels"], **labels}}
