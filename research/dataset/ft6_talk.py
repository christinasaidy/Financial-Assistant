"""Fine-tune 6: small talk that never repeats itself and answers what was just said (plan
documentation/research_critique/PLAN_2026-11-25.md, A1 "Repeating its own previous reply": sing / dance x4 and
"habibi" in her chat; the mix's 524 small-talk replies are 195 sentences, and no example has two or more small-talk
turns before it).

    python -m research.dataset.ft6_talk --prepare   # every turn of every chat through the app (seed, run, remove)
    python -m research.dataset.ft6_talk --review    # -> reports/ft6_talk_review.md (the new replies first)
    python -m research.dataset.ft6_talk --audit     # the variant table, reply copies, offers, test copies
    python -m research.dataset.ft6_talk --replay    # her reviewed chats -> data/ft6/talk_{train,validation}.jsonl

The parts (drafts in raw/ft6/talk/drafts.txt):
1. chain: 2-4 small-talk turns in a row, the last a small-talk turn whose reply repeats no earlier reply of the chat
   and answers what was just said: asked to sing or dance twice, "habibi / bhebbak / tetjawazne", a laugh or "tayeb"
   after a joke, greetings and thanks; small talk after a spending answer; and two chats whose last turn is a
   spending question after small talk (SQL, from ft6_chats' builders);
2. react: the right reaction (tired / stressed, paid / a new job, sad / angry, bored, the assistant's name, "are you
   a robot", who made it, "inta ghabe", goodbyes, thanks, and "ma fhemet / shu ya3ne / sorry?" after a small-talk
   reply);
3. neutral: users whose gender is not given (users.gender_of: NOT_GIVEN), whose replies hold no "you" form at all.

Replies come from REPLIES: her approved ones (genders.SMALLTALK / TALK in their three forms, talk.py's and
smalltalk.py's English) and new ones written here in her style. Every new Arabizi reply is marked ⚠ for her review.
A draft names a reply by its key; the example holds the user's own form (man / woman / not given). Each reply text is
used at most twice in the batch, counting the chats' earlier turns.

Decisions (the builder's; recorded here, none needed her):
- The app never knows the gender, so the app is asked to take each reply's NOT-GIVEN form (as ft6_chats does), with
  the chat's earlier replies in their not-given form: its reply checks (masculine words, a repeat of an earlier reply)
  then judge what the app would really see. The example holds the user's form.
- "ma fhemet / shu ya3ne / sorry?" after a small-talk reply goes to the model (the app's _explain_again only runs
  after an answer), so the reply says what the last reply meant, more simply. After a query they are never used here
  (the app answers them itself; a test).
- The assistant speaks of itself in the masculine ("ana mnih", "ana mosa3ed" in her approved table): "ana shater",
  "mjawaz", "mabsut".
- A week is "jemaa" and "jem3a", about half each, in both REPLY and SQL turns (her ask, 2026-11-26).
- Spec "ft6-st-<id>", part "ft6_talk"; a chat's history_role is "dependent" (each reply answers the turn before it),
  except a spending question after small talk ("independent": it states everything). Template "ST6-<part>" (not
  R1-R5, which the mix drops).
- Replies are stored as written, like ft6_chats' (the mix's rerender finds their forms, then spells fwatirak /
  fawatirak); the app is checked with the spelled not-given form, as the mix will show it. The history questions are
  ones fixes.fixed_question leaves as they are, so rerender changes only those spellings (a test, with these forms
  in genders.py).

The drafts:
    @ <id> | <part> | <user> | <language> [| ⚠ why]
    > <question> | <gold> [| ⚠ why]      an earlier turn
    = <question> | <gold> [| ⚠ why]      the final turn (exactly one, last)
- gold: "reply:<key>" (a key of REPLIES) or an ft6_chats SQL gold ("<builder>;<arg>;<period>;<shop>");
- user: a batch 1-4 training or validation user (the split follows the user); language: ar / mix / en.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Gender

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset.genders import MASCULINE_WORDS, SMALLTALK, TALK, Forms

RAW_DIR = build.RAW_DIR / "ft6" / "talk"
DRAFTS = RAW_DIR / "drafts.txt"
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft6"
REVIEW_FILE = Path(__file__).resolve().parents[2] / "reports" / "ft6_talk_review.md"
SPEC = "ft6-st-"
PARTS = ("chain", "react", "neutral", "useless", "round3")
WANTED = {"chain": 40, "react": 40, "neutral": 20, "useless": 6, "round3": 15}  # "about"; "useless" / "round3": hers
# Parts drafted after her last review: not in reviewed.json until she reviews them. None now (round 3 reviewed).
NEW_PARTS: tuple[str, ...] = ()
# Replies she has not reviewed yet: kept out of table J (genders_table_j.py), listed in the additions file instead.
UNREVIEWED: tuple[str, ...] = ()  # round 3 reviewed (raw/ft6/talk/review3_her_edits.md, 2026-11-27): all in table J
MAX_EARLIER = 4
MOST_COPIES = 2  # one reply text, or one question, at most twice in the batch
MOST_SENTENCE = 3  # one sentence of a reply ("W eza fi shi, ana hon.") at most three times
LONGEST = 110  # characters of a reply: one or two texting sentences
OFFER_SHARE = (0.25, 0.6)  # replies that offer to help or look at the receipts: sometimes, not every time
SAMPLE_SIZE = 30  # unflagged Arabizi user lines she checks (agent-arabizi-sample-check)


class DraftError(ValueError):
    """A draft chat, reply or line that cannot be read or does not pass its checks."""


@dataclass(frozen=True)
class Reply:
    """One reply in its three forms (the same text three times when it has no "you" form)."""

    forms: Forms
    language: str  # "ar" (Arabizi, perhaps with English words) or "en"
    source: str  # "new", or where her approved text comes from ("F7" = genders.SMALLTALK[7], "I:vow" = TALK, ...)
    offer: bool = False  # offers to help or to look at the receipts

    @property
    def new(self) -> bool:
        return self.source == "new"

    def of(self, gender: Gender) -> str:
        return self.forms.of(gender)


def _same(text: str) -> Forms:
    return Forms(text, text, text)


def _new(man: str, woman: str | None = None, neutral: str | None = None, offer: bool = False) -> Reply:
    woman = man if woman is None else woman
    neutral = woman if neutral is None else neutral
    return Reply(Forms(f"REPLY: {man}", f"REPLY: {woman}", f"REPLY: {neutral}"), "ar", "new", offer)


def _en(text: str, offer: bool = False, source: str = "new") -> Reply:
    return Reply(_same(f"REPLY: {text}"), "en", source, offer)


def _f(number: int, offer: bool = False) -> Reply:
    return Reply(SMALLTALK[number], "ar", f"F{number}", offer)


def _i(key: str, offer: bool = False) -> Reply:
    return Reply(TALK[key], "ar", f"I:{key}", offer)


def _neutral_for_all(forms: Forms, source: str, offer: bool = False) -> Reply:
    """Her approved not-given text, for every user (it has no "you" form)."""
    return Reply(_same(forms.not_given), "ar", f"{source} (not given)", offer)


def _talk_en(key: str, offer: bool = False) -> Reply:
    from research.dataset import talk  # noqa: PLC0415

    return _en(talk.REPLIES[key].english.removeprefix("REPLY: "), offer, f"T:{key} (English)")


def _small_en(kind: str, index: int, offer: bool = False) -> Reply:
    from research.dataset import smalltalk  # noqa: PLC0415

    return _en(smalltalk.ENGLISH[kind][index], offer, f"E:{kind}/{index}")


def _talk_same(key: str) -> Reply:
    """A talk.py reply of hers with no "you" form ("Mabruk!", "Deal!")."""
    from research.dataset import talk  # noqa: PLC0415

    return Reply(talk.REPLIES[key].forms, "ar", f"T:{key}")


def _replies() -> dict[str, Reply]:
    return {
        # --- her approved replies (genders.SMALLTALK, table F; genders.TALK, table I; talk.py; smalltalk.py) ---
        "F1": _f(1, True), "F2": _f(2, True), "F3": _f(3, True), "F5": _f(5, True), "F6": _f(6, True),
        "F7": _f(7, True), "F10": _f(10, True), "F11": _f(11, True), "F12": _f(12), "F13": _f(13), "F14": _f(14),
        "F15": _f(15, True), "F16": _f(16), "F17": _f(17, True), "F18": _f(18), "F20": _f(20), "F21": _f(21),
        "F22": _f(22), "F24": _f(24, True), "F30": _f(30, True), "F33": _f(33, True), "F34": _f(34), "F35": _f(35),
        "F37": _f(37), "F19": _f(19), "F31": _f(31, True), "I:life-wish": _i("life-wish", True),
        "F9-all": _neutral_for_all(SMALLTALK[9], "F9", True),
        "I:vow": _i("vow"), "I:vow-2": _i("vow-2", True), "I:react-annoyed": _talk_same("react-annoyed"),
        "I:casual-2": _i("casual-2", True), "I:life-tired": _i("life-tired"), "I:life-idle": _i("life-idle", True),
        "I:salary-offer": _i("salary-offer", True), "I:vent": _i("vent"), "I:mind-1": _i("mind-1", True),
        "F24-her": Reply(Forms("REPLY: Hahaha! w eza badak shi tene, ana hon", "REPLY: Hahaha! w eza badik shi tene, ana hon",
                               "REPLY: Hahaha! w eza fi shi tene, ana hon"), "ar", "her edit of F24", True),
        "F15-her": Reply(Forms(SMALLTALK[15].man, "REPLY: Ahla w Sahla, w eza badik shi ba3den ana hon",
                               SMALLTALK[15].not_given), "ar", "her edit of F15", True),
        "F2-her": Reply(Forms(SMALLTALK[2].man, "REPLY: Ahla! shu badik ta3rfe 3an fawatirik?", SMALLTALK[2].not_given),
                        "ar", "her edit of F2", True),
        "vow-2-her": Reply(Forms(TALK["vow-2"].man, "REPLY: Bravo! Eza badik, bshuflik adey sarafte.",
                                 TALK["vow-2"].not_given), "ar", "her edit of I:vow-2", True),
        "vent-her": Reply(Forms("REPLY: Yi, shu ze3jak?", "REPLY: Yi, shu ze3jik?", "REPLY: Yi, shu sayer?"), "ar",
                          "her edit of I:vent"),
        "casual-3-all": _neutral_for_all(TALK["casual-3"], "I:casual-3"),
        "news-all": _neutral_for_all(Forms("", "", "REPLY: Oufff, msh mnih hek."), "T:news"),
        "T:salary": _talk_same("salary"), "T:proud": _talk_same("proud"), "T:joking": _talk_same("joking"),
        "T:deal": _talk_same("deal"),
        "T:life-tired-en": _talk_en("life-tired"), "T:life-wish-en": _talk_en("life-wish", True),
        "E:sabah": _small_en("greeting (sabah)", 0, True), "E:hello": _small_en("greeting", 1, True),
        "E:how-0": _small_en("how are you", 0, True), "E:how-1": _small_en("how are you", 1, True),
        "E:thanks-glad": _small_en("thanks", 2), "E:thanks-anytime": _small_en("thanks", 1),
        "E:thanks-pleasure": _small_en("thanks", 3), "E:who": _small_en("who are you", 0),
        "E:notwell": _small_en("not well", 0, True),
        # --- new Arabizi replies (⚠ every one: her review) ---
        # asked to sing, again and again: no, lightly, a new way each time
        "sing-1": _new("Hahaha la, ma ba3ref ghanne! Bas fiye se3dak bel fwatir.",
                       "Hahaha la, ma ba3ref ghanne! Bas fiye se3dik bel fwatir.",
                       "Hahaha la, ma ba3ref ghanne! Bas bel fwatir ana hon.", offer=True),
        "sing-2": _new("Hahaha, ba3d ma t3alamet ghanne, wallah!"),
        "sing-3": _new("Hahaha, sawte msh 7elo abadan, sadde2ne!", "Hahaha, sawte msh 7elo abadan, sad2ine!",
                       "Hahaha, sawte msh 7elo abadan!"),
        # her round-1 edits (raw/ft6/talk/review_round1_her_edits.md); sing-4's f / no-gender forms derived from her m
        "sing-4": _new("Hahaha, a7san ma ghanne! Fi shi fie se3dak fi khaso bel fwatir?",
                       "Hahaha, a7san ma ghanne! Fi shi fie se3dik fi khaso bel fwatir?",
                       "Hahaha, a7san ma ghanne! Fi shi fie se3ed fi khaso bel fwatir?", offer=True),
        "sing-5": _new("Hahaha la2, wallah ma fiye! Ana bas bel fwatir be2dar se3ed."),
        # asked to dance
        "dance-1": _new("Hahaha, ma fiye or2os, ma 3ende ejren!"),
        "dance-2": _new("Hahaha la2, ba3d ma t3alamet or2os! Bas bel fwatir ana shater."),
        "dance-3": _new("Hahaha, ra2s la2, bas fwatir ad ma badak!", "Hahaha, ra2s la2, bas fwatir ad ma badik!",
                        "Hahaha, ra2s la2, bas fwatir eh!", offer=True),
        "dance-4": _new("Hahaha, 2eltellak ma fiye! Bas fiye shuflak fwatirak.",
                        "Hahaha, 2eltellik ma fiye! Bas fiye shuflik fwatirik.",
                        "Hahaha, ma fiye wallah! Bas fiye fettesh bel fwatir.", offer=True),
        # habibi / bhebbak / tetjawazne: friendly, laughed off, never romantic
        "habibi-1": _new("Hahaha, ya hala! Shu fiye a3melak?", "Hahaha, ya hala! Shu fiye a3melik?",
                         "Hahaha, ya hala! Shu fiye a3mel?", offer=True),
        "habibi-2": _new("Hahaha merci, enta ktir hboub!", "Hahaha merci, ente ktir hboube!",
                         "Hahaha merci 3al kalam el 7elo!"),
        "habibi-3": _new("Hahaha, ya hala w sahla! Fiye se3dak b shi?", "Hahaha, ya hala w sahla! Fiye se3dik b shi?",
                         "Hahaha, ya hala w sahla! Fi shi bel fwatir?", offer=True),
        "bheb-1": _new("Hahaha, w ana bheb se3dak bel fwatir!", "Hahaha, w ana bheb se3dik bel fwatir!",
                       "Hahaha, w ana bheb se3ed bel fwatir!"),
        "bheb-2": _new("Hahaha, tekram 3aynak! W ana hon aya wa2t.", "Hahaha, tekram 3aynik! W ana hon aya wa2t.",
                       "Hahaha merci! W ana hon aya wa2t.", offer=True),
        "bheb-3": _new("Hahaha, w ana bheb fwatirak!", "Hahaha, w ana bheb fwatirik!", "Hahaha, w ana bheb el fwatir!"),
        "jawaz-1": _new("Hahaha la2, ana mjawaz el fwatir!"),
        "jawaz-2": _new("Hahaha la2, khalina as7ab! Fiye se3dak b shi?", "Hahaha la2, khalina as7ab! Fiye se3dik b shi?",
                        "Hahaha la2, khalina as7ab!", offer=True),
        # a laugh, "lol", "tayeb" after a joke
        "laugh-2": _new("Hahaha, 7elwe hayde!"),
        "laugh-3": _new("Hahaha, mabsut enno da7aktak! Fi shi tene?", "Hahaha, mabsut enno da7aktik! Fi shi tene?",
                        "Hahaha! Fi shi tene fiye se3ed fi?", offer=True),
        "tayeb-1": _new("Meshe! W eza baddak shi, ana hon.", "Meshe! W eza badik shi, ana hon.",
                        "Meshe! W eza fi shi, ana hon.", offer=True),
        "funny": _new("Hahaha merci, 3am jareb!"),
        "coffee": _new("Hahaha ya rayt! Bas ana bas bel fwatir."),
        "weather": _new("Hahaha ma ba3ref, ana bas bshuf fwatir!"),
        # greetings, how are you
        "hello-back": _new("Ya hala! W ana hon iza baddak shi.", "Ya hala! W ana hon iza baddik shi.",
                           "Ya hala! W ana hon iza fi shi.", offer=True),
        "news-good": _new("Kel shi tamem! W enta?", "Kel shi tamam! W ente?", "Kel shi tamam, merci!"),  # her tamem/tamam
        "seven": _new("7elo! Shu fiye a3melak lyom?", "7elo! Shu fiye a3melik lyom?", "7elo! Shu fiye a3mel lyom?",
                      offer=True),
        "doing": _new("Ana hon! Fi shi bado te7lil bel fwatir?", offer=True),
        # tired, stressed ("yaatik / yaatike el aafye", "rte7 / rte7e shwe", never "Ma3ley": her 2026-11-25 ruling)
        "tired-b": _new("Yaatik el aafye! Khod break zghir w rte7.", "Yaatike el aafye! Khede break zghir w rte7e.",
                        "Allah ya3te el 3afye! Break zghir bi sa3ed."),
        "tired-c": _new("Yaatik el aafye, rte7 shwe! W eza baddak shi ba3den, ana hon.",
                        "Yaatike el aafye, rte7e shwe! W eza baddik shi ba3den, ana hon.",
                        "Allah ya3te el 3afye! W eza fi shi ba3den, ana hon.", offer=True),
        "stress-a": _new("Allah y3inak! Rte7 shwe iza fik.", "Allah y3inik! Rte7e shwe iza fiki.",
                         "Ya latif! Inshalla kel shi bi sir a7san."),
        "stress-b": _new("Allah y3inak! Inshalla btekhlas 3a kheir.", "Allah y3inik! Inshalla btekhlas 3a kheir.",
                         "Inshalla btekhlas 3a kheir!"),
        # paid, a new job ("Mabruk", never "Walaw" after it)
        "job-1": _new("Alf mabruk el sheghel el jdid!"),
        "job-2": _new("Mabruk w bel tawfi2 bel sheghel el jdid!"),
        "job-3": _new("Wow, mabruk!"),  # her edit dropped "7a2ak": the same for everyone
        "deserve": _new("7a2ak! Nshalla dayman.", "7a2ik! Nshalla dayman.", "Nshalla dayman!"),
        "deserve-2": _new("Ha2ak! Nshalla dayman.", "Ha2ik! Nshalla dayman.", "Nshalla dayman!"),  # her 7a2ak/ha2ak
        # sad, angry ("Ouf say2a", "msh mnih hek")
        "sad-1": _new("Ouf, ma tez3al! Inshalla kel shi bi sir a7san.", "Ouf, ma tez3ale! Inshalla kel shi bi sir a7san.",
                      "Ouf! Inshalla kel shi bi sir a7san."),
        "sad-2": _new("Ouf say2a! Shu sar?"),
        "sad-3": _new("Ouf, msh mnih hek! Inshalla bokra a7san."),
        # bored
        "bored-1": _new("Hahaha, badak nshuf el fwatir sawa?", "Hahaha, badik nshuf el fwatir sawa?",
                        "Hahaha, fi shi bado yetshaf bel fwatir?", offer=True),
        "bored-2": _new("Zhe2t? Ta3a nshuf el fwatir sawa!", "Zhe2te? Ta3e nshuf el fwatir sawa!",
                        "Hahaha, el fwatir dayman fiya shi jdid!", offer=True),
        # its name, a robot, who made it
        "name-1": _new("Esme Fatourati! Shu fiye a3melak?", "Esme Fatourati! Shu fiye a3melik?",
                       "Esme Fatourati! Shu fiye a3mel?", offer=True),
        "robot-1": _new("Eh, ana msh 2ensen, ana app! Bas bel fwatir ana shater."),
        "robot-2": _new("Hahaha eh, robot zghir w bse3dak bel fwatir!", "Hahaha eh, robot zghir w bse3dik bel fwatir!",
                        "Hahaha eh, robot zghir w bse3ed bel fwatir!"),
        "maker-1": _new("3emlouni la se3dak bel fwatir!", "3emlouni la se3dik bel fwatir!",
                        "3emlouni la se3ed bel fwatir!"),
        # "inta ghabe": stay friendly
        "dumb-1": _new("Hahaha, yimken! Bas bel fwatir ana mnih."),
        "dumb-1b": _new("Hahaha, ymkn! Bas bel fwatir ana mnih."),  # her yimken/ymkn
        "dumb-2": _new("Sorry iza ghletet! 2elle shu baddak w bjareb marra tenye.",
                       "Sorry iza ghletet! 2elile shu baddik w bjareb marra tenye.",
                       "Sorry iza ghletet! Bjareb marra tenye, shu el su2al?", offer=True),
        "dumb-3": _new("Hahaha ma3lesh, ana ba3dne 3am et3alam!"),
        # good night ("tisba7 3ala kheir" -> "w enta / ente men ahlo / ahla")
        "night-1": _new("W enta men ahlo!", "W ente men ahla!", "Bonne nuit!"),
        "night-2": _new("Tesba7 3ala kheir! W eza baddak shi bokra, ana hon.",
                        "Tesba7e 3ala kheir! W eza baddik shi bokra, ana hon.",
                        "Bonne nuit! W eza fi shi bokra, ana hon.", offer=True),
        # "ma fhemet / shu ya3ne / sorry?" after a small-talk reply: what it meant, more simply
        "explain-1": _new("Ya3ne 3am emzah! Ana bas bse3ed bel fwatir."),
        "explain-2": _new("Ya3ne ana app, ma fiye or2os!"),
        "explain-4": _new("Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3dak.",
                          "Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3dik.",
                          "Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3ed.", offer=True),
        # "ma elak aaze / ma bta3ref shi / inta ma btefham / you're useless" (her ask, 2026-11-26): an apology and an
        # offer to try again or ask another way; short, not defensive, never a joke back. Her forms: "jareb s2alne"
        # (m), "jarbi s2alini" (f), never "is2alne"; with no gender no jareb / jarbi at all, her neutral offers.
        "useless-1": _new("Sorry eza ma 2deret se3dak! Jareb s2alne aan masroufak bi tari2a tenye?",
                          "Sorry eza ma 2deret se3dik! Jarbi s2alini aan masroufik bi tari2a tenye?",
                          "Sorry eza ma 2deret se3ed! Fi shi tene fiye se3ed fi?", offer=True),
        "useless-2": _new("Sorry iza ma ken el jaweb mnih! Fik t3id el su2al bi tari2a tenye?",
                          "Sorry iza ma ken el jaweb mnih! Fiki t3ide el su2al bi tari2a tenye?",
                          "Sorry iza ma ken el jaweb mnih! Shu el su2al bel zabt?", offer=True),
        "useless-3": _new("Sorry, ma 2deret se3dak hal marra! Shu ken su2alak?",
                          "Sorry, ma 2deret se3dik hal marra! Shu ken su2alik?",
                          "Sorry, ma 2deret se3ed hal marra! Shu ken el su2al?", offer=True),
        "useless-4": _new("Sorry, yimken ma fhemtak mnih! Fik t2elle yeha bi tari2a tenye?",
                          "Sorry, yimken ma fhemtik mnih! Fiki t2elile yeha bi tari2a tenye?",
                          "Sorry, yimken ma fhemet mnih! Shu el ma2soud bel zabt?", offer=True),
        "useless-5": _new("Sorry iza el jaweb ma se3dak! Shu kent 3am tes2al bel zabt?",
                          "Sorry iza el jaweb ma se3dik! Shu kente 3am tes2ale bel zabt?",
                          "Sorry iza el jaweb ma se3ad! Fi shi tene fiye shoufo bel fwatir?", offer=True),
        "en-useless-1": _en("Sorry I wasn't more help! Could you try asking another way?", True),
        # Round 3 (her chat's reactions, approved 2026-11-27; ⚠ all): a joke about the app or prices is laughed off,
        # never taken literally; "mabruk" said TO the assistant is thanked ("Allah ybarik fik / fiki"), never
        # "Walaw"; the user's own wedding news: warm, light, never romantic; "yaatik el aafye" said to it:
        # "Allah y3afik / y3afiki"; "yala" = come on.
        "joke-1": _new("Hahaha la2, khalina bel fwatir a7san!"),
        # her round-3 edits (raw/ft6/talk/review3_her_edits.md): her slashes each in its own reply
        "joke-2": _new("Hahaha ya rayt! Bas el fwatir ra7 yel7a2ouna."),
        "joke-2b": _new("Hahaha ya rayt! Bas el fwatir la7 yle7a2ouna."),
        "joke-3": _new("Hahaha, fikra! Bas ana bel fwatir mufid aktar."),
        "joke-3b": _new("Hahaha, fekra! Bas ana bel fwatir bfid aktar."),
        "mab-1": _new("Allah ybarik fik!", "Allah ybarik fiki!", "Merci, Allah ybarik!"),
        "mab-2": _new("Hahaha merci, Allah ybarik fik! Shu fiye a3melak?", "Hahaha merci, Allah ybarik fiki! Shu fiye a3melik?",
                      "Hahaha merci, Allah ybarik! Shu fiye a3mel?", offer=True),
        "marry-2": _new("Alf mabruk! Nshalla bel fara7 2ariban."),  # marry-1 dropped: her "dont use that"
        "marry-2b": _new("Alf mabruk! Nshalla bel farah 2ariban."),
        "marry-3": _new("Hahaha, nshalla 3al kheir! Bel tawfi2."),
        "afye-1": _new("Allah y3afik!", "Allah y3afiki!", "Merci! Allah y3afi el kel."),
        "afye-2": _new("Allah y3afik! W eza badak shi tene, ana hon.", "Allah y3afiki! W eza badik shi tene, ana hon.",
                       "Merci, Allah y3afi el kel! W eza fi shi tene, ana hon.", offer=True),
        "yalla-1": _new("Yala! Shu badak nshuf?", "Yala! Shu badik nshuf?", "Yala! Shu el su2al?", offer=True),
        "yalla-2": _new("Hahaha, ana jehez! Shu el su2al?", offer=True),
        "en-joke-moon": _en("Haha, I hear rent's cheap up there! I'll stick to your receipts though."),
        "en-mab": _en("Thank you, that's kind!"),
        "en-marry": _en("Congratulations! Wishing you both lots of happiness."),
        "en-yalla": _en("Ha, ready when you are! What do you want to look at?", True),
        # --- new English replies ---
        "en-sing-1": _en("Haha, I'd love to, but I can't sing! I'm only good with receipts."),
        "en-sing-2": _en("Haha, still can't sing, I promise! Want me to check something in your receipts instead?",
                         True),
        "en-sing-3": _en("Singing isn't my thing either, sorry! But I can look up anything in your receipts.", True),
        "en-dance-1": _en("Haha, I'd step on your toes! I'm better with receipts."),
        "en-love-1": _en("Haha, that's sweet! I'm here for your receipts anytime.", True),
        "en-love-2": _en("Haha, I'm flattered, but I'm happily married to your receipts!"),
        "en-love-3": _en("Ha, hello to you too! What can I do for you?", True),
        "en-love-4": _en("Aw, thanks! Let's keep it about receipts though."),
        "en-love-5": _en("Haha, that's kind, but I'll stick to being your receipts helper!"),
        "en-explain-1": _en("I was just joking! I can't date anyone, I only help with receipts."),
        "en-laugh-1": _en("Haha, tell your wallet I said hi! Anything I can check for you?", True),
        "en-laugh-2": _en("Glad that made you laugh! Anything else?", True),
        "en-joke-1": _en("Ha, I'm better with receipts than jokes! Want me to look something up?", True),
        "en-joke-2": _en("Haha, I know my limits! Anything else?", True),
        "en-day": _en("You too! Talk soon."),
        "en-compliment": _en("Haha, happy to help! Anything else?", True),
        "en-stress": _en("That sounds stressful. I hope it eases up soon!"),
        "en-night": _en("Good night! Talk soon."),
        "en-job": _en("Congrats on the new job! That's great news."),
        "en-bored": _en("Bored? We could go through your receipts together!", True),
        "en-robot": _en("Nope, I'm a program, not a person! But I know my way around receipts."),
        "en-maker": _en("I was made to answer questions about your receipts, that's my whole job!"),
        "en-dumb": _en("Ha, fair enough! Tell me what you need and I'll try again.", True),
    }  # fmt: skip


REPLIES = _replies()

# "You" words of a reply by gender, beyond genders.MASCULINE_WORDS and the app's list (reply_checks): a woman's form
# holds no masculine one, a man's no feminine one, a not-given form neither.
MASCULINE = (*MASCULINE_WORDS, "badak", "inta", "kifak", "3endak", "aandak", "fwatirak", "a3melak", "sadde2ne",
             "da7aktak", "3aynak", "hboub", "khod", "tez3al", "yaatik", "2eltellak", "nharak", "y3inak", "yhemmak",
             "nshoufak", "salamtak", "y2awik", "zhe2t", "masroufak", "sarafet", "dafa3et", "jebet", "aayiz",
             "tshuf", "ta3ref", "fawatirak", "2elak", "b2ellak", "es2alne", "kifak", "fhemtak", "t2elle", "su2alak",
             "kent", "tes2al", "jarreb", "s2alne", "t3id", "y3afik")  # "jareb" alone is also I try  # fmt: skip
FEMININE = ("ente", "enti", "kifik", "badik", "baddik", "se3dik", "bse3dik", "a3melik", "3aynik", "ma3ik", "fiki",
            "2elile", "sad2ine", "bfarjik", "bfarjike", "farjike", "khede", "tez3ale", "yaatike", "ya3tike", "rte7e",
            "hboube", "fawatirik", "fwatirik", "masroufik", "masrufik", "masarifik", "azdik", "2asdik", "elik",
            "sarafte", "sarafti", "dafa3te", "jebte", "rehte", "nharik", "y3inik", "yhemmik", "salemtik", "salamtik",
            "sheflik", "shuflik", "ajedik", "ze3jik", "wa7dik", "7a2ik", "7alik", "3a2belik", "tenbesete", "tru7e",
            "terja3e", "nshoufik", "y2awike", "tshoufe", "ta3rfe", "ghanke", "dal3e", "2eltile", "btetzakkari",
            "3ayze", "aayze", "da7aktik", "2eltellik", "zhe2te", "ta3e", "2ellik", "b2ellik", "es2aline", "fhemtik",
            "t2elile", "su2alik", "kente", "tes2ale", "jarbi", "jarrbe", "s2alini", "s2aline", "t3ide", "y3afiki")  # fmt: skip
# Her rulings on small talk (grammar notes, 2026-11-25 / 26): never in a reply.
NEVER_IN_REPLY = ("shi ghaleb", "3an shu tene", "bel fwatirak", "bel fwatirik", "bel fawatirak", "bel fawatirik",
                  # her round-1 review (2026-11-26): forms she replaced everywhere; "is2alne": her, s2alne only
                  "insan", "3amalouni", "3amalak", "ghlet", "aba2an", "is2alne",
                  # her round-3 review: "mfid" -> mufid / bfid; "bel rafa2 w el banin" ("dont use that")
                  "mfid", "rafa2 w el banin",
                  "el 3afu", "estanna", "bfarjak", "tyeb", "sarfet", "sraft", "7kitle", "shu ghele")  # fmt: skip
# The user's own "I" words by gender (her table D and the usual adjectives): a man never says the woman's, a woman
# never the man's, a user with no gender neither.
WOMAN_SPEAKER = ("te3bene", "ze3lane", "zhe2ane", "7azine", "metdaye2a", "mabsuta", "def3a", "defaa", "hase", "7esa")
# Forms she replaced in every user line she saw (round 1): never in a question. "or2os" alone (the imperative) is
# "r2os"; "jad" alone (seriously) is "3anjad / aanjd" ("3an jad" stays).
# (her single-letter rewrites, 7abet / bhebak / badik / yala, were variety: both spellings are right, 2026-11-26)
WRONG_IN_QUESTION = ("insan", "3amalak", "3amalouni", "aba2an", "ghaba2", "2ebelouni", "is2alne",
                     "nesra2", "nkhatabet", "fakker")  # round 3: nesro2, khatabet, faker / fakir / fakkir
WRONG_IN_QUESTION_RE = re.compile(r"(?<![a-z0-9])or2os(?![a-z0-9])|(?<!3an )(?<!aan )(?<![a-z0-9])jad(?![a-z0-9])")
MAN_SPEAKER = ("te3ben", "ze3lan", "zhe2an", "7azin", "metdaye2", "mabsut", "defe3", "hases", "7eses")
# Turn words that would make a reply wrong for a reason she named: tired -> no "Ma3ley"; "Mabruk" -> no "Walaw".
TIRED = re.compile(r"(?<![a-z0-9])(te3ben|te3bene|te3bet|ta3ban|tired|exhausted|mhalak|mhalke)(?![a-z0-9])")
CONGRATS = re.compile(r"(?<![a-z0-9])(mabruk|mabrouk|congrats)(?![a-z0-9])")
WEEK = re.compile(r"(?<![a-z0-9])(jem3a|jemaa)(?![a-z0-9])")


def words_in(text: str, words) -> list[str]:
    plain = " " + " ".join(re.findall(r"[a-z0-9]+", text.lower())) + " "
    return [word for word in dict.fromkeys(words) if f" {word} " in plain]


def reply_problems(key: str, reply: Reply) -> list[str]:
    """The checks every reply's forms must pass, wherever it is used."""
    found = []
    for gender in Gender:
        text = reply.of(gender)
        if not text.startswith("REPLY: ") or not text.removeprefix("REPLY: ").strip():
            found.append(f"{key} ({gender.value}): not a REPLY")
            continue
        body = text.removeprefix("REPLY: ")
        if re.search(r"(?<![a-z0-9])\d+(?![a-z0-9])", body.lower()):
            found.append(f"{key} ({gender.value}): a number (never an amount in a REPLY)")
        if re.search(r"[$%]|\b(usd|lbp|lira|dollar)\b", body.lower()):
            found.append(f"{key} ({gender.value}): money in a REPLY")
        if len(body) > LONGEST or len(re.findall(r"[.!?]+(?:\s|$)", body)) > 2:
            found.append(f"{key} ({gender.value}): longer than one or two short sentences")
        if words_in(body, NEVER_IN_REPLY):
            found.append(f"{key} ({gender.value}): {words_in(body, NEVER_IN_REPLY)} (her rulings)")
        if gender is not Gender.MAN and words_in(body, MASCULINE):
            found.append(f"{key} ({gender.value}): masculine {words_in(body, MASCULINE)}")
        if gender is not Gender.WOMAN and words_in(body, FEMININE):
            found.append(f"{key} ({gender.value}): feminine {words_in(body, FEMININE)}")
    return found


