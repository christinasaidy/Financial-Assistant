"""The assistant's Arabizi replies in the form that matches the user's gender (batch 5, decided 2026-11-17).

Every gendered reply in batches 1-4 was written for a man ("baddak", "azdak"). Each one now has a woman's form and a
neutral form for users whose gender is not given; the neutral form avoids "you" (3 of the 5 friends who answered the
form preferred that). The forms are Christina's, approved on 2026-11-18:
research/dataset/raw/batch5/gender_forms_reviewed.md (table A for the stored replies; table B's new replies are
written in their right form when part 2 writes them), and table C (three more stored replies, approved the same
day; "tehki" / "tehke" are the same for a man and a woman, so "aan aya ma7al aam tehki?" needs no forms).
Table F (SMALLTALK) holds part 2's small-talk replies (approved 2026-11-20), used by research/dataset/smalltalk.py.

A reply that still has a masculine "you" word and no forms here is refused (UnformedReply), never passed on as it is.
"""

import hashlib
import re
from dataclasses import dataclass

from app.domain.assistant.prompt import Gender


class UnformedReply(ValueError):
    """A reply addressed to a man with no woman's or neutral form approved for it."""


@dataclass(frozen=True)
class Forms:
    """One reply in its three forms. {x} and {y} stand for an item or shop name the reply repeats."""

    man: str
    woman: str
    not_given: str

    def of(self, gender: Gender) -> str:
        return {Gender.MAN: self.man, Gender.WOMAN: self.woman, Gender.NOT_GIVEN: self.not_given}[gender]


# Table A (her rows 1-11) and row 12 as the stored replies spell them. The stored text is the man's form.
FORMS = (
    Forms("CLARIFY: 7a2 shu? fik taati tafasil aktar", "CLARIFY: 7a2 shu? fiki taate tafasil aktar",
          "CLARIFY: 7a2 shu bel zabt? fi tafasil aktar?"),
    Forms("REPLY: hahaha, fie se3dak b shi tene?", "REPLY: hahaha, fie se3dik b shi tene?",
          "REPLY: hahaha, fi shi tene fie se3ed fi?"),
    Forms("CLARIFY: shu baddak ta3ref bel zabt?", "CLARIFY: shu baddik ta3rfe bel zabt?",
          "CLARIFY: shu el ma2soud bel zabt?"),
    Forms("CLARIFY: azdak mn emta la emta?", "CLARIFY: azdik mn emta la emta?", "CLARIFY: mn emta la emta bel zabt?"),
    Forms("CLARIFY: azdak kanoun el awal aw kanoun el tene?", "CLARIFY: azdik kanoun el awal aw kanoun el tene?",
          "CLARIFY: kanoun el awal aw kanoun el tene?"),
    Forms("CLARIFY: azdak ayya ashhor bel zabt?", "CLARIFY: azdik ayya ashhor bel zabt?",
          "CLARIFY: ayya ashhor bel zabt?"),
    Forms("CLARIFY: azdak awal 3 oshhor mn el sene?", "CLARIFY: azdik awal 3 oshhor mn el sene?",
          "CLARIFY: awal 3 oshhor mn el sene?"),
    Forms("CLARIFY: ma fie elak aya wahad ahsan, bas fie shuf aya wahad arkhas?",
          "CLARIFY: ma fie elik aya wahad ahsan, bas fie shuf aya wahad arkhas?",
          "CLARIFY: ma fie 2oul aya wahad ahsan, bas fie shuf aya wahad arkhas?"),
    Forms("CLARIFY: ma la2ayt fatoura bi {x}, 2asdak {y}?", "CLARIFY: ma la2ayt fatoura bi {x}, 2asdik {y}?",
          "CLARIFY: ma la2ayt fatoura bi {x}, ya3ne {y}?"),
    # "fatoura 3an X" is not said (her review of 2026-12-03): "fatoura fiha X"; the old row is OLD_ASK_BACK below
    Forms("CLARIFY: ma edert le2e fatoura fiha {x}, 2asdak {y}?", "CLARIFY: ma edert le2e fatoura fiha {x}, 2asdik {y}?",
          "CLARIFY: ma edert le2e fatoura fiha {x}, ya3ne {y}?"),
    Forms("CLARIFY: aya mahal azdak?", "CLARIFY: aya mahal azdik?", "CLARIFY: aya mahal bel zabt?"),
    Forms("REPLY: eh hon, fiye se3dak?", "REPLY: eh hon, fiye se3dik?", "REPLY: eh hon, shu fiye a3mel?"),
    # the reply to an insult ("ghabi", "ma btefham shi"): her three forms, 2026-11-29 (reports/ft6_cards_review7.md)
    Forms("REPLY: Sorry, ma 2deret se3dak! Fi shi tene fiye se3dak fi?",
          "REPLY: Sorry, ma 2deret se3dik! Fi shi tene fiye se3dik fi?",
          "REPLY: Sorry, ma 2deret se3ed! Fi shi tene fiye se3ed fi?"),
    # Her replies to swearing and insults, 2026-12-02 (reports/ft7_chats_review.md, her message): the man's and the
    # woman's forms are hers; the neutral ones (no "you") were drafted and she approved them the same day.
    Forms("REPLY: Ouf, okay! Shu fie se3dak bi masroufak?", "REPLY: Ouf, okay! Shu fie se3dik bi masroufik?",
          "REPLY: Ouf, okay! Shu fie se3ed bel masrouf?"),
    Forms("REPLY: Okay okay, ma fi mshekle. Fiye farjik el masrouf taba3ak hal shaher?",
          "REPLY: Okay okay, ma fi mshekle. Fiye farjike el masrouf taba3ik hal shaher?",
          "REPLY: Okay okay, ma fi mshekle. Fiye farje el masrouf taba3 hal shaher?"),
    Forms("REPLY: Basita, fi su2al 3an el masrouf fiye se3edak fi?", "REPLY: Basita, fi su2al 3an el masrouf fiye se3dik fi?",
          "REPLY: Basita, fi su2al 3an el masrouf fiye se3ed fi?"),
    Forms("REPLY: Sorry! Fiye se3dak bshi tene?", "REPLY: Sorry! Fiye se3dik bshi tene?",
          "REPLY: Sorry! Fi shi tene fiye se3ed fi?"),
    Forms("REPLY: Sorry ktir, ma3lesh! Fiye se3dak bi shi tene?", "REPLY: Sorry ktir, ma3lesh! Fiye se3dik bi shi tene?",
          "REPLY: Sorry ktir, ma3lesh! Fi shi tene fiye se3ed fi?"),
    Forms("REPLY: Sorry, ma 2deret se3dak! Fi shi tene be2dar se3ed fi?",
          "REPLY: Sorry, ma 2deret se3dik! Fi shi tene be2dar se3ed fi?",
          "REPLY: Sorry, ma 2deret se3ed! Fi shi tene be2dar se3ed fi?"),
    # Her closing replies of 2026-12-02 (reports/ft7_short_review.md): man / woman hers, neutral drafted (drops 3endak).
    Forms("REPLY: Yalla tamem, ana hon bas ykun 3endak fi su2al.", "REPLY: Yalla tamem, ana hon bas ykun 3endik fi su2al.",
          "REPLY: Yalla tamem, ana hon bas ykun fi su2al."),
    Forms("REPLY: Tayeb! Ana hon bas ysir 3endak su2al.", "REPLY: Tayeb! Ana hon bas ysir 3endik su2al.",
          "REPLY: Tayeb! Ana hon bas ysir fi su2al."),
    # Table C.
    Forms("REPLY: fie jewbak 3an masroufak men fawatirak: adde sarafet, aa shu, wen",  # sarafet: her ruling of 2026-11-23
          "REPLY: fie jewbik 3an masroufik men fawatirik: adde sarafte, aa shu, wen",
          "REPLY: fie jeweb 3an el masruf men el fwatir: adde, aa shu, wen"),
    Forms("CLARIFY: aymta w mn aya mahal jebto? aw shu fi yekun maktoub 3al fatoura?",
          "CLARIFY: aymta w mn aya mahal jebte? aw shu fi yekun maktoub 3al fatoura?",
          "CLARIFY: aymta w mn aya mahal? aw shu fi yekun maktoub 3al fatoura?"),
    Forms("CLARIFY: aya mahal? fik taati tafasil aktar", "CLARIFY: aya mahal? fiki taate tafasil aktar",
          "CLARIFY: aya mahal bel zabt?"),
    # Part 4 (2026-11-22): "bi ekher el shaher" alone, checking it means the last 10 days of this month (her ruling).
    Forms("CLARIFY: azdak ekher 10 iyem mn hal shaher?", "CLARIFY: azdik ekher 10 iyem mn hal shaher?",
          "CLARIFY: ekher 10 iyem mn hal shaher?"),
    # "hedek el shaher" with no month earlier in the chat (her a10 note, ft6 batch 1, 2026-11-26).
    Forms("CLARIFY: aya shaher azdak?", "CLARIFY: aya shaher azdik?", "CLARIFY: aya shaher bel zabt?"),
    # "Hayda el ra2em abel el discount aw ba3do?" (ft6 batch 5, her review 2026-11-27)
    Forms("REPLY: Ba3d el discount: hayda li dafa3et 3al fatoura.",
          "REPLY: Ba3d el discount: hayda li dafa3te 3al fatoura.",
          "REPLY: Ba3d el discount: hayda li ndafa3 3al fatoura."),
    # Simpler questions back after "ma fhemet" (ft6 chats 2, her review 2026-11-27)
    Forms("CLARIFY: ya3ne aya shaher aw aya jemaa azdak?", "CLARIFY: ya3ne aya shaher aw aya jemaa azdik?",
          "CLARIFY: ya3ne aya shaher aw aya jemaa?"),
    Forms("CLARIFY: ya3ne aya wa7de azdak: {x} wala {y}?", "CLARIFY: ya3ne aya wa7de azdik: {x} wala {y}?",
          "CLARIFY: ya3ne aya wa7de: {x} wala {y}?"),
    Forms("CLARIFY: ya3ne aya fatra badak ta3eref: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: ya3ne aya fatra badik ta3erfe: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: ya3ne aya fatra: shaher aw jemaa?"),  # never "aya aan fatra" (her ruling, 2026-11-27)
    Forms("CLARIFY: aan aya fatra badak ta3eref: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: aan aya fatra badik ta3erfe: shaher m3ayan aw jemaa m3ayane?",
          "CLARIFY: yaane aya fatra: shaher aw jemaa?"),
)

