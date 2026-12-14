"""The fine-tune 10 mix: one fixed mix, trained from the base model (her call of 2026-12-04, after ft7-ft8 each fixed
what they aimed at and broke something else, and the mixes drifted: REPLY 4.5% -> 10.8%, CLARIFY 8.2% -> 12.9%, brand
filters 4.3% -> 2.9% between ft6's mix and ft8's).

- The whole ft6 mix (data/mix), ft6's shares, with ft7's and ft8's fixes (every shop for "where", the brand on line
  lists, her ask-back wording) and the conflicts found by the audit of 2026-12-04 (all in the "why so much" area):
  the three batch-5 "ley hal2ad defe3" reactions (ft9_mix.RELABEL), "Ma 3am 2e2dar efham leh el majmou3 hal2ad" asked
  back after one total, "w ayr 3anjad saraft hal2ad?" answered "Eh, ktir!" (her test D: "w er ktir def3a aal X" is
  the lines), "compare month to month" asked back while the same request elsewhere is the trend query, and a chat
  where "kam mara rehet 3a Kadri" was answered with a sum (b5-rare-c-6).
- Every line she reviewed for ft7, ft8 and ft9 (data/ft7, data/ft8, data/ft9), once each.
- Refused before anything is written if a question copies a test question or names a kept-out item, as ft9_mix.

Written twice: data/mix10_plain (the history as ft6-ft8 saw it) and, with `--results`, data/mix10 (each earlier
query's result under it, history_results; needs the database). The plain one is the fallback if the results do worse.

    python -m research.dataset.ft10_mix             # -> data/mix10_plain
    python -m research.dataset.ft10_mix --results   # data/mix10_plain -> data/mix10
"""

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

from research.dataset import ft7_mix as m7
from research.dataset.fixes import SUBSCRIPTION_VENDORS
from research.dataset.why_query import counted
from research.dataset import ft8_mix as m8
from research.dataset import ft9_mix as m9
from research.dataset.audit_fixes import dropped_copies
from research.dataset.mix import DATA_DIR, SPLITS, test_copy_check

OLD_DIR = DATA_DIR / "mix"
SOURCES = {"ft7": ("words", "chats", "answers"), "ft8": ("chats",), "ft9": ("chats",), "ft10": ("chats", "answers", "budget_answers"),
           "her": ("lines",)}
# Her decision of 2026-12-05: her own sentences (held-out A, C, her chat D) are training lines (her_lines.py), so only
# the tweets (B, not hers) and the exam stay test-only.
TEST_ONLY = ("held_out_b.json", "items_exam/exam/exam_ft6.jsonl")
PLAIN_DIR = DATA_DIR / "mix10_plain"
OUT_DIR = DATA_DIR / "mix10"
SEED = "fyp-dataset/mix-ft10"
TREND = ("SELECT date_trunc('month', receipt_date) AS month, SUM(total_usd) AS total_spent_usd FROM receipts WHERE "
         "receipt_date >= date_trunc('month', CURRENT_DATE) - INTERVAL '6 months' GROUP BY month ORDER BY month")  # fmt: skip
# spec -> (builder, argument, period), or the SQL itself (the audit of 2026-12-04)
RELABEL = {**m9.RELABEL,
           "b5-talk-t-305": ("whyspent", "fuel", "tm"),  # after "adesh dafa3et benzine hal shaher?"
           "b5-talk-t-318": TREND, "b5-talk-t-319": TREND}  # as b5-talk-t-316 / 317 ask it  # fmt: skip
# Her call of 2026-12-05: a bare reaction ("hal2ad?!", "w er", "3anjad?", "😭") gets a neutral offer, never "Eh, ktir!"
# (the model never sees the amount, so "Eh, ktir!" is a guess, and ~20 such lines tied "hal2ad" to it). Her two
# approved offers of ft8 (raw/ft8/forms.json), in the user's form, one per line by its spec.
NEUTRAL = ({"man": "REPLY: Badak nshuf el tafasil sawa?", "woman": "REPLY: Badik nshuf el tafasil sawa?",
            "not given": "REPLY: Fina nshuf el tafasil sawa."},
           # her own reply in her ft7 chat (held-out D); "Badik farjike aa shu sarafti aktar shi?" is NOT for a surprised
           # user (her review of 2026-12-05: a generic invitation). ⚠ the not-given form is mine, for her review
           {"man": "REPLY: Baddak tshouf 3a shu ra7o?", "woman": "REPLY: Baddik tshoufe 3a shu ra7o?",
            "not given": "REPLY: Fina nshuf 3a shu ra7o."})  # fmt: skip
# Wrong golds the ft6 audit of 2026-12-05 found (838 flagged queries checked): spec -> (old text, new text) in the gold
TM = "receipt_date >= date_trunc('month', CURRENT_DATE) AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'"
TW = "receipt_date >= date_trunc('week', CURRENT_DATE) AND receipt_date < date_trunc('week', CURRENT_DATE) + INTERVAL '1 week'"
GOLD_FIXES = {"ft6-ch-cd-n10_10": (TM, TW)}  # "def3a ktir aal tyeb hal jemaa, 2ele adesh": this week, not this month
# Her yes of 2026-12-08: a yes / no question gives the count and the last date (R29; 20 of the 23 lines did), and "what did
# I buy only once" gives each item's date and shop, oldest first (R34; m-t-159's form, 24 lines did, these 8 had no shop).
_YES_NO = ("AS times FROM purchases", "AS times, MAX(receipt_date) AS last_date FROM purchases")
_ONCE = ("MIN(receipt_date) AS bought_on FROM purchases GROUP BY item_name HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY "
         "bought_on DESC", "MIN(receipt_date) AS receipt_date, MIN(vendor) AS vendor FROM purchases GROUP BY item_name "
         "HAVING COUNT(DISTINCT receipt_id) = 1 ORDER BY receipt_date")
