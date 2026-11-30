"""Spellings, short forms and months as people really write them (her WhatsApp chats, 2026-11-28).

Mined from the seven training exports by counts only (Desktop/fyp_wa_scripts), then ruled on by her:
reports/ft6_spellings_review.md (133 spellings, "all correct"), reports/ft6_short_forms_review.md (32 short forms in,
10 out), reports/ft6_months_review.md (her chats write months in English or as short forms far more than in Arabic;
her approved Arabic spellings). The mix applies them to the questions of the older batches, by code and by a stable
hash of the question, so no sentence is added and no answer changes. Her fine-tune 6 lines keep her own words.

Left out on purpose, though they are in her tables: a stretched letter ("ehhh", "liii": people stretch a word that
stands alone, not one inside a question), words of one or two letters, and three rows where dropping the "3" makes
another word ("mashe" for ma3ashe, "aid" for 3ed, "asir" for 3asir).
"""

import hashlib
import re

# training word -> how the chats also spell it
SPELLINGS = {
    "taba3": ("tabaa",), "wen": ("wein",), "yali": ("yale", "yalli"), "lyom": ("lyum", "lyawm"), "lyoum": ("lyum",),
    "ru7": ("rouh",), "ruh": ("rouh",), "kif": ("keef",), "emme": ("eme", "emmi"), "mbere7": ("mberih",),
    "mbereh": ("mberih",), "tole3": ("toli3",), "3ande": ("3nde",), "7abe": ("habe",), "howe": ("huwi",),
    "yetla3": ("yetlaa",), "fiyon": ("fiyun",), "a3ref": ("aaref",), "ra7o": ("raho",), "byetla3": ("byetlaa",),
    "wa7de": ("wahde",), "la7ala": ("lahala",), "tlet": ("tleet",), "jibo": ("jebo",), "tene": ("teni",),
    "3andon": ("aandun",), "3adad": ("aadad",),
    "fatoura": ("fatura", "fetura"), "fetoura": ("fetura",),  # hers, 2026-11-29 (the mix had fatura 3, fetura 0)
}
# training word -> its short form with the vowels dropped (her 32)
SHORT_FORMS = {
    "kenet": "knt", "kent": "knt", "kenit": "knt", "hala2": "hl2", "kamen": "kmn", "halla2": "hll2", "3am": "3m",
    "ba3d": "b3d", "ba3ed": "b3d", "lezem": "lzm", "lezim": "lzm", "bas": "bss", "taba3": "tb3", "taba3e": "tb3",
    "kel": "kl", "khalas": "khls", "ghalat": "ghlt", "hal2ad": "hl2d", "3al": "3l", "ma3": "m3", "ken": "kn",
    "kenu": "kn", "ba3ref": "b3rf", "3an": "3n", "3ano": "3n", "mbereh": "mbrh", "mberha": "mbrh", "3anjad": "3njd",
    "3and": "3nd", "3ande": "3nd", "3ende": "3nd", "3endo": "3nd", "wahad": "whd", "fhemet": "fhmt",
    "be2dar": "b2dr", "wade3": "wd3", "aktar": "ktr", "ktir": "ktr", "habibi": "hbb", "sert": "srt", "seret": "srt",
    "soret": "srt", "serit": "srt", "ba3mel": "b3ml", "3melet": "3mlt", "tab": "tb", "rebe3": "rb3",
}
# two words people write as one
JOINED = {"kel shi": "kelshi", "ma fi": "mafi", "el shaher": "lshaher", "el jem3a": "ljem3a", "el nhar": "lnhar"}
SPELLING_SHARE, SHORT_SHARE, JOINED_SHARE = 25, 10, 15  # in 100, of the questions that hold the word
MOST_SWAPS = 2  # in one question

_WORD = re.compile(r"(?<![\w'-])[A-Za-z0-9']+(?![\w'-])")
_JOINED = re.compile(r"(?<![\w'-])(" + "|".join(re.escape(p) for p in JOINED) + r")(?![\w'-])", re.IGNORECASE)


def _pick(salt: str, key: str) -> int:
    return int(hashlib.sha256(f"{salt}/{key}".encode("utf-8")).hexdigest(), 16)


def _kept(text: str, names) -> list[tuple[int, int]]:
    """Where the user's own shop, item and category names are: never respelled."""
    return [(m.start(), m.end()) for name in names if name
            for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE)]


