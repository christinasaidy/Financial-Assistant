"""Corrections to stored gold replies, made by code when the mix is built (batch 5, from 2026-11-19).

The stored batches stay as they were reviewed; each fix rewrites one exact SQL shape, so it can only change the lines
it names, and the rebuild (rerender.py) applies it to every reply in an example (the answer and the chat's earlier
turns), so the model never sees the old shape next to the new one.

- "How often do I go to <shop>" (B13, batch 4): it returned only the visits per month (0.7), which no one says.
  It now also returns the visits of those 3 months, so the answer can say "martain bel 3 eshor el ekhrin"
  (approved by Christina on 2026-11-19). The per-month figure stays, as the prompt's rule asks.
"""

import hashlib
import re

from research.dataset import batch1_cleanup

_VISITS_PER_MONTH = re.compile(r"^SELECT ROUND\(COUNT\(DISTINCT receipt_id\) / 3\.0, 1\) AS visits_per_month FROM ")
_WITH_VISITS = "SELECT COUNT(DISTINCT receipt_id) AS visits, ROUND(COUNT(DISTINCT receipt_id) / 3.0, 1) AS visits_per_month FROM "



# - "Did the price of X go up" (B4, batch 3, 42 lines) compared the latest purchase with the one before it whatever
#   its currency (420,000 LBP against $4.20: +9,999,900%). Both purchases are now in the latest one's currency, which
#   is returned too (approved by Christina on 2026-11-19, with the prompt rule "in the same currency").
_PRICE_CHANGE = re.compile(
    r"\(SELECT receipt_date, (?P<price>COALESCE\(unit_price, line_total / quantity\)(?: / size_amount \* 1000)?) AS "
    r"price FROM purchases WHERE (?P<where>item_name = '(?:[^']|'')*'(?: AND size_unit = '[a-z]+')?) ORDER BY "
    r"receipt_date DESC, receipt_id DESC LIMIT 1(?P<offset> OFFSET 1)?\)")
_PRICE_CHANGE_START = "SELECT latest.receipt_date AS latest_date, "


def _same_currency(found: re.Match) -> str:
    where = found.group("where")
    latest_currency = f"(SELECT currency FROM purchases WHERE {where} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1)"
    return (f"(SELECT receipt_date, currency, {found.group('price')} AS price FROM purchases WHERE {where} AND currency = "
            f"{latest_currency} ORDER BY receipt_date DESC, receipt_id DESC LIMIT 1{found.group('offset') or ''})")


def _price_change(reply: str) -> str:
    if not reply.startswith(_PRICE_CHANGE_START) or " AND currency = " in reply:
        return reply
    fixed, count = _PRICE_CHANGE.subn(_same_currency, reply)
    if count != 2:
        raise ValueError(f"A price-change query not in the approved shape: {reply[:120]}")
    return "SELECT latest.currency, " + fixed.removeprefix("SELECT ")



# - "The shop I went to most" (all shops, the top one; 24 lines) counted a bill or a subscription as a visit (one
#   user's answer was Anghami). Bills are left out by their category (Utilities) and subscriptions by name, since
#   they often have no category of their own (approved by Christina on 2026-11-19, option B, with the prompt rule).
SUBSCRIPTION_VENDORS = ("Netflix", "Shahid", "Anghami", "Spotify")
_TOP_VISITED = re.compile(r"^SELECT vendor, COUNT\(DISTINCT receipt_id\) AS visits FROM receipts WHERE (?P<period>.+) "
                          r"GROUP BY vendor ORDER BY visits DESC LIMIT 1$")


def _quoted(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _top_visited(reply: str, vendors) -> str:
    found = _TOP_VISITED.match(reply)
    if not found:
        return reply
    theirs = [name for name in SUBSCRIPTION_VENDORS if name in vendors]
    listed = ", ".join(_quoted(name) for name in theirs)
    not_subscriptions = f" AND vendor NOT IN ({listed})" if theirs else ""
    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending WHERE category <> 'Utilities'"
            f"{not_subscriptions} AND {found.group('period')} GROUP BY vendor ORDER BY visits DESC LIMIT 1")


# - Question words (approved by Christina on 2026-11-22), rewritten in the question and in a chat's earlier questions,
#   so the model never sees them: "man2ish" (1 batch-4 question; her word is mana2ish, the plural of man2ushi) and
#   batch 4's one "3al el" ("aday def3a 3al el iqos" -> "3al iqos").
# - Her batch-1 rules (batch1_cleanup.py) applied to every stored question: they were only ever run on batch 1, and
#   batch 2 still had them: sarfet -> sarafet (174 questions), "ekher 2 shhour" -> "ekher shahrain" (34), "el osbou3
#   li mara2" -> "el jem3a li mar2it" (26), baskawit -> baskot (10), "kam total" -> "aday total" (1). Her "articles"
#   rule is left out: written for batch 1's wording, it breaks batch 2's ("se3er el litre ma3 ..." -> "litre el ma3").
QUESTION_WORDS = ((re.compile(r"(?<!\w)man2ish(?!\w)", re.IGNORECASE), "mana2ish"),
                  (re.compile(r"(?<!\w)3al el (?=\w)", re.IGNORECASE), "3al "),
                  # her rejected spellings still in stored batch 2-3 questions (found by the check table, 2026-11-23):
                  # weeks are jema3 (never jem3at), 3ela2at (never 3alla2at), and "li fet / fetou" is never hers:
                  # "bel 5 shhour li fetou" -> her "bi ekher 5 shhour"
                  (re.compile(r"(?<!\w)jem3at(?!\w)", re.IGNORECASE), "jema3"),
                  (re.compile(r"(?<!\w)3alla2at(?!\w)", re.IGNORECASE), "3ela2at"),
                  (re.compile(r"(?<!\w)ekhe(?!\w)", re.IGNORECASE), "khaye"),  # my brother: her "khaye" (2026-11-23)
                  (re.compile(r"(?<!\w)(?:bel|bl|bi|b) ((?:\w+ )?\w+) li fetou(?!\w)", re.IGNORECASE), r"bi ekher \1"),
                  # "la" is not used for going to a place (her, 2026-11-23: "ro7t aa / jit aa / ro7t aand X"); only
                  # "la 3end X" is ("rehet la 3end Mcdonalds"), and so is "la honik" (her, 2026-11-23: right)
                  (re.compile(r"(?<!\w)(ro7t|re7t|rehet|reht|ru7t|rohet) la (?!(?:3and|3end|aand|3andon|3endon|aandon|"
                              r"3endo|3ando|honik|hunik)(?!\w))", re.IGNORECASE), r"\1 aa "),
                  # her answers of 2026-11-27 (the pre-ft6 audits): rent is "ajar" (never "ijar"); plural "they are"
                  # is "hine" (her 2026-11-23 ruling: "shu hine aktar 3 categories"); "defe3t" is wrong, it is "defe3"
                  (re.compile(r"(?<!\w)ijar(?!\w)", re.IGNORECASE), "ajar"),
                  (re.compile(r"(?<!\w)hiye(?= aktar (?:\d+|tlet|arba3|khames|khamst|tnen|tnayn) categories(?!\w))",
                              re.IGNORECASE), "hine"),
                  (re.compile(r"(?<!\w)defe3t(?!\w)", re.IGNORECASE), "defe3"),
                  # forms she ruled wrong that were still in stored questions, found by the test she asked for over
                  # the whole mix (test_dataset_chat_forms, 2026-11-28): "kam 3elbe X" is "kam 3elbet X"; never
                  # "taba3 el gazoz" (soda); "fershet sean" is "fershet snan"; "shu was" is "shu ken"
                  (re.compile(r"(?<!\w)(kam) 3elbe (?!(?:jebt|jebet|jibt|shtrit|shtarayt|3am|aam)(?!\w))(?=\w)",
                              re.IGNORECASE), r"\1 3elbet "),
                  (re.compile(r"(?<!\w)taba3 el gazoz(?!\w)", re.IGNORECASE), "taba3 el soda"),
                  (re.compile(r"(?<!\w)fershet sean(?!\w)", re.IGNORECASE), "fershet snan"),
                  (re.compile(r"(?<!\w)shu was(?!\w)", re.IGNORECASE), "shu ken"))
