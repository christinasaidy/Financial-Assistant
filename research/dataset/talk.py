"""Batch 5: money talk with no question (A) and detours in a chat (B), from Christina's own lines.

    python -m research.dataset.talk --plan     # -> raw/batch5/talk/plan.json (the chats to write)
    python -m research.dataset.talk --review   # the WRITER's lines -> raw/batch5/talk_review.md and talk_sample30.md

Her file raw/batch5/talk_and_detours.md (2026-11-24): Step 1's 13 rules approved as written (left blank), Step 2 her
lines and replies. Her lines come first, word for word (a slash gives each of its forms its own line, an X is one of
the user's own things); then the WRITER's lines in her style, other items, shops and times, mixed and English. Her
swear-word placeholder line is left out.

A, talk with no question, gets a short REPLY: no query, no number (her rules 1-7). Situations 1-4 and 6-10 (her 5 is
folded into 1), and "3abele <thing>" alone (a craving, her form of 2026-11-24). Situation 9 ("3am bemzah") is a chat:
the user's vow first, then the joke.
B, detours in a chat, each a chat with history (her rules 8-11): 12 a reaction to an answer (a REPLY); 13 back to
asking after a chat turn, which follows on from the last real question, not the chatter; 14 "never mind" after a
question back (a REPLY, no query); 15 "never mind" with a new question (the new question's SQL); 16 changing one's mind
after an answer (a REPLY).
Questions get SQL (her rule 5): 11 ("leh msh mfadil ma3i masare ..."), two of her 12 lines, "aabele 2a3ref ..." (I want
to know), a craving with a question ("3abele gateaux, mn wen jebton ekher mara?"), 13's follow-ups and 15's new
questions. Each SQL turn carries a slot (what it asks: its kind, item, shop, category, period); the BUILDER writes the
SQL from it, then prepares and replays. A reply's man form is what the examples hold (the mix gives each user theirs);
its forms move into genders.py once she has picked them.
"""

import argparse
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

from app.domain.assistant.prompt import Gender

from research.dataset import batch5, build, chat_gaps, periods
from research.dataset.answers_build import MAN_ONLY, REJECTED, WOMAN_ONLY
from research.dataset.checks import _ARABIC, _NUMBER
from research.dataset.genders import AKEL, FORMS, MASCULINE_WORDS, SMALLTALK, Forms
from research.dataset.users import gender_of

RAW_DIR = build.RAW_DIR / "batch5" / "talk"
HER_FILE = build.RAW_DIR / "batch5" / "talk_and_detours.md"
PLAN_FILE = RAW_DIR / "plan.json"
VERSIONS_FILE = RAW_DIR / "versions.json"  # the WRITER's lines
REVIEWED = RAW_DIR / "reviewed.json"  # her reviewed lines
REVIEW_FILE = build.RAW_DIR / "batch5" / "talk_review.md"
SAMPLE_FILE = build.RAW_DIR / "batch5" / "talk_sample30.md"
SEED = "fyp-dataset/batch5-talk"
LANGUAGES = ("arabizi", "mixed", "english")


class TalkError(ValueError):
    """A plan, line or reply that does not match what was approved, or fails a check."""


@dataclass(frozen=True)
class Reply:
    """One reply: its three forms (genders.Forms), its English, the situations it answers, and whose it is."""

    forms: Forms
    english: str
    situations: tuple[str, ...]
    hers: bool  # her wording ("" note: what the WRITER added, e.g. the not-given form)
    note: str = ""
    approved: tuple[str, ...] = ()  # the forms of a WRITER's reply she approved (on APPROVED_ON): man, woman, not_given


def _same(text: str) -> Forms:
    return Forms(text, text, text)