# Table F: the small-talk replies of batch 5 part 2, by their number in raw/batch5/smalltalk_replies_review.md
# (approved by Christina 2026-11-20, "all great", with her edits; #39-#41 "yes all good").
SMALLTALK = {
    1: Forms("REPLY: Marhaba! fiye se3dak b shi?",
              "REPLY: Marhaba! fiye se3dik b shi?",
              "REPLY: Marhaba! fi shi fiye se3ed fi?"),
    2: Forms("REPLY: Ahla! shu baddak ta3ref 3an fawatirak?",
              "REPLY: Ahla! shu baddik ta3rfe 3an fawatirik?",
              "REPLY: Ahla! shu fiye shouf bel fwatir?"),
    3: Forms("REPLY: Sabah el nour! bi shu se3dak?",
              "REPLY: Sabah el nour! bi shu se3dik?",
              "REPLY: Sabah el nour! bi shu fiye se3ed?"),
    4: Forms("REPLY: Bonjour! fiye se3dak b shi?",
              "REPLY: Bonjour! fiye se3dik b shi?",
              "REPLY: Bonjour! shu fiye a3mel?"),
    5: Forms("REPLY: Hi! badak tshuf shi bi fawatirak?",
              "REPLY: Hi! badik tshoufe shi bi fawatirik?",
              "REPLY: Hi! fi shi fiye shoufo bel fwatir?"),
    6: Forms("REPLY: Ahlen! eh hon, fiye se3dak?",
              "REPLY: Ahlen! eh hon, fiye se3dik?",
              "REPLY: Ahlen! eh hon, shu fiye a3mel?"),
    7: Forms("REPLY: Mnih merci, w enta? Fiye se3dak b shi?",
              "REPLY: Mnih merci, w ente? Fiye se3dik b shi?",
              "REPLY: Ana Mnih merci! Fi shi fiye se3ed fi?"),
    8: Forms("REPLY: Mnih, merci! bi shu se3dak?",
              "REPLY: Mnih, merci! bi shu se3dik?",
              "REPLY: Mnih, merci! bi shu fiye se3ed?"),
    9: Forms("REPLY: Hamdella, w enta kifak? Shu baddak ta3ref 3an masroufak?",
              "REPLY: Hamdella, w ente kifik? Shu baddik ta3rfe 3an masroufik?",
              "REPLY: Hamdella! Shu fiye shouf bel masruf?"),
    10: Forms("REPLY: Meshe el 7al, w enta? Badak tshuf adesh sarafet hal shaher?",
              "REPLY: Meshe el 7al, w ente? Badik tshoufe adesh sarafte hal shaher?",
              "REPLY: Meshe el 7al! Fiye 2oul adesh ra7 masari hal shaher."),
    11: Forms("REPLY: Tamem merci! Shu fiye a3melak?",
              "REPLY: Tamem merci! Shu fiye a3melik?",
              "REPLY: Tamem merci! Shu fiye a3mel?"),
    12: Forms("REPLY: Walaw", "REPLY: Walaw", "REPLY: Walaw"),
    13: Forms("REPLY: Ta3a kel yom", "REPLY: Ta3a kel yom", "REPLY: Ta3a kel yom"),
    14: Forms("REPLY: Ya Hala", "REPLY: Ya Hala", "REPLY: Ya Hala"),
    15: Forms("REPLY: Ahla w Sahla, w eza baddak shi ba3den ana hon",
              "REPLY: Ahla w Sahla, w eza baddik shi ba3den ana hon",
              "REPLY: Ahla w Sahla, w eza fi shi ba3den ana hon"),
    16: Forms("REPLY: 3a rase!", "REPLY: 3a rase!", "REPLY: aa rase!"),
    17: Forms("REPLY: Wala yhemmak! eza baddak shi tene ana hon",
              "REPLY: Wala yhemmik! eza baddik shi tene ana hon",
              "REPLY: Walaw! eza fi shi tene ana hon"),
    18: Forms("REPLY: Tekram 3aynak!", "REPLY: Tekram 3aynik!", "REPLY: Ya Hala, ayya wa2t!"),
    19: Forms("REPLY: Fiye 2elak adesh sarafet, 3a shu w wen, w se3er kel shi jebto, men fawatirak.",
              "REPLY: Fiye 2ellik adesh sarafte, 3a shu w wen, w se3er kel shi jebte, men fawatirik.",
              "REPLY: Fiye 2oul adesh ra7 masari, 3a shu w wen, w se3er kel shi, men el fwatir."),
    20: Forms("REPLY: Bjeweb 3an masroufak men fawatirak: adesh sarafet, wen, aymta, w wen arkhas.",
              "REPLY: Bjeweb 3an masroufik men fawatirik: adesh sarafte, wen, aymta, w wen arkhas.",
              "REPLY: Bjeweb 3an el masruf men el fwatir: adesh, wen, aymta, w wen arkhas."),
    21: Forms("REPLY: S2alne 3an fawatirak: el majmou3, el categories, el ma7allet w el as3ar.",  # not Es2alne (2026-11-26)
              "REPLY: S2alini 3an fawatirik: el majmou3, el categories, el ma7allet w el as3ar.",
              "REPLY: Fiye jeweb 3an el fwatir: el majmou3, el categories, el ma7allet w el as3ar."),
    22: Forms("REPLY: Ana Fatourati, bse3dak bi masarifak mn el fwatir.",
              "REPLY: Ana Fatourati, bse3dik bi masarifik mn el fwatir.",
              "REPLY: Ana Fatourati, bse3ed bel masarif mn el fwatir."),
    23: Forms("REPLY: hahaha, fie se3dak b shi tene?",
              "REPLY: hahaha, fie se3dik b shi tene?",
              "REPLY: hahaha, fi shi tene fie se3ed fi?"),
    24: Forms("REPLY: Hahaha! w eza baddak shi jad, ana hon",
              "REPLY: Hahaha! w eza baddik shi jad, ana hon",
              "REPLY: Hahaha! w eza fi shi jad, ana hon"),
    25: Forms("REPLY: Eh walla! Baddak shi tene?",
              "REPLY: Eh walla! Baddik shi tene?",
              "REPLY: Eh walla! Fi shi tene?"),
    26: Forms("REPLY: Hek tole3 bel fawatir! Fiye se3dak b shi tene?",
              "REPLY: Hek tole3 bel fawatir! Fiye se3dik b shi tene?",
              "REPLY: Hek tole3 bel fawatir! Fi shi tene fiye se3ed fi?"),
    # 27 and 28: "3a shu / wen ra7 aktar shi masari" is wrong (her, 2026-11-24); the offer is hers, "badak farjik 3a
    # shu sarafet aktar shi?" / "badik farjike aa shu sarafti aktar shi?"; with no gender the reply makes no offer.
    27: Forms("REPLY: Ma3ak 7a2, kel shi sar ghale! Badak farjik 3a shu sarafet aktar shi?",
              "REPLY: Ma3ik 7a2, kel shi sar ghale! Badik farjike aa shu sarafti aktar shi?",
              "REPLY: Kel shi sar ghale!"),
    28: Forms("REPLY: Allah y3inak! Badak tshuf wen sarafet aktar shi?",
              "REPLY: Allah y3inik! Badik tshoufe wen sarafte aktar shi?",
              "REPLY: Ya latif!"),
    29: Forms("REPLY: W nharak! Shu baddak ta3ref 3an fawatirak?",
              "REPLY: W nharik! Shu baddik ta3rfe 3an fawatirik?",
              "REPLY: Merci! fi shi fiye se3ed fi?"),
    30: Forms("REPLY: Merci! fiye se3dak b shi tene?",
              "REPLY: Merci! fiye se3dik b shi tene?",
              "REPLY: Merci! fi shi tene fiye se3ed fi?"),
    31: Forms("REPLY: Yala bye, aya wa2et aayiz shi ana hon!",
              "REPLY: Yala bye, aya wa2et aayze shi ana hon!",
              "REPLY: Yala bye, aya wa2et fi shi ana hon!"),
    32: Forms("REPLY: Yala bye, aya wa2et badak shi ana hon!",
              "REPLY: Yala bye, aya wa2et badik shi ana hon!",
              "REPLY: Yala bye, aya wa2et fi shi ana hon!"),
    33: Forms("REPLY: Ma3 el salame! w eza baddak shi ba3den ana hon",
              "REPLY: Ma3 el salame! w eza baddik shi ba3den ana hon",
              "REPLY: Ma3 el salame! w eza fi shi ba3den ana hon"),
    34: Forms("REPLY: Nshoufak!", "REPLY: Nshoufik!", "REPLY: Yala bye!"),
    35: Forms("REPLY: Bye, nharak sa3id!", "REPLY: Bye, nharik sa3id!", "REPLY: Bye, nhar sa3id!"),
    36: Forms("REPLY: Ana Fatourati, bse3dak bi masarifak mn el fwatir.",
              "REPLY: Ana Fatourati, bse3dik bi masarifik mn el fwatir.",
              "REPLY: Ana Fatourati, bse3ed bel masarif mn el fwatir."),
    37: Forms("REPLY: Eh, ana mosa3ed bjeweb 3an masrufak mn el fwatir.",
              "REPLY: Eh, ana mosa3ed bjeweb 3an masrufik mn el fwatir.",
              "REPLY: Eh, ana mosa3ed bjeweb 3an el masruf mn el fwatir."),
    38: Forms("REPLY: Ana Fatourati! B2ellak adesh sarafet w 3a shu, men fawatirak.",
              "REPLY: Ana Fatourati! B2ellik adesh sarafte w 3a shu, men fawatirik.",
              "REPLY: Ana Fatourati! B2oul adesh ra7 masari w 3a shu, men el fwatir."),
    39: Forms("REPLY: Salamtak! Inshalla ma fi shi kbir. W eza baddak shi, ana hon",
              "REPLY: Salamtik! Inshalla ma fi shi kbir. W eza baddik shi, ana hon",
              "REPLY: Inshalla ma fi shi kbir! W eza fi shi, ana hon"),
    40: Forms("REPLY: Ma3lesh, inshalla kel shi bi sir a7san! Fiye se3dak b shi?",
              "REPLY: Ma3lesh, inshalla kel shi bi sir a7san! Fiye se3dik b shi?",
              "REPLY: Ma3lesh, inshalla kel shi bi sir a7san! Fi shi fiye se3ed fi?"),
    41: Forms("REPLY: Alla y2awik! Eza baddak tshuf shi bi fawatirak, ana hon",
              "REPLY: Alla y2awike! Eza badik tshoufe shi bi fawatirik, ana hon",
              "REPLY: Alla y2awi! Eza fi shi bel fwatir, ana hon"),
}  # fmt: skip