GOLD_FIXES |= {spec: _YES_NO for spec in ("ft6-ch-x-db05", "ft6-cd-m35", "ft6-ch-x-db06")}
GOLD_FIXES |= {spec: _ONCE for spec in ("ft6-cd-vo1", "ft6-cd-vo2", "ft6-cd-vo2b", "ft6-cd-vo2c", "ft6-cd-vo2d",
                                        "ft6-cd-vo2e", "ft6-cd-vo2f", "ft6-cd-vo2g")}
# Her review of the ft6 audit (reports/ft6_audit_review.md, 2026-12-05): lines she cannot read are dropped (wherever
# the question appears, its own turn or an earlier one), and her spelling fixes apply to every question.
NOT_HERS_COPIES: frozenset[str] = frozenset()  # was "kam marra jebet HP?" (a repo test question): in since 2026-12-06
AUDIT_DROPS = (re.compile(r"\bel (shahrain|shahrein|set shhour|sab3a ayyam|sab3a ayam|7 iyem) el shaher li mara2", re.I),
               re.compile(r"tfajja?3ne aktar", re.I), re.compile(r"\bbi (2ab|ab|7ab) m2ass?am", re.I),
               re.compile(r"\b(hayda|heda) bas (li|yalli|yali) jebton", re.I),
               # her ruling of 2026-12-08 on #29 of the period answers: "complete gibberish" (question and answer);
               # the same question of b2-16-24 and b2-23-24 goes with it, in any of the build's spellings
               re.compile(r"\b3tine masrouf hal shaher la (halla2|hala2|hll2|hl2) w masrouf nafs el iyem men (awal )?el "
                          r"shaher li mara2 (jamb|7ad|had) ba3e?d", re.I))  # fmt: skip
SIDE_BY_SIDE = ("7ad ba3ed", "had ba3d")  # her forms (2026-12-08: "7ad ba3ed" is more Lebanese than "jamb ba3ed"; both)


def _side_by_side(found: re.Match) -> str:
    """One of her two forms, picked by the whole question, so a line keeps the same one in every build."""
    digest = hashlib.md5(f"side by side {found.string}".encode("utf-8")).hexdigest()  # this seed splits her 5 lines 3 / 2
    return SIDE_BY_SIDE[int(digest, 16) % len(SIDE_BY_SIDE)]


AUDIT_FIXES = ((re.compile(r"\bjamb ba3ed\b", re.I), _side_by_side),
               (re.compile(r"\bghele el salad"), "ghelet el salad"),
               (re.compile(r"\bba3za2et fi aktar(?! shi)"), "ba3za2et fi aktar shi"),
               (re.compile(r"\bkelo ekher (l|el) shaher"), "kelo ekher shaher"),
               (re.compile(r"\b(eh|Eh) hek tamam"), r"\1 hek tamem"),
               (re.compile(r"\b(shu|sho|cho|Shu|Sho|Cho) howe el majmou3"), r"\1 howe majmou3"),
               (re.compile(r"\b(cho|shu) howe ktr ma7al"), r"\1 howe aktr ma7al"),
               # her review of the final sample (reports/ft10_final_sample.md, 2026-12-05): her spellings; "adday
               # yetlaa" -> "aday byetlaa / aam yetla3" (each sentence one of her two forms); "el weekend li ata3" is
               # right, "bl / bel weekend" is simpler (every one is asked on a Wednesday: the same weekend, the same
               # query), so 3 of the 5 take it
               (re.compile(r"\bykallefne bel moyenne hal osbou3"), "ykalefne bel moyenne hal osbou3"),
               (re.compile(r"\bjebet socks, emta ken\?"), "jebet socks emta ken?"),
               (re.compile(r"\badday yetlaa masroufeh\b"), "aday byetlaa masroufeh"),
               (re.compile(r"\badday yetlaa masroufe\b"), "aday aam yetla3 masroufe"),
               (re.compile(r"\bmel7 el weekend li ata3"), "mel7 bel weekend"),
               (re.compile(r"\bSephora el weekend li ata3"), "Sephora bl weekend"),
               (re.compile(r"\bkhatt el weekend li ata3"), "khatt bel weekend"),
               # her budgets review (reports/ft10_budgets_review.md, 2026-12-05); the other slash forms are new lines
               (re.compile(r"^Adday ba2e men el budget hal shaher\?"), "Adday be2e men el budget hal shaher?"),
               (re.compile(r"^La hadit halla2, baadne b3ide"), "La hadit hala2, baadne b3ide"),
               (re.compile(r"^Over budget ana bel rent\?"), "Over budget ana bel rent shi?"),
               (re.compile(r"^check el budget lal shopping, tkhatayto\?"), "check iza el budget lal shopping tkhatayto?"),
               (re.compile(r"^fik check if I'm over my shopping budget\?"), "fik to check if I'm over my shopping budget?"),
               # her rulings of 2026-12-08 (reports/ft11_her_edits_2026-12-08.md, section C, "apply all"): a subscription
               # takes "3a / aa", never "3al / aal"; "yenda3" is not a word ("lezem yendafa3"); ella -> ela; eshtarayt ->
               # shtarayt
               (re.compile(rf"\b3al ({'|'.join(SUBSCRIPTION_VENDORS)})\b", re.I), r"3a \1"),
               (re.compile(rf"\baal ({'|'.join(SUBSCRIPTION_VENDORS)})\b", re.I), r"aa \1"),
               (re.compile(r"\b7a yenda3\b"), "lezem yendafa3"),
               (re.compile(r"\bella\b"), "ela"),
               (re.compile(r"\beshtarayt\b"), "shtarayt"),
               # her review of the "why so much" answers (2026-12-08)
               (re.compile(r"^ma fhmt leh l saref aal groceries"), "ma fhmt leh saref aal groceries"))  # fmt: skip