# Rulings that came after a line was reviewed: applied to every question, her fine-tune 6 lines too.
LATE_WORDS = ((re.compile(r"(?<!\w)e7jezle(?!\w)", re.IGNORECASE), "7jezle"),)  # book: 7jezle / hjezle, never e7jezle
# Never hers in any wording, and no approved rewording: the line is left out of the mix.
RULED_OUT = re.compile(r"(?<!\w)(?:bekhlas|men jaybte|mn jaybte|sa7abit)(?!\w)", re.IGNORECASE)


def late_rulings(text: str) -> str:
    for word, fixed in LATE_WORDS:
        text = word.sub(lambda m, fixed=fixed: fixed.capitalize() if m.group(0)[0].isupper() else fixed, text)
    return text
QUESTION_RULES = (batch1_cleanup.sarfet, batch1_cleanup.kam_money, batch1_cleanup.rejected_word, batch1_cleanup.dual,
                  batch1_cleanup.period)  # batch 1's order


# - Double letters (approved by Christina on 2026-11-22: "lessen their count if they are the overwhelming majority"):
#   words written doubled in 80% or more of the Arabizi questions (10+ uses) are written single in about half of
#   the questions (a hash of the question picks which; all its listed words change together, so running the fix
#   again changes nothing). 3eddele, 2elle, kallafne, tammouz and adday were already mixed
#   and stay; French and English words (moyenne, dollar) keep their spelling; replies are not changed (her choice).
SINGLE_LETTERS = {"baddi": "badi", "7abbe": "7abe", "ykallefne": "ykalefne", "ayyar": "ayar", "marraat": "marat",
                  "ayyam": "ayam", "3edde": "3ede", "t2elle": "t2ele", "addeh": "adeh", "ma7allet": "ma7alet",
                  "besse": "bese", "7abbet": "7abet", "miyye": "miye", "7ommos": "7omos", "hommos": "homos",
                  "yalla": "yala"}  # fmt: skip
_DOUBLED = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, SINGLE_LETTERS)) + r")(?!\w)", re.IGNORECASE)


def _single(found: re.Match) -> str:
    word = SINGLE_LETTERS[found.group(1).lower()]
    return word.capitalize() if found.group(1)[0].isupper() else word


# - Numbers said in words before a period (her spellings, 2026-11-23): "ekher tlet shhour", "arba3 shhour",
#   "3ashr iyem", 5 = "khames" (a few "khamst"), 6 = "set" (her "set / sette esshor"), in about half of the Arabizi
#   questions that write 3, 4, 5, 6 or 10 in digits before shhour / eshhor / iyem / jema3 ... (other numbers: not hers).
_PERIOD_NOUNS = "shhour|shhur|eshhor|eshor|esshor|oshhor|iyem|iyyem|ayyam|ayam|jema3|jme3|jemaa|jeme3"
_IN_WORDS = {"3": "tlet", "4": "arba3", "5": "khames", "6": "set", "10": "3ashr"}
_DIGITS = re.compile(rf"(?<![\w.])(3|4|5|6|10) ({_PERIOD_NOUNS})(?!\w)", re.IGNORECASE)
_WORDS = re.compile(rf"(?<!\w)(tlet|arba3|khames|khamst|set|3ashr) ({_PERIOD_NOUNS})(?!\w)", re.IGNORECASE)
_AS_DIGITS = {"tlet": "3", "arba3": "4", "khames": "5", "khamst": "5", "set": "6", "3ashr": "10"}

# - This week (her, 2026-11-23: "hay el jem3a is more likely to be used than he el jem3a", both fine): the mix had he 32
#   / hay 2. About 60% of the questions with "he el jem3a / jemaa" say "hay el ..." (a hash of the usual form, which
#   reads hay as he, picks which, so no other pick changes and running it again changes nothing).
_HE_JEM3A = re.compile(r"(?<!\w)(h)e el (jem3a|jemaa)(?!\w)", re.IGNORECASE)
_HAY_JEM3A = re.compile(r"(?<!\w)hay el (jem3a|jemaa)(?!\w)")
HAY_SHARE = 6  # in 10