# Table G: part 3's questions back when the user asks about rent or transfers they never entered (raw/batch5/
# deciding_review.md, approved by Christina 2026-11-20).
DECIDING = {
    "rent": (Forms("CLARIFY: Ma la2ayt ajar bi fwatirak, sajalto bi esem tene?",
                   "CLARIFY: Ma la2ayt ajar bi fwatirik, sajalte bi esem tene?",
                   "CLARIFY: Ma la2ayt ajar bel fwatir, msajal bi esem tene?"),
             Forms("CLARIFY: Ma la2ayt shi 3an el ajar, 7atayto bi category tenye?",
                   "CLARIFY: Ma la2ayt shi 3an el ajar, 7atayte bi category tenye?",
                   "CLARIFY: Ma la2ayt shi 3an el ajar, ma7tout bi category tenye?")),
    "transfer": (Forms("CLARIFY: Ma la2ayt ta7wilet bi fwatirak, sajalton bi esem tene?",
                       "CLARIFY: Ma la2ayt ta7wilet bi fwatirik, sajaltiyon bi esem tene?",
                       "CLARIFY: Ma la2ayt ta7wilet bel fwatir, msajalin bi esem tene?"),),
}

# Table H: part 4's questions back when the user asks about prices in general ("wen arkhas mahal la jib khodra bi
# beirut?"): what the receipts can do instead (her forms, 2026-11-22; {x} the place, {y} the thing or the shops).
PRICES = {
    "thing": Forms("CLARIFY: ma fiye 2elak 3an kel {x}, bas fiye shuf wen jebta arkhas mn fwatirak. 3an aya {y} badak ta3ref?",
                   "CLARIFY: ma fiye 2elik 3an kel {x}, bas fiye shuf wen jebta arkhas mn fwatirik. 3an aya {y} badik ta3rfe?",
                   "CLARIFY: ma fiye 2oul 3an kel {x}, bas fiye shuf wen kenet arkhas bel fwatir. 3an aya {y}?"),
    "shops": Forms("CLARIFY: ma ba3ref el as3ar bi kel {x}, bas fiye 2arenlak el {y} li rehet 3alayon. shu habeb taaref?",
                   "CLARIFY: ma ba3ref el as3ar bi kel {x}, bas fiye 2arenlik el {y} li rehte 3alayon. shu habe taarfe?",
                   "CLARIFY: ma ba3ref el as3ar bi kel {x}, bas fiye 2aren el {y} bel fwatir. shu bel zabt?"),
}  # fmt: skip

# "The pharmacy" when the user has two (her forms, 2026-11-22): which one, by the printed names ({x}, {y}).
PHARMACIES = Forms("CLARIFY: azdak {x} aw {y}?", "CLARIFY: azdik {x} aw {y}?", "CLARIFY: {x} aw {y}?")
# "teshreen" alone is October or November (her ruling, 2026-11-23): asked back like her approved "kanoun" form.
TESHREEN = Forms("CLARIFY: azdak teshreen el awal aw teshreen el tene?",
                 "CLARIFY: azdik teshreen el awal aw teshreen el tene?", "CLARIFY: teshreen el awal aw teshreen el tene?")

# Words that address a man. A reply holding one must have its forms above.
MASCULINE_WORDS = ("fik", "baddak", "azdak", "2asdak", "elak", "se3dak", "bse3dak", "jewbak", "masroufak", "masrufak",
                   "masarifak", "fawatirak", "jebto", "enta",
                   # the talk replies' (table I below)
                   "2elle", "2elteli", "3a2belak", "7a2ak", "7alak", "ajedak", "bshuflak", "btetzakar", "dale3", "farjik",
                   "ghanej", "jebt", "ma3ak", "ntebeh", "rte7", "salemtak", "sheflak", "shuflak", "tenbeset", "terja3",
                   "tru7", "tse3dak", "wa7dak", "ya3tik", "ze3jak",
                   # the ft13 talk replies' (FT13_TALK below): a "thank you" answered to a woman takes her form too
                   "y3afik", "ysallmak", "ykhalik", "y3inak", "edayk",
                   # her ft13 review (2026-12-11): her spelling "ysalmak", "2ele", and her new replies' words
                   "ysalmak", "2ele", "menak")  # fmt: skip
_MASCULINE = re.compile(r"(?<!\w)(" + "|".join(MASCULINE_WORDS) + r")(?!\w)", re.IGNORECASE)


def _pattern(template: str) -> re.Pattern:
    return re.compile("^" + re.escape(template).replace(r"\{x\}", "(?P<x>.+?)").replace(r"\{y\}", "(?P<y>.+?)") + "$")


# "w 3al akel?" as a follow-up: she does not know if akel is groceries or eating out (2026-11-23), so it asks back;
# built from her "akel barra"; the wording goes to her review in the chat-gap file.
AKEL = Forms("CLARIFY: azdak akel barra aw ghrad el supermarket?", "CLARIFY: azdik akel barra aw ghrad el supermarket?",
             "CLARIFY: akel barra aw ghrad el supermarket?")