_W = "the not-given form is the WRITER's (no 'you', as the approved ones)"
APPROVED_ON = "2026-11-24"
# Her offer to show where the money went (her review, 2026-11-24: "3a shu / wen ra7 aktar shi" is wrong in a reply).
# With no gender given there is no offer.
OFFER = Forms("Badak farjik 3a shu sarafet aktar shi?", "Badik farjike aa shu sarafti aktar shi?", "")
# Replies held until she rules on them: no line may use them.
HELD: dict[str, str] = {}  # none: she rewrote "sa7tein mn abel" (crave-1) herself
REPLIES: dict[str, Reply] = {
    # 1: complaining. Hers (her "ma3ak ha2 / maak hae" spelled 7a2, as her approved replies), then the WRITER's drafts.
    "pricey": Reply(Forms("REPLY: Ktir fi ghala, ma3ak 7a2!", "REPLY: Ktir fi ghala, ma3ik 7a2!",
                          "REPLY: Ktir fi ghala, wallah!"),
                    "REPLY: You're right, everything is so expensive.", ("1",), True, _W),
    "spent-too-much": Reply(Forms("REPLY: Ma3ley! Btsir ma3 ahla el aalam, ntebeh la ghair mara.",
                                  "REPLY: Ma3ley! Btsir ma3 ahla el aalam, ntebhe la ghair mara.",
                                  "REPLY: Ma3ley! Btsir ma3 ahla el aalam."),
                            "REPLY: Don't worry, it happens to the best of us. Just be careful next time.", ("1",), True, _W),
    "casual-1": Reply(Forms("REPLY: Wallah ma3ak 7a2, el wad3 ktir bu ta3ib! Eza baddak shuf adde sarafet, 2elle.",
                            "REPLY: Wallah ma3ik 7a2, el wad3 ktir met3ib! Eza baddik shuf adde sarafte, 2elile.",
                            "REPLY: Wallah el wad3 ktir b ta3ib! W eza fi shi bel fwatir, ana hon."),  # her edits
                      "REPLY: Honestly, things are tough! If you want me to check how much you spent, just say.", ("1",),
                      False),
    "casual-2": Reply(Forms("REPLY: Ouf, ajedak! " + OFFER.man, "REPLY: Ouf, ajedik! " + OFFER.woman, "REPLY: Ouf, ma3ley!"),
                      "REPLY: Ugh, I feel you! Want me to show you what you spent the most on?", ("1", "4"), False,
                      "with her offer (her review, 2026-11-24)", approved=("man", "woman", "not_given")),
    "casual-3": Reply(Forms("REPLY: Hahaha, mesh enta wa7dak! Badak nshuf sawa adde sarafet?",
                            "REPLY: Hahaha, mesh ente wa7dik! Badik nshuf sawa adde sarafte?",
                            "REPLY: Hahaha, kelna hek!"),  # no gender: no offer (her review, 2026-11-24)
                      "REPLY: Haha, you're not the only one! Want to look at how much you spent together?", ("1",), False,
                      approved=("not_given",)),
    # 2: venting, "don't check": no offer to check (her rule 2).
    "vent": Reply(Forms("REPLY: Eh akid, shu ze3jak?", "REPLY: Eh akid, shu ze3jik?", "REPLY: Eh akid, shu sayer?"),
                  "REPLY: Of course, what's bothering you?", ("2",), True, _W),
    # 3: salary in.
    "salary": Reply(_same("REPLY: Mabruk!"), "REPLY: Congrats!", ("3",), True),
    "salary-offer": Reply(Forms("REPLY: Mabruk! W eza baddak tshuf adde sarafet hal shaher, 2elle.",
                                "REPLY: Mabruk! W eza baddik tshoufe adde sarafte hal shaher, 2elile.",
                                "REPLY: Mabruk! W eza fi shi bel fwatir, ana hon."),
                          "REPLY: Congrats! If you want to see how much you've spent this month, just ask.", ("3",),
                          False, "her 'Mabruk!' with rule 2's offer to check"),
    # 4: salary gone ("sarafit": her spelling of the woman's "you spent" here).
    "salary-gone": Reply(Forms("REPLY: Ouf say2a! badak sheflak 3a shu sarafet aktar shi?",
                               "REPLY: Ouf say2a! badik sheflik 3a shu sarafit aktar shi?",
                               "REPLY: Ouf say2a!"),  # no gender: no offer (her review, 2026-11-24)
                         "REPLY: Oh no! Want me to check what you spent the most on?", ("4",), True, _W),
    # 6, 7, 8, 9: hers.
    "news": Reply(_same("REPLY: Oufff, msh mnih hek."), "REPLY: Oof, that's not great.", ("6",), True),
    "proud": Reply(_same("REPLY: Khay, Mabruk!"), "REPLY: Nice, congrats!", ("7",), True),
    "regret": Reply(Forms("REPLY: Ouf! Yala maaley, ntebeh tene mara.", "REPLY: Ouf! Yala maaley, ntebhe tene mara.",
                          "REPLY: Ouf! Yala maaley, btsir."),
                    "REPLY: Oh well, never mind. Be careful next time.", ("8",), True, _W),
    "vow": Reply(Forms("REPLY: Hahaha, mnshuf!", "REPLY: Hahaha, mnshuf!", "REPLY: Hahaha, menshuf!"),
                 "REPLY: Haha, we'll see!", ("9",), False,
                 "the reply to the vow before the joke"),
    "vow-2": Reply(Forms("REPLY: Bravo! Eza baddak, bshuflak adey sarafet.", "REPLY: Bravo! Eza badik, bshuflik adde sarafte.",
                         "REPLY: Bravo! W eza fi shi bel fwatir, ana hon."),
                   "REPLY: Good for you! If you want, I can check how much you spent.", ("9",), False,
                   "the reply to the vow before the joke"),
    "joking": Reply(_same("REPLY: Hahahaha, Deal!"), "REPLY: Hahaha, deal!", ("9",), True),
    # 10: life news. Her "idk depends saraha": the WRITER's drafts, one per kind of news, and table F #39 (approved).
    "life-wish": Reply(Forms("REPLY: Allah ma3ak! W eza baddak shi bel fawatir, ana hon.",
                             "REPLY: Allah ma3ik! W eza baddik shi bel fawatir, ana hon.",
                             "REPLY: Bel tawfi2! W eza fi shi bel fwatir, ana hon."),
                       "REPLY: Good luck! And if you need anything about your receipts, I'm here.", ("10",), False,
                       "exam, uni, an appointment"),
    "life-good": Reply(Forms("REPLY: Yiii ktir 7elo! Nshalla tenbeset.", "REPLY: Yiii ktir 7elo! Nshalla tenbesete.",
                             "REPLY: Yiii ktir 7elo, enjoy!"),
                       "REPLY: Aww, that's lovely! Have fun!", ("10",), False, "a date, a night out, a new dress"),
    "life-wedding": Reply(Forms("REPLY: Mabruk, 3a2belak!", "REPLY: Mabruk, 3a2belik!", "REPLY: Mabruk, 3a2bel el kel!"),
                          "REPLY: Congrats to the whole family!", ("10",), False, "someone got married"),
    "life-food": Reply(_same("REPLY: Sa7tein!"), "REPLY: Enjoy your meal!", ("10",), False, "cooked something"),
    "life-tired": Reply(Forms("REPLY: Ya3tik el 3afye! Rte7 shwe.", "REPLY: Ya3tike el 3afye! Rte7e shwe.",
                              "REPLY: Allah ya3te el 3afye"),  # her ruling, 2026-11-24
                        "REPLY: That sounds tiring! Get some rest.", ("10",), False, "a long day"),
    "life-trip": Reply(Forms("REPLY: Tru7 w terja3 bel salame!", "REPLY: Tru7e w terja3e bel salame!",
                             "REPLY: Bel salame, raw7a w raj3a!"),
                       "REPLY: Have a safe trip!", ("10",), False, "a trip"),
    "life-idle": Reply(Forms("REPLY: Hahaha ok! W eza baddak shi bel fawatir, ana hon.",
                             "REPLY: Hahaha ok! W eza baddik shi bel fawatir, ana hon.",
                             "REPLY: Hahaha ok! W eza fi shi bel fwatir, ana hon."),
                       "REPLY: Haha, okay! If you need anything about your receipts, I'm here.", ("10",), False,
                       "TV, bored, stopped the gym"),
    "life-sick": Reply(Forms("REPLY: Salemtak! Inshalla ma fi shi kbir. W eza baddak shi, ana hon",
                             "REPLY: Salemtik! Inshalla ma fi shi kbir. W eza baddik shi, ana hon", SMALLTALK[39].not_given),
                       "REPLY: Feel better! I hope it's nothing serious. I'm here if you need anything.",
                       ("10",), True, "table F #39 (approved 2026-11-20), with her Salemtak / Salemtik (2026-11-24)"),
    "advice-smoke": Reply(Forms("REPLY: Ma fiye se3dak bi hayda shi, ana bas bel fawatir. Bas fiye shuflak adde sarafet 3al "
                                "dekhan, yimken tse3dak!",
                                "REPLY: Ma fiye se3dik bi hayda shi, ana bas bel fawatir. Bas fiye shuflik adde sarafte 3al "
                                "dekhan, yimken tse3dik!",  # her "shj": "shi"
                                "REPLY: Hayda ma fiye se3ed fi, ana bas bel fawatir."),  # no gender: no offer
                          "REPLY: I can't help with that, I only do receipts. But I can show you how much you've spent on "
                          "cigarettes, it might help!", ("10",), False, "advice outside receipts: quitting smoking",
                          approved=("not_given",)),
    "advice-outfit": Reply(Forms("REPLY: Hahaha ma fiye se3dak bel lebes, ana bas bel fawatir! Bas nshalla tenbeset.",
                                 "REPLY: Hahaha ma fiye se3dik bel lebs, ana bas bel fawatir! Bas nshalla tenbesete.",
                                 "REPLY: Hahaha ma fiye se3ed bel lebs, ana bas bel fawatir! Bas enjoy!"),
                           "REPLY: Haha, I can't help with outfits, I only do receipts! Have fun tonight.", ("10",), False,
                           "advice outside receipts: what to wear"),
    # "3abele <thing>" alone: a craving (her form of 2026-11-24).
    "crave-1": Reply(Forms("REPLY: Hahaha, sa7tein salaf!", "REPLY: Hahaha sahtein salaf!", "REPLY: Hahaha, sahtein!"),
                     "REPLY: Haha, enjoy it in advance!", ("3abele-talk",), False, "her edit of \"sa7tein mn abel\""),
    "crave-2": Reply(Forms("REPLY: Yammm! W eza badak ta3ref mn wen jebto ekher mara, 2elle.",
                           "REPLY: Yammm! W eza badik ta3rfe mn wen jebte ekher mara, 2elile.",
                           "REPLY: Yammm!"),  # no gender: no offer (her review, 2026-11-24)
                     "REPLY: Yum! If you want to know where you got it last time, just ask.", ("3abele-talk",), False,
                     approved=("not_given",)),
    # her "Ghanej/Dale3 7alak", "Ghanke/Dal3e 7alik": each form its own reply
    "crave-3": Reply(Forms("REPLY: Hahaha, 7a2ak! Ghanej 7alak shwe.", "REPLY: Hahaha, 7a2ik! Ghanke 7alik shwe.",
                           "REPLY: Hahaha, go for it!"),
                     "REPLY: Haha, you deserve it! Treat yourself a little.", ("3abele-talk",), False),
    "crave-4": Reply(Forms("REPLY: Hahaha, 7a2ak! Dale3 7alak shwe.", "REPLY: Hahaha, 7a2ik! Dal3e 7alik shwe.",
                           "REPLY: Hahaha, go for it!"),
                     "REPLY: Haha, you deserve it! Treat yourself a little.", ("3abele-talk",), False),
    # 12 (and 13's chatter): reactions to an answer. Table F #25 and #26 (approved for "surprise"), then drafts.
    "react-walla": Reply(SMALLTALK[25], "REPLY: Yeah, really! Anything else?", ("12-react", "13"), True,
                         "table F #25, approved 2026-11-20 (surprise)"),
    "react-receipts": Reply(SMALLTALK[26], "REPLY: That's what the receipts say! Anything else I can help with?",
                            ("12-react", "13"), True, "table F #26, approved 2026-11-20 (surprise)"),
    # Her reply to a reaction after a total (her review, 2026-11-24): alone, no offer.
    "react-annoyed": Reply(Forms("REPLY: Eh, ktir!", "REPLY: Eh, ktir!", "REPLY: Eh, ktir!"), "REPLY: Yeah, it's a lot!",
                           ("12-react", "13"), True, "her review, 2026-11-24"),
    "react-pricey": Reply(_same("REPLY: Eh, ktir ghale!"), "REPLY: Yeah, it's expensive!", ("12-react", "13"), True,
                          "her review, 2026-11-24: after a price only, never after a total"),
    "react-happy": Reply(Forms("REPLY: Bravo! Fiye se3dak b shi tene?", "REPLY: Bravo! Fiye se3dik b shi tene?",
                               "REPLY: Bravo! Fi shi tene fiye se3ed fi?"),
                         "REPLY: Nice! Anything else I can help with?", ("12-react", "13"), False),
    # "btetzakar ...?" about something not in the chat: her reply (2026-11-24). Said earlier in the chat: the WRITER's.
    "memory": Reply(Forms("REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflak fawatirak.",
                          "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye shuflik bel fawatirik.",
                          "REPLY: Sorry, ma betzakkar el chats el adime. Bas fiye fettesh bel fawatir."),
                    "REPLY: Sorry, I don't remember older chats. But I can look through your receipts.", ("memory",), True,
                    "her forms, 2026-11-24"),
    "memory-said": Reply(Forms("REPLY: Eh akid, 2elteli mn shwe!", "REPLY: Eh akid, 2eltile mn shwe!",
                               "REPLY: Eh akid, hkina abel shwey!"),
                         "REPLY: Yes, you told me a moment ago!", ("memory-said",), True,
                         "her forms, 2026-11-24 (not \"7kitle\")"),
    # "Ana khabaset bel masrouf ...", "3am khabis ktir bl akel": hers (2026-11-24)
    "khabas-spent": Reply(Forms("REPLY: Ma3ley! " + OFFER.man, "REPLY: Ma3ley! " + OFFER.woman, "REPLY: Ma3ley!"),
                          "REPLY: Don't worry! Want me to show you what you spent the most on?", ("khabes-spent",), True,
                          "her forms, 2026-11-24"),
    "khabas-akel": Reply(Forms("REPLY: Ma3ley! Badak sheflak adde sarafet 3al akel?",
                               "REPLY: Ma3ley! Badik sheflik adde sarafit 3al akel?", "REPLY: Ma3ley!"),
                         "REPLY: Don't worry! Want me to check how much you spent on food?",
                         ("khabes-akel", "khabes-akel-eh"), True, "her forms, 2026-11-24"),
    # 14: never mind after a question back: hers. 16 takes "Meshe!" too.
    "deal": Reply(_same("REPLY: Deal!"), "REPLY: Deal!", ("14",), True),
    "meshe": Reply(_same("REPLY: Meshe!"), "REPLY: Okay!", ("14", "16"), True),
    # 16: changing one's mind after an answer: the WRITER's drafts.
    # her "mshkle/mashak" (woman), "meshkle/mashak" (not given): each form its own reply
    "mind-1": Reply(Forms("REPLY: Meshe, ma fi mshkle! Eza baddak shi ba3den, ana hon.",
                          "REPLY: Meshe, ma fi mshkle! Eza baddik shi ba3den, ana hon.",
                          "REPLY: Meshe, ma fi meshkle! Eza fi shi ba3den, ana hon."),
                    "REPLY: Okay, no problem! I'm here if you need anything later.", ("16",), False),
    "mind-3": Reply(Forms("REPLY: Meshe, mashak! Eza baddak shi ba3den, ana hon.",
                          "REPLY: Meshe, mashak! Eza baddik shi ba3den, ana hon.",
                          "REPLY: Meshe, mashak! Eza fi shi ba3den, ana hon."),
                    "REPLY: Okay, no problem! I'm here if you need anything later.", ("16",), False,
                    "her \"mashak\"; the man's form is the WRITER's", approved=("woman", "not_given")),
    "mind-2": Reply(Forms("REPLY: Ok khalas! Aya wa2t baddak, ana hon.", "REPLY: Ok khalas! Aya wa2t baddik, ana hon.",
                          "REPLY: Ok khalas! Aya wa2t, ana hon."),
                    "REPLY: Okay, sure! I'm here anytime.", ("16",), False),
}  # fmt: skip
# Her review of the table is done (2026-11-24): silence means approved, and her edits are in. mind-3's man's form is
# the WRITER's (she gave "mashak" for a woman and with no gender).
UNREVIEWED: tuple[str, ...] = ()  # none: mind-3's man's form approved, memory-said in her forms (2026-11-24)
REPLIES = {k: r if r.hers or k in UNREVIEWED else replace(r, approved=("man", "woman", "not_given"))
           for k, r in REPLIES.items()}  # fmt: skip