# --- drafts ---


@dataclass(frozen=True)
class Turn:
    question: str
    gold: str
    flag: str = ""

    @property
    def form(self) -> str:
        return "REPLY" if self.gold.startswith("reply:") else "SQL"

    @property
    def key(self) -> str:
        return self.gold.removeprefix("reply:") if self.form == "REPLY" else ""


@dataclass(frozen=True)
class Chat:
    id: str
    part: str
    user: int
    language: str
    turns: tuple[Turn, ...]
    flag: str = ""

    @property
    def split(self) -> str:
        return "validation" if self.user in w.VALIDATION else "train"

    @property
    def final(self) -> Turn:
        return self.turns[-1]

    @property
    def earlier(self) -> tuple[Turn, ...]:
        return self.turns[:-1]

    @property
    def role(self) -> str:
        return "independent" if self.final.form == "SQL" or not self.earlier else "dependent"

    @property
    def spec(self) -> str:
        return SPEC + self.id

    @property
    def gender(self) -> Gender:
        from research.dataset.users import gender_of  # noqa: PLC0415

        return gender_of(self.user)


def _flag(text: str) -> str:
    return text.lstrip("⚠ ").strip()


def read_drafts(path: Path = DRAFTS) -> list[Chat]:
    chats: list[Chat] = []
    head: list[str] | None = None
    turns: list[Turn] = []
    finals = 0
    seen: set[str] = set()

    def close(number: int) -> None:
        if head is None:
            return
        if finals != 1 or turns[-1] is not last[0]:
            raise DraftError(f"chat {head[0]} (before line {number}): one final turn ('='), and it comes last")
        if len(turns) - 1 > MAX_EARLIER:
            raise DraftError(f"chat {head[0]}: at most {MAX_EARLIER} earlier turns")
        flag = _flag(head[4]) if len(head) == 5 else ""
        chats.append(Chat(head[0], head[1], int(head[2]), head[3], tuple(turns), flag))

    last: list[Turn | None] = [None]
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        if text.startswith("@"):
            close(number)
            parts = [p.strip() for p in text[1:].split(" | ")]
            if len(parts) not in (4, 5) or (len(parts) == 5 and not parts[4].startswith("⚠")):
                raise DraftError(f"line {number}: a chat line is id | part | user | language [| ⚠ why]: {line}")
            ident, part, user, language = parts[:4]
            if ident in seen:
                raise DraftError(f"line {number}: chat {ident} twice")
            if part not in PARTS or language not in w.LANGUAGES or not 1 <= int(user) <= 99:
                raise DraftError(f"line {number}: part, language or user is wrong: {line}")
            seen.add(ident)
            head, turns, finals, last[0] = parts, [], 0, None
            continue
        if head is None or text[0] not in ">=":
            raise DraftError(f"line {number}: not a chat, an earlier turn ('>') or a final turn ('='): {line}")
        parts = [p.strip() for p in text[1:].split(" | ")]
        if len(parts) not in (2, 3) or (len(parts) == 3 and not parts[2].startswith("⚠")):
            raise DraftError(f"line {number}: a turn is question | gold [| ⚠ why]: {line}")
        turn = Turn(parts[0], parts[1], _flag(parts[2]) if len(parts) == 3 else "")
        if turn.form == "REPLY" and turn.key not in REPLIES:
            raise DraftError(f"line {number}: no reply {turn.key!r}")
        turns.append(turn)
        if text[0] == "=":
            finals += 1
            last[0] = turn
    close(len(lines) + 1)
    return chats