def hay_el_jem3a(question: str) -> str:
    if not _HE_JEM3A.search(question):
        return question
    if int(hashlib.sha256(f"hay/{_usual(question)}".encode("utf-8")).hexdigest(), 16) % 10 >= HAY_SHARE:
        return question
    return _HE_JEM3A.sub(lambda m: f"{m.group(1)}ay el {m.group(2)}", question)


def _usual(question: str) -> str:
    """The question in lower case with sho / mish / mesh written shu / msh and numbers before a period in digits:
    what the hash-picked fixes read, so none changes what another picks and running them again changes nothing."""
    q = re.sub(r"(?<!\w)(mish|mesh)(?!\w)", "msh", re.sub(r"(?<!\w)sho(?!\w)", "shu", question.lower()))
    q = re.sub(r"(?<!\w)bs(?!\w)", "bas", q)
    q = _HAY_JEM3A.sub(r"he el \1", q)
    return _WORDS.sub(lambda m: f"{_AS_DIGITS[m.group(1)]} {m.group(2)}", q)


def numbers_in_words(question: str) -> str:
    if not _DIGITS.search(question):
        return question
    key = int(hashlib.sha256(f"numbers/{_usual(question)}".encode("utf-8")).hexdigest(), 16)
    if key % 2:
        return question
    five = "khamst" if key % 5 == 0 else "khames"  # mostly khames, her better form
    return _DIGITS.sub(lambda m: f"{five if m.group(1) == '5' else _IN_WORDS[m.group(1)]} {m.group(2)}", question)


def single_letters(question: str) -> str:
    """The question with its listed doubled words single, in about half of the questions."""
    if not _DOUBLED.search(question):
        return question
    if int(hashlib.sha256(_usual(question).encode("utf-8")).hexdigest(), 16) % 2:
        return question
    return _DOUBLED.sub(_single, question)


_OLD_C = "REPLY: fie jewbak 3an masroufak men fawatirak: adde sarfet, aa shu, wen"
_NEW_C = "REPLY: fie jewbak 3an masroufak men fawatirak: adde sarafet, aa shu, wen"


# - Her everyday spellings (2026-11-22: "sho, mish ... are very common"): the mix had sho 1 / shu 1,151 and mish 1 /
#   msh + mesh 193. About a third of the questions with "shu" say "sho", and about a third with "msh" / "mesh" say
#   "mish" (a hash of the question picks which, each word on its own); "bs" in about a quarter of those with "bas"
#   (her 2026-11-18 "bs = bas", and 2026-11-23: the model must understand both).
HER_SPELLINGS = ((re.compile(r"(?<!\w)shu(?!\w)", re.IGNORECASE), "sho", "sho", 3),
                 (re.compile(r"(?<!\w)(msh|mesh)(?!\w)", re.IGNORECASE), "mish", "mish", 3),
                 (re.compile(r"(?<!\w)bas(?!\w)", re.IGNORECASE), "bs", "bs", 4))  # bs: a quarter (her, 2026-11-23)


def her_spellings(question: str) -> str:
    """Stable: the choice reads the question with sho / mish put back, so running it again changes nothing."""
    key = _usual(question)
    for word, spelling, salt, one_in in HER_SPELLINGS:
        if word.search(question) and int(hashlib.sha256(f"{salt}/{key}".encode("utf-8")).hexdigest(), 16) % one_in == 0:
            question = word.sub(lambda m: spelling.capitalize() if m.group(0)[0].isupper() else spelling, question)
    return question


# - "3a shu ra7 aktar shi masari" is wrong (her, 2026-11-24: "yes change it"). Her right forms for what the money
#   went on: "3a shu saraft aktar shi ..." and "3a shu ra7 aktar shi masroufe?"; "aya shaher / yom ra7 fi aktar shi
#   masari" stays (her form). Half the questions get each (a hash of the usual form picks), so running it again
#   changes nothing: neither result matches again.
_RA7_MASARI = re.compile(r"(?<!\w)(3a|aa) shu ra7 aktar shi (?:mene |men )?masari(?!\w)", re.IGNORECASE)


def money_went_on(question: str) -> str:
    if not _RA7_MASARI.search(question):
        return question
    if int(hashlib.sha256(f"went/{_usual(question)}".encode("utf-8")).hexdigest(), 16) % 2:
        return _RA7_MASARI.sub(r"\1 shu ra7 aktar shi masroufe", question)
    return _RA7_MASARI.sub(r"\1 shu sarafet aktar shi", question)


# - "abssat" (simpler) was in 6 stored questions; she finds it too common (2026-11-24) and spells it "absat". Half get
#   her other ways to ask for a simpler answer (her forms: "btari2a ashal", "bi tari2a tenye", "bi tari2a simple
#   aktar"), the rest are spelled "absat".
REWORDED = {"fik tshra7le abssat? ma fhemet li 2elto": "fik teshrahle btari2a ashal? ma fhemet li 2elto",
            "ma fhemet, baddi shar7 abssat la ekher jaweb": "ma fhemet, shra7le ekher jaweb bi tari2a simple aktar",
            "fik teshra7le abssat? ma fhemet el jawab": "ma fhemet el jawab, fik teshra7le bi tari2a tenye?",
            # "kif fiye save" is wrong (her, 2026-11-29, reports/ft6_final_batch_review.md part 5): b4-49-22, one copy
            "my salary 3am yekhtefe, kif fiye save?": "my salary 3am yekhtefe, kif fiye wafer?"}
_ABSSAT = re.compile(r"(?<!\w)(a)bssat(?!\w)", re.IGNORECASE)


def fixed_question(question: str) -> str:
    question = _ABSSAT.sub(r"\1bsat", REWORDED.get(question, question))
    for rule in QUESTION_RULES:
        question = rule(question)
    for word, fixed in QUESTION_WORDS:
        question = word.sub(fixed, question)
    question = late_rulings(money_went_on(question))
    return hay_el_jem3a(numbers_in_words(her_spellings(single_letters(question))))


# - Capitals (plan item A4, 2026-11-23): an iPhone starts a message with a capital, but the stored Arabizi / mixed
#   questions start in lower case. About 30% of the questions starting with a lower-case letter get a capital first
#   letter (a hash of the usual form picks; it is read in lower case, so no other pick changes). Applied when the
#   mix is built, with the other typing effects (shop_names.Swapper), not in fixed_question.
CAPITAL_SHARE = 3  # in 10