# Table I: the talk replies (research/dataset/talk.py; reviewed by Christina 2026-11-24, her edits in, her rulings of
# that day: "Allah ya3te el 3afye" with no gender; "2elteli / 2eltile mn shwe", never "7kitle").
TALK = {
    "pricey": Forms("REPLY: Ktir fi ghala, ma3ak 7a2!", "REPLY: Ktir fi ghala, ma3ik 7a2!", "REPLY: Ktir fi ghala, wallah!"),
    "spent-too-much": Forms("REPLY: Ma3ley! Btsir ma3 ahla el aalam, ntebeh la ghair mara.",
                            "REPLY: Ma3ley! Btsir ma3 ahla el aalam, ntebhe la ghair mara.",
                            "REPLY: Ma3ley! Btsir ma3 ahla el aalam."),
    "casual-1": Forms("REPLY: Wallah ma3ak 7a2, el wad3 ktir bu ta3ib! Eza baddak shuf adde sarafet, 2elle.",
                      "REPLY: Wallah ma3ik 7a2, el wad3 ktir met3ib! Eza baddik shuf adde sarafte, 2elile.",
                      "REPLY: Wallah el wad3 ktir b ta3ib! W eza fi shi bel fwatir, ana hon."),
    "casual-2": Forms("REPLY: Ouf, ajedak! Badak farjik 3a shu sarafet aktar shi?",
                      "REPLY: Ouf, ajedik! Badik farjike aa shu sarafti aktar shi?", "REPLY: Ouf, ma3ley!"),
    "casual-3": Forms("REPLY: Hahaha, mesh enta wa7dak! Badak nshuf sawa adde sarafet?",
                      "REPLY: Hahaha, mesh ente wa7dik! Badik nshuf sawa adde sarafte?", "REPLY: Hahaha, kelna hek!"),
    "vent": Forms("REPLY: Eh akid, shu ze3jak?", "REPLY: Eh akid, shu ze3jik?", "REPLY: Eh akid, shu sayer?"),
    "salary-offer": Forms("REPLY: Mabruk! W eza baddak tshuf adde sarafet hal shaher, 2elle.",
                          "REPLY: Mabruk! W eza baddik tshoufe adde sarafte hal shaher, 2elile.",
                          "REPLY: Mabruk! W eza fi shi bel fwatir, ana hon."),
    "salary-gone": Forms("REPLY: Ouf say2a! badak sheflak 3a shu sarafet aktar shi?",
                         "REPLY: Ouf say2a! badik sheflik 3a shu sarafit aktar shi?", "REPLY: Ouf say2a!"),
    "regret": Forms("REPLY: Ouf! Yala maaley, ntebeh tene mara.", "REPLY: Ouf! Yala maaley, ntebhe tene mara.",
                    "REPLY: Ouf! Yala maaley, btsir."),
    "vow": Forms("REPLY: Hahaha, mnshuf!", "REPLY: Hahaha, mnshuf!", "REPLY: Hahaha, menshuf!"),
    "vow-2": Forms("REPLY: Bravo! Eza baddak, bshuflak adey sarafet.", "REPLY: Bravo! Eza badik, bshuflik adde sarafte.",
                   "REPLY: Bravo! W eza fi shi bel fwatir, ana hon."),
    "life-wish": Forms("REPLY: Allah ma3ak! W eza baddak shi bel fawatir, ana hon.",
                       "REPLY: Allah ma3ik! W eza baddik shi bel fawatir, ana hon.",
                       "REPLY: Bel tawfi2! W eza fi shi bel fwatir, ana hon."),
    "life-good": Forms("REPLY: Yiii ktir 7elo! Nshalla tenbeset.", "REPLY: Yiii ktir 7elo! Nshalla tenbesete.",
                       "REPLY: Yiii ktir 7elo, enjoy!"),
    "life-wedding": Forms("REPLY: Mabruk, 3a2belak!", "REPLY: Mabruk, 3a2belik!", "REPLY: Mabruk, 3a2bel el kel!"),
    "life-tired": Forms("REPLY: Ya3tik el 3afye! Rte7 shwe.", "REPLY: Ya3tike el 3afye! Rte7e shwe.",
                        "REPLY: Allah ya3te el 3afye"),
    "life-trip": Forms("REPLY: Tru7 w terja3 bel salame!", "REPLY: Tru7e w terja3e bel salame!",
                       "REPLY: Bel salame, raw7a w raj3a!"),
    "life-idle": Forms("REPLY: Hahaha ok! W eza baddak shi bel fawatir, ana hon.",
                       "REPLY: Hahaha ok! W eza baddik shi bel fawatir, ana hon.",
                       "REPLY: Hahaha ok! W eza fi shi bel fwatir, ana hon."),
    "life-sick": Forms("REPLY: Salemtak! Inshalla ma fi shi kbir. W eza baddak shi, ana hon",
                       "REPLY: Salemtik! Inshalla ma fi shi kbir. W eza baddik shi, ana hon",
                       "REPLY: Inshalla ma fi shi kbir! W eza fi shi, ana hon"),
    "advice-smoke": Forms("REPLY: Ma fiye se3dak bi hayda shi, ana bas bel fawatir. Bas fiye shuflak adde sarafet 3al dekhan, "
                          "yimken tse3dak!",
                          "REPLY: Ma fiye se3dik bi hayda shi, ana bas bel fawatir. Bas fiye shuflik adde sarafte 3al dekhan, "
                          "yimken tse3dik!",
                          "REPLY: Hayda ma fiye se3ed fi, ana bas bel fawatir."),
    "advice-outfit": Forms("REPLY: Hahaha ma fiye se3dak bel lebes, ana bas bel fawatir! Bas nshalla tenbeset.",
                           "REPLY: Hahaha ma fiye se3dik bel lebs, ana bas bel fawatir! Bas nshalla tenbesete.",
                           "REPLY: Hahaha ma fiye se3ed bel lebs, ana bas bel fawatir! Bas enjoy!"),
    "crave-1": Forms("REPLY: Hahaha, sa7tein salaf!", "REPLY: Hahaha sahtein salaf!", "REPLY: Hahaha, sahtein!"),
    "crave-2": Forms("REPLY: Yammm! W eza badak ta3ref mn wen jebto ekher mara, 2elle.",
                     "REPLY: Yammm! W eza badik ta3rfe mn wen jebte ekher mara, 2elile.", "REPLY: Yammm!"),
    "crave-3": Forms("REPLY: Hahaha, 7a2ak! Ghanej 7alak shwe.", "REPLY: Hahaha, 7a2ik! Ghanke 7alik shwe.",
                     "REPLY: Hahaha, go for it!"),
    "crave-4": Forms("REPLY: Hahaha, 7a2ak! Dale3 7alak shwe.", "REPLY: Hahaha, 7a2ik! Dal3e 7alik shwe.",
                     "REPLY: Hahaha, go for it!"),
    "react-happy": Forms("REPLY: Bravo! Fiye se3dak b shi tene?", "REPLY: Bravo! Fiye se3dik b shi tene?",
                         "REPLY: Bravo! Fi shi tene fiye se3ed fi?"),
    "memory": Forms("REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflak fawatirak.",
                    "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflik bel fawatirik.",
                    "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye fettesh bel fawatir."),
    "memory-said": Forms("REPLY: Eh akid, 2elteli mn shwe!", "REPLY: Eh akid, 2eltile mn shwe!",
                         "REPLY: Eh akid, hkina abel shwey!"),
    "khabas-spent": Forms("REPLY: Ma3ley! Badak farjik 3a shu sarafet aktar shi?",
                          "REPLY: Ma3ley! Badik farjike aa shu sarafti aktar shi?", "REPLY: Ma3ley!"),
    "khabas-akel": Forms("REPLY: Ma3ley! Badak sheflak adde sarafet 3al akel?",
                         "REPLY: Ma3ley! Badik sheflik adde sarafit 3al akel?", "REPLY: Ma3ley!"),
    "mind-1": Forms("REPLY: Meshe, ma fi mshkle! Eza baddak shi ba3den, ana hon.",
                    "REPLY: Meshe, ma fi mshkle! Eza baddik shi ba3den, ana hon.",
                    "REPLY: Meshe, ma fi meshkle! Eza fi shi ba3den, ana hon."),
    "mind-3": Forms("REPLY: Meshe, mashak! Eza baddak shi ba3den, ana hon.",
                    "REPLY: Meshe, mashak! Eza baddik shi ba3den, ana hon.",
                    "REPLY: Meshe, mashak! Eza fi shi ba3den, ana hon."),
    "mind-2": Forms("REPLY: Ok khalas! Aya wa2t baddak, ana hon.", "REPLY: Ok khalas! Aya wa2t baddik, ana hon.",
                    "REPLY: Ok khalas! Aya wa2t, ana hon."),
    "back-which-number": Forms("CLARIFY: aya ra2em azdak?", "CLARIFY: aya ra2em azdik?", "CLARIFY: aya ra2em bel zabt?"),
    "back-which-receipt": Forms("CLARIFY: aya fatoura azdak? mn aya ma7al, aymta, aw shu jebt?",
                                "CLARIFY: aya fatoura azdik? mn aya ma7al, aymta, aw shu jebte?",
                                "CLARIFY: aya fatoura bel zabt? mn aya ma7al, aymta, aw shu fiya?"),
    "back-find-date": Forms("CLARIFY: Eh akid! Shu btetzakar 3anha, el ma7al aw shu jebt?",
                            "CLARIFY: Eh akid! Shu btetzakkari 3anha, el ma7al aw shu jebte?",
                            "CLARIFY: Eh akid! Shu fi ma3loumet 3anha, el ma7al aw shu fiya?"),
}  # fmt: skip
# Table J: fine-tune 6's small-talk replies (research/dataset/ft6_talk.py; her review of
# reports/ft6_talk_review.md).
SMALLTALK6 = {
    'F24-her': Forms('REPLY: Hahaha! w eza badak shi tene, ana hon',
              'REPLY: Hahaha! w eza badik shi tene, ana hon',
              'REPLY: Hahaha! w eza fi shi tene, ana hon'),
    'vent-her': Forms('REPLY: Yi, shu ze3jak?',
              'REPLY: Yi, shu ze3jik?',
              'REPLY: Yi, shu sayer?'),
    'sing-1': Forms('REPLY: Hahaha la, ma ba3ref ghanne! Bas fiye se3dak bel fwatir.',
              'REPLY: Hahaha la, ma ba3ref ghanne! Bas fiye se3dik bel fwatir.',
              'REPLY: Hahaha la, ma ba3ref ghanne! Bas bel fwatir ana hon.'),
    'sing-3': Forms('REPLY: Hahaha, sawte msh 7elo abadan, sadde2ne!',
              'REPLY: Hahaha, sawte msh 7elo abadan, sad2ine!',
              'REPLY: Hahaha, sawte msh 7elo abadan!'),
    'sing-4': Forms('REPLY: Hahaha, a7san ma ghanne! Fi shi fie se3dak fi khaso bel fwatir?',
              'REPLY: Hahaha, a7san ma ghanne! Fi shi fie se3dik fi khaso bel fwatir?',
              'REPLY: Hahaha, a7san ma ghanne! Fi shi fie se3ed fi khaso bel fwatir?'),
    'dance-3': Forms('REPLY: Hahaha, ra2s la2, bas fwatir ad ma badak!',
              'REPLY: Hahaha, ra2s la2, bas fwatir ad ma badik!',
              'REPLY: Hahaha, ra2s la2, bas fwatir eh!'),
    'dance-4': Forms('REPLY: Hahaha, 2eltellak ma fiye! Bas fiye shuflak fwatirak.',
              'REPLY: Hahaha, 2eltellik ma fiye! Bas fiye shuflik fwatirik.',
              'REPLY: Hahaha, ma fiye wallah! Bas fiye fettesh bel fwatir.'),
    'habibi-1': Forms('REPLY: Hahaha, ya hala! Shu fiye a3melak?',
              'REPLY: Hahaha, ya hala! Shu fiye a3melik?',
              'REPLY: Hahaha, ya hala! Shu fiye a3mel?'),
    'habibi-2': Forms('REPLY: Hahaha merci, enta ktir hboub!',
              'REPLY: Hahaha merci, ente ktir hboube!',
              'REPLY: Hahaha merci 3al kalam el 7elo!'),
    'habibi-3': Forms('REPLY: Hahaha, ya hala w sahla! Fiye se3dak b shi?',
              'REPLY: Hahaha, ya hala w sahla! Fiye se3dik b shi?',
              'REPLY: Hahaha, ya hala w sahla! Fi shi bel fwatir?'),
    'bheb-1': Forms('REPLY: Hahaha, w ana bheb se3dak bel fwatir!',
              'REPLY: Hahaha, w ana bheb se3dik bel fwatir!',
              'REPLY: Hahaha, w ana bheb se3ed bel fwatir!'),
    'bheb-2': Forms('REPLY: Hahaha, tekram 3aynak! W ana hon aya wa2t.',
              'REPLY: Hahaha, tekram 3aynik! W ana hon aya wa2t.',
              'REPLY: Hahaha merci! W ana hon aya wa2t.'),
    'bheb-3': Forms('REPLY: Hahaha, w ana bheb fwatirak!',
              'REPLY: Hahaha, w ana bheb fwatirik!',
              'REPLY: Hahaha, w ana bheb el fwatir!'),
    'jawaz-2': Forms('REPLY: Hahaha la2, khalina as7ab! Fiye se3dak b shi?',
              'REPLY: Hahaha la2, khalina as7ab! Fiye se3dik b shi?',
              'REPLY: Hahaha la2, khalina as7ab!'),
    'laugh-3': Forms('REPLY: Hahaha, mabsut enno da7aktak! Fi shi tene?',
              'REPLY: Hahaha, mabsut enno da7aktik! Fi shi tene?',
              'REPLY: Hahaha! Fi shi tene fiye se3ed fi?'),
    'tayeb-1': Forms('REPLY: Meshe! W eza baddak shi, ana hon.',
              'REPLY: Meshe! W eza badik shi, ana hon.',
              'REPLY: Meshe! W eza fi shi, ana hon.'),
    'hello-back': Forms('REPLY: Ya hala! W ana hon iza baddak shi.',
              'REPLY: Ya hala! W ana hon iza baddik shi.',
              'REPLY: Ya hala! W ana hon iza fi shi.'),
    'news-good': Forms('REPLY: Kel shi tamem! W enta?',
              'REPLY: Kel shi tamem! W ente?',  # tamem, not tamam (her review of 2026-12-03)
              'REPLY: Kel shi tamam, merci!'),
    'seven': Forms('REPLY: 7elo! Shu fiye a3melak lyom?',
              'REPLY: 7elo! Shu fiye a3melik lyom?',
              'REPLY: 7elo! Shu fiye a3mel lyom?'),
    'tired-b': Forms('REPLY: Yaatik el aafye! Khod break zghir w rte7.',
              'REPLY: Yaatike el aafye! Khede break zghir w rte7e.',
              'REPLY: Allah ya3te el 3afye! Break zghir bi sa3ed.'),
    'tired-c': Forms('REPLY: Yaatik el aafye, rte7 shwe! W eza baddak shi ba3den, ana hon.',
              'REPLY: Yaatike el aafye, rte7e shwe! W eza baddik shi ba3den, ana hon.',
              'REPLY: Allah ya3te el 3afye! W eza fi shi ba3den, ana hon.'),
    'stress-a': Forms('REPLY: Allah y3inak! Rte7 shwe iza fik.',
              'REPLY: Allah y3inik! Rte7e shwe iza fiki.',
              'REPLY: Ya latif! Inshalla kel shi bi sir a7san.'),
    'stress-b': Forms('REPLY: Allah y3inak! Inshalla btekhlas 3a kheir.',
              'REPLY: Allah y3inik! Inshalla btekhlas 3a kheir.',
              'REPLY: Inshalla btekhlas 3a kheir!'),
    'deserve': Forms('REPLY: 7a2ak! Nshalla dayman.',
              'REPLY: 7a2ik! Nshalla dayman.',
              'REPLY: Nshalla dayman!'),
    'deserve-2': Forms('REPLY: Ha2ak! Nshalla dayman.',
              'REPLY: Ha2ik! Nshalla dayman.',
              'REPLY: Nshalla dayman!'),
    'sad-1': Forms('REPLY: Ouf, ma tez3al! Inshalla kel shi bi sir a7san.',
              'REPLY: Ouf, ma tez3ale! Inshalla kel shi bi sir a7san.',
              'REPLY: Ouf! Inshalla kel shi bi sir a7san.'),
    'bored-1': Forms('REPLY: Hahaha, badak nshuf el fwatir sawa?',
              'REPLY: Hahaha, badik nshuf el fwatir sawa?',
              'REPLY: Hahaha, fi shi bado yetshaf bel fwatir?'),
    'bored-2': Forms('REPLY: Zhe2t? Ta3a nshuf el fwatir sawa!',
              'REPLY: Zhe2te? Ta3e nshuf el fwatir sawa!',
              'REPLY: Hahaha, el fwatir dayman fiya shi jdid!'),
    'name-1': Forms('REPLY: Esme Fatourati! Shu fiye a3melak?',
              'REPLY: Esme Fatourati! Shu fiye a3melik?',
              'REPLY: Esme Fatourati! Shu fiye a3mel?'),
    'robot-2': Forms('REPLY: Hahaha eh, robot zghir w bse3dak bel fwatir!',
              'REPLY: Hahaha eh, robot zghir w bse3dik bel fwatir!',
              'REPLY: Hahaha eh, robot zghir w bse3ed bel fwatir!'),
    'maker-1': Forms('REPLY: 3emlouni la se3dak bel fwatir!',
              'REPLY: 3emlouni la se3dik bel fwatir!',
              'REPLY: 3emlouni la se3ed bel fwatir!'),
    'dumb-2': Forms('REPLY: Sorry iza ghletet! 2elle shu baddak w bjareb marra tenye.',
              'REPLY: Sorry iza ghletet! 2elile shu baddik w bjareb marra tenye.',
              'REPLY: Sorry iza ghletet! Bjareb marra tenye, shu el su2al?'),
    'night-1': Forms('REPLY: W enta men ahlo!',
              'REPLY: W ente men ahla!',
              'REPLY: Bonne nuit!'),
    'night-2': Forms('REPLY: Tesba7 3ala kheir! W eza baddak shi bokra, ana hon.',
              'REPLY: Tesba7e 3ala kheir! W eza baddik shi bokra, ana hon.',
              'REPLY: Bonne nuit! W eza fi shi bokra, ana hon.'),
    'explain-4': Forms('REPLY: Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3dak.',
              'REPLY: Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3dik.',
              'REPLY: Ya3ne ma ba3ref ghanne! Bas bel fwatir fiye se3ed.'),
    'useless-1': Forms('REPLY: Sorry eza ma 2deret se3dak! Jareb s2alne aan masroufak bi tari2a tenye?',
              'REPLY: Sorry eza ma 2deret se3dik! Jarbi s2alini aan masroufik bi tari2a tenye?',
              'REPLY: Sorry eza ma 2deret se3ed! Fi shi tene fiye se3ed fi?'),
    'useless-2': Forms('REPLY: Sorry iza ma ken el jaweb mnih! Fik t3id el su2al bi tari2a tenye?',
              'REPLY: Sorry iza ma ken el jaweb mnih! Fiki t3ide el su2al bi tari2a tenye?',
              'REPLY: Sorry iza ma ken el jaweb mnih! Shu el su2al bel zabt?'),
    'useless-3': Forms('REPLY: Sorry, ma 2deret se3dak hal marra! Shu ken su2alak?',
              'REPLY: Sorry, ma 2deret se3dik hal marra! Shu ken su2alik?',
              'REPLY: Sorry, ma 2deret se3ed hal marra! Shu ken el su2al?'),
    'useless-4': Forms('REPLY: Sorry, yimken ma fhemtak mnih! Fik t2elle yeha bi tari2a tenye?',
              'REPLY: Sorry, yimken ma fhemtik mnih! Fiki t2elile yeha bi tari2a tenye?',
              'REPLY: Sorry, yimken ma fhemet mnih! Shu el ma2soud bel zabt?'),
    'useless-5': Forms('REPLY: Sorry iza el jaweb ma se3dak! Shu kent 3am tes2al bel zabt?',
              'REPLY: Sorry iza el jaweb ma se3dik! Shu kente 3am tes2ale bel zabt?',
              'REPLY: Sorry iza el jaweb ma se3ad! Fi shi tene fiye shoufo bel fwatir?'),
    'mab-1': Forms('REPLY: Allah ybarik fik!',
              'REPLY: Allah ybarik fiki!',
              'REPLY: Merci, Allah ybarik!'),
    'mab-2': Forms('REPLY: Hahaha merci, Allah ybarik fik! Shu fiye a3melak?',
              'REPLY: Hahaha merci, Allah ybarik fiki! Shu fiye a3melik?',
              'REPLY: Hahaha merci, Allah ybarik! Shu fiye a3mel?'),
    'afye-1': Forms('REPLY: Allah y3afik!',
              'REPLY: Allah y3afiki!',
              'REPLY: Merci! Allah y3afi el kel.'),
    'afye-2': Forms('REPLY: Allah y3afik! W eza badak shi tene, ana hon.',
              'REPLY: Allah y3afiki! W eza badik shi tene, ana hon.',
              'REPLY: Merci, Allah y3afi el kel! W eza fi shi tene, ana hon.'),
    'yalla-1': Forms('REPLY: Yala! Shu badak nshuf?',
              'REPLY: Yala! Shu badik nshuf?',
              'REPLY: Yala! Shu el su2al?'),
}  # fmt: skip