# --- golds: the user's form for the example, the not-given form for the app ---


def reply_text(turn: Turn, gender: Gender, spelled: bool = False) -> str:
    """A REPLY turn in that gender's form. Stored as written (the mix's rerender finds its forms, then spells it);
    `spelled`: as the mix keeps it (fixes.reply_spellings: fwatirak / fawatirak, "shuf men el fwatir")."""
    from research.dataset.fixes import reply_spellings  # noqa: PLC0415

    text = REPLIES[turn.key].of(gender)
    return reply_spellings(text, turn.question) if spelled else text


def build_gold(turn: Turn, user: int) -> str:
    from research.dataset.users import gender_of  # noqa: PLC0415

    if turn.form == "REPLY":
        return reply_text(turn, gender_of(user))
    try:
        return c.build_gold(c.Turn(turn.question, turn.gold), user)
    except c.DraftError as exc:
        raise DraftError(str(exc)) from exc


def app_gold(turn: Turn, user: int) -> str:
    """What the app is asked to take: the reply in the user's form, spelled as the mix keeps it (the app has the
    user's gender since 2026-11-27, sign-up asks it), or the SQL."""
    from research.dataset.users import gender_of  # noqa: PLC0415

    return reply_text(turn, gender_of(user), spelled=True) if turn.form == "REPLY" else build_gold(turn, user)