# What each situation is (for her review), and its jobs per split. A situation's new turns are "reply", "sql" or
# "clarify"; B's chats start with one of her approved stored lines.
TITLES = {
    "1": "1. Complaining: spent a lot, or everything is expensive (her 5 folded in)",
    "2": "2. Venting, and 'don't check anything'",
    "3": "3. The salary came in",
    "4": "4. The salary is gone before the end of the month",
    "6": "6. Someone else spent a lot, told as news",
    "7": "7. Proud: saved money, didn't eat out",
    "8": "8. Regretting something bought",
    "9": "9. 'I was joking', after a vow",
    "10": "10. Life news with no money in it",
    "3abele-talk": "3abele <thing> alone: a craving",
    "11": "11. Venting that is really a question (SQL)",
    "3abele-q": "aabele 2a3ref ...: I want to know (SQL)",
    "3abele-ask": "3abele <thing> with a question (SQL)",
    "12-react": "12. A reaction to an answer",
    "12-ask": "12. A 'reaction' that is really a question (SQL, her rule 5)",
    "13-prev-month": "13. Back to asking after chatter: 'w el shaher li ablo?' (SQL)",
    "13-this-month": "13. Back to asking after chatter: 'w hal shaher?' (SQL)",
    "13-category": "13. Back to asking after chatter: 'w 3al shopping adde?' (SQL)",
    "13-akel": "13. Back to asking after chatter: 'w 3al akel adde?' (ask which)",
    "13-time-before": "13. Back to asking after chatter: 'w el mara yali abla?' (SQL)",
    "14": "14. Never mind, after a question back",
    "15": "15. Never mind, and a new question (SQL)",
    "16": "16. Changing one's mind after an answer",
    "top-month": "Which month I spent the most in (SQL)",
    "top-day": "Which day I spent the most on (SQL)",
    "top-category": "What most of my money went on (SQL)",
    "memory": "btetzakar ...? about something never said in the chat",
    "memory-said": "btetzakar ...? about something said earlier in the chat",
    "memory-sql": "btetzakar with a receipts question (SQL)",
    "can-total": "Bte2dar t2elle adey saraft ...? (SQL: the total)",
    "can-receipts": "Be2dar shouf fawatir ...? (SQL: the receipts)",
    "can-per-month": "Bte2dar tfarjine kel shaher la7alo? after an answer over months (SQL)",
    "can-per-month-alone": "Bte2dar tfarjine kel shaher la7alo? alone (ask which months)",
    "can-year-ago": "adir tshefli shu sarafet mn sene? (SQL: this month a year ago)",
    "can-explain": "Bte2dar teshra7le hal ra2em? after a total (SQL: by category)",
    "can-explain-alone": "Bte2dar teshra7le hal ra2em? alone (ask which number)",
    "can-find": "Ma 3am 2e2dar la2e el fatoura (ask which receipt)",
    "can-find-date": "adir tle2e el fatoura eza ma betzakkar el tari5? (ask what they remember)",
    "can-compare": "Bade e2dar 2aren masroufe men shaher la shaher (ask which months)",
    "simpler": "Explain it simpler, after an answer (ask what exactly, as the stored ma fhemet lines)",
    "khabes-month": "3am tkhabes, I said this month: after an answer for last month (SQL: this month)",
    "khabes-total": "Shu hal tokhbis? the total is wrong: after a total (SQL: the receipts behind it)",
    "khabes-per-month": "Ma tkhabes, each month: after an answer over months (SQL: month by month)",
    "khabes-not-that": "La2 balashet tkhabis, not that: after an answer (ask what exactly)",
    "khabes-spent": "Ana khabaset bel masrouf: messed up my spending",
    "khabes-akel": "3am khabis ktir bl akel: overdoing it on food",
    "khabes-akel-eh": "3am khabis ktir bl akel, then \"eh\" to the offer (ask akel which)",
}
COUNTS = {"train": {"1": 20, "2": 9, "3": 9, "4": 6, "6": 7, "7": 7, "8": 9, "9": 7, "10": 24, "3abele-talk": 5,
                    "11": 6, "3abele-q": 12, "3abele-ask": 5, "12-react": 16, "12-ask": 3, "13-prev-month": 4,
                    "13-this-month": 3, "13-category": 3, "13-akel": 3, "13-time-before": 3, "14": 13, "15": 11, "16": 12},
          "validation": {"1": 2, "2": 1, "3": 1, "4": 1, "6": 1, "7": 1, "8": 1, "9": 1, "10": 2, "11": 1,
                         "12-react": 2, "13-prev-month": 1, "13-category": 1, "14": 1, "15": 1, "16": 1}}  # fmt: skip