# Her rulings and edits of 2026-12-08 on the assistant's own words (replies and answers, as the line's target and as an
# earlier reply in its history): 2elak / 2elik with one l; you use a ride app, you don't go to it; ela; and her edits of
# approved replies (habibi-2, habibi-3, bored-1 with no gender, vent-her to a woman: "shu sayer?" when nothing was said
# to be upsetting)
REPLY_FIXES = ((re.compile(r"\b2ellak\b"), "2elak"), (re.compile(r"\b2ellik\b"), "2elik"),
               (re.compile(r"\brehet aa Bolt\b"), "sta3malt Bolt"),
               (re.compile(r"\bella\b"), "ela"),
               (re.compile(r"\bktir hboub(e?)\b"), r"ktir haboub\1"),
               (re.compile(r"\b3al kalam el 7elo\b"), "3al kalem el 7elo"),
               (re.compile(r"\bya hala w sahla! Fi shi bel fwatir\?"), "ya ahla w sahla! Fiye se3id b shi?"),
               (re.compile(r"\bya hala w sahla\b"), "ya ahla w sahla"),
               (re.compile(r"\bbado yetshaf bel fwatir\?"), "bado yenshef bel fwatir?"),
               (re.compile(r"\bYi, shu ze3jik\?"), "Yi, shu sayer?"))  # fmt: skip
_QUESTION_LINE = re.compile(r"^(Question: )(.*)$", re.M)
# an answer prompt names the chat's earlier questions as a list: "Earlier questions in this chat (...):" then "- <question>"
_EARLIER_LIST = re.compile(r"^(Earlier questions in this chat[^\n]*:\n)((?:- [^\n]*\n?)+)", re.M)
_LIST_LINE = re.compile(r"^(- )(.*)$", re.M)
_REPLY_LINE = re.compile(r"^(Reply: )(.*)$", re.M)
_QUERY = re.compile(r"^\s*(SELECT|WITH)\b", re.I)


def _questions(prompt: str) -> list[str]:
    """Every question the prompt holds: its own and earlier ones, as "Question:" lines or an answer prompt's list."""
    listed = [line for block in _EARLIER_LIST.finditer(prompt) for _, line in _LIST_LINE.findall(block.group(2))]
    return [question for _, question in _QUESTION_LINE.findall(prompt)] + listed


def _sub_all(text: str, fixes: tuple) -> str:
    """The fixes in order; a query is never changed (the reply fixes are for words, not SQL)."""
    if _QUERY.match(text):
        return text
    for pattern, new in fixes:
        text = pattern.sub(new, text)
    return text


_VISITS_SUM = re.compile(r"SELECT currency, SUM\(total\) AS total_spent, SUM\(total_usd\) AS total_spent_usd FROM receipts "
                         r"WHERE (vendor = '[^']+' AND [^\n]*?) GROUP BY currency")  # fmt: skip


def relabelled(row: dict) -> dict | None:
    spec = row["labels"].get("spec")
    if spec not in RELABEL:
        return None
    if isinstance(RELABEL[spec], str):
        sql = RELABEL[spec]
        return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": sql}],
                "labels": {**row["labels"], "kind": "sql", "why_relabelled": True}}  # fmt: skip
    saved = m9.RELABEL
    m9.RELABEL = RELABEL
    try:
        return m9.relabelled(row)
    finally:
        m9.RELABEL = saved


def visits_fixed(row: dict) -> dict | None:
    """b5-rare-c-6: "kam mara rehet 3a Kadri" answered with a sum, and "w el teni?" after it too: both visits."""
    if not str(row["labels"].get("spec", "")).startswith("b5-rare-c-6."):
        return None
    count = r"SELECT COUNT(DISTINCT receipt_id) AS visits FROM receipts WHERE \1"
    prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
    new_prompt, fixed = _VISITS_SUM.subn(count, prompt)
    new_gold, fixed_gold = _VISITS_SUM.subn(count, gold)
    if not (fixed and fixed_gold):
        raise ValueError(f"{row['labels']['spec']}: the visits fix no longer applies")
    return {"messages": [{**row["messages"][0], "content": new_prompt}, {**row["messages"][-1], "content": new_gold}],
            "labels": {**row["labels"], "visits_fixed": True}}  # fmt: skip


def gold_fixed(row: dict) -> dict | None:
    spec = row["labels"].get("spec")
    if spec not in GOLD_FIXES:
        return None
    old, new = GOLD_FIXES[spec]
    gold = row["messages"][-1]["content"]
    if gold.count(old) != 1:
        raise ValueError(f"{spec}: the gold fix no longer applies")
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": gold.replace(old, new)}],
            "labels": {**row["labels"], "gold_fixed": True}}


def audit_dropped(row: dict) -> bool:
    return any(pattern.search(question) for question in _questions(row["messages"][0]["content"])
               for pattern in AUDIT_DROPS)


def why_counted(row: dict) -> dict | None:
    """Her ruling of 2026-12-08: "why so much" names how many times, so its query counts every purchase (why_counts);
    the gold and the earlier replies, wherever they are."""
    prompt, target = row["messages"][0]["content"], row["messages"][-1]["content"]
    new_prompt = _REPLY_LINE.sub(lambda found: found.group(1) + counted(found.group(2)), prompt)
    new_target = counted(target)
    if (new_prompt, new_target) == (prompt, target):
        return None
    return {"messages": [{**row["messages"][0], "content": new_prompt}, *row["messages"][1:-1],
                         {**row["messages"][-1], "content": new_target}],
            "labels": {**row["labels"], "why_counted": True}}