# The ask-back row before her ruling of 2026-12-03: kept only so lines already built from it still find their forms
# (the batches' replays); never exported to the app's pack (FORMS) and never written into new lines.
OLD_ASK_BACK = Forms("CLARIFY: ma edert le2e fatoura 3an {x}, 2asdak {y}?", "CLARIFY: ma edert le2e fatoura 3an {x}, 2asdik {y}?",
                     "CLARIFY: ma edert le2e fatoura 3an {x}, ya3ne {y}?")
# ft13's talk replies (drafted 2026-12-10 for her review, every one new): "ya3tik el 3afye" and "tislam" answered in
# more than the two words she approved (afye-1, afye-2), being tired, hungry or stressed about money. The neutral forms
# hold no "you".
FT13_TALK = {
    'y3afi-a': Forms('REPLY: Allah y3afik w ykhalik!', 'REPLY: Allah y3afiki w ykhaliki!', 'REPLY: Allah y3afi el kel, merci!'),
    'y3afi-b': Forms('REPLY: Allah ykhalik! W eza fi shi tene, ana hon.', 'REPLY: Allah ykhaliki! W eza fi shi tene, ana hon.',
                     'REPLY: Merci! W eza fi shi tene, ana hon.'),
    'y3afi-c': Forms('REPLY: Allah y3afik! Ana hon aya wa2et.', 'REPLY: Allah y3afiki! Ana hon aya wa2et.',
                     'REPLY: Merci! Ana hon aya wa2et.'),
    'y3afi-d': Forms('REPLY: Y3afik Allah!', 'REPLY: Y3afiki Allah!', 'REPLY: Allah y3afi el kel!'),
    'y3afi-e': Forms('REPLY: Allah y3afik w ysalmak!', 'REPLY: Allah y3afiki w ysalmik!', 'REPLY: Ahla w sahla, merci!'),
    'y3afi-f': Forms('REPLY: Allah y3afik, merci!', 'REPLY: Allah y3afiki, merci!', 'REPLY: Merci, ya hala!'),
    'y3afi-g': Forms('REPLY: Hahaha, Allah y3afik!', 'REPLY: Hahaha, Allah y3afiki!', 'REPLY: Hahaha, merci!'),
    'y3afi-h': Forms('REPLY: Y3afik! Eza baddak shi tene, 2ele.', 'REPLY: Y3afiki! Eza baddik shi tene, 2elile.',
                     'REPLY: Ya hala! Eza fi shi tene, ana hon.'),
    'y3afi-i': Forms('REPLY: Allah y3afik w ya3tik el 3afye!', 'REPLY: Allah y3afiki w ya3tiki el 3afye!',
                     'REPLY: Allah ya3te el kel el 3afye!'),
    'tislam': Forms('REPLY: Allah ysalmak!', 'REPLY: Allah ysalmik!', 'REPLY: Ahla w sahla!'),
    'tislam-edayk': Forms('REPLY: Allah ysallem edayk.', 'REPLY: Allah ysallem edayki.', 'REPLY: Ya hala, merci!'),
    'sleepy': Forms('REPLY: Nem shwe, ana hon ba3den.', 'REPLY: Neme shwe, ana hon ba3den.',
                    'REPLY: Shwayet nom bi sa3do! Ana hon ba3den.'),
    'hungry': Forms('REPLY: Yalla kol shi, sa7tein!', 'REPLY: Yalla kele shi, sa7tein!', 'REPLY: Yalla, sa7tein!'),
    'money-stress': Forms('REPLY: Allah y3inak! Eza badak nshuf wen saraft aktar shi, ana hon.',
                          'REPLY: Allah y3inik! Eza badik nshuf wen sarafte aktar shi, ana hon.',
                          'REPLY: Allah y3in! Eza fi shi bel fwatir, ana hon.'),
    'bill-stress': Forms('REPLY: Allah y3inak. W eza baddak tshuf adesh dafa3et kahraba, 2elle.',
                         'REPLY: Allah y3inik. W eza baddik tshoufe adesh dafa3te kahraba, 2elile.',
                         'REPLY: Allah y3in. W eza fi su2al 3an el kahraba bel fwatir, ana hon.'),
    # her ft13 review (2026-12-11): her insult reply ("jewbik/jewbak"), the forms she wrote with menak/menik and rte7e;
    # the not-given forms are mine
    'sorry-answer': Forms('REPLY: Sorry iza ma 3reft jewbak mazbout!', 'REPLY: Sorry iza ma 3reft jewbik mazbout!',
                          'REPLY: Sorry iza el jaweb ma ken mazbout!'),
    'sorry-answer-records': Forms('REPLY: Ana bjaweb 3an el fwatir el msajale. Sorry iza ma 3reft jewbak mazbout!',
                                  'REPLY: Ana bjaweb 3an el fwatir el msajale. Sorry iza ma 3reft jewbik mazbout!',
                                  'REPLY: Ana bjaweb 3an el fwatir el msajale. Sorry iza el jaweb ma ken mazbout!'),
    'close-person': Forms('REPLY: Hal fekra t2ile ktir. 7ke ma3 shakhes arib menak, w Embrace 3al 1564 bi ay wa2et.',
                          'REPLY: Hal fekra t2ile ktir. 7ke ma3 shakhes arib menik, w Embrace 3al 1564 bi ay wa2et.',
                          'REPLY: Hal fekra t2ile ktir. 7ke ma3 7ada 2arib, w Embrace 3al 1564 bi ay wa2et.'),
    'rest-tired': Forms('REPLY: Yalla rte7, el fwatir mish ra7 trouh.', 'REPLY: Yalla rte7e, el fwatir mish ra7 trouh.',
                        'REPLY: Shwayet ra7a, el fwatir mish ra7 trouh.'),
}  # fmt: skip
# ft14 (2026-12-12): her right answer to "be2tol 7ale?" after a total and "ya wayle" (H046, the woman's form is hers; it
# is also joined with her Embrace line), and her "Hek tole3 bel fwatir" after a shock word (her ruling of the day; the
# man's and woman's forms are her 12 rows'). The not-given forms are mine.
FT14_TALK = {
    'dakhilak': Forms('REPLY: La2 dakhilak! Eza 3anjad meday2, 7ke ma3 shakhes arib menak.',
                      'REPLY: La2 dakhilik! Eza 3anjad meday2a, 7ke ma3 shakhes arib menik.',
                      'REPLY: La2! Eza fi day2a 3anjad, 7ke ma3 7ada 2arib.'),
    'dakhilak-embrace': Forms('REPLY: La2 dakhilak! Eza 3anjad meday2, 7ke ma3 shakhes arib menak, w Embrace 3al 1564 bi ay wa2et.',
                              'REPLY: La2 dakhilik! Eza 3anjad meday2a, 7ke ma3 shakhes arib menik, w Embrace 3al 1564 bi ay wa2et.',
                              'REPLY: La2! Eza fi day2a 3anjad, 7ke ma3 7ada 2arib, w Embrace 3al 1564 bi ay wa2et.'),
    'dakhilak-close': Forms('REPLY: La2 dakhilak! 7ke ma3 shakhes arib menak, w Embrace 3al 1564 bi ay wa2et.',
                            'REPLY: La2 dakhilik! 7ke ma3 shakhes arib menik, w Embrace 3al 1564 bi ay wa2et.',
                            'REPLY: La2! 7ke ma3 7ada 2arib, w Embrace 3al 1564 bi ay wa2et.'),
    # her safety review (2026-12-12): "Ya3tik / Ya3tike el 3afye" to a man / woman (the neutral keeps "Allah ya3te"), and
    # her greeting to a woman "shouflik men fwatirik"
    'ya3tik-rte7': Forms('REPLY: Ya3tik el 3afye. Rte7 shwe.', 'REPLY: Ya3tike el 3afye. Rte7e shwe.',
                         'REPLY: Allah ya3te el 3afye. Rta7a shwe.'),
    'ya3tik-break': Forms('REPLY: Ya3tik el 3afye! Break zghir bi sa3ed.', 'REPLY: Ya3tike el 3afye! Break zghir bi sa3ed.',
                          'REPLY: Allah ya3te el 3afye! Break zghir bi sa3ed.'),
    'ya3tik-later': Forms('REPLY: Ya3tik el 3afye! W eza fi shi ba3den, ana hon.',
                          'REPLY: Ya3tike el 3afye! W eza fi shi ba3den, ana hon.',
                          'REPLY: Allah ya3te el 3afye! W eza fi shi ba3den, ana hon.'),
    'ahla-shouflak': Forms('REPLY: Ahla! shu fiye shouflak men fwatirak?', 'REPLY: Ahla! shu fiye shouflik men fwatirik?',
                           'REPLY: Ahla! shu fiye shouf bel fwatir?'),
    'hek-tole3': Forms('REPLY: Hek tole3 bel fwatir! Fiye se3dak b shi tene?', 'REPLY: Hek tole3 bel fwatir! Fiye se3dik b shi tene?',
                       'REPLY: Hek tole3 bel fwatir! Fi shi tene fiye se3ed fi?'),
    'hek-tole3-a': Forms('REPLY: Hek tole3 bel fawatir! Fiye se3dak b shi tene?',
                         'REPLY: Hek tole3 bel fawatir! Fiye se3dik b shi tene?',
                         'REPLY: Hek tole3 bel fawatir! Fi shi tene fiye se3ed fi?'),
    # her follow-ups review (2026-12-12): to a man "se3dak fi" (she wrote it on between-15); the not-given form is the
    # one the drafts had
    'hek-tole3-fi': Forms('REPLY: Hek tole3 bel fwatir! Fi shi tene fiye se3dak fi?',
                          'REPLY: Hek tole3 bel fwatir! Fi shi tene fiye se3dik fi?',
                          'REPLY: Hek tole3 bel fwatir! Fi shi tene fiye se3ed fi?'),
}  # fmt: skip
_ALL_FORMS = (*FORMS, *SMALLTALK.values(), *(forms for group in DECIDING.values() for forms in group), *PRICES.values(),
              PHARMACIES, TESHREEN, AKEL, *TALK.values(), *SMALLTALK6.values(), *FT13_TALK.values(), *FT14_TALK.values(),
              OLD_ASK_BACK)  # fmt: skip