A_SITUATIONS = ("1", "2", "3", "4", "6", "7", "8", "9", "10", "3abele-talk", "11", "3abele-q", "3abele-ask", "top-month",
                "top-day", "top-category")
# Her top questions (2026-11-24, relayed): (situation, split, period) per job, hers first; planned after both splits.
TOP = (*[("top-month", "train", "since_start_of_year")] * 5, ("top-month", "train", "last_year"),
       ("top-month", "train", "last_6_months"), ("top-month", "train", "since_start_of_year"),
       ("top-month", "validation", "last_year"),
       *[("top-day", "train", "this_month")] * 5, ("top-day", "train", "last_month"), ("top-day", "train", "this_week"),
       ("top-day", "train", "this_month"), ("top-day", "validation", "last_week"),
       *[("top-category", "train", "last_week")] * 3, ("top-category", "train", "this_month"),
       ("top-category", "train", "last_month"), ("top-category", "train", "this_week"),
       ("top-category", "validation", "this_month"))  # fmt: skip
# Her memory, "can" and simpler lines (2026-11-24, relayed), word for word; X is something personal.
HER_NEW = ("Btetzakar lamma 7kitelak 3an X?", "Marra 2eltelak 3an X, btetzakkar?", "Btetzakkar enno 7kitlak 3an X abel?",
           "7kitlak marra 3an X, bteztakkar?", "bte2dar tetzakar shu hkina last week?",
           "Bte2dar t2elle adey saraft hal shaher?", "Be2dar shouf fawatir el shaher li mara2?",
           "Bte2dar tfarjine kel shaher la7alo?", "adir tshefli shu sarafet mn sene?", "Bte2dar teshra7le hal ra2em?",
           "Ma 3am 2e2dar efham leh el majmou3 hal2ad.", "Ma 3am 2e2dar la2e el fatoura.",
           "adir tle2e el fatoura eza ma betzakkar el tari5?", "Ra7 te2dar tle2e el fatoura eza ma betzakkar el date?",
           "Bade e2dar 2aren masroufe men shaher la shaher.", "fik teshrahle btari2a ashal", "bi tari2a tenye",
           "shra7le bi tari2a simple aktar", "simpler",
           "3am tkhabes/tkhabis, ana 2eltelak hal shaher mish el shaher el madi.", "Shu hal tokhbis? El majmou3 mish mazbout.",
           "Ma tkhabes/tkhabis, badde kel shaher la7alo.", "La2 balashet tkhabis, msh hek azde.",
           "Ana khabaset bel masrouf ktir hal shaher.", "3am khabis ktir bl akel.")
# Her lines for them, word for word; a slash gives each form its own line ("fi/mene").
HER_TOP = ("Men awal el sene, aya shaher ra7 fi/mene aktar shi masari?", "Aya shaher saraft fi aktar shi men awal el sene?",
           "Men awal el sene, b aya shaher ken masroufe a3la shi?", "Hal shaher, aya yom ra7 fi/mene aktar shi masari?",
           "Aya yom saraft fi aktar shi hal shaher?", "Hal shaher, b aya yom ken masroufe a3la shi?",
           "El osbou3 li mara2, 3a shu ra7 aktar shi masroufe?", "3a shu saraft aktar shi el osbou3 li mara2?")
EVERYDAY = ("this_month", "last_month", "this_week", "last_week")
FOOD = ("Groceries", "Dining")  # the catalogue's categories of things to eat or drink
QUESTION_KINDS = ("categories", "money item", "top shop item", "times shop", "money category", "money shop")
NEW_QUESTION_KINDS = ("money total", "money item", "times shop", "money shop", "categories")
AKEL_ENGLISH = chat_gaps.AKEL_ENGLISH

# Words of the speaker's own gender in her lines ("7abe / 7abib fadfid", "sakhne / sakhen", "ghanie / ghane").
SPEAKER = {"woman": ("7abe", "habbe", "habe", "sakhne", "hase", "ghanie", "3ayzeta", "festan", "dafir", "fakhoura",
                     "mni7a", "fehme", "aayshe", "fakra", "metwa23a"),
           "man": ("7abib", "habib", "sakhen", "7ases", "ghane", "metwa23", "fehem", "fakher")}  # fmt: skip
# Her 3abele / aabele lines (the grammar notes, 2026-11-24), used word for word like the lines of her file.
# Her lines given outside her file, word for word: the grammar notes (2026-11-24) and her talk review (2026-11-24:
# her reactions to a total). Marked "(your note)" in the review, never "(yours)".
HER_NOTES = ("3abele gateaux", "aabele 2a3ref wain 3am esrof aktar shi",
             "Ktir hek!", "Uf, ktir!", "Hayda ktir!", "Hal2ad?!", "ley hal2ad defe3", "c'est trop",
             # 3anjad / Aanjad: seriously? really? (her uses, 2026-11-24; 0 lines in training before)
             "3anjad?", "Aanjad?", "3anjad aam tehki?", "3anjad saraft hal2ad?", "3anjad fi ktir ghala bl as3ar",
             "Ana 3anjad te3bene")
# After a total, a reaction never says expensive: "ghele" / "ghale" fit a price only (her review, 2026-11-24).
EXPENSIVE = ("ghele", "ghale", "ghalye", "ghalyin", "expensive", "pricey")
# A question may start with one of these clauses before its comma (a lead-in, not the topic fronting she rejected).
LEAD_INS = re.compile(r"^((ma ba2a fi de3e|khalas lae|lae khalas|khalas (ensa|mashi|nayyim|ca va)|khalas|"
                      r"(merci )?ma drure ba2a|tayeb|eh sa7|yalla nkammel|nerja3 lal masrouf|meshe|ha ekhwat|ma habait|"
                      r"3am tkhab[ie]s|ma tkhab[ie]s|la2 balashet tkhab[ie]s|la2 ma tkhab[ie]s|"
                      r"ok|okay|never mind|forget it|nvm|(ana )?(3abele|aabele)( [^,?]+)?)\s*[,!:]?\s+)+",
                      re.IGNORECASE)  # fmt: skip


def _words(text: str, words) -> list[str]:
    return [w for w in words if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.IGNORECASE)]


def reply_problems(key: str, reply: Reply, start: str = "REPLY: ") -> list[str]:
    """A reply's checks: REPLY (or CLARIFY) first, no number, each form in its own gender."""
    found = []
    forms = (reply.forms.man, reply.forms.woman, reply.forms.not_given, reply.english)
    if any(not f.startswith(start) for f in forms):
        found.append(f"not a {start.strip(': ')}")
    if any(_NUMBER.search(f) for f in forms):
        found.append("a REPLY states a number")
    if any(_ARABIC.search(f) for f in forms):
        found.append("Arabic script")
    if bad := _words(reply.forms.man, WOMAN_ONLY):
        found.append(f"the man's form has {bad}")
    if bad := _words(reply.forms.woman, MAN_ONLY):
        found.append(f"the woman's form has {bad}")
    if bad := _words(reply.forms.not_given, (*MAN_ONLY, *WOMAN_ONLY, *MASCULINE_WORDS)):
        found.append(f"the not-given form has {bad}")
    return [f"{key}: {p}" for p in found]


# --- the plan: each line's user, and the earlier turns of a chat ---


def _period(name: str, today) -> periods.Period:
    if name in EVERYDAY:
        return chat_gaps._period(name, today)
    if name in ("summer", "since_summer"):  # batch 5's simple periods (a stored question's)
        return batch5._SIMPLE[name](today)
    return {"none": lambda d: periods.no_period(), "since_start_of_year": periods.since_start_of_year,
            "last_year": periods.last_year, "last_6_months": lambda d: periods.last_months(d, 6),
            "this_month_last_year": _this_month_last_year}[name](today)