def capitalised(question: str) -> str:
    if not question[:1].islower():
        return question
    if int(hashlib.sha256(f"capital/{_usual(question)}".encode("utf-8")).hexdigest(), 16) % 10 >= CAPITAL_SHARE:
        return question
    return question[0].upper() + question[1:]


# - Reply words (her rulings, 2026-11-23): table C's man reply says "adde sarafet" (it said "sarfet", approved before
#   her "sarfet is wrong"); stored replies are changed before their gender form is looked up. And fawatirak /
#   fawatirik are correct but fwatirak / fwatirik a bit more common: about 60% of the replies that use them say
#   fwatirak / fwatirik (a hash of the question picks which; the reply tables keep her approved fawatirak).
REPLY_WORDS = ((f"{_OLD_C}", f"{_NEW_C}"),)


def stored_reply_words(reply: str) -> str:
    for old, new in REPLY_WORDS:
        reply = reply.replace(old, new)
    return reply


_FAWATIR = re.compile(r"(?<!\w)fawatir(ak|ik)(?!\w)")


_EITHER_FAWATIR = re.compile(r"(?<!\w)f(?:a)?watir(ak|ik)(?!\w)")  # fawatirak or fwatirak


# - "shuflak fwatirak" / "men fwatirak", never "bel fwatirak" after shuf / shuflak (her marking of the Haiku small-talk
#   test, 2026-11-26). The woman's form of the approved memory reply said "Bas fiye shuflik bel fawatirik" (6 replies
#   in the mix, more in chats' earlier turns); it becomes her "shuflik fawatirik". The same after shouf / tshuf with
#   no object pronoun: "shouf bel fwatir" -> "shouf men el fwatir", "tshuf shi bi fwatirak" -> "tshuf shi men
#   fwatirak" (her "men fwatirak"). "fettesh bel fawatir" (search in) and "ana bas bel fawatir" are not after shuf
#   and stay. Run after the gender form is chosen (for_gender writes the woman's form), so in reply_spellings.
_SHUFLAK_BEL = re.compile(r"(?<!\w)(b?shufl(?:ak|ik)|b?shefl(?:ak|ik)) (?:bel|bl|bil|bi|b) (f(?:a)?watir(?:ak|ik))(?!\w)",
                          re.IGNORECASE)  # fmt: skip
_SHUF_BEL = re.compile(r"(?<!\w)((?:t)?sh(?:o|ou|u)f(?:e)?) ((?:shi )?)(?:bel|bl|bil|bi|b) (f(?:a)?watir)(ak|ik)?(?!\w)",
                       re.IGNORECASE)  # fmt: skip


def shuf_fwatir(reply: str) -> str:
    reply = _SHUFLAK_BEL.sub(r"\1 \2", reply)
    return _SHUF_BEL.sub(lambda m: f"{m.group(1)} {m.group(2)}men "
                                   + (f"{m.group(3)}{m.group(4)}" if m.group(4) else "el fwatir"), reply)  # fmt: skip


_SARAFIT = re.compile(r"(?<!\w)sarafit(?!\w)")


def reply_spellings(reply: str, question: str) -> str:
    """About 60% of the replies saying fawatirak / fwatirak say fwatirak, the rest fawatirak, whatever the stored reply
    said (the check table, 2026-11-23: 37 stored replies already said fwatirak, so changing only the fawatirak ones
    gave 76%). Never "bel fwatirak" after shuf (shuf_fwatir, 2026-11-26)."""
    if not reply.startswith("SELECT"):
        reply = _SARAFIT.sub("sarafte", shuf_fwatir(reply))  # "you spent" to a woman: sarafte (2026-11-27)
    if reply.startswith("SELECT") or not _EITHER_FAWATIR.search(reply):
        return reply
    short = int(hashlib.sha256(f"fwatir/{_usual(question)}".encode("utf-8")).hexdigest(), 16) % 10 < 6
    return _EITHER_FAWATIR.sub(lambda m: ("fwatir" if short else "fawatir") + m.group(1), reply)


# - A bill's rounding line is not a visit either (her ruling, 2026-11-23, found by the new-kinds work): the approved
#   clause category <> 'Utilities' still counted a bill's receipt through its 'Tax, discounts & rounding' row (one
#   user: EDL 3, Ogero 3 "visits"). Counts over category_spending leave both categories out.
_BILLS_CLAUSE = "category <> 'Utilities'"
NOT_BILLS = "category NOT IN ('Utilities', 'Tax, discounts & rounding')"


def _no_rounding_visits(reply: str) -> str:
    if reply.startswith("SELECT") and "FROM category_spending" in reply and "COUNT(" in reply:
        return reply.replace(_BILLS_CLAUSE, NOT_BILLS)
    return reply


def fixed_reply(reply: str, vendors=()) -> str:
    """The gold reply with every approved fix applied (`vendors`: the user's, as the prompt lists them); any other
    reply is returned as it is."""
    return _no_rounding_visits(_top_visited(_price_change(_VISITS_PER_MONTH.sub(_WITH_VISITS, stored_reply_words(reply), count=1)), vendors))


# - "The pharmacy" when the user has two (her ruling, 2026-11-22): a stored question about "el saydaliye / pharmacie /
#   the pharmacy" with no name, from a user with more than one pharmacy, added them all up; it now asks which,
#   naming them (genders.PHARMACIES gives the woman's and neutral forms). "a / any pharmacy", the plural
#   ("saydaliyet" alone, "pharmacies") and a named one ("saydaliyet Mazloum", "Pharmacie Nassar") are left as they are.
_ONE_PHARMACY = re.compile(r"(?<![\w-])(saydaliye|saydalie|pharmacie|pharmacy)(?!\w)", re.IGNORECASE)
_ANY = re.compile(r"(?<!\w)(a|any)\s+$", re.IGNORECASE)


def pharmacy_reply(reply: str, question: str, vendors=(), english: bool = False) -> str:
    pharmacies = sorted(v for v in vendors if v.startswith("Pharmacie"))
    if len(pharmacies) < 2 or not reply.startswith("SELECT"):
        return reply
    if f"vendor IN ({', '.join(map(_quoted, pharmacies))})" not in reply:
        return reply
    found = _ONE_PHARMACY.search(question)
    if not found or _ANY.search(question[: found.start()]):
        return reply
    names = {w.lower() for p in pharmacies for w in p.split()[1:]}
    if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", question, re.IGNORECASE) for n in names):
        return reply
    a, b = pharmacies[:2] if len(pharmacies) == 2 else (", ".join(pharmacies[:-1]), pharmacies[-1])
    return f"CLARIFY: {a} or {b}?" if english else f"CLARIFY: azdak {a} aw {b}?"