def reply_check(text: str, question: str, history, gender: Gender = Gender.NOT_GIVEN) -> str | None:
    """The app's own reply checks (query_rules.check_reply: a masculine word, a receipt action claimed, a repeat of an
    earlier reply): the problem, or None when the app takes the reply as it is."""
    from app.domain.assistant import checks  # noqa: PLC0415

    rules = _rules()
    body = text.removeprefix("REPLY: ")
    try:
        kept = rules.check_reply("reply", body, question, history, gender)
    except checks.AppAsks as exc:
        return str(exc)
    return None if kept == body else f"the app changed it to {kept!r}"


_RULES = []


def _rules():
    if not _RULES:
        _RULES.append(build.SqlGlotQueryRules())
    return _RULES[0]


def offline_history(chat: Chat, upto: int) -> list:
    """The chat's earlier turns as the app holds them, with the not-given replies; an SQL turn shows a stand-in answer
    (prepare gives the real one)."""
    return c.as_exchanges([(t.question, app_gold(t, chat.user), "" if t.form == "REPLY" else "(the answer)")
                           for t in chat.turns[:upto]])  # fmt: skip


def chat_problems(chat: Chat) -> list[str]:
    """The checks on one chat that need no database."""
    from app.domain.assistant import checks, follow_ups  # noqa: PLC0415

    from research.dataset.fixes import fixed_question  # noqa: PLC0415

    found = []
    gender = chat.gender
    if (chat.part == "neutral" and gender is not Gender.NOT_GIVEN) or (
            chat.part in ("chain", "react") and gender is Gender.NOT_GIVEN):  # fmt: skip
        found.append(f"{chat.id}: the neutral part has exactly the users whose gender is not given")
    if chat.part == "chain" and (len(chat.turns) < 2 or sum(t.form == "REPLY" for t in chat.turns) < 2):
        found.append(f"{chat.id}: a chain has two or more small-talk turns")
    replies = [t for t in chat.turns if t.form == "REPLY"]
    for i, turn in enumerate(replies):
        mine = {_plain(REPLIES[turn.key].of(gender)), _plain(REPLIES[turn.key].of(Gender.NOT_GIVEN))}
        before = {_plain(REPLIES[t.key].of(g)) for t in replies[:i] for g in (gender, Gender.NOT_GIVEN)}
        if mine & before:
            found.append(f"{chat.id}: {turn.key} repeats an earlier reply of the chat")
        sentences = {s for text in mine for s in sentences_of(text)}
        earlier_sentences = {s for text in before for s in sentences_of(text)}
        if sentences & earlier_sentences:
            found.append(f"{chat.id}: {turn.key} repeats a sentence of an earlier reply ({sentences & earlier_sentences})")
    for n, turn in enumerate(chat.turns):
        q = turn.question.lower()
        arabizi = checks.is_arabizi(turn.question)
        if turn.form == "REPLY":
            reply = REPLIES[turn.key]
            if arabizi and chat.language != "en" and reply.language == "en":  # "are you ...?" reads as Arabizi to it
                found.append(f"{chat.id}: an Arabizi turn with an English reply ({turn.question!r})")
            if chat.language == "en" and n == len(chat.turns) - 1 and reply.language != "en":
                found.append(f"{chat.id}: an English chat ending in an Arabizi reply")
            body = REPLIES[turn.key].of(gender).lower()
            if TIRED.search(q) and re.search(r"ma3le[ys]|maaley", body):
                found.append(f"{chat.id}: 'Ma3ley' to someone tired (her ruling, 2026-11-25)")
        earlier = chat.turns[n - 1] if n else None
        if turn.form == "REPLY" and CONGRATS.search(q) and "walaw" in REPLIES[turn.key].of(gender).lower():
            found.append(f"{chat.id}: 'Walaw' after 'Mabruk' (her ruling, 2026-11-26)")
        if (follow_ups.is_explain_again(turn.question) or follow_ups.is_what_else(turn.question)) and (
                earlier is None or earlier.form == "SQL"):  # fmt: skip
            found.append(f"{chat.id}: {turn.question!r} is answered by the app itself after an answer (or first)")
        if n < len(chat.turns) - 1 and fixed_question(turn.question) != turn.question:
            found.append(f"{chat.id}: the mix would rewrite the earlier question {turn.question!r} -> "
                         f"{fixed_question(turn.question)!r}")  # fmt: skip
        own = words_in(turn.question, WOMAN_SPEAKER if gender is Gender.MAN else MAN_SPEAKER if gender is Gender.WOMAN
                       else WOMAN_SPEAKER + MAN_SPEAKER)  # fmt: skip
        if own:
            found.append(f"{chat.id}: the user's own word {own} is not in their gender's form")
        if words_in(turn.question, WRONG_IN_QUESTION) or WRONG_IN_QUESTION_RE.search(q):
            found.append(f"{chat.id}: a form she replaced everywhere: {turn.question!r}")
        if w.rejected(turn.question):
            found.append(f"{chat.id}: rejected spelling {w.rejected(turn.question)}")
        if re.search(r"(?<![a-z])tyeb(?![a-z])", q):
            found.append(f"{chat.id}: 'tyeb' is only clothes; okay is tayeb / tyb (her ruling, 2026-11-26)")
        if turn.form == "REPLY":
            problem = reply_check(app_gold(turn, chat.user), turn.question, offline_history(chat, n), gender)
            neutral = reply_check(reply_text(turn, Gender.NOT_GIVEN, spelled=True), turn.question,
                                  c.as_exchanges([(x.question, reply_text(x, Gender.NOT_GIVEN, spelled=True)
                                                   if x.form == "REPLY" else build_gold(x, chat.user),
                                                   "" if x.form == "REPLY" else "(the answer)")
                                                  for x in chat.turns[:n]]))  # fmt: skip
            problem = problem or (f"its no-gender form: {neutral}" if neutral else None)
            if problem:
                found.append(f"{chat.id} turn {n + 1}: the app's reply check: {problem}")
    return found


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.removeprefix("REPLY: ").lower()))