def _this_month_last_year(today) -> periods.Period:
    start = date(today.year - 1, today.month, 1)
    end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return periods.Period("this_month_last_year", "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '1 year' "
                          "AND receipt_date < date_trunc('month', CURRENT_DATE) - INTERVAL '1 year' + INTERVAL '1 month'",
                          start, end, "this month a year ago", ("mn sene", "a year ago"))  # fmt: skip


def _categories(data, p) -> set[str]:
    return {line.category or r.category for r in data.receipts_in(p) for line in r.lines} - {
        "Tax, discounts & rounding", "Uncategorized", None}  # fmt: skip


def _slot(kind: str, data, rng: random.Random, names=EVERYDAY, need: str | None = None, food: bool = False
          ) -> dict | None:  # fmt: skip
    """What a new question asks, with something the user has in its period (so its answer is not empty); `need`, a
    thing it must be about; `food`, only things to eat or drink (a craving)."""
    options = []
    for name in names:
        p = _period(name, data.today)
        if not data.receipts_in(p):
            continue
        items = sorted({l.item for l in data.bought(p) if not batch5._is_bill(data, l.item)
                        and (not food or data.catalogue.item(l.item).category in FOOD)})  # fmt: skip
        shops = sorted({r.shop for r in data.receipts_in(p) if not batch5._is_bill(data, r.shop)})
        if kind in ("categories", "money total"):
            options.append({"period": name})
        elif kind == "money item":
            options += [{"item": i, "period": name} for i in items]
        elif kind in ("times shop", "money shop"):
            options += [{"shop": s, "period": name} for s in shops]
        elif kind == "money category":
            options += [{"category": c, "period": name} for c in sorted(_categories(data, p))]
        elif kind == "top shop item":
            options += [{"item": i, "period": name} for i in items
                        if len({r.shop for r in data.receipts_in(p) for l in r.lines if l.item == i}) > 1]  # fmt: skip
        elif kind == "receipts list":
            options.append({"period": name})
        elif kind in ("last shop item", "last time item"):
            options += [{"item": i, "period": name} for i in items]
        elif kind == "time before":
            options += [{"item": i, "period": name} for i in items
                        if len({r.day for r in data.receipts_in(p) for l in r.lines if l.item == i}) > 1]  # fmt: skip
        else:
            raise TalkError(f"no slot of kind {kind!r}")
    if need:
        options = [o for o in options if need in o.values()]
    if not options:
        return None
    return {"kind": kind, **rng.choice(options)}


def _say(slot: dict, data) -> str:
    p = _period(slot["period"], data.today).description
    what = slot.get("item") or slot.get("shop") or slot.get("category")
    return {"categories": f"Spending by category, {p}", "money total": f"Total spending, {p}",
            "money item": f"How much on {what}, {p}", "money shop": f"How much at {what}, {p}",
            "times shop": f"How many visits to {what}, {p}", "money category": f"How much on the {what} category, {p}",
            "top shop item": f"Which shop they bought {what} at most, {p}",
            "last shop item": f"Where they bought {what} last time", "again": f"The first question again, {p}",
            "top month": f"Which month they spent the most in, {p}", "top day": f"Which day they spent the most on, {p}",
            "top category": f"Which category most of their money went on, {p}",
            "receipts list": f"Their receipts (shop, date, total), {p}",
            "last time item": f"When they last bought {what}",
            "again per month": f"The first question again, month by month, {p}",
            "receipts behind": f"The receipts behind the first question's total (shop, date, amount), {p}",
            "time before": f"When they bought {what} the time before the last"}[slot["kind"]]  # fmt: skip


def _new(kind: str, say: str, slot: dict | None = None, reply: str | None = None, english: str | None = None) -> dict:
    turn = {"who": "new", "kind": kind, "say": say}
    if slot is not None:
        turn["slot"] = slot
    if reply is not None:
        turn["reply"], turn["english_reply"] = reply, english
    return turn


def _money_first(mine, used, names) -> batch5.Stored | None:
    for s in mine:
        if s.spec not in used and s.view and batch5._measure(s) == "money" and s.labels.get("period") in names:
            return s
    return None


def _again(data, first: batch5.Stored, name: str, rng) -> dict | None:
    """The first question again with another period, when it has an answer there."""
    p = _period(name, data.today)
    item, shop = batch5._item_name(first.what), batch5._shop_name(first.what)
    has = chat_gaps._item_has(data, item) if item else chat_gaps._shop_has(data, shop) if shop else (
        lambda q: bool(data.receipts_in(q)))  # fmt: skip
    if not has(p):
        return None
    return {"kind": "again", "period": name, "first": first.spec, "view": first.view, "measure": batch5._measure(first),
            "what": first.what}  # fmt: skip


@dataclass(frozen=True)
class Back:
    """A question back (CLARIFY): its three forms, its English, and whose it is (hers, approved, or the WRITER's draft)."""

    forms: Forms
    english: str
    status: str  # "hers", "approved <date>", "draft"
    note: str = ""


CLARIFIES: dict[str, Back] = {
    "akel": Back(AKEL, AKEL_ENGLISH, "hers", "her akel ruling, 2026-11-23"),
    "months": Back(FORMS[5], "CLARIFY: Which months exactly?", "hers", "table A"),
    "what-exactly": Back(FORMS[2], "CLARIFY: What exactly would you like to know?", "hers",
                         "table A: the stored \"ma fhemet\" lines' question back"),
    "which-number": Back(Forms("CLARIFY: aya ra2em azdak?", "CLARIFY: aya ra2em azdik?", "CLARIFY: aya ra2em bel zabt?"),
                         "CLARIFY: Which number do you mean?", "approved 2026-11-24"),
    "which-receipt": Back(Forms("CLARIFY: aya fatoura azdak? mn aya ma7al, aymta, aw shu jebt?",
                                "CLARIFY: aya fatoura azdik? mn aya ma7al, aymta, aw shu jebte?",
                                "CLARIFY: aya fatoura bel zabt? mn aya ma7al, aymta, aw shu fiya?"),
                          "CLARIFY: Which receipt do you mean? The shop, the date, or what you bought?",
                          "approved 2026-11-24",
                          "from her forms (table C, and her g)"),
    "find-date": Back(Forms("CLARIFY: Eh akid! Shu btetzakar 3anha, el ma7al aw shu jebt?",
                            "CLARIFY: Eh akid! Shu btetzakkari 3anha, el ma7al aw shu jebte?",
                            "CLARIFY: Eh akid! Shu fi ma3loumet 3anha, el ma7al aw shu fiya?"),
                      "CLARIFY: Sure! What do you remember about it, the shop or what you bought?", "approved 2026-11-24",
                      "her man's form; the woman's and not-given forms approved 2026-11-24"),
}  # fmt: skip
MULTI_MONTH = ("last_year", "since_start_of_year", "since_summer", "summer")  # a stored question's, over months
_T, _V = "train", "validation"
# The extra jobs (2026-11-24), in this order: (situation, split, period, slot kind, the thing it must be about).
EXTRA = (*[("memory", _T, None, None, None)] * 17, *[("memory", _V, None, None, None)] * 2,
         *[("memory-said", _T, None, None, None)] * 7, ("memory-said", _V, None, None, None),
         ("memory-sql", _T, "last_month", "money shop", "Spinneys"), ("memory-sql", _T, "none", "last time item", "laban"),
         ("memory-sql", _T, "this_month", "money item", None), ("memory-sql", _T, "last_month", "times shop", None),
         ("memory-sql", _T, "last_week", "money total", None), ("memory-sql", _T, "none", "last time item", None),
         ("memory-sql", _T, "this_week", "money shop", None), ("memory-sql", _T, "last_month", "money category", None),
         ("memory-sql", _T, "none", "last time item", None), ("memory-sql", _T, "last_month", "money shop", None),
         ("memory-sql", _T, "none", "last time item", None), ("memory-sql", _V, "this_month", "money total", None),
         ("can-total", _T, "this_month", "money total", None), ("can-total", _T, "last_month", "money total", None),
         ("can-total", _T, "this_week", "money total", None), ("can-total", _V, "this_month", "money total", None),
         ("can-receipts", _T, "last_month", "receipts list", None), ("can-receipts", _T, "this_month", "receipts list", None),
         ("can-receipts", _T, "last_week", "receipts list", None), ("can-receipts", _T, "last_month", "receipts list", None),
         *[("can-per-month", _T, None, None, None)] * 4, *[("can-per-month-alone", _T, None, None, None)] * 3,
         *[("can-year-ago", _T, "this_month_last_year", "money total", None)] * 4,
         *[("can-explain", _T, None, None, None)] * 5, *[("can-explain-alone", _T, None, None, None)] * 3,
         *[("can-find", _T, None, None, None)] * 4, *[("can-find-date", _T, None, None, None)] * 5,
         *[("can-compare", _T, None, None, None)] * 4, *[("simpler", _T, None, None, None)] * 4,
         # her "tkhabes" lines (D, 2026-11-24)
         *[("khabes-month", _T, None, None, None)] * 5, *[("khabes-total", _T, None, None, None)] * 4,
         *[("khabes-per-month", _T, None, None, None)] * 5, *[("khabes-not-that", _T, None, None, None)] * 4,
         *[("khabes-spent", _T, None, None, None)] * 4, *[("khabes-akel", _T, None, None, None)] * 4,
         *[("khabes-akel-eh", _T, None, None, None)] * 3)  # fmt: skip