# - Gold replies left out of the mix (found by the pre-mortem audit, 2026-11-22): a question that names a period
#   whose SQL has no date at all (8 batch-1 lines: "how much did I spend on President cheese this month"), and visits
#   counted for a bill or a subscription (41 lines: "kam marra re7et 3a Touch?"; her rule: bills are not visits).
_PERIOD = re.compile(r"\b(this|last) (month|year|week)\b|\bhal (shaher|sene|jem3a|jemaa|osbou3)\b|\bekher shaher\b|"
                     r"\bmbere7\b|\byesterday\b|\btoday\b|\blyom\b|since the start", re.IGNORECASE)  # fmt: skip
_BILLS = ("Netflix", "Spotify", "Shahid", "Anghami", "Ishtirak el Hay", "Ogero", "EDL", "Alfa", "Touch")


# - Answerable + advice (her ruling, 2026-11-23: "answer the answerable part"): two stored lines asking where the
#   money goes AND how to save were refused. Their answerable part names no period, so they ask which period, with
#   her approved period question (genders.PERIOD_QUESTIONS: for_gender picks the form). Advice-only lines stay
#   UNSUPPORTED; with a period ("wayn 3am yekhtefe ma3ashe hal shaher?") the stored query already answers.
ANSWERABLE_ADVICE = frozenset({"wayn 3am yekhtefe ma3ashe? w kif bwafir?",
                               "badi a3ref wayn aam bi tiro mosriyete, w shu baamel la wafir"})
# Her decision (2026-11-26, ft6 batch 1 review): with no period, the answerable part is answered as if asked alone,
# never "ask the period": where the money goes is spending by category over all receipts.
ALL_SPENDING_BY_CATEGORY = ("SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd "
                            "FROM category_spending GROUP BY category, currency ORDER BY total_spent_usd DESC")  # fmt: skip


# - How to stop (smoking, ...) is advice, so UNSUPPORTED like the ft6 lines ("kif bwa2ef?", "any tips la wa2ef el
#   dekhan?"; plan A5, approved 2026-11-26): the talk job's "kif fie wa2if dekhan" was a small-talk REPLY. Only a
#   question asking HOW ("kif" + can I / do I + stop or quit); her statements ("lezem wa2if eshtere osas ...", "wa2afet
#   ruh aa gym") stay small talk.
_HOW_TO_STOP = re.compile(r"^\W*kif (?:fie|fiye|fiyi|fine|fini|bi|b)? ?(?:wa2(?:e|i)f|bwa2(?:e|i)f|2e2ta3|e2ta3|o2taa|"
                          r"bo2ta3|b2e2ta3)\b", re.IGNORECASE)  # fmt: skip


# - Month by month with no period (the pre-ft6 audit, 2026-11-27): the rule and the trend lines (ft6-f01, f03) answer
#   it with one USD total a month over the last 6 complete months and this one; five talk lines asked "which months"
#   back (CLARIFY: azdak ayya ashhor bel zabt?). Their gold is now that query, as ft6-f01's.
MONTH_BY_MONTH = frozenset({"bte2dar tfarjine kel shaher la7alo?", "bte2dar t2elle adde sarafet kel shaher la7alo?",
                            "can you show me each month separately?", "bade e2dar 2aren masroufe men shaher la shaher.",
                            "be2dar 2aren adde sarafet shaher b shaher?"})  # fmt: skip
MONTHLY_TREND = ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts "
                 "WHERE receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP BY month "
                 "ORDER BY month")  # fmt: skip
# - Small talk (her rulings, 2026-11-24 / 25, applied to older lines on 2026-11-27): a TIRED user gets "yaatik / yaatike
#   el aafye, rte7 / rte7e shwe" (never "Ma3lesh"; table J's tired-c, her forms), and "el wad3 ktir met3ib / b ta3ib"
#   (the writer's, not hers) becomes her own reply to price complaints, "Ktir fi ghala, ma3ak 7a2!", or for a tired
#   user her "Ya3tik el 3afye! Rte7 shwe.". The man's form is written here; for_gender gives the user's form.
_TIRED = re.compile(r"(?<!\w)(ta3ben|ta3bene|ta3ban|ta3bane|te3ben|te3bene|t3ebet|te3bet|t3abet)(?!\w)", re.IGNORECASE)
_MA3LESH_BETTER = re.compile(r"^REPLY: Ma3lesh, inshalla kel shi bi sir a7san! (?:Fiye se3d[ai]k b shi\?|Fi shi fiye se3ed "
                             r"fi\?)$")  # fmt: skip
TIRED_REPLY = "REPLY: Yaatik el aafye, rte7 shwe! W eza baddak shi ba3den, ana hon."
_HARD_TIMES = re.compile(r"^REPLY: Wallah (?:ma3[ai]k 7a2, )?el wad3 ktir (?:bu ta3ib|b ta3ib|met3ib)!")
PRICES_REPLY, TIRED_SHORT = "REPLY: Ktir fi ghala, ma3ak 7a2!", "REPLY: Ya3tik el 3afye! Rte7 shwe."


def advice_reply(reply: str, question: str) -> str:
    if reply.strip() == "UNSUPPORTED" and question.strip() in ANSWERABLE_ADVICE:
        return ALL_SPENDING_BY_CATEGORY
    if reply.startswith("REPLY:") and _HOW_TO_STOP.search(question):
        return "UNSUPPORTED"
    if reply.startswith("CLARIFY:") and question.strip().lower() in MONTH_BY_MONTH:
        return MONTHLY_TREND
    if _MA3LESH_BETTER.match(reply) and _TIRED.search(question):
        return TIRED_REPLY
    if _HARD_TIMES.match(reply):
        return TIRED_SHORT if _TIRED.search(question) else PRICES_REPLY
    return reply