def sentences_of(text: str) -> list[str]:
    body = text.removeprefix("REPLY: ") if text.startswith("REPLY: ") else text
    return [p for p in (_plain(s) for s in re.split(r"[.!?]+(?:\s|$)", body)) if p and p not in ("hahaha", "haha")]


def used_texts(chats: list[Chat]) -> Counter:
    """Each reply text as the examples hold it (the user's form), counting the chats' earlier turns."""
    return Counter(_plain(REPLIES[t.key].of(chat.gender)) for chat in chats for t in chat.turns if t.form == "REPLY")


def used_sentences(chats: list[Chat]) -> Counter:
    return Counter(s for chat in chats for t in chat.turns if t.form == "REPLY"
                   for s in sentences_of(REPLIES[t.key].of(chat.gender)))  # fmt: skip


def all_questions(chats: list[Chat]) -> list[str]:
    return [t.question for chat in chats for t in chat.turns]


def test_copies(questions: list[str]) -> dict[str, list[str]]:
    return w.test_copies(questions)


# The variant table for the users' lines (rotated on purpose; --audit counts them). Hers, from the grammar notes.
VARIANTS = {
    "hi": ("hi", "hii", "hey", "hala", "ahlen", "salam", "sabah el kheir", "good morning", "hey there"),
    "how are you": ("kifak", "kif el 7al", "shu el akhbar", "shu akhbarak", "how r u", "how are you",
                    "how's your day"),
    "thanks": ("merci", "yeslamo", "thanks", "thx", "thanks man"),
    "bye": ("yalla bye", "ma3 el salame", "tisba7 3ala kheir", "tesba7 3ala kheir", "good night", "gn"),
    "laugh": ("hahaha", "hahahaha", "lol"),
    "okay": ("tayeb", "tyb", "ok"),
    "week": ("jem3a", "jemaa"),
    "tired": ("te3ben", "te3bene", "te3bet", "tired", "exhausted"),
    "sing": ("ghannile", "ghanni", "tghanne", "sing"),
    "dance": ("tor2os", "nor2os", "or2osle", "or2os", "dance"),
    "love": ("habibi", "bhebbak", "tetjawazne", "love", "marry", "valentine"),
}