_BACK = {"can-per-month-alone": "months", "can-explain-alone": "which-number", "can-find": "which-receipt",
         "can-find-date": "find-date", "can-compare": "months", "simpler": "what-exactly",
         "khabes-not-that": "what-exactly"}


def _back(key: str, say: str) -> dict:
    turn = _new("clarify", say, reply=CLARIFIES[key].forms.man, english=CLARIFIES[key].english)
    turn["forms"] = key
    return turn


def _extra_turns(situation, data, mine, used, rng, name, kind, need, number=None) -> list | None:
    title = TITLES[situation]
    if situation == "memory":
        return [_new("reply", title)]
    if situation == "memory-said":
        return [_new("reply", "News about something (said first)"), _new("reply", title)]
    if kind:
        slot = _slot(kind, data, rng, (name,), need=need)
        return [_new("sql", _say(slot, data), slot)] if slot else None
    if situation in ("can-per-month-alone", "can-explain-alone", "can-find", "can-find-date", "can-compare"):
        return [_back(_BACK[situation], title)]
    if situation == "can-per-month":
        first = next((s for s in mine if s.spec not in used and s.view and s.labels.get("period") in MULTI_MONTH
                      and _months_with_receipts(data, _stored_period(s, data)) > 1), None)  # fmt: skip
        if first is None:
            return None
        slot = {"kind": "again per month", "period": first.labels["period"], "first": first.spec, "view": first.view,
                "measure": batch5._measure(first), "what": first.what}  # fmt: skip
        return [chat_gaps._first_from_stored(first), _new("sql", _say(slot, data), slot)]
    if situation == "can-explain":
        first = next((s for s in mine if s.spec not in used and _is_total(chat_gaps._first_from_stored(s))
                      and s.labels.get("period") in EVERYDAY), None)  # fmt: skip
        if first is None:
            return None
        slot = {"kind": "categories", "period": first.labels["period"], "first": first.spec}
        return [chat_gaps._first_from_stored(first), _new("sql", _say(slot, data), slot)]
    if situation in ("khabes-spent", "khabes-akel"):
        return [_new("reply", title)]
    if situation == "khabes-akel-eh":  # "eh" answers the offer, so only a user who was offered (a man or a woman)
        if gender_of(number) == Gender.NOT_GIVEN:
            return None
        return [_new("reply", TITLES["khabes-akel"]), _back("akel", "eh: yes, check it; akel is either, so ask which")]
    if situation == "khabes-month":
        first = next((s for s in mine if s.spec not in used and s.view and s.labels.get("period") == "last_month"), None)
        slot = _again(data, first, "this_month", rng) if first else None
        return [chat_gaps._first_from_stored(first), _new("sql", _say(slot, data), slot)] if slot else None
    if situation == "khabes-total":
        first = next((s for s in mine if s.spec not in used and s.view == "receipts" and batch5._measure(s) == "money"
                      and s.labels.get("period") in EVERYDAY), None)  # fmt: skip
        if first is None:
            return None
        slot = {"kind": "receipts behind", "period": first.labels["period"], "first": first.spec, "what": first.what}
        return [chat_gaps._first_from_stored(first), _new("sql", _say(slot, data), slot)]
    if situation == "khabes-per-month":
        return _extra_turns("can-per-month", data, mine, used, rng, name, kind, need, number)
    if situation == "khabes-not-that":
        first = next((s for s in mine if s.spec not in used and s.view and s.labels.get("period") in EVERYDAY), None)
        return [chat_gaps._first_from_stored(first), _back("what-exactly", title)] if first else None
    if situation == "simpler":
        first = next((s for s in mine if s.spec not in used and s.view and s.labels.get("period") in EVERYDAY), None)
        return [chat_gaps._first_from_stored(first), _back("what-exactly", title)] if first else None
    raise TalkError(f"no extra situation {situation!r}")


def _stored_period(s: batch5.Stored, data) -> periods.Period:
    return s.dates or _period(s.labels["period"], data.today)


def extra_jobs(start: int, stored) -> list[dict]:
    """The memory, "can" and simpler jobs (EXTRA), users in turn; a stored line starts at most one chat of each."""
    rng = random.Random(f"{SEED}/extra")
    jobs, turn, used = [], {_T: 0, _V: 0}, defaultdict(set)
    for situation, split, name, kind, need in EXTRA:
        users = batch5.TRAIN if split == _T else batch5.VALIDATION
        for _ in range(len(users) * 2):
            number = users[turn[split] % len(users)]
            turn[split] += 1
            data = batch5.user_data(number)
            mine = sorted(stored[number], key=lambda s: s.spec)
            rng.shuffle(mine)
            turns = _extra_turns(situation, data, mine, used[situation], rng, name, kind, need, number)
            if turns:
                break
        else:
            raise TalkError(f"no user allows a {situation} job")
        if turns[0]["who"] == "stored":
            used[situation].add(turns[0]["spec"])
        jobs.append({"situation": situation, "user": number, "gender": gender_of(number).value, "split": split,
                     "today": data.today.isoformat(), "turns": turns, "job_id": f"b5-talk-{split[0]}-{start + len(jobs)}"})
    return jobs


def memory_problems(job: dict, v: dict) -> list[str]:
    """Her memory rule: "ma betzakkar" only when nothing earlier in the chat says the thing (v["x"]); said earlier,
    the chat's own reply."""
    found = []
    earlier = " ".join(v["lines"][:-1]).lower()
    keys = [k for k in v["replies"] if k]
    if "memory" in keys:
        if job["situation"] != "memory" or any(t["who"] == "stored" for t in job["turns"]) or len(v["lines"]) > 1:
            found.append("\"ma betzakkar\" after earlier turns")
        if v.get("x") and v["x"].lower() in earlier:
            found.append(f"\"ma betzakkar\" although {v['x']!r} was said earlier")
    if job["situation"] == "memory-said":
        if not v.get("x") or v["x"].lower() not in earlier or v["x"].lower() not in v["lines"][-1].lower():
            found.append(f"{v.get('x')!r} is not said earlier and asked about after")
        if keys[-1] == "memory":
            found.append("said earlier, yet \"ma betzakkar\"")
    return found