# - Answer sentences (plan A5; her ruling of 2026-11-25): "3and / aand" before a place, never "3al / aal / la" ("Sarafet
#   3and Sushi Co"); "la" stays for a company the user pays (bills, subscriptions, taxis, delivery: "dafa3et la EDL",
#   "la Allo Taxi"). The app's own fix (answer_checks.fix_place_words, with the word table's kinds of shop), applied to
#   every stored answer naming a shop. A shop name followed by an item word is a brand of item ("3al Wooden Bakery
#   bread") and stays.
def answer_place_words(answer: str) -> str:
    from app.domain.assistant.answer_checks import fix_place_words
    from app.infrastructure.sql.word_table import load_word_table

    table = load_word_table()
    items = table.item_words()
    shops = [name for name in table.shops if re.search(rf"(?i)(?<!\w){re.escape(name)}(?!\w)", answer)]
    places = [name for name in shops if not any(
        word.lower() in items for word in re.findall(rf"(?i)(?<!\w){re.escape(name)} (\w+)", answer))]
    return fix_place_words(answer, places, table) if places else answer


def wrong_gold(question: str, reply: str) -> str | None:
    """Why a stored gold reply must not be trained on, or None."""
    reads = reply.startswith("SELECT") and " FROM " in reply  # a query over the receipts, not a placeholder
    if reads and _PERIOD.search(question) and "receipt_date" not in reply and "CURRENT_DATE" not in reply:
        return "a period with no date"
    if "COUNT(DISTINCT receipt_id) AS visits" in reply and any(f"vendor = {_quoted(b)}" in reply for b in _BILLS):
        return "visits to a bill"
    return None


def history_problem(question_turns, names) -> str | None:
    """Why the earlier turns of a chat could never come from the app, or None: an earlier query naming a category,
    shop or item not in the user's lists (the 6 "Rent" chats), or an earlier "the pharmacy" turn still adding two up."""
    for turn in question_turns:
        for column, listed in (("category", names.categories), ("vendor", names.vendors), ("item_name", names.items)):
            for name in re.findall(rf"{column} = '((?:[^']|'')*)'", turn.reply):
                if name.replace("''", "'") not in listed:
                    return f"an earlier {column} not listed"
        if pharmacy_reply(turn.reply, turn.question, names.vendors) != turn.reply:
            return "an earlier pharmacy turn adding two up"
    return None


# - Double letters, round 2 (her rulings of 2026-11-26: "don't default to double letters, both are right", single at
#   least as common as double; and no spelling of one word mostly in one answer type, the ma7allet lesson). Applied to
#   every finished row of the mix (spelled, called by mix.py after history and the shop swap, so no other pick moves),
#   never to her fine-tune 6 lines (spec "ft6-", her exact reviewed wording), never inside a query, never inside a
#   listed shop, item or category name.
#   - marra / marrat, barra, baddik / baddak, badde: single in a share of the texts that write them doubled (a hash
#     of the text with every listed word written doubled picks, each word on its own, so the same text always gets
#     the same form and running it again changes nothing). Questions are picked by their own text; replies and
#     answer sentences by their text and the question (one reply form is used by many questions). The shares (in 10)
#     leave single at least as common as double with the fine-tune 6 lines as they are; barra in questions needs all
#     of them (17 of the 36 uses are not ft6); marrat in questions was already even (34 / 36) and stays.
#   - ma7allet / ma7alet in a question: a hash of the question (either spelling read as ma7allet) picks one of the
#     two, half each, whatever the answer type, so neither spelling goes with one type.
LETTER_SPREAD = (  # (doubled, single, share in questions, share in replies and answers)
    ("marraat", "marat", 0, 6), ("marrat", "marat", 0, 6), ("marra", "mara", 5, 6), ("barra", "bara", 5, 6),
    ("baddik", "badik", 5, 5), ("baddak", "badak", 5, 5), ("badde", "bade", 7, 5))  # fmt: skip
_LETTER_WORDS = {double: re.compile(rf"(?<![\w-]){double}(?![\w-])", re.IGNORECASE) for double, *_ in LETTER_SPREAD}
_AS_DOUBLED = re.compile(r"(?<![\w-])(" + "|".join(sorted({single for _, single, *_ in LETTER_SPREAD} | {"ma7alet"},
                                                          key=len, reverse=True)) + r")(?![\w-])")  # fmt: skip
_TO_DOUBLED = {"marat": "marrat", "mara": "marra", "bara": "barra", "badik": "baddik", "badak": "baddak",
               "bade": "badde", "ma7alet": "ma7allet"}
_SHOPS_WORD = re.compile(r"(?<![\w-])ma7all?et(?![\w-])", re.IGNORECASE)


def _spelling_key(text: str) -> str:
    """The text in lower case with every listed word written doubled: what the picks read."""
    import unicodedata

    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return _AS_DOUBLED.sub(lambda m: _TO_DOUBLED[m.group(1)], text)


def _picked(salt: str, key: str, share: int, out_of: int = 10) -> bool:
    return int(hashlib.sha256(f"{salt}/{key}".encode("utf-8")).hexdigest(), 16) % out_of < share


def _in_names(text: str, names) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for name in names if name
            for m in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE)]  # fmt: skip


def _respelled(text: str, word: re.Pattern, spelling: str, names) -> str:
    kept = _in_names(text, names)

    def one(m: re.Match) -> str:
        if any(start <= m.start() < end for start, end in kept):
            return m.group(0)
        return spelling.capitalize() if m.group(0)[0].isupper() else spelling

    return word.sub(one, text)


# - "On it / on them" (her ruling of 2026-11-28, "fed up with this one"): the FULL forms are the main ones, 3alay /
#   aalay (m), 3alaya / aalaya / 3alayha (f), 3alayon / aalayon (pl); the short 3leh / 3leha / 3layon are a rare
#   variant, at most about 1 in 5. A short form stays in 2 of 10 of the texts that write it (a hash of the text with
#   every form of the group read as the short one, so the pick is stable); the others take one of the full forms, by
#   the same hash. Questions, replies and answer sentences, her ft6 lines too; never a query or a listed name.
ON_IT = (("3leh", ("3alay", "aalay")), ("3leha", ("3alaya", "aalaya", "3alayha")), ("3layon", ("3alayon", "aalayon")))
SHORT_KEPT = 2  # in 10
_SHORT_ON_IT = {short: re.compile(rf"(?<![\w-]){short}(?![\w-])", re.IGNORECASE) for short, _ in ON_IT}
_FULL_ON_IT = re.compile(r"(?<![\w-])(" + "|".join(sorted({f for _, full in ON_IT for f in full}, key=len, reverse=True))
                         + r")(?![\w-])", re.IGNORECASE)  # fmt: skip