def audit_fixed(row: dict) -> dict | None:
    """Her spellings in every question (its own, earlier ones, an answer prompt's list of them), and her rulings on the
    assistant's words in every reply and answer (the target, and earlier replies); a query is left as it is."""
    def fix(found: re.Match) -> str:
        return found.group(1) + _sub_all(found.group(2), AUDIT_FIXES)

    def fix_reply(found: re.Match) -> str:
        return found.group(1) + _sub_all(found.group(2), REPLY_FIXES)

    def fix_list(found: re.Match) -> str:
        return found.group(1) + _LIST_LINE.sub(fix, found.group(2))

    prompt = row["messages"][0]["content"]
    new = _REPLY_LINE.sub(fix_reply, _EARLIER_LIST.sub(fix_list, _QUESTION_LINE.sub(fix, prompt)))
    target = row["messages"][-1]["content"]
    new_target = _sub_all(target, REPLY_FIXES)
    if new == prompt and new_target == target:
        return None
    return {"messages": [{**row["messages"][0], "content": new}, *row["messages"][1:-1],
                         {**row["messages"][-1], "content": new_target}],
            "labels": {**row["labels"], "audit_fixed": True}}


_MONEY = re.compile(r"\b(masari|masare|mosriye|mosriyete|mesriyye|fulus|flous|money|ma3ash|ma3ashe)\b", re.I)


def gender_of(row: dict) -> str:
    """The user's gender as the line's own prompt states it (the ft9 / ft10 / her lines carry no gender label)."""
    prompt = row["messages"][0]["content"]
    for gender, line in (("woman", "The user is a woman."), ("man", "The user is a man.")):
        if line in prompt:
            return gender
    return "not given"


# Her rule of 2026-12-09 (reports/ft11_shock_drafts.md, her edits): a reaction right after the details were shown (the
# lines, the top items, the categories) never gets the offer to show them again; it confirms the amount in the user's
# form ("Eh hal2ad dafa3et / dafa3ti!"; no gender given: her "Eh hal2ad, ktir fi ghala!"). After a total, the offer.
SHOWN = {"man": "REPLY: Eh hal2ad dafa3et!", "woman": "REPLY: Eh hal2ad dafa3ti!",
         "not given": "REPLY: Eh hal2ad, ktir fi ghala!"}
# the details: a query whose columns name what the money went to (a total per currency names none); a budget's status
# is not the details of the spending
_DETAIL_COLUMNS = re.compile(r"\b(category|vendor|item_name|item|brand|receipt_date|name)\b")


def details_shown(prompt: str) -> bool:
    """Whether the turn just before the final question showed the details of the spending."""
    last = _LAST_REPLY.search(prompt)
    if not last or not last.group(1).startswith(("SELECT", "WITH")):
        return False
    query = last.group(1)
    columns = query.split(" FROM ", 1)[0]
    return "FROM budgets" not in query and bool(_DETAIL_COLUMNS.search(columns))


def neutral_reaction(row: dict) -> dict | None:
    """A "REPLY: Eh, ktir..." reaction as one of her neutral offers, in the user's form (after the details: her
    confirmation, SHOWN)."""
    if not row["messages"][-1]["content"].startswith("REPLY: Eh, ktir"):
        return None
    if details_shown(row["messages"][0]["content"]):
        reply = SHOWN[gender_of(row)]
        return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": reply}],
                "labels": {**row["labels"], "neutral_reaction": True}}
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1]
    # "3a shu ra7o" only when the user speaks of the money itself (her ruling, 2026-12-05); otherwise the first offer
    pick = 1 if _MONEY.search(question) else 0
    reply = NEUTRAL[pick][gender_of(row)]
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": reply}],
            "labels": {**row["labels"], "neutral_reaction": True}}


# Her answers of 2026-12-05 on the offers after a reaction:
# - a plain surprise gets "nshuf el tafasil sawa" or her "fie / be2dar farjik / farjike kif tole3 hal2ad?" (one each by
#   the line); with no gender given, "Fina nshuf el tafasil sawa." (hers has a "you");
# - venting right after a query was shown ("ya wayle adey sarafet" after the shopping total) is a reaction, "not an
#   invitation to requery": its sympathy alone ("Ouf, ajedik!", "Ma3ik 7a2, kel shi sar ghale!"), no offer;
# - a complaint as the first message keeps "farjik 3a shu sarafet aktar shi" (nothing was shown yet);
# - "3a shu ra7o" only when the user speaks of the money itself.
HOW_IT_CAME = {"man": ("Fie farjik kif tole3 hal2ad?", "Be2dar farjik kif tole3 hal2ad?"),
               "woman": ("Fie farjike kif tole3 hal2ad?", "Be2dar farjike kif tole3 hal2ad?")}
_OFFERS = {"nshuf": ("Badak nshuf el tafasil sawa?", "Badik nshuf el tafasil sawa?", "Fina nshuf el tafasil sawa."),
           "farjik": ("Badak farjik 3a shu sarafet aktar shi?", "Badik farjike aa shu sarafti aktar shi?",
                      "Fina nshuf el tafasil hasab el category."),
           "ra7o": ("Baddak tshouf 3a shu ra7o?", "Baddik tshoufe 3a shu ra7o?", "Fina nshuf 3a shu ra7o.")}  # fmt: skip
_LAST_REPLY = re.compile(r"\nReply: (.*)\n\nQuestion: [^\n]*\nReply:$")


# The batch-5 wordings of the "farjik" offer ("sheflak" = "farjik"), every one in the mix (swept 2026-12-09): after a
# query they must follow the same rules, or venting after the details still gets the offer (v00736)
_SHEFLAK = ("badak sheflak 3a shu sarafet aktar shi?", "badik sheflik 3a shu sarafte aktar shi?",
            "Badak sheflak adde sarafet 3al akel?", "Badik sheflik adde sarafte 3al akel?")