def _job(situation: str, index: int, number: int, split: str, stored, used: set, rng) -> dict | None:
    data = batch5.user_data(number)
    mine = sorted(stored[number], key=lambda s: s.spec)
    rng.shuffle(mine)
    base = {"situation": situation, "user": number, "gender": gender_of(number).value, "split": split,
            "today": data.today.isoformat()}  # fmt: skip
    title = TITLES[situation]
    if situation in ("1", "2", "3", "4", "6", "7", "8", "10", "3abele-talk"):
        return {**base, "turns": [_new("reply", title)]}
    if situation == "9":
        return {**base, "turns": [_new("reply", "A vow ('I'll never eat out again')"), _new("reply", title)]}
    if situation in ("11", "3abele-q", "3abele-ask"):
        kind = {"11": "categories", "3abele-q": QUESTION_KINDS[index % len(QUESTION_KINDS)],
                "3abele-ask": ("last shop item", "money item")[index % 2]}[situation]
        names = ("this_month",) if situation == "11" and index == 0 else ("none",) if kind in (
            "top shop item", "last shop item") else ("none", *EVERYDAY) if situation == "3abele-q" else EVERYDAY  # fmt: skip
        slot = _slot(kind, data, rng, names, need="cake" if situation == "3abele-ask" and index == 0 else None,
                     food=situation == "3abele-ask")  # her "3abele gateaux, mn wen jebton ekher mara?"
        return {**base, "turns": [_new("sql", _say(slot, data), slot)]} if slot else None
    if situation in ("12-react", "12-ask", "16") or situation.startswith("13"):
        names = {"12-ask": ("this_month",), "13-prev-month": ("this_month",),
                 "13-this-month": ("last_month", "this_week", "last_week")}.get(situation, EVERYDAY)
        if situation == "13-time-before":
            first = next((s for s in mine if s.spec not in used and s.template == "B11" and s.labels.get("item")), None)
        elif situation == "16":
            first = next((s for s in mine if s.spec not in used and s.view and s.labels.get("period") in EVERYDAY), None)
        else:
            first = _money_first(mine, used, names)
        if first is None:
            return None
        turns = [chat_gaps._first_from_stored(first)]
        if situation in ("12-react", "16"):
            return {**base, "turns": [*turns, _new("reply", title)]}
        if situation == "12-ask":
            slot = {"kind": "categories", "period": "this_month"}
            return {**base, "turns": [*turns, _new("sql", _say(slot, data), slot)]}
        chatter = _new("reply", "A reaction to the answer (chatter)")
        if situation == "13-akel":
            return {**base, "turns": [*turns, chatter, _new("clarify", "And on 'akel' (food): eating out or groceries? "
                                                         "Ask which", reply=AKEL.man, english=AKEL_ENGLISH)]}  # fmt: skip
        if situation == "13-time-before":
            item = first.labels["item"]
            if len({r.day for r in data.user.receipts for l in r.lines if l.item == item}) < 2:
                return None
            slot = {"kind": "time before", "item": item, "period": "none", "first": first.spec}
        elif situation == "13-category":
            p = _period(first.labels["period"], data.today)
            found = sorted(_categories(data, p))
            if not found:
                return None
            category = "Shopping" if index == 0 and "Shopping" in found else rng.choice(found)
            slot = {"kind": "money category", "category": category, "period": first.labels["period"], "first": first.spec}
        else:
            slot = _again(data, first, "last_month" if situation == "13-prev-month" else "this_month", rng)
            if slot is None:
                return None
        return {**base, "turns": [*turns, chatter, _new("sql", _say(slot, data), slot)]}
    if situation in ("14", "15"):
        first = next((s for s in mine if s.spec not in used and s.kind == "clarify"), None)
        if first is None:
            return None
        turns = [chat_gaps._first_from_stored(first)]
        if situation == "14":
            return {**base, "turns": [*turns, _new("reply", title)]}
        kind = ("money item", "money total")[index] if index < 2 else NEW_QUESTION_KINDS[index % len(NEW_QUESTION_KINDS)]
        slot = _slot(kind, data, rng, ("this_month",) if index == 0 else ("last_month",) if index == 1 else EVERYDAY)
        return {**base, "turns": [*turns, _new("sql", _say(slot, data), slot)]} if slot else None
    raise TalkError(f"no situation {situation!r}")


def plan(stored=None) -> list[dict]:
    """The jobs, in a fixed order: users in turn; a stored line starts at most one chat of each situation."""
    stored = stored or batch5.load_stored()
    jobs = []
    for split, users in (("train", batch5.TRAIN), ("validation", batch5.VALIDATION)):
        rng = random.Random(f"{SEED}/{split}")
        turn = 0
        for situation, count in COUNTS[split].items():
            used = set()
            for index in range(count):
                job = None
                for _ in range(len(users) * 2):
                    number = users[turn % len(users)]
                    turn += 1
                    job = _job(situation, index, number, split, stored, used, rng)
                    if job:
                        break
                if job is None:
                    raise TalkError(f"{split}: no user allows a {situation} job")
                job["job_id"] = f"b5-talk-{split[0]}-{len(jobs)}"
                if job["turns"][0]["who"] == "stored":
                    used.add(job["turns"][0]["spec"])
                jobs.append(job)
    jobs += top_jobs(len(jobs))
    return jobs + extra_jobs(len(jobs), stored)


def _months_with_receipts(data, p) -> int:
    return len({(r.day.year, r.day.month) for r in data.receipts_in(p)})


def top_jobs(start: int) -> list[dict]:
    """Her top questions (TOP), each on a user who has receipts on more than one month / day / category of its period
    (so there is a top one); the users taken in turn."""
    jobs, turn = [], {"train": 0, "validation": 0}
    for situation, split, name in TOP:
        users = batch5.TRAIN if split == "train" else batch5.VALIDATION
        for _ in range(len(users)):
            number = users[turn[split] % len(users)]
            turn[split] += 1
            data = batch5.user_data(number)
            p = _period(name, data.today)
            spread = {"top-month": _months_with_receipts(data, p), "top-day": len({r.day for r in data.receipts_in(p)}),
                      "top-category": len(_categories(data, p))}[situation]  # fmt: skip
            if spread > 1:
                break
        else:
            raise TalkError(f"no user has a top {situation} for {name}")
        slot = {"kind": situation.replace("-", " "), "period": name}
        jobs.append({"situation": situation, "user": number, "gender": gender_of(number).value, "split": split,
                     "today": data.today.isoformat(), "turns": [_new("sql", _say(slot, data), slot)],
                     "job_id": f"b5-talk-{split[0]}-{start + len(jobs)}"})  # fmt: skip
    return jobs


# --- the written lines and their checks ---


def _new_turns(job: dict) -> list[dict]:
    return [t for t in job["turns"] if t["who"] == "new"]


def fronted(question: str) -> bool:
    """Her no-fronting rule for a question, after its lead-in clause ("khalas lae, ...", "3abele gateaux, ...")."""
    return chat_gaps.fronted(LEAD_INS.sub("", question))


def line_problems(language: str, line: str, question: bool) -> list[str]:
    found = []
    if language not in LANGUAGES:
        found.append(f"unknown language {language!r}")
    if not line.strip() or len(line) > 300:
        found.append("blank or too long")
    if _ARABIC.search(line):
        found.append("Arabic script")
    found += [f"rejected spelling {w!r}" for w in _words(line, REJECTED)]
    if question and language != "english" and fronted(line):
        found.append("a topic first (her no-fronting rule)")
    return found


def her_text() -> str:
    return HER_FILE.read_text(encoding="utf-8")


def her_lines(text: str | None = None) -> set[str]:
    """Her own lines in her file: every "You type" bullet of Step 2 after the worked example, without her notes in
    brackets at the end ("7a balish jem3a (uni)" -> "7a balish jem3a"). Step 1's examples and the headings are not hers."""
    text = her_text() if text is None else text
    found, typing = set(), False
    for raw in text[text.index("### Money talk"):].splitlines():
        if re.match(r"^\s*- You type:", raw):
            typing = True
        elif re.match(r"^\s*- Fatourati answers:", raw) or raw.startswith(("**", "#", "No answer")):
            typing = False
        elif typing and (bullet := re.match(r"^\s*-\s+(.+)$", raw)):
            line = bullet.group(1).strip().rstrip(",").strip()
            while (cut := re.sub(r"\s*\([^()]*\)$", "", line).rstrip(",").strip()) != line:
                line = cut
            if line:
                found.add(line)
    return found | set(HER_TOP) | set(HER_NEW)


def after_price(job_id: str) -> str:
    """Her two replies to a reaction after a price, picked by the job so the same job always gets the same one."""
    return ("react-annoyed", "react-pricey")[int(hashlib.sha256(f"price/{job_id}".encode()).hexdigest(), 16) % 2]


def _is_total(turn: dict) -> bool:
    """A stored turn asking for a total (no item, shop or category): its gold sums receipts with no filter but a period."""
    sql = turn["reply"] if turn["who"] == "stored" else ""
    return sql.startswith("SELECT currency, SUM(total)") and "vendor" not in sql and "category" not in sql