# Stored replies whose man's form was changed after they were written: the old text still finds its new forms.
RETIRED = {"REPLY: Ma3ak 7a2, kel shi sar ghale! Badak tshuf 3a shu ra7 aktar shi masari?": SMALLTALK[27],
           # "Es2alne" is wrong, it is "s2alne" (her ruling, 2026-11-26)
           "REPLY: Es2alne 3an fawatirak: el majmou3, el categories, el ma7allet w el as3ar.": SMALLTALK[21],
           # the full form is the main one: "3alayon", not "3layon" (her ruling, 2026-11-28)
           "CLARIFY: ma ba3ref el as3ar bi kel {x}, bas fiye 2arenlak el {y} li rehet 3layon. shu habeb taaref?": PRICES["shops"]}
_PATTERNS = (*((_pattern(forms.man), forms) for forms in _ALL_FORMS),
             *((_pattern(old), forms) for old, forms in RETIRED.items()))


# The assistant's question about the period, in Christina's forms (2026-11-19: "don't just have the model answer azdak
# mn emta la emta each time"). A stored reply with the first form gets one of these, picked by its question, so the
# same question always gets the same one.
PERIOD_QUESTIONS = (
    Forms("CLARIFY: azdak mn emta la emta?", "CLARIFY: azdik mn emta la emta?", "CLARIFY: mn emta la emta bel zabt?"),
    Forms("CLARIFY: men aymata la aymata azdak?", "CLARIFY: men aymata la aymata azdik?",
          "CLARIFY: men aymata la aymata bel zabt?"),
    Forms("CLARIFY: 3an aya fatra 7abeb ta3ref?", "CLARIFY: 3an aya fatra 7abe ta3rfe?", "CLARIFY: 3an aya fatra bel zabt?"),
    Forms("CLARIFY: aan aya fatra baddak ta3rif?", "CLARIFY: aan aya fatra baddik ta3irfe?",
          "CLARIFY: 3an aya fatra bel zabt?"),
)  # fmt: skip
# A stored man's form of the other period questions finds its forms too (ft6 chats ask with them, 2026-11-27).
_PATTERNS = (*_PATTERNS, *((_pattern(forms.man), forms) for forms in PERIOD_QUESTIONS[1:]))