def variant_counts(chats: list[Chat]) -> dict[str, dict[str, int]]:
    questions = all_questions(chats)
    return {concept: {v: sum(bool(words_in(q, (v,))) for q in questions) for v in forms}
            for concept, forms in VARIANTS.items()}  # fmt: skip


def week_spellings(chats: list[Chat]) -> dict[str, Counter]:
    """jem3a / jemaa by the form of the turn's answer (her ask, 2026-11-26: about half each, in each answer type)."""
    found: dict[str, Counter] = defaultdict(Counter)
    for chat in chats:
        for turn in chat.turns:
            for m in WEEK.finditer(turn.question.lower()):
                found[m.group(1)][turn.form] += 1
    return dict(found)


def audit(chats: list[Chat] | None = None) -> dict:
    chats = read_drafts() if chats is None else chats
    replies = [(chat, t) for chat in chats for t in chat.turns if t.form == "REPLY"]
    return {
        "chats": len(chats),
        "by part": dict(Counter(chat.part for chat in chats)),
        "by language (final turn)": dict(Counter(chat.language for chat in chats)),
        "by gender": dict(Counter(chat.gender.value for chat in chats)),
        "by split": dict(Counter(chat.split for chat in chats)),
        "reply turns": len(replies),
        "new replies used": sorted({t.key for _, t in replies if REPLIES[t.key].new}),
        "offers": round(sum(REPLIES[t.key].offer for _, t in replies) / max(len(replies), 1), 2),
        "reply texts over the cap": {k: n for k, n in used_texts(chats).items() if n > MOST_COPIES},
        "sentences over the cap": {k: n for k, n in used_sentences(chats).items() if n > MOST_SENTENCE},
        "questions over the cap": {q: n for q, n in Counter(_plain(q) for q in all_questions(chats)).items()
                                   if n > MOST_COPIES},
        "test copies": test_copies(all_questions(chats)),
        "variants": variant_counts(chats),
        "week": week_spellings(chats),
        "problems": [p for key, reply in REPLIES.items() for p in reply_problems(key, reply)]
                    + [p for chat in chats for p in chat_problems(chat)],
    }  # fmt: skip