def check_versions(jobs: list[dict], versions: dict, her: str | None = None) -> None:
    hers = her_lines(her)
    by_id = {j["job_id"]: j for j in jobs}
    if set(versions) != set(by_id):
        raise TalkError(f"lines for {sorted(set(versions) ^ set(by_id))[:5]} do not match the plan")
    for key, reply in REPLIES.items():
        if bad := reply_problems(key, reply):
            raise TalkError("; ".join(bad))
    for key, back in CLARIFIES.items():
        if bad := reply_problems(key, Reply(back.forms, back.english, (), True), "CLARIFY: "):
            raise TalkError("; ".join(bad))
    for job_id, v in versions.items():
        job, news = by_id[job_id], _new_turns(by_id[job_id])
        if not (len(v["lines"]) == len(v["replies"]) == len(v["from"]) == len(news)):
            raise TalkError(f"{job_id}: a line, a reply and a source for each new turn")
        if bad := memory_problems(job, v):
            raise TalkError(f"{job_id}: {'; '.join(bad)}")
        for line, key, source, turn in zip(v["lines"], v["replies"], v["from"], news):
            if bad := line_problems(v["language"], line, question=turn["kind"] != "reply"):
                raise TalkError(f"{job_id}: {line!r}: {bad}")
            if turn["kind"] == "reply":
                situation = "13" if job["situation"].startswith("13") else job["situation"]
                if job["situation"] == "memory-said" and turn is news[0]:
                    situation = "10"  # the news said first
                if key not in REPLIES or situation not in REPLIES[key].situations:
                    raise TalkError(f"{job_id}: the reply {key!r} is not one of {situation}'s")
            elif key is not None:
                raise TalkError(f"{job_id}: a {turn['kind']} turn takes no reply of the list")
            if source is not None and source not in hers and source not in HER_NOTES:
                raise TalkError(f"{job_id}: {source!r} is not one of her lines")
            if key in ("react-annoyed", "react-pricey") and not _is_total(job["turns"][0]) and key != after_price(job_id):
                raise TalkError(f"{job_id}: after a price the reply is the stable pick {after_price(job_id)!r}")
            if key == "react-pricey" and _is_total(job["turns"][0]):
                raise TalkError(f"{job_id}: after a total only \"Eh, ktir!\"")
            if key in HELD:
                raise TalkError(f"{job_id}: the reply {key!r} is held ({HELD[key]})")
            if turn["kind"] == "reply" and _is_total(job["turns"][0]) and _words(line, EXPENSIVE):
                raise TalkError(f"{job_id}: {line!r}: after a total a reaction never says expensive")
            for gender, words in SPEAKER.items():
                if _words(line, words) and job["gender"] != gender:
                    raise TalkError(f"{job_id}: {line!r} is a {gender}'s line, on a {job['gender']} user")


def reply_of(key: str, language: str) -> str:
    """The reply an example holds: the man's form for Arabizi and mixed (the mix gives each user theirs), or English."""
    return REPLIES[key].english if language == "english" else REPLIES[key].forms.man


# --- her review file and sample ---


def _chat(job: dict, v: dict) -> str:
    parts, news = [], iter(zip(v["lines"], v["replies"]))
    for turn in job["turns"]:
        if turn["who"] == "stored":
            parts.append(f"_{chat_gaps._stored_question(turn, 0, v['language'])[1]}_ (yours)")
            continue
        line, key = next(news)
        gender = Gender(job["gender"])  # her review shows the form this user gets (the mix gives it)
        if turn["kind"] == "reply":
            reply = REPLIES[key].english if v["language"] == "english" else REPLIES[key].forms.of(gender)
            parts.append(f"**{line}** → {reply.removeprefix('REPLY: ')}")
        elif turn["kind"] == "clarify":
            back = CLARIFIES[turn.get("forms", "akel")]
            parts.append(f"**{line}** → {back.english if v['language'] == 'english' else back.forms.of(gender)}")
        else:
            parts.append(f"**{line}** → (SQL: {turn['say']})")
    return "  →  ".join(parts)


def _entry(job: dict, v: dict) -> str:
    labels = [(" (your note)" if s == line else " (your note, filled in)") if s in HER_NOTES else " (yours)" if s == line
              else " (yours: one form of your slashes, or X filled in)" for s, line in zip(v["from"], v["lines"]) if s]
    hers = labels[0] if labels else f" (approved by you on {v['approved']})" if v.get("approved") else ""  # fmt: skip
    return f"- `{job['job_id']}` ({v['language']}, {job['gender']}){hers} {_chat(job, v)}"


def review(jobs: list[dict], versions: dict) -> str:
    by_id = {j["job_id"]: j for j in jobs}
    out = ["# Money talk and detours: lines to review (name only the wrong ones)", "",
           "First the replies (⚠ = my draft for you to pick from; the rest are yours), then the lines I am unsure of",
           "(⚠, with why), then all the others by situation. Each line is a chat: your approved lines in _italics_,",
           "the new ones in **bold**, each with what Fatourati answers. \"(yours)\" marks your own lines.", "",
           "## Replies", "", "| | for a man | for a woman | gender not given | English |", "|---|---|---|---|---|"]
    for key, r in REPLIES.items():
        mark = "" if r.hers or len(r.approved) == 3 else "⚠ "
        note = f" ({r.note})" if r.note else ""
        if r.approved:
            forms = "all forms" if len(r.approved) == 3 else ", ".join(f.replace("_", "-") for f in r.approved) + " form"
            note += f" (approved by you on {APPROVED_ON}: {forms})"
        cells = (r.forms.man, r.forms.woman, r.forms.not_given, r.english)
        out.append(f"| {mark}`{key}`{note} | " + " | ".join(c.removeprefix("REPLY: ") for c in cells) + " |")
    flagged, rest = [], defaultdict(list)
    for job_id, v in versions.items():
        job = by_id[job_id]
        if not v.get("confident", True):
            flagged.append(f"{_entry(job, v)}  ⚠ {v.get('why', 'writer unsure')}")
        else:
            rest[job["situation"]].append(_entry(job, v))
    out += ["", "## Questions back", "", "| | for a man | for a woman | gender not given | English |", "|---|---|---|---|---|"]
    for key, b in CLARIFIES.items():
        mark = "⚠ " if b.status == "draft" or "WRITER" in b.note else ""
        note = f" ({b.note})" if b.note else ""
        cells = (b.forms.man, b.forms.woman, b.forms.not_given, b.english)
        out.append(f"| {mark}`{key}` {b.status}{note} | " + " | ".join(c.removeprefix("CLARIFY: ") for c in cells) + " |")
    out += ["", f"## Flagged ({len(flagged)})", "", *flagged, ""]
    for situation, title in TITLES.items():
        if rest[situation]:
            out += [f"## {title} ({len(rest[situation])})", "", *rest[situation], ""]
    return "\n".join(out)


def sample30(jobs: list[dict], versions: dict) -> str:
    """30 unflagged lines the WRITER wrote (not hers), Arabizi and mixed, seeded and spread over the situations."""
    by_id = {j["job_id"]: j for j in jobs}
    pool = defaultdict(list)
    for job_id, v in versions.items():
        if v["language"] != "english" and v.get("confident", True):
            for line, source, turn in zip(v["lines"], v["from"], _new_turns(by_id[job_id])):
                if source is None and not v.get("approved"):  # hers (a slash form, an X) or approved: not sampled
                    pool[by_id[job_id]["situation"]].append((job_id, line, turn["say"]))
    rng = random.Random(f"{SEED}/sample30")
    picked = []
    while len(picked) < 30 and any(pool.values()):
        for situation in sorted(pool):
            if pool[situation] and len(picked) < 30:
                found = sorted(pool[situation])
                choice = found[rng.randrange(len(found))]
                pool[situation].remove(choice)
                picked.append(choice)
    out = ["# Money talk and detours: 30 lines to check", "",
           "For each line: **Would someone actually type this?** (wrong = unnatural, not only misspelled). Name only "
           "the wrong ones.", ""]  # fmt: skip
    out += [f"- `{k}` {line} — {say}" for k, line, say in picked]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--review"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        jobs = plan()
        PLAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        PLAN_FILE.write_text(json.dumps(jobs, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(jobs), "jobs:", dict(Counter((j["split"], j["situation"]) for j in jobs)))
    else:
        jobs = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
        versions = json.loads(VERSIONS_FILE.read_text(encoding="utf-8"))
        check_versions(jobs, versions)
        REVIEW_FILE.write_text(review(jobs, versions), encoding="utf-8")
        SAMPLE_FILE.write_text(sample30(jobs, versions), encoding="utf-8")
        print("written", REVIEW_FILE, "and", SAMPLE_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