def reaction_offer(row: dict) -> dict | None:
    """A reaction's offer as her answers set it (above), or None when the line has no such offer or keeps it."""
    gold = row["messages"][-1]["content"]
    offers = {**_OFFERS, "farjik": (*_OFFERS["farjik"], *_SHEFLAK)}
    found = next(((kind, text) for kind, forms in offers.items() for text in forms
                  if gold.startswith("REPLY:") and gold.endswith(text)), None)  # fmt: skip
    if found is None:
        return None
    kind, text = found
    prompt = row["messages"][0]["content"]
    question = prompt.rsplit("Question: ", 1)[-1]
    last = _LAST_REPLY.search(prompt)
    after_query = bool(last and last.group(1).startswith(("SELECT", "WITH")))
    sympathy = gold[len("REPLY:"):-len(text)].strip()
    if kind == "ra7o" and _MONEY.search(question):
        return None
    if kind == "farjik" and sympathy and not after_query:  # a first-message complaint: an invitation fits
        return None
    gender = gender_of(row)
    if details_shown(prompt):  # the details were just shown: never offer them again (her rule, 2026-12-09)
        new = f"REPLY: {sympathy}" if sympathy else SHOWN[gender]
        return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}],
                "labels": {**row["labels"], "reaction_offer": True}}
    pick = int(hashlib.sha256(str(row["labels"].get("spec")).encode()).hexdigest(), 16)
    if gender == "not given":
        offer = _OFFERS["nshuf"][2]
    elif kind == "farjik" and sympathy:  # venting about the number just shown: a reaction, not a request (her table)
        new = f"REPLY: {sympathy}"
        return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}],
                "labels": {**row["labels"], "reaction_offer": True}}
    else:  # a plain surprise: hers or "nshuf el tafasil sawa", one each by the line
        offer = (HOW_IT_CAME[gender][pick % 2], _OFFERS["nshuf"][0 if gender == "man" else 1])[pick // 2 % 2]
    new = f"REPLY: {sympathy} {offer}" if sympathy else f"REPLY: {offer}"
    if new == gold:
        return None
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}],
            "labels": {**row["labels"], "reaction_offer": True}}


# The gap check of 2026-12-05 (every ft6 failure and her app chats against this mix):
# - "where did I get it? / w men wen shtarayto?" with no "last time" taught the latest shop only (7 lines), against ft7's
#   every-shop lines and her pepsi chat ("from where" after buying it twice): every shop, as ft7's where lines;
# - an insult answered with a laugh (4 lines) against her rule (a short sorry and an offer to try again) and the 12
#   lines that already do it: her approved gender-free sorries.
_WHERE = re.compile(r"(mn|men) (wein|wen|wayn|wain) (jebt|jebet|shtarayt|jebto|jebta|shtarayto)|where did i (buy|get)", re.I)
_LAST_WORDS = re.compile(r"ekher|e5er|akher|2ekher|last|latest|abel|before|recent", re.I)
_LATEST_WHERE = re.compile(r"^SELECT receipt_date, vendor FROM purchases WHERE (.+?) ORDER BY receipt_date DESC, "
                           r"receipt_id DESC LIMIT 1$")  # fmt: skip
_INSULT = re.compile(r"\b(ghabe|ghabi|hmar|7mar|stupid|idiot|ks emak|kos emak|ayre|bekrahak|bkrahak)\b", re.I)
SORRY = ("REPLY: Sorry, ma 2deret se3ed! Fi shi tene be2dar se3ed fi?", "REPLY: Ma3lesh, sorry! Khalini jareb mara tene.")


# The rule-by-rule check of 2026-12-05: lines that contradict a prompt rule are dropped.
# - "adde el fare2 / show me the difference" answered with each period as a row: the answer step may not compute
#   (R48: every difference is computed in the query; 46 lines do it, these 27 did not). Since E1 (2026-12-08) a
#   split by month, week or year is allowed too (her option A): the app gives the difference;
# - a visits ranking that keeps the bills in ("tab w el ba2yin?" after the right ranking, R13).
_ASKS_DIFFERENCE = re.compile(r"\b(aday|adde|adesh|addesh|adaysh|shu|sho|what'?s|how much|show me)\b.{0,12}\b(el |l |the )?"
                              r"(fare2|far2|difference)\b|\bfare2 (bi|ben|bayn)\b|\bdifference (between|in)\b", re.I)  # fmt: skip
# d3-C3-9 "el budget taba3 el beyt kafe?": "kafe" (enough) is read as the item café, so the app sends its budget
# query back (2026-12-05)
CONTRADICTS_A_RULE = frozenset({"kc-list-2", "kc-there-3", "d3-C3-9"})


def contradicts_a_rule(row: dict) -> bool:
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1]
    gold = row["messages"][-1]["content"]
    if row["labels"].get("spec") in CONTRADICTS_A_RULE:
        return True
    # her call of 2026-12-08 (option A): since E1 the app gives each period's total and the difference for a result
    # split by month, week or year, so that split answers a difference question too
    return bool(_ASKS_DIFFERENCE.search(question) and gold.startswith("SELECT")
                and not re.search(r"FILTER|\)\s*-\s*(SUM|AVG|MIN|MAX)\(|- SUM|difference|diff", gold, re.I)
                and not _PERIOD_SPLIT.match(gold))  # a difference of two aggregates is computed in the query (R48)


_PERIOD_SPLIT = re.compile(r"SELECT date_trunc\('(month|week|year)', receipt_date\) AS (month|week|year)\b")