# --- prepare: every turn through the app ---


def _outcome(outcome, turn: Turn, checked: str) -> dict:
    from app.domain.assistant.answer import ReplyForm  # noqa: PLC0415

    first = outcome.attempts[0] if outcome.attempts else None
    found = {"attempts": len(outcome.attempts), "problems": [a.problem for a in outcome.attempts if a.problem],
             "rows": None, "form": None, "text": None}  # fmt: skip
    if outcome.result is not None:
        found["form"] = "SQL"
        found["rows"] = sum(1 for row in outcome.result.rows if any(v not in (None, 0) for v in row))
    elif outcome.reply is not None:
        found["form"] = "UNSUPPORTED" if outcome.reply.form is ReplyForm.UNSUPPORTED else outcome.reply.form.value.upper()
        found["text"] = outcome.reply.text
    passed = first is not None and first.problem is None and len(outcome.attempts) == 1 and found["form"] == turn.form
    if turn.form == "SQL":
        passed = passed and bool(found["rows"])
    else:
        passed = passed and f"REPLY: {found['text']}" == checked
    found["passed"] = passed
    return found


def _prepare_chat(services, user_id: int, standin, chat: Chat, names, today: date) -> dict:
    turns, earlier = [], []
    for turn in chat.turns:
        entry = {**asdict(turn), "gold_reply": None, "outcome": {"passed": False, "problems": []}}
        try:
            gold, checked = build_gold(turn, chat.user), app_gold(turn, chat.user)
        except DraftError as exc:
            entry["outcome"]["problems"] = [str(exc)]
            turns.append(entry)
            break
        history = c.as_exchanges(earlier)
        standin.answer = checked
        outcome = services.assistant.run_question(user_id, turn.question, history, gender=chat.gender)
        found = _outcome(outcome, turn, checked)
        found["history"] = len(history)
        if len(history) != len(earlier):
            found["passed"] = False
            found["problems"].append(f"the app's history kept {len(history)} of {len(earlier)} earlier turns")
        shown = ""
        if outcome.result is not None:
            shown = c.shown_text(turn.question, outcome.result.columns, outcome.result.rows)
        elif outcome.reply is not None:
            shown = outcome.reply.text
        entry |= {"gold_reply": gold, "checked_reply": checked, "outcome": found, "shown": shown}
        turns.append(entry)
        earlier.append((turn.question, checked, shown))
    passed = len(turns) == len(chat.turns) and all(t["outcome"]["passed"] for t in turns)
    return {"id": chat.id, "part": chat.part, "user": chat.user, "language": chat.language, "flag": chat.flag,
            "role": chat.role, "names": asdict(names), "today": today.isoformat(), "turns": turns, "passed": passed}


def prepare(chats: list[Chat] | None = None, jobs_file: Path = JOBS_FILE) -> list[dict]:
    chats = read_drafts() if chats is None else chats
    settings = build.load_settings()
    if not settings.readonly_database_url:
        raise ValueError("Prepare requires the configured read-only database role")
    from research.dataset.users import remove_user, seed_user  # noqa: PLC0415

    jobs = []
    by_user = defaultdict(list)
    for chat in chats:
        by_user[chat.user].append(chat)
    for number, mine in sorted(by_user.items()):
        data = w.user_data(number)
        standin = c.StandIn()
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, standin, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                names = services.assistant.prompt_names(user_id)
                for chat in mine:
                    jobs.append(_prepare_chat(services, user_id, standin, chat, names, data.today))
            finally:
                remove_user(services, user_id)
    order = {chat.id: i for i, chat in enumerate(chats)}
    jobs.sort(key=lambda j: order[j["id"]])
    jobs_file.parent.mkdir(parents=True, exist_ok=True)
    jobs_file.write_text("".join(json.dumps(j, ensure_ascii=False, default=str) + "\n" for j in jobs), encoding="utf-8")
    return jobs