def chat_spellings(question: str, names=()) -> str:
    """The question with at most two of its words written as the chats write them (never a name, never a word with a
    capital, which is a name the list does not know)."""
    key = question.lower()
    kept = _kept(question, names)
    swaps = []

    def free(found: re.Match) -> bool:
        return not any(start <= found.start() < end for start, end in kept)

    for found in _JOINED.finditer(question):
        if free(found) and _pick("joined:" + found.group(1).lower(), key) % 100 < JOINED_SHARE:
            new = JOINED[found.group(1).lower()]
            swaps.append((found.start(), found.end(), new.capitalize() if found.group(1)[0].isupper() else new))
    for found in _WORD.finditer(question):
        written = found.group(0)
        # A capital marks a name the list does not know, except on the question's first word: an iPhone starts a
        # message with a capital (mix.with_capital), and the pick must be the same with or without it.
        first = found.start() == len(question) - len(question.lstrip())
        word = written.lower() if first else written
        if not free(found) or word != word.lower() or any(s <= found.start() < e for s, e, _ in swaps):
            continue
        roll = _pick("word:" + word, key) % 100
        new = None
        if word in SPELLINGS and roll < SPELLING_SHARE:
            forms = SPELLINGS[word]
            new = forms[_pick("form:" + word, key) % len(forms)]
        elif word in SHORT_FORMS and SPELLING_SHARE <= roll < SPELLING_SHARE + SHORT_SHARE:
            new = SHORT_FORMS[word]
        if new:
            swaps.append((found.start(), found.end(), new.capitalize() if written[0].isupper() else new))
    swaps = sorted(swaps, key=lambda s: _pick("order", f"{key}/{s[0]}"))[:MOST_SWAPS]
    for start, end, new in sorted(swaps, reverse=True):
        question = question[:start] + new + question[end:]
    return question


# --- months ---

_SECOND = r"(?:el |l )?"
# the training forms of a month -> (English, short English, her Arabic spellings; the first is training's own)
MONTHS = (
    (rf"k[ae]noun {_SECOND}(?:tene|tani)", "january", "jan",
     ("kanoun el tene", "kanoun l tene", "kanoun tene", "kanun el tene", "kanoon el tene", "kanoun el tani")),
    (r"shbat|chbat", "february", "feb", ("shbat", "chbat", "shebat", "shoubat", "shbet")),
    (r"adar", "march", "mar", ("adar", "azar", "2adar", "2azar")),
    (r"nisan", "april", "apr", ("nisan", "nissan", "nisen")),
    (r"ayyar|ayar", None, None, ("ayyar", "ayar", "2ayar")),  # "may" is also water: no English form in Arabizi
    (r"7zayran|hzairan", "june", "jun", ("7zayran", "hzairan", "hzayran", "7zairan", "7ziran", "hziran")),
    (r"tammouz|tamouz", "july", "jul", ("tamouz", "tammouz", "tamuz", "tammuz")),
    (r"ayloul|aylul", "september", "sept", ("ayloul", "aylul", "eyloul", "ailoul", "eylul")),
    (rf"teshreen {_SECOND}awal", "october", "oct",
     ("teshreen el awal", "teshrin el awal", "tishreen el awal", "tishrin el awal", "techrin el awal",
      "teshreen l awal", "teshreen awal")),
    (rf"teshreen {_SECOND}(?:tene|tani)", "november", "nov",
     ("teshreen el tene", "teshrin el tene", "tishreen el tene", "tishrin el tene", "techrin el tene",
      "teshreen l tene", "teshreen tene", "teshreen el tani")),
    (rf"k[ae]noun {_SECOND}awal", "december", "dec",
     ("kanoun el awal", "kanun el awal", "kanoon el awal", "kanoun awal", "kanoun l awal")),
)
# "teshreen" or "kanoun" with no second word (the app asks which): her spellings only, never an English month
BARE = ((r"teshreen", ("teshreen", "teshrin", "tishreen", "tishrin", "techrin")),
        (r"kanoun", ("kanoun", "kanun", "kanoon")))
_AUGUST = re.compile(r"(?<![\w'-])((?:shaher|bi|b|bl|bel|mn|men|la) )(ab)(?![\w'-])", re.IGNORECASE)
ENGLISH_SHARE, SHORT_ENGLISH_SHARE = 35, 20  # in 100; the rest keep an Arabic name, spread over her spellings
CAPITAL_SHARE = 30  # in 100 of the English names

def _any_of(pattern: str, arabic) -> str:
    """The month in training's own forms and in every spelling of hers: a stored question that already wrote "nisen"
    is spread again like the others, or the old data's one variant would stay the most common (found on the first
    rebuild, 2026-11-28: "nisen" 27 of 36)."""
    return "|".join([*sorted(map(re.escape, arabic), key=len, reverse=True), pattern])


_MONTHS = [(re.compile(rf"(?<![\w'-])(?:{_any_of(pattern, arabic)})(?![\w'-])", re.IGNORECASE), full, short, arabic)
           for pattern, full, short, arabic in MONTHS]
_BARE = [(re.compile(rf"(?<![\w'-])(?:{_any_of(pattern, arabic)})(?! (?:el |l )?(?:awal|tene|tani))(?![\w'-])",
                     re.IGNORECASE), arabic) for pattern, arabic in BARE]