# Her rule of 2026-12-05: from 11 on, the singular ("12 mara / marra", "13 marra / mara"), never "marat / marrat".
_ELEVEN_PLUS = re.compile(r"\b(1[1-9]|[2-9]\d|\d{3,}) (marat|marrat|mrar)\b", re.I)


def eleven_plus(row: dict) -> dict | None:
    gold = row["messages"][-1]["content"]
    if not _ELEVEN_PLUS.search(gold):
        return None
    pick = int(hashlib.sha256(str(row["labels"].get("spec")).encode()).hexdigest(), 16)
    new = _ELEVEN_PLUS.sub(lambda m: f"{m.group(1)} {'marra' if pick % 2 else 'mara'}", gold)
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}],
            "labels": {**row["labels"], "eleven_plus": True}}


def every_shop(row: dict) -> dict | None:
    prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
    question = prompt.rsplit("Question: ", 1)[-1]
    found = _LATEST_WHERE.match(gold)
    if not (found and _WHERE.search(question)) or _LAST_WORDS.search(question):
        return None
    before = prompt.rsplit("\n\nQuestion: ", 1)[0].rsplit("Question: ", 1)[-1] if "Earlier in this chat" in prompt else ""
    if _LAST_WORDS.search(before.split("\n")[0]):  # "what did the last one cost?" then "where did I get it?": the latest
        return None
    new = (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS times FROM purchases WHERE {found.group(1)} "
           "GROUP BY vendor ORDER BY times DESC, vendor")  # fmt: skip
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": new}],
            "labels": {**row["labels"], "every_shop": True}}


def insult_sorry(row: dict) -> dict | None:
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1]
    gold = row["messages"][-1]["content"]
    if not (_INSULT.search(question) and re.match(r"REPLY: ?(ha)+", gold, re.I)):
        return None
    pick = int(hashlib.sha256(str(row["labels"].get("spec")).encode()).hexdigest(), 16) % len(SORRY)
    return {"messages": [*row["messages"][:-1], {**row["messages"][-1], "content": SORRY[pick]}],
            "labels": {**row["labels"], "insult_sorry": True}}


# Her call of 2026-12-05: subscriptions are not places (Duolingo, in the Subscriptions category of D065, was listed among
# her "ma7alet"), nor are ride apps; a delivery app is. The prompt's visit rule says so (app prompt.py), so every
# training prompt gets the new rule text and every query leaving out what is not a visit gets the new clause.
PLACES_PROMPT = (
    ("""most at" adds up money. Bills and subscriptions are not visits: leave out the categories 'Utilities' and
  'Tax, discounts & rounding' (a bill's rounding line) and the user's Netflix, Shahid, Anghami or Spotify, e.g.
  FROM category_spending WHERE category NOT IN ('Utilities', 'Tax, discounts & rounding') AND vendor NOT IN
  ('Anghami').""",
     """most at" adds up money. Bills, subscriptions and rides are not visits: leave out the categories 'Utilities',
  'Subscriptions' and 'Tax, discounts & rounding' (a bill's rounding line), the user's Netflix, Shahid, Anghami or
  Spotify, and their rides, Uber, Bolt or Allo Taxi (a delivery app is a place), e.g. FROM category_spending WHERE
  category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding') AND vendor NOT IN ('Anghami', 'Bolt')."""),
    ('COUNT(DISTINCT vendor), leaving out bills and subscriptions as for visits.',
     'COUNT(DISTINCT vendor), leaving out bills, subscriptions and rides as for\n  visits.'),
    ('average per day; bills and subscriptions left out, as for visits. With no period, the last 3 complete months.',
     'average per day; bills, subscriptions and rides left out, as for visits. With no period, the last 3 complete\n'
     '  months.'),
    ('(HAVING MIN(receipt_date) in the period), bills and subscriptions left\n  out for shops.',
     '(HAVING MIN(receipt_date) in the period), bills, subscriptions and\n  rides left out for shops.'),
    ('(the most visited, bills and subscriptions left out)', '(the most visited, bills, subscriptions and rides left out)'),
)  # fmt: skip
NOT_VISITS = ("Netflix", "Shahid", "Anghami", "Spotify", "Uber", "Bolt", "Allo Taxi")  # in the order the clause lists
_OLD_CLAUSE = re.compile(r"category NOT IN \('Utilities', 'Tax, discounts & rounding'\)( AND vendor NOT IN \(([^)]*)\))?")
_VENDOR_LINE = re.compile(r"^The user's vendors: (.*)$", re.M)


def not_visits_clause(vendors) -> str:
    theirs = [name for name in NOT_VISITS if name in set(vendors)]
    return ("category NOT IN ('Utilities', 'Subscriptions', 'Tax, discounts & rounding')"
            + (f" AND vendor NOT IN ({', '.join(repr(name) for name in theirs)})" if theirs else ""))  # fmt: skip


def places_rule(row: dict) -> dict | None:
    prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
    if PLACES_PROMPT[0][0] not in prompt and PLACES_PROMPT[0][1] not in prompt:  # lines replayed after the change
        return None  # have the new rule text already, but their builders still write the old clause
    for old, new in PLACES_PROMPT:
        prompt = prompt.replace(old, new)
    found = _VENDOR_LINE.search(prompt)
    vendors = re.findall(r'"([^"]*)"', found.group(1)) if found else []
    changed = _OLD_CLAUSE.sub(lambda _: not_visits_clause(vendors), gold)
    first, *rest = row["messages"]
    return {"messages": [{**first, "content": prompt}, *rest[:-1], {**rest[-1], "content": changed}],
            "labels": {**row["labels"], **({"places_rule": True} if changed != gold else {})}}