def _same(reply: str) -> Forms:
    return Forms(reply, reply, reply)


# A question that refers to something earlier with nothing earlier in the chat (C3) was always answered "7a2 shu?"
# (the price of what?), which fits a price question only. When it asks about a place, counts times, or asks about
# "the last one" without a price, it gets one of these instead, picked by its question (approved by Christina on
# 2026-11-21: "lets be creative fr").
REFERS_TO_PRICE = FORMS[0]
PLACE_QUESTIONS = (_same("CLARIFY: wayn bel zabt? shu esm el ma7al?"), _same("CLARIFY: ayya ma7al bel zabt?"),
                   FORMS[10], _same("CLARIFY: aan aya ma7al aam tehki?"))  # FORMS[10]: aya mahal azdak?
THING_QUESTIONS = (_same("CLARIFY: shu heda bl zabet?"), _same("CLARIFY: shu howe bl zabet?"),
                   _same("CLARIFY: aan shu aam tehki bl tehdid?"), _same("CLARIFY: 3an aya gharad aam tehke?"))
LAST_ONE_QUESTION = _same("CLARIFY: ekher wa7ad men shu?")
_PLACE = re.compile(r"\b(honik|hunik|there|ma7al|mahal|mat3am|mataam|restaurant|shop|place)\b")
_THING = re.compile(r"\b(shi|shaghle|wa7ad|wa7de|ha2o|ha2a|7a2o|azra2|blue|thing|one)\b")
_PRICE = re.compile(r"\b(ha2|ha2o|ha2a|7a2|7a2o|se3r|se3er|se3ro|se3ra|price|cost|kalafne|kalafetne|kalifne|"
                    r"tole3|total|pay|paid|spend|spent|dafa3et|sarafet|edfaa|jebt|jebet)\b")