def month_spread(question: str) -> str:
    """The question's Arabic month names as people write months: English, a short English form, or one of her Arabic
    spellings. One pick a question, so two months in one question are written the same way."""
    key = question.lower()
    roll = _pick("month", key) % 100

    def written(full, short, arabic) -> str:
        if full and roll < ENGLISH_SHARE:
            return full.capitalize() if _pick("capital", key) % 100 < CAPITAL_SHARE else full
        if short and roll < ENGLISH_SHARE + SHORT_ENGLISH_SHARE:
            return short
        return arabic[_pick("arabic:" + arabic[0], key) % len(arabic)]

    for pattern, arabic in _BARE:  # "teshreen" / "kanoun" standing alone: first, so a full name is not read twice
        question = pattern.sub(lambda m, arabic=arabic: arabic[_pick("arabic:" + arabic[0], key) % len(arabic)], question)
    for pattern, full, short, arabic in _MONTHS:
        question = pattern.sub(lambda m, full=full, short=short, arabic=arabic: written(full, short, arabic), question)
    # August in Arabic is "ab" / "2ab"; never "aab", which is not a word (she took it out of the drafts).
    return _AUGUST.sub(lambda m: m.group(1) + written("august", "aug", ("ab", "2ab")), question)


# --- English as people text it ---

# Her point (2026-11-29): in English a lot of people write "u" for you and "r" for are. The mix had 3 lines with "u"
# and none with "r". One pick a question, so "r u" go together; a name is never touched.
TEXTED = {"you": "u", "are": "r", "your": "ur"}
TEXTED_SHARE = 15  # in 100 of the questions that hold one of the words
_TEXTED = re.compile(r"(?<![\w'-])(" + "|".join(TEXTED) + r")(?![\w'-])", re.IGNORECASE)


def texted(question: str, names=()) -> str:
    key = question.lower()
    if _pick("texted", key) % 100 >= TEXTED_SHARE:
        return question
    kept = _kept(question, names)

    def swap(found: re.Match) -> str:
        if any(start <= found.start() < end for start, end in kept):
            return found.group(0)
        new = TEXTED[found.group(1).lower()]
        return new.capitalize() if found.group(1)[0].isupper() else new

    return _TEXTED.sub(swap, question)


# --- letters as numbers, "ch" for "sh", emojis (the gaps counted on 2026-11-29) ---

# "5" for kh and "8" for gh ("5ebez", "8ale"): 29 lines in the mix. One person writes it everywhere, so it is the whole
# question or none of it. Never a name, never an English word ("night", "enough", "yoghurt").
NUMBERED_SHARE = 4  # in 100 of the questions that hold such a word
_ENGLISH_GH = re.compile(r"igh|ough|augh|eigh|ghost|yog|spagh|khaki|ugh$", re.IGNORECASE)
_KH_GH = re.compile(r"(?<![\w'-])[a-z0-9']*(?:kh|gh)[a-z0-9']*(?![\w'-])")
# "ch" for "sh", the French way ("chou", "chaher"): 37 lines in the mix. Only words that are surely Arabizi.
CH_SHARE = 3
CH_WORDS = {"shu": ("chu", "chou"), "sho": ("cho",), "shaher": ("chaher",), "shahr": ("chahr",), "shi": ("chi",),
            "adesh": ("adech",), "2adesh": ("2adech",), "addesh": ("addech",), "lesh": ("lech",), "mish": ("mich",),
            "mesh": ("mech",), "shwe": ("chwe",), "shway": ("chway",), "shefle": ("chefle",), "shuf": ("chouf",),
            "shtrit": ("chtrit",), "shhour": ("chhour",), "eshhor": ("echhor",), "shbat": ("chbat",),
            "teshreen": ("techrin",), "sheghel": ("cheghel",), "shghel": ("chghel",)}
# Emojis as her chats use them (counts of the seven training exports, Desktop/fyp_wa_scripts/wa_emoji.py): 4.6% of
# messages hold one, nearly always at the end; the crying face leads by far.
EMOJI_SHARE = 4
EMOJIS = ("\U0001F62D",) * 8 + ("\U0001F602",) * 3 + ("\U0001F923", "\U0001F972", "\U0001F979", "\U0001F480",
                                                        "\U0001F64F", "\U0001F62D\U0001F62D", "\U0001F602\U0001F602")


def numbered(question: str, names=()) -> str:
    """ "kh" as 5 and "gh" as 8 in every Arabizi word of the question, or "sh" as "ch": one habit a question."""
    key = question.lower()
    kept = _kept(question, names)
    roll = _pick("numbered", key) % 100

    def free(found: re.Match) -> bool:
        return not any(start <= found.start() < end for start, end in kept)

    if roll < NUMBERED_SHARE:
        def swap(found: re.Match) -> str:
            word = found.group(0)
            if not free(found) or _ENGLISH_GH.search(word):
                return word
            return word.replace("kh", "5").replace("gh", "8")

        return _KH_GH.sub(swap, question)
    if roll < NUMBERED_SHARE + CH_SHARE:
        def french(found: re.Match) -> str:
            word = found.group(0)
            if not free(found) or word not in CH_WORDS:
                return word
            forms = CH_WORDS[word]
            return forms[_pick("ch:" + word, key) % len(forms)]

        return _WORD.sub(french, question)
    return question


def with_emoji(question: str) -> str:
    key = question.lower()
    if _pick("emoji", key) % 100 >= EMOJI_SHARE:
        return question
    return f"{question} {EMOJIS[_pick('which emoji', key) % len(EMOJIS)]}"