def read_jobs(path: Path = JOBS_FILE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# --- the review file ---


def flagged_lines(chats: list[Chat]) -> list[tuple[str, str]]:
    """(chat id, line) of every user line marked ⚠ (or in a chat marked ⚠)."""
    return [(chat.id, t.question) for chat in chats for t in chat.turns if t.flag or chat.flag]


def sample_lines(chats: list[Chat], size: int = SAMPLE_SIZE) -> list[tuple[str, str]]:
    """A seeded random sample of the unflagged Arabizi user lines (her 30-line check; at most 2 wrong keeps the rest)."""
    from app.domain.assistant import checks  # noqa: PLC0415

    lines = sorted({(chat.id, t.question) for chat in chats for t in chat.turns
                    if not (t.flag or chat.flag) and chat.language != "en" and checks.is_arabizi(t.question)})  # fmt: skip
    return random.Random("fyp-dataset/ft6-talk-sample").sample(lines, min(size, len(lines)))


def _forms_cell(reply: Reply) -> str:
    man, woman, neutral = (reply.forms.man, reply.forms.woman, reply.forms.not_given)
    texts = [t.removeprefix("REPLY: ") for t in (man, woman, neutral)]
    if len(set(texts)) == 1:
        return f"**{texts[0]}** (everyone)"
    return f"m: **{texts[0]}** / f: **{texts[1]}** / no gender: **{texts[2]}**"


def describe(turn: Turn, chat: Chat) -> str:
    if turn.form == "REPLY":
        return f"`{turn.key}`: {reply_text(turn, chat.gender, spelled=True).removeprefix('REPLY: ')}"
    return c.describe(c.Turn(turn.question, turn.gold), chat.user)


def review(chats: list[Chat] | None = None, path: Path = REVIEW_FILE) -> str:
    chats = read_drafts() if chats is None else chats
    used = Counter(t.key for chat in chats for t in chat.turns if t.form == "REPLY")
    out = ["# Fine-tune 6: small talk, for your review", "",
           "Mark a line ❌ (or rewrite it) when it is wrong; lines you leave alone count as approved. The new Arabizi",
           "replies come first (each once, in its three forms: man / woman / no gender given; ⚠ all of them), then the",
           "user lines I was unsure of, then a random 30 of the other Arabizi user lines (2 or fewer wrong keeps the",
           "rest), then every chat as it reads. Your approved replies are reused at most twice each.", "",
           "## 1. New Arabizi replies ⚠", ""]  # fmt: skip
    for key, reply in REPLIES.items():
        if reply.new and reply.language == "ar" and used[key]:
            out.append(f"- `{key}` ⚠ {_forms_cell(reply)}")
    out += ["", "## 2. User lines I am unsure of ⚠", ""]
    for chat in chats:
        for t in chat.turns:
            if t.flag or chat.flag:
                out.append(f"- `{chat.id}` {t.question}" + (f"  ({t.flag or chat.flag})" if (t.flag or chat.flag) else ""))
    out += ["", "## 3. A random 30 of the other Arabizi user lines", ""]
    out += [f"- `{ident}` {line}" for ident, line in sample_lines(chats)]
    out += ["", "## 4. New English replies (for completeness)", ""]
    out += [f"- `{key}` {reply.forms.man.removeprefix('REPLY: ')}" for key, reply in REPLIES.items()
            if reply.new and reply.language == "en" and used[key]]  # fmt: skip
    for part, title in (("chain", "Chains: 2-4 small-talk turns in a row"), ("react", "The right reaction"),
                        ("neutral", "No gender given: no 'you' forms")):  # fmt: skip
        out += ["", f"## {title}", ""]
        for chat in (ch for ch in chats if ch.part == part):
            said = [f"{t.question} → {describe(t, chat)}" for t in chat.earlier]
            said.append(f"**{chat.final.question}** → {describe(chat.final, chat)}")
            out.append(f"- `{chat.id}` ({chat.gender.value}, {chat.language}) " + "  /  ".join(said))
    text = "\n".join(out) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


REVIEW3_FILE = REVIEW_FILE.with_name("ft6_talk_review3.md")


def review_new(chats: list[Chat] | None = None, path: Path = REVIEW3_FILE) -> str:
    """Only the lines she has not reviewed (NEW_PARTS): their new replies, then the chats."""
    chats = [ch for ch in (read_drafts() if chats is None else chats) if ch.part in NEW_PARTS]
    keys = list(dict.fromkeys(x.key for ch in chats for x in ch.turns if x.form == "REPLY"))
    out = ["# Fine-tune 6 small talk, round 3: reactions from your 25 November chat", "",
           "Only the new lines (new wordings of your chat's situations, never its turns). Mark a line ❌ (or rewrite it)",
           "when it is wrong; silence means approved. A joke is laughed off; \"mabruk\" said to the assistant is",
           "thanked (never \"Walaw\"); your own wedding news is warm and light; \"yaatik el aafye\" gets \"Allah y3afik\".",
           "", "## New replies ⚠ (man / woman / no gender given)", ""]  # fmt: skip
    for k in keys:
        if REPLIES[k].new:
            cell = _forms_cell(REPLIES[k]) if REPLIES[k].language == "ar" else REPLIES[k].forms.man.removeprefix("REPLY: ")
            out.append(f"- `{k}` ⚠ {cell}")
    out += ["", "## The chats", ""]
    for chat in chats:
        said = [f"{x.question} → {describe(x, chat)}" for x in chat.earlier]
        said.append(f"**{chat.final.question}** → {describe(chat.final, chat)}")
        out.append(f"- `{chat.id}` ({chat.gender.value}, {chat.language}) " + "  /  ".join(said))
    text = "\n".join(out) + "\n"
    path.write_text(text, encoding="utf-8")
    return text


# --- what genders.py needs for the mix (the lead adds it) ---


def gendered_forms() -> dict[str, Forms]:
    """The new replies whose man's form differs from another form: the mix's for_gender must know them (the examples
    hold them as written; rerender finds the forms, then spells fwatirak / fawatirak)."""
    return {key: reply.forms for key, reply in REPLIES.items()
            if (reply.new or reply.source.startswith("her edit")) and reply.language == "ar" and key not in UNREVIEWED
            and len({reply.forms.man, reply.forms.woman, reply.forms.not_given}) > 1
            and not _known(reply.forms.man)}  # fmt: skip


def _known(man: str) -> bool:
    """A man's form her older tables already map (her approved replies keep their own forms); table J itself, once
    the lead has added it, does not count, so --genders still prints the whole table."""
    from research.dataset import genders  # noqa: PLC0415

    table_j = set(getattr(genders, "SMALLTALK6", {}).values())
    return any(pattern.match(man) for pattern, forms in genders._PATTERNS if forms not in table_j)


def genders_additions() -> str:
    """Table J's additions for the unreviewed replies (UNREVIEWED), to paste once she has approved them."""
    forms = {key: REPLIES[key].forms for key in UNREVIEWED if REPLIES[key].language == "ar"
             and len({REPLIES[key].forms.man, REPLIES[key].forms.woman, REPLIES[key].forms.not_given}) > 1}  # fmt: skip
    lines = ["# Table J additions (ft6_talk round 3, reports/ft6_talk_review3.md): paste inside SMALLTALK6 after her review."]
    for key, f in forms.items():
        lines.append(f"    {key!r}: Forms({f.man!r},\n{' ' * 14}{f.woman!r},\n{' ' * 14}{f.not_given!r}),")
    return "\n".join(lines)


def genders_lines() -> str:
    """The exact lines for genders.py (table J), to add to _ALL_FORMS."""
    lines = ["# Table J: fine-tune 6's small-talk replies (research/dataset/ft6_talk.py; her review of",
             "# reports/ft6_talk_review.md).", "SMALLTALK6 = {"]
    for key, forms in gendered_forms().items():
        lines.append(f"    {key!r}: Forms({forms.man!r},\n{' ' * 14}{forms.woman!r},\n{' ' * 14}{forms.not_given!r}),")
    lines.append("}  # fmt: skip")
    return "\n".join(lines)


# --- replay: only her reviewed chats ---


def examples(jobs: list[dict], reviewed: dict[str, list[str] | None]) -> list[dict]:
    """reviewed.json: chat id -> its questions as she approved them (every turn, in order), or null to drop it."""
    from app.domain.assistant.prompt import UserNames, build_prompt  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    by_id = {j["id"]: j for j in jobs}
    if set(reviewed) - set(by_id):
        raise DraftError(f"reviewed ids not in the jobs: {sorted(set(reviewed) - set(by_id))[:5]}")
    out = []
    for ident, questions in reviewed.items():
        if questions is None:
            continue
        job = by_id[ident]
        if not job["passed"]:
            raise DraftError(f"{ident}: a turn of this chat did not pass the app")
        if questions != [turn["question"] for turn in job["turns"]]:
            raise DraftError(f"{ident}: the questions changed after the app check: prepare again")
        turns = job["turns"]
        history = c.as_exchanges([(t["question"], t["gold_reply"], t.get("shown", "")) for t in turns[:-1]])
        if len(history) != len(turns) - 1:
            raise DraftError(f"{ident}: the app's history would cut this chat")
        prompt = build_prompt(turns[-1]["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]),
                              tuple(history), gender=gender_of(job["user"]))  # fmt: skip
        final = turns[-1]
        kind = "reply" if final["gold"].startswith("reply:") else "sql"
        labels = {"template": f"ST6-{job['part']}", "kind": kind, "language": w.LANGUAGES[job["language"]],
                  "user": job["user"], "split": "validation" if job["user"] in w.VALIDATION else "train",
                  "spec": SPEC + ident, "result_rows": final["outcome"]["rows"], "history": len(history),
                  "part": "ft6_talk", "talk_kind": job["part"],
                  "period": c.gold_parts(final["gold"])[2] if kind == "sql" else "none"}  # fmt: skip
        if history:
            labels["history_role"] = job["role"]
        out.append({"messages": [{"role": "user", "content": prompt},
                                 {"role": "assistant", "content": final["gold_reply"]}], "labels": labels})
    return out


def replay(reviewed_file: Path = REVIEWED, jobs_file: Path = JOBS_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = read_jobs(jobs_file)
    found = examples(jobs, json.loads(reviewed_file.read_text(encoding="utf-8")))
    by_id = {SPEC + j["id"]: j for j in jobs}
    copied = test_copies([t["question"] for e in found for t in by_id[e["labels"]["spec"]]["turns"]])
    if copied:
        raise DraftError(f"test copies: {list(copied)[:3]}")
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"talk_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                     encoding="utf-8")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--review3", "--audit", "--replay", "--genders", "--genders-new"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.prepare:
        jobs = prepare()
        failed = [j for j in jobs if not j["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    elif args.review:
        review()
        print("written", REVIEW_FILE)
    elif args.review3:
        review_new()
        print("written", REVIEW3_FILE)
    elif args.audit:
        print(json.dumps(audit(), ensure_ascii=False, indent=1, default=str))
    elif args.genders:
        print(genders_lines())
    elif args.genders_new:
        print(genders_additions())
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