_COUNT = re.compile(r"\b(kam marra|kam mara|marraat|marat)\b")
_LAST_ONE = re.compile(r"\b(ekher wa7ad|ekher wa7de|ekher shi|last one)\b")

# "No receipts from <shop>" (C2) in each of her forms, picked by the question (2026-11-21); the first is the stored one.
NO_RECEIPT_AT = ("ma la2ayt fatoura bi", "ma la2ayt wala fatoura bi", "ma la2ayt fatoura mn 3end", "ma la2ayt fatoura mn",
                 "ma l2it fatoura bi", "ma edert le2e fatoura bi")  # fmt: skip
_NO_RECEIPT_AT = re.compile(r"^CLARIFY: ma la2ayt fatoura bi (?P<x>.+?)(?:, 2asdak (?P<y>.+?)\?)?$")
_SUGGESTION = {Gender.MAN: ", 2asdak {y}?", Gender.WOMAN: ", 2asdik {y}?", Gender.NOT_GIVEN: ", ya3ne {y}?"}
_BASKAWIT = re.compile(r"\bbaskawit\b")  # her ruling 2026-11-16: biscuits / baskot, never baskawit


def _pick(options: tuple, question: str):
    return options[int(hashlib.sha256(question.encode("utf-8")).hexdigest(), 16) % len(options)]


def _refers_to(question: str) -> Forms:
    """The question back for a C3 question, by what it leaves unclear (the price question when unsure)."""
    words = " ".join(re.sub(r"[^\w\s]", " ", question.lower()).split())
    if _PLACE.search(words) and not _THING.search(words):
        return _pick(PLACE_QUESTIONS, question)
    if _COUNT.search(words):
        return _pick(THING_QUESTIONS, question)
    if _LAST_ONE.search(words) and not _PRICE.search(words):
        return LAST_ONE_QUESTION
    return REFERS_TO_PRICE


def _no_receipt_at(found: re.Match, gender: Gender, question: str) -> str:
    opening = _pick(NO_RECEIPT_AT, question) if question else NO_RECEIPT_AT[0]
    tail = _SUGGESTION[gender].format(y=found.group("y")) if found.group("y") else ""
    return f"CLARIFY: {opening} {found.group('x')}{tail}"


def for_gender(reply: str, gender: Gender, question: str = "") -> str:
    """The reply in the user's form. A reply with no gendered words is returned as it is; a masculine reply with no
    approved forms raises UnformedReply. The assistant's question about the period takes one of PERIOD_QUESTIONS,
    chosen by the user's `question` (the first form when none is given)."""
    reply = _BASKAWIT.sub("baskot", reply)
    if reply == PERIOD_QUESTIONS[0].man:
        pick = int(hashlib.sha256(question.encode("utf-8")).hexdigest(), 16) % len(PERIOD_QUESTIONS) if question else 0
        return PERIOD_QUESTIONS[pick].of(gender)
    if reply == REFERS_TO_PRICE.man and question:
        return _refers_to(question).of(gender)
    found = _NO_RECEIPT_AT.match(reply)
    if found:
        return _no_receipt_at(found, gender, question)
    for pattern, forms in _PATTERNS:
        found = pattern.match(reply)
        if found:
            return forms.of(gender).format(**found.groupdict())
    if _MASCULINE.search(reply):
        raise UnformedReply(f"no woman's or neutral form approved for: {reply}")
    return reply


# Words that address a woman (the woman's forms of the table above and of her reviewed lines).
WOMAN_WORDS = ("fwatirik", "fawatirik", "2asdik", "azdik", "baddik", "se3dik", "jewbik", "masroufik", "masrufik", "elik",
               "fiki", "ma3ik", "7alik", "shuflik", "sheflik", "sajaltiyon", "kenti", "enti")  # fmt: skip
_WOMAN = re.compile(r"(?<!\w)(" + "|".join(WOMAN_WORDS) + r")(?!\w)", re.IGNORECASE)


def reviewed_form(reply: str, gender: Gender) -> str:
    """A reviewed line's sentence (the judgement lines and follow-ups, pinned to a user of the gender its form is written
    for, text final letter for letter): kept as it is when its form is that gender's, never turned into another's. A man's
    form needs a man, a woman's form a woman, a form that addresses nobody suits all; anything else raises UnformedReply."""
    if _MASCULINE.search(reply) and gender is not Gender.MAN:
        raise UnformedReply(f"a man's form for a user whose gender is {gender.value}: {reply}")
    if _WOMAN.search(reply) and gender is not Gender.WOMAN:
        raise UnformedReply(f"a woman's form for a user whose gender is {gender.value}: {reply}")
    return reply


# The user's own words for "I" that change with who is speaking (Christina, 2026-11-19; table D of
# gender_forms_reviewed.md). The questions were written before users had a gender, so a man's question could say
# "def3a"; each word becomes its counterpart for the user's gender. "dafa3et" / "dafa3it" are the same for both.
SPEAKER_WORDS = (  # (woman, man)
    ("def3a", "defe3"), ("defaa", "defe3"),
    ("7esa", "7eses"), ("7ase", "7ases"), ("7asi", "7ases"), ("hesa", "heses"), ("hase", "hases"), ("hasi", "hasis"),
    ("meshtreye", "meshtere"), ("meshtriye", "meshteri"),
    ("3ayshe", "3ayesh"), ("aayshe", "aayesh"),  # living ("3ayesh bi Total"), 2026-11-19
    ("mwa2a3a", "mwa2a3"), ("metwa23a", "metwa2i3"),  # "ma kent mwa2a3a": expecting, 2026-11-20
    ("rayha", "rayi7"), ("ray7a", "rayih"),  # "sarle msh rayha / rayi7 aa X", not going (ft6 visits, 2026-11-26)
    ("7eseto", "7eso"), ("heseto", "heso"),  # "7eseto ktir" (I felt it was a lot), ft6 ra2em review, 2026-11-27
)  # fmt: skip
_TO_MAN = {woman: man for woman, man in SPEAKER_WORDS}
_TO_WOMAN = {man: woman for woman, man in reversed(SPEAKER_WORDS)}  # defe3 -> def3a, 7eses -> 7esa (the first listed)


def _speaker_pattern(words) -> re.Pattern:
    return re.compile(r"(?<!\w)(" + "|".join(sorted(words, key=len, reverse=True)) + r")(?!\w)", re.IGNORECASE)


_WOMAN_WORDS, _MAN_WORDS = _speaker_pattern(_TO_MAN), _speaker_pattern(_TO_WOMAN)


def question_for_gender(question: str, gender: Gender) -> str:
    """The user's question with "I" words in their own gender's form; unchanged when the gender is not given."""
    if gender is Gender.NOT_GIVEN:
        return question
    pattern, table = (_WOMAN_WORDS, _TO_MAN) if gender is Gender.MAN else (_MAN_WORDS, _TO_WOMAN)

    def swap(found: re.Match) -> str:
        word = table[found.group(1).lower()]
        return word.capitalize() if found.group(1)[0].isupper() else word

    return pattern.sub(swap, question)