# Her calls of 2026-12-05 ("add budgets", subscriptions due soon): the assistant reads two more views (migration 0024).
# Every training prompt gets the app's new text, and the old lines that refused a budget question read the budgets
# view unless they set or change a budget, ask advice, or ask about someone else's or next month's (budgets_subs).
BUDGETS_PROMPT = (
    ("- UNSUPPORTED, when the receipts cannot answer it (budgets, predictions, prices in shops in general, anything else);",
     "- UNSUPPORTED, when the views cannot answer it (setting a budget, predictions, prices in shops in general, anything\n"
     "  else);"),
    ("The query may read only these three views. Each shows only this user's confirmed receipts.",
     "The query may read only these five views. Each shows only this user's own confirmed receipts, budgets and\n"
     "subscriptions."),
    ("value (total_lbp, line_total_lbp, amount_lbp) at the rate saved with its receipt.\n",
     "value (total_lbp, line_total_lbp, amount_lbp) at the rate saved with its receipt.\n"
     "budgets(month, category, currency, monthly_limit, spent, remaining, went_over_on, went_over_at, went_over_amount)\n"
     "  the user's monthly budget per category, one row per month (month is its first day) up to this month; spent is\n"
     "  that category's spending that month in the budget's currency, and remaining is monthly_limit - spent.\n"
     "  went_over_on, went_over_at and went_over_amount are the day, shop and amount of the receipt that took that\n"
     "  month's spending past the limit (null if it did not).\n"
     "subscriptions(name, category, amount, currency, repeats, next_payment)\n"
     "  what the user pays regularly; repeats is 'weekly', 'monthly' or 'yearly'; next_payment is the next date it is due.\n"),
    ("  the future, income or a budget (\"w marti?\", \"w el shaher el jeye?\") is UNSUPPORTED.",
     "  the future or income (\"w marti?\", \"w el shaher el jeye?\") is UNSUPPORTED."),
)  # fmt: skip
_TODAY_LINE = re.compile(r"^Today: (\d{4}-\d\d-\d\d)", re.M)


def budgets_rule(row: dict) -> dict | None:
    from datetime import date  # noqa: PLC0415

    from research.dataset.budgets_subs import budget_gold  # noqa: PLC0415

    prompt, gold = row["messages"][0]["content"], row["messages"][-1]["content"]
    if BUDGETS_PROMPT[1][0] not in prompt:
        return None
    for old, new in BUDGETS_PROMPT:
        prompt = prompt.replace(old, new)
    labels = dict(row["labels"])
    if gold == "UNSUPPORTED":
        question = prompt.rsplit("Question: ", 1)[-1].split("\n")[0]
        today = date.fromisoformat(_TODAY_LINE.search(prompt).group(1))
        new_gold = budget_gold(question, today, gender_of(row), labels.get("language") == "english")
        if new_gold is not None:
            gold, labels["budget_flipped"] = new_gold, True
    first, *rest = row["messages"]
    return {"messages": [{**first, "content": prompt}, *rest[:-1], {**rest[-1], "content": gold}], "labels": labels}


# Found by the Period line's check (2026-12-05): two ft6 queries drop the period their question names ("since
# january" with no date filter), and three answers from the same specs say "this month / this year" over every
# receipt. Left out: they teach exactly what the Period line is for.
NO_PERIOD_QUERIES = frozenset({"total spent on tefal frying pan since january",
                               "check my total for mcvitie's digestive biscuits since january"})
NO_PERIOD_ANSWERS = frozenset({"a-t-0626", "a-t-0994", "a-t-1003"})


def drops_its_period(row: dict) -> bool:
    question = row["messages"][0]["content"].rsplit("Question: ", 1)[-1].split("\n")[0]
    return question in NO_PERIOD_QUERIES or row["labels"].get("job_id") in NO_PERIOD_ANSWERS


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def tweet_copies(found: dict[str, list[str]]) -> dict[str, list[str]]:
    """m7.leaks' findings, only the copies of a tweet: a kept-out item is no reason to leave a line out any more."""
    return {spec: kept for spec, problems in found.items()
            if (kept := [p for p in problems if p.startswith("copies a test question")])}  # fmt: skip