_AS_SHORT = {f: short for short, full in ON_IT for f in full}


def spread_on_it(text: str, context: str = "", names=(), reply: bool = False) -> str:
    """`text` with each short "on it" form kept in about 2 of 10 texts and a full form in the others."""
    if text.startswith(("SELECT", "WITH")) or not any(word.search(text) for word in _SHORT_ON_IT.values()):
        return text
    key = _FULL_ON_IT.sub(lambda m: _AS_SHORT[m.group(1).lower()], _spelling_key(context + "\n" + text if reply else text))
    for short, full in ON_IT:
        if not _SHORT_ON_IT[short].search(text):
            continue
        pick = int(hashlib.sha256(f"on-it/{short}/{key}".encode("utf-8")).hexdigest(), 16)
        if pick % 10 < SHORT_KEPT:
            continue
        text = _respelled(text, _SHORT_ON_IT[short], full[pick // 10 % len(full)], names)
    return text


def spread_letters(text: str, context: str = "", names=(), reply: bool = False) -> str:
    """`text` (a question, or with reply=True a reply or answer sentence; `context` is its question) with the listed
    doubled words single in their share of the texts, and the short "on it" forms rare (spread_on_it, 2026-11-28).
    The double-letter picks read the text as it came, so they are the same as before the "on it" spread."""
    if text.startswith(("SELECT", "WITH")):
        return text
    key = _spelling_key(context + "\n" + text if reply else text)
    for double, single, in_questions, in_replies in LETTER_SPREAD:
        if _LETTER_WORDS[double].search(text) and _picked(f"letters/{double}", key, in_replies if reply else in_questions):
            text = _respelled(text, _LETTER_WORDS[double], single, names)
    return spread_on_it(text, context, names, reply)


def spread_shops_word(question: str, names=()) -> str:
    """ma7allet or ma7alet, half each by a hash of the question, so neither goes with one answer type."""
    if not _SHOPS_WORD.search(question):
        return question
    spelling = "ma7allet" if _picked("ma7allet", _spelling_key(question), 1, 2) else "ma7alet"
    return _respelled(question, _SHOPS_WORD, spelling, names)


# - "7asab no3 el masrouf" (by kind of spending) is not the most natural and repeats a lot (her, 2026-11-26): 17 older
#   questions said it. A hash of the question picks one of her ways to say "by category", and about 1 in 6 keep it.
#   After "m2assam" (divided) only the forms that follow it; "3a aya categories ra7o" (which categories they went on)
#   only when the money is plural (masari, mosriyete). The gold is the same (spending by category).
_NO3_EL_MASROUF = re.compile(r"(?<![\w-])(m2assam )?7asab no3 el masrouf(?![\w-])", re.IGNORECASE)
BY_CATEGORY = ("7asab el categories", "category category", "kel category la7ala", "m2assam 7asab el category",
               "3a aya categories ra7o")  # fmt: skip
AFTER_M2ASSAM = ("7asab el categories", "category category", "7asab el category")
_PLURAL_MONEY = re.compile(r"(?<![\w-])(masari|masare|mosriyete|masriyete|mosriyeti)(?![\w-])", re.IGNORECASE)
KEEP_NO3 = 6  # 1 in 6 keep "no3 el masrouf"


def by_category_words(question: str) -> str:
    found = _NO3_EL_MASROUF.search(question)
    if not found:
        return question
    pick = int(hashlib.sha256(f"no3/{_spelling_key(question)}".encode("utf-8")).hexdigest(), 16)
    if pick % KEEP_NO3 == 0:
        return question
    if found.group(1):
        return question[:found.start()] + "m2assam " + AFTER_M2ASSAM[pick // KEEP_NO3 % len(AFTER_M2ASSAM)] + question[found.end():]
    forms = BY_CATEGORY if _PLURAL_MONEY.search(question) else BY_CATEGORY[:-1]
    return question[:found.start()] + forms[pick // KEEP_NO3 % len(forms)] + question[found.end():]


def spelled_question(question: str, names=()) -> str:
    from research.dataset.chat_forms import (  # noqa: PLC0415
        chat_spellings, month_spread, numbered, texted, with_emoji)

    # the older batches' questions also take the chats' spellings, short forms and months (2026-11-28); her
    # fine-tune 6 lines never come through here (spelled: only the double-letter spread for them)
    spread = spread_shops_word(spread_letters(by_category_words(question), names=names), names)
    return with_emoji(numbered(texted(chat_spellings(month_spread(spread), names), names), names))


# - "aal / 3al <shop>" in a question (her rulings of 2026-11-16 and 2026-11-25): before a named shop "3and / aand",
#   or "aa / 3a" after a verb of going ("rehet aa Pharmacie Nassar"); "la <shop>" stays ("nafs el shi la X" = for X),
#   and so does a company the user pays and a shop name followed by an item word (a brand: "3al Wooden Bakery bread").
_GOING = re.compile(r"(?<!\w)(rehet|reht|re7t|ro7t|ru7t|rohet|ruh|rou7|ra7|rehte|ro7te)(?:\s+\w+){0,2}\s*$", re.IGNORECASE)


def question_place_words(question: str, vendors=()) -> str:
    if not re.search(r"(?i)(?<!\w)(3al|aal)\s", question):
        return question
    from app.domain.assistant.answer_checks import _PAYEE_KINDS
    from app.infrastructure.sql.word_table import load_word_table

    table = load_word_table()
    places = [v for v in sorted(vendors, key=len, reverse=True) if v and table.shop_kind(v) not in _PAYEE_KINDS]
    if not places:
        return question
    items = table.item_words()
    shops = "|".join(re.escape(v) for v in places)

    def one(m: re.Match) -> str:
        after = question[m.end():].split(None, 1)
        if after and re.sub(r"\W", "", after[0]).lower() in items:
            return m.group(0)
        going = _GOING.search(question[: m.start()])
        word = ("3a" if going else "3and") if m.group(1).lower() == "3al" else ("aa" if going else "aand")
        return f"{word} {m.group(3)}"

    return re.sub(rf"(?i)(?<!\w)(3al|aal)\s+(el\s+)?({shops})(?!\w)", one, question)


# Spec prefixes of reviewed lines whose text is never rewritten, in any stage (rerender's reply spread, the capital, the
# dropped accents, the double-letter spread): the judgement lines and the follow-ups after a not-found question, her
# review of 2026-11-30 ("letter for letter", ft6_judgement.py, ft6_followups.py).
LETTER_FOR_LETTER = ("ft6-jd-", "ft6-ch-jd-", "ft6-fu-", "ft6-ch-fu-")


def spelled(row: dict) -> dict:
    """The finished row (a question with its earlier turns, or an answer example) with the spelling spread. Her
    fine-tune 6 lines (spec "ft6-") and earlier turns taken from them (labels history_specs) get only the double-letter
    spread of LETTER_SPREAD (her ruling of 2026-11-27: both forms right, single at least as common); every other word
    of her wording stays."""
    from app.domain.assistant.prompt import Exchange, build_prompt

    from research.dataset.rerender import UnreadablePrompt, read_prompt
    from research.dataset.users import gender_of

    labels = row["labels"]
    if labels.get("repair"):  # a second attempt (ft6_repairs): its wrong first reply is quoted in the prompt as it was
        return row
    if str(labels.get("spec", "")).startswith(LETTER_FOR_LETTER):
        return row
    hers = str(labels.get("spec", "")).startswith("ft6-")
    prompt, reply = row["messages"][0]["content"], row["messages"][1]["content"]
    if labels["kind"] == "answer":
        question = _ANSWER_QUESTION.search(prompt)
        asked = question.group(1) if question else ""
        new_prompt = _ANSWER_QUESTION.sub(lambda m: "Question: " + spread_letters(
            m.group(1) if hers else by_category_words(m.group(1))), prompt, count=1)  # fmt: skip
        new_reply = spread_letters(reply, asked, reply=True)
    else:
        try:
            parts = read_prompt(prompt)
        except UnreadablePrompt:
            return row
        names = (*parts.names.vendors, *parts.names.items, *parts.names.categories)
        specs = labels.get("history_specs") or []

        def asked_well(text: str, from_hers: bool) -> str:
            if from_hers:
                return spread_letters(text, names=names)
            return spelled_question(question_place_words(text, parts.names.vendors), names)

        history = tuple(
            Exchange(asked_well(e.question, hers or (index < len(specs) and str(specs[index]).startswith("ft6-"))),
                     spread_letters(e.reply, e.question, names, True))
            for index, e in enumerate(parts.history))  # fmt: skip
        question = asked_well(parts.question, hers)
        new_reply = spread_letters(reply, parts.question, names, reply=True)
        if question == parts.question and history == parts.history:
            new_prompt = prompt
        else:
            new_prompt = build_prompt(question, parts.names, parts.today, history, gender=gender_of(labels["user"]))
    if new_prompt == prompt and new_reply == reply:
        return row
    return {**row, "messages": [{**row["messages"][0], "content": new_prompt},
                                {**row["messages"][1], "content": new_reply}, *row["messages"][2:]]}


_ANSWER_QUESTION = re.compile(r"^Question: (.*)$", re.MULTILINE)


# - The shop swap (shop_names.Swapper) and nicknames (an outside review, 2026-11-28): s-t-17 asked about "Carefour"
#   (her spelling of Carrefour, not one the catalogue lists) while the swapped gold filtered "Supermarket Assaf". A shop
#   is swapped only when no question of the row writes it in a spelling the swap cannot replace: a word of 5 letters
#   or more close to one of the shop's own words (one letter off up to 6 letters, two for a longer one, the same first
#   two letters) that is none of its listed spellings, no word of a listed shop, no item word and none of the app's
#   English or Arabizi words.
_LETTERS = re.compile(r"[a-z0-9]+")
_KIND_WORDS = frozenset({"supermarket", "supermarche", "market", "cafe", "café", "pharmacie", "pharmacy", "restaurant",
                         "snack", "furn", "boulangerie", "station", "boucherie", "patisserie", "pâtisserie", "mini",
                         "epicerie", "alimentation", "chez", "shop", "the", "el", "and", "bou", "abou", "abi", "cinema",
                         "cinemas", "saydaliye", "saydaliyet", "saydalie", "dekenet", "dekkenet", "dekkene", "ma7al"})  # fmt: skip


def _plain_words(text: str) -> list[str]:
    import unicodedata

    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")
    return _LETTERS.findall(text)


def _distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def near_spellings(text: str, spellings, listed=()) -> list[str]:
    """The words of `text` that look like a misspelling of the shop (`spellings`: its name and the spellings the swap
    replaces) but are none of them and no word of a `listed` shop."""
    known = {w for s in spellings for w in _plain_words(s)}
    own = {w for w in known if len(w) >= 5 and not _is_kind(w)}
    others = {w for name in listed for w in _plain_words(name)} | _common_words()
    found = []
    for word in _plain_words(text):
        if len(word) < 5 or word in known or word in others or _is_kind(word) or re.search(r"\d", word):
            continue  # a word with a digit is Arabizi ("halla2"), never a printed shop name
        for mine in own:
            if mine.startswith(word):  # "khali" (my uncle) is no misspelling of "Khalil"
                continue
            if word[:2] == mine[:2] and _distance(word, mine) <= (1 if min(len(word), len(mine)) <= 6 else 2):
                found.append(word)
                break
    return found


def _is_kind(word: str) -> bool:
    """A kind of shop (saydaliye, cinema, dekkenet ...): never one shop's name."""
    return word in _KIND_WORDS


def _common_words() -> frozenset[str]:
    """Words that are never a shop's misspelling: the app's English and Arabizi words and every item's spellings."""
    global _COMMON
    if _COMMON is None:
        from app.domain.assistant import checks
        from app.infrastructure.sql.word_table import load_word_table

        _COMMON = frozenset(checks._ARABIZI | checks._ENGLISH | load_word_table().item_words())
    return _COMMON


_COMMON = None