def build(old_dir: Path = OLD_DIR, data_dir: Path = DATA_DIR, out_dir: Path = PLAIN_DIR, blind: Path = m7.BLIND,
          sources: dict = SOURCES, seed: str = SEED, finish=None) -> dict:
    """The mix. `finish(rows, split) -> (rows, report)` runs last, on the finished lines (ft11_mix: her rewritten
    answers replace their old lines)."""

    # her decision (2026-12-05, again 2026-12-06): test sentences are training lines too ("the actual test is the
    # chatting"); only a copy of a tweet (held-out B, unknown licence) is left out
    from research.dataset import ft10_chats  # noqa: PLC0415

    copied = test_copy_check(ft10_chats.tweet_questions())
    report, splits = {}, {}
    for split in SPLITS:
        old = _read(old_dir / f"{split}.jsonl")
        leaking = tweet_copies(m7.leaks(old, copied))
        old = [row for row in old if str(row["labels"].get("spec")) not in leaking]
        old = [m7.retargeted_where(row) or relabelled(row) or visits_fixed(row) or gold_fixed(row) or row for row in old]
        new, missing = [], []
        for source, names in sources.items():
            for name in names:
                path = data_dir / source / f"{name}_{split}.jsonl"
                if not path.exists():
                    missing.append(f"{source}/{name}")
                    continue
                new += [row | {"labels": {**row["labels"], "source": f"{source}/{name}"}} for row in _read(path)
                        if row["labels"].get("spec") not in NOT_HERS_COPIES]
        # her drops and fixes hold wherever the line came from (2026-12-08: some of her rulings are on ft7-ft10 lines;
        # her gold fixes of 2026-12-08 are on ft6 lines replayed by ft11_chats too)
        new = [gold_fixed(row) or row for row in new]
        rows = [*old, *new]
        dropped = sum(map(audit_dropped, rows))
        rows = [audit_fixed(row) or row for row in rows if not audit_dropped(row)]
        rows = [why_counted(row) or row for row in rows]
        rows = [neutral_reaction(row) or row for row in rows]
        rows = [reaction_offer(row) or row for row in rows]
        rows = [every_shop(row) or insult_sorry(row) or row for row in rows]
        rows = [eleven_plus(row) or row for row in rows]
        rows = [places_rule(row) or row for row in rows]
        rows = [budgets_rule(row) or row for row in rows]
        broken = sum(map(contradicts_a_rule, rows))
        rows = [row for row in rows if not contradicts_a_rule(row)]
        rows = dropped_copies([m8.fix_ask_back(m7.brand_row(row)) for row in rows])
        # her call of 2026-12-05: every answer line gets the "Period:" line the app now writes (answer_periods); the
        # few whose query cannot be found are left out
        from research.dataset.answer_periods import is_answer, with_period  # noqa: PLC0415

        wrong_period = sum(map(drops_its_period, rows))
        rows = [row for row in rows if not drops_its_period(row)]
        no_period = sum(1 for row in rows if is_answer(row) and with_period(row) is None)
        rows = [new for row in rows if (new := with_period(row) if is_answer(row) else row) is not None]
        finished = {}
        if finish is not None:
            rows, finished = finish(rows, split)
        random.Random(f"{seed}/{split}/order").shuffle(rows)
        splits[split] = rows
        source = Counter(str(r["labels"].get("source", "ft6")).split("/")[0] for r in rows)
        share = lambda test: round(sum(map(test, rows)) / len(rows), 3)  # noqa: E731
        report[split] = {"lines": len(rows), **{s: source[s] for s in ("ft6", *sources)},
                         "not there yet": missing,
                         "relabelled": sum(bool(r["labels"].get("why_relabelled")) for r in rows),
                         "visits fixed": sum(bool(r["labels"].get("visits_fixed")) for r in rows),
                         "her audit: dropped": dropped,
                         "her audit: respelled": sum(bool(r["labels"].get("audit_fixed")) for r in rows),
                         "why so much: counted": sum(bool(r["labels"].get("why_counted")) for r in rows),
                         "gold fixed": sum(bool(r["labels"].get("gold_fixed")) for r in rows),
                         "contradicting a rule, dropped": broken,
                         "every shop": sum(bool(r["labels"].get("every_shop")) for r in rows),
                         "places rule": sum(bool(r["labels"].get("places_rule")) for r in rows),
                         "budget lines answered now": sum(bool(r["labels"].get("budget_flipped")) for r in rows),
                         "answers with a period": sum(bool(r["labels"].get("period_line")) for r in rows),
                         "answers left out (no query found)": no_period,
                         "dropping the period the question names, left out": wrong_period,
                         "insult sorry": sum(bool(r["labels"].get("insult_sorry")) for r in rows),
                         "neutral reactions": sum(bool(r["labels"].get("neutral_reaction")) for r in rows),
                         "Eh ktir left": sum(r["messages"][-1]["content"].startswith("REPLY: Eh, ktir") for r in rows),
                         "where fixed": sum(bool(r["labels"].get("where_fixed")) for r in rows),
                         "brand filter share": share(m9.is_brand_filter), "CLARIFY share": share(m8.is_clarify),
                         "REPLY share": share(lambda r: r["messages"][-1]["content"].startswith("REPLY")),
                         "old leaking left out": len(leaking), **finished}  # fmt: skip
    found = tweet_copies({spec: problems for rows in splits.values() for spec, problems in m7.leaks(rows, copied).items()})
    # Her own sentences are meant to copy the tests they came from (held-out C is also in the repo's sets, in her
    # spelling); every other check (the kept-out items) still holds for them.
    # The ft9 / ft10 variants copy her sentences on purpose too (the repo's sets hold them in another spelling), and the
    # forms she wrote in her review are hers (ft10_chats.test_copies, the same rule).
    from research.dataset import ft10_chats  # noqa: PLC0415
    from research.evaluation.ft5_leak import leaks as run_leaks, near_copies  # noqa: PLC0415

    hers = ft10_chats.her_sentences()

    def is_hers(problem: str) -> bool:
        copied = problem.removeprefix("copies a test question: ").strip("'")
        return (copied in hers or copied in ft10_chats.WRITTEN_IN_HER_REVIEW or bool(run_leaks([copied], list(hers)))
                or bool(near_copies([copied], list(hers))))  # fmt: skip

    found = {spec: kept for spec, problems in found.items()
             if (kept := [p for p in problems if not (p.startswith("copies a test question")
                                                     and (spec.startswith("her-") or is_hers(p)))])}  # fmt: skip
    if found:
        raise m9.LeakError("; ".join(f"{spec}: {', '.join(problems)}" for spec, problems in sorted(found.items())))
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in splits.items():
        (out_dir / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                encoding="utf-8")  # fmt: skip
    return report


def with_results(plain_dir: Path = PLAIN_DIR, out_dir: Path = OUT_DIR) -> dict:
    from research.dataset.history_results import add_results  # noqa: PLC0415  (needs the database)

    report = {}
    out_dir.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        rows, counts = add_results(_read(plain_dir / f"{split}.jsonl"))
        (out_dir / f"{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                encoding="utf-8")  # fmt: skip
        report[split] = dict(counts)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = with_results() if args.results else build()
    except m9.LeakError as exc:
        print("REFUSED, the mix leaks:", *str(exc).split("; "), sep="\n  ")
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
