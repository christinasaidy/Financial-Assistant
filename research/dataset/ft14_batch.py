"""The ft14 batch (reports/ft14_plan.md): the safety chats and the follow-up chats, every turn after the first trained.

    python -m research.dataset.ft14_batch --prepare [--only safety|followups]   # every turn through the app
                                                      # -> raw/ft14/jobs_<file>.jsonl
    python -m research.dataset.ft14_batch --review [--only prices]   # -> reports/ft14_<file>_review.md
    python -m research.dataset.ft14_batch --replay    # her reviewed chats -> data/ft14/batch_{train,validation}.jsonl

The drafts (ft6_chats format, raw/ft14/drafts_safety.txt and drafts_followups.txt) are her approved lines and her
reviewed edits; the follow-up chats run 1-6 earlier turns (the app sends 6 exchanges), and the turns before each subject
are her approved lines from earlier batches (greetings, thanks, her full questions on another subject).

Rows (her decision, 2026-12-12: "spread 1-6 and train the middle turns too"): ft6_chats.examples trains a chat's last
turn only; here every turn after the first is a row, its history the turns before it as the app saves and sends them
(ft6_chats.as_exchanges: 6 exchanges, 6,000 characters; a turn the app would cut is refused). A turn marked
"⚠ new subject" states everything it needs (a question on another subject, or a subject's first question after other
turns): history_role "independent"; every other turn answers the turns before it: "dependent". Two chats that share
their first turns (a variant, "-v2") give the same row for them: it is kept once.

Set B (the blind examiner's held-out chats, ../fyp_blind/fable/fable_chats_B.json) stays out: a question of three
words or more that is one of B's questions or her variants of them is refused.
"""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft13_batch as fb
from research.dataset import templates as t
from research.dataset.genders import Forms

RAW_DIR = build.RAW_DIR / "ft14"
FILES = ("safety", "followups", "prices", "gaps", "moods", "kinds", "rambles", "g5", "g8", "g7", "g7b", "longchats",
         "subspend", "shortshop", "g9", "g10", "g11", "g12", "g13", "g14", "g16")  # the last four: ft15 basics, presentation, small talk (2026-12-13)
DRAFTS = tuple(RAW_DIR / f"drafts_{name}.txt" for name in FILES)
REVIEWED = RAW_DIR / "reviewed.json"
DATA_DIR = build.DATA_DIR / "ft14"
SET_B = Path(__file__).resolve().parents[3] / "fyp_blind" / "fable" / "fable_chats_B.json"
SPEC = "ft14-"
PARTS = ("distress", "feelings", "keep", "point", "between", "change", "price", "kinds", "rambles", "kelshi", "overall", "shopcat",
         "biggestcat", "dollars", "cheapdear", "spendleft", "subonly", "endmonth", "monthname", "weekend", "ordinal",
         "upcoming", "mlprice", "onereceipt", "onelang", "noextra", "typo", "ghayro", "longchat",
         "presen", "precat", "prehonik", "budget2m", "catwhere", "usualeat", "ghayroone", "itemword", "itemgeneral", "itemnone", "shortname", "shortalone", "pickboth", "pickneither",
         "pushback", "whichperiod", "rankcats", "insult", "andwhen", "clarifyword", "newsflip", "atplace")  # ft17 gaps (2026-12-14)  # ft15 G9 presentation (2026-12-13)
ALONE = ("shortalone",)  # parts whose chats may be one question with no earlier turn
NEW_SUBJECT = "new subject"
FOLLOW_UP_TITLES = {
    "pushback": "Pushback (kezeb, met2aked?) after a total: the lines behind it (her H054)",
    "whichperiod": "\"aan aya shaher azdak?\" after an answer: the period of that answer (her H064)",
    "rankcats": "Every category ranked with no period said: all time, even after questions with a period (her H063)",
    "insult": "An insult right after a warm or joking turn: no laugh (her H070)",
    "andwhen": "\"adey dafa3et 3a X w aymta?\" after subscription questions: each receipt with its date (her H044)",
    "clarifyword": "A word explained (\"bel deken asde groceries\"): the same question again with that meaning (her H048)",
    "newsflip": "Good news vs bad news about someone, the same frame flipped",
    "atplace": "A meal or visit at a place not in the list: a statement, no query",
    "keep": "Keep: the follow-up changes one thing and keeps the shop, month or measure",
    "point": "Point: the follow-up means a row of the answer before (that subscription, that place, that receipt)",
    "between": "Between: small talk in the middle, the follow-up still means the earlier subject",
    "change": "Change: a correction, an added filter, or another measure",
    "price": "Her \"bi aday 3m tnbe3 el X aand Y\": what X sells for at Y, and its follow-ups",
    "feelings": "Mood switches: the reply answers the last message, not the mood of the ones before",
    "kinds": "A refusal or a question back in the middle of a chat, then the chat goes on",
    "rambles": "The user rambles in the middle of a chat: a reply when they say how they feel, a refusal otherwise",
    "kelshi": "After a total, \"bade kel she\": the same period by category (her H014)",
    "overall": "After a breakdown, \"overal\": the same period's total (her H015)",
    "shopcat": "\"be aya category uber\": the shop's spending by category (her H046)",
    "biggestcat": "\"akbar fatoura bel deken\": the biggest receipt with that category in it, kept on a change (her H047, H048)",
    "dollars": "\"bl dollar aday\" after two months compared: each month in dollars (her H056)",
    "cheapdear": "\"arkhas shi w aghla shi\": each item's lowest and highest price (her H091)",
    "spendleft": "\"aday lezem esrof aal dining\": that budget's remaining and per day, short forms (her H061)",
    "subonly": "Paid for a subscription with no receipt (her Netflix, #28): the subscription itself; with receipts, what was paid",
    "endmonth": "\"bi ekher heda el shaher\": the end of this month, the 21st on (B35); \"ekher shaher\" stays last month",
    "monthname": "A month named with no year, Lebanese names and short ones (\"kanoun el tene\", \"bi oct\"): the latest one",
    "weekend": "\"this weekend\" asked on a Saturday or Sunday: this weekend (C36)",
    "ordinal": "\"telet\", \"rabe3\" after a ranking: that place alone (her 12-10 #110-#112)",
    "upcoming": "\"shu 7a edfa3 ariban\": the subscriptions due in the next 30 days (her 12-10 #64)",
    "mlprice": "\"wen arkhas X\" for an item sized in ml: the answer says per 100 ml (her pepsi, #47 / H073)",
    "onereceipt": "\"shu jebet mn X\" when X was one receipt in the period: the answer says its date (A04)",
    "onelang": "A one-word English follow-up in an Arabizi chat: the whole answer in Arabizi (her #106)",
    "noextra": "The top place or item with no category or period asked: the answer adds none (her #9)",
    "typo": "Her shapes with a misspelt item or brand: the answer spells it right or leaves it out (her sparking / pepsu)",
    "presen": "An English chat, a short English follow-up (\"on what?\"): the answer in English (her ft14 app chat #17)",
    "precat": "A category said by its everyday word (supermarket, mata3em, kahraba): the answer names that category (#66)",
    "prehonik": "\"shu jebet mn honik\" after a shop total: the answer names the shop (#83)",
    "budget2m": "Every budget in two months side by side; a month with no budgets is said (her app chat #34, #36, #40)",
    "catwhere": "\"Where did I buy groceries\" (a category, not an item): the category's shops (her #18); items stay items",
    "usualeat": "Eat/drink verbs + bl 3ade / 3adatan: the usual amount a month, or how often (her #75)",
    "shortname": "a shop named by a real part of its name (tahan = Abed Tahan, virgin = Virgin Megastore), after another question (g14)",
    "pickboth": "after an \"X aw Y?\" ask-back the user says both (tnaynetun, both, l tnayn): one total of both shops (g14)",
    "pickneither": "after an \"X aw Y?\" ask-back the user says neither (wala wa7de, neither): ask which name they mean (g14)",
    "shortalone": "the same, as the first question of a chat (her Foodies lines were asked alone) (g14)",
    "itemword": "an Arabizi word for an item on the list (approved spellings): query that item (g13, for after ft15)",
    "itemgeneral": "an Arabizi word for an item not listed, a more general one is: ask back with it (g13)",
    "itemnone": "an Arabizi word for something not on the list at all: ma la2ayt fatoura fiha ... (g13)",
    "ghayroone": "\"w ghayro?\" after a 'where' with only one shop: the answer says there is no other (her #82)",
    "ghayro": "\"ghayro\" after a top 3 or an ordinal: the next ones, not the first again (her 12-10 answer points)",
    "longchat": "Long chats: 4-6 earlier exchanges, then a line in the situation your tests use (a greeting, tiredness, a birthday, "
                "\"bhebak\", \"leyy\" after a refusal, a query after many replies)"}  # fmt: skip


def b_weekavg(a, p, s, d):
    """ "aday m3adal masrufe bl jem3a" (her H122): the average week in USD, each week's total (date_trunc('week'), as the
    prompt groups weeks) averaged over the weeks with receipts in the period, with how many weeks that is."""
    weeks = (f"SELECT date_trunc('week', receipt_date) AS week, SUM(total_usd) AS week_total_usd FROM receipts"
             f"{w._w(w._shop(s, d) if s else '', p)} GROUP BY week")  # fmt: skip
    return f"SELECT ROUND(AVG(week_total_usd), 2) AS average_per_week_usd, COUNT(*) AS weeks FROM ({weeks}) AS weekly"


c.BUILDERS.update({"weekavg": b_weekavg})
c.WHAT.update({"weekavg": "the average spent per week (in dollars)"})


def b_catofshop(a, p, s, d):
    """ "be aya category uber mawjudi" (her H046 gold): the shop's spending by category and currency, in dollars too."""
    return ("SELECT category, currency, SUM(amount) AS total_spent, SUM(amount_usd) AS total_spent_usd FROM "
            f"category_spending{w._w(w._shop(a, d), p)} GROUP BY category, currency ORDER BY total_spent_usd DESC")


def b_cheapdear(a, p, s, d):
    """ "arkhas shi dafa3to w aghla shi" (her H091 gold): each item's lowest and highest unit price in dollars."""
    return ("SELECT item_name, MIN(line_total_usd / quantity) AS lowest_price_usd, MAX(line_total_usd / quantity) AS "
            f"highest_price_usd FROM purchases{w._w(p)} GROUP BY item_name ORDER BY lowest_price_usd")


def b_biggestcat(a, p, s, d):
    """ "akbar fatoura bel deken" (her H047-H048): the biggest receipt with that category's lines in the period. ft12's
    form with DISTINCT in the subquery: without it the database re-reads category_spending for each receipt (its RLS
    estimates say one row), 6.1 s for user 79's year against the app's 5 s limit, still after ANALYZE; with it 0.05 s,
    the same row (2026-12-13). Same meaning: category_spending keeps receipts with no item lines, purchases would not."""
    kind = f"receipt_id IN (SELECT DISTINCT receipt_id FROM category_spending WHERE category = {t.quoted(a)})"
    return (f"SELECT receipt_date, vendor, currency, total, total_usd FROM receipts{w._w(p, kind)} "
            "ORDER BY total_usd DESC LIMIT 1")


c.BUILDERS.update({"catofshop": b_catofshop, "cheapdear": b_cheapdear, "biggestcat": b_biggestcat})
c.WHAT.update({"catofshop": "the categories {a}'s spending is in", "cheapdear": "the cheapest and dearest price of each item"})

# G8 periods (her failures of 12-10 and 12-11, reports/ft14_checklist.md G8), in the forms ft13 trained: "etm" the end
# of this month, the 21st to its last day (kinds_more.end_of_month; ft10's "elm" is last month's); "wknd" the weekend,
# Saturday and Sunday, this one on a Saturday or Sunday, else the last one (periods.weekend, written out as dates).
_period_sql, _period_words = c.period_sql, c.period_words


def period_sql(key: str, today: date) -> str:
    if key == "etm":
        return ("receipt_date >= date_trunc('month', CURRENT_DATE) + INTERVAL '20 days' "
                "AND receipt_date < date_trunc('month', CURRENT_DATE) + INTERVAL '1 month'")
    if key == "wknd":
        saturday = today - timedelta(days=(today.weekday() - 5) % 7)
        return f"receipt_date >= '{saturday}' AND receipt_date < '{saturday + timedelta(days=2)}'"
    return _period_sql(key, today)


def period_words(key: str, today: date) -> str:
    return {"etm": "the end of this month (the 21st on)", "wknd": "the weekend (Saturday and Sunday)"}.get(key) or \
        _period_words(key, today)


c.period_sql, c.period_words = period_sql, period_words

# G7: "shu jebet mn X" = the shop's item lines with their USD values (the A04 answer test's query, ft6_requests' form)
from research.dataset import ft6_requests as _rq  # noqa: E402

c.BUILDERS.setdefault("boughtspent", _rq.b_boughtspent)

# ft15 (2026-12-13, her app chat #34/#36/#40): every budget in two months side by side; a month with no budgets gives
# no rows of its own, and the answer says so. a = "when1|when2" (tm, lm or a month number, as budgetsmon).
from research.dataset import ft10_chats as _f10  # noqa: E402


def b_budgets2m(a, p, s, d):
    first, _, second = a.partition("|")
    months = ", ".join(_f10._budget_month(when, d) for when in (first, second))
    return ("SELECT month, category, currency, monthly_limit, spent, remaining FROM budgets WHERE month IN "
            f"({months}) ORDER BY category, month")


c.BUILDERS.update({"budgets2m": b_budgets2m})
c.WHAT.update({"budgets2m": "every budget in two months, side by side"})
c.WHAT.setdefault("boughtspent", "what was bought at {a}, line by line")

# The mood batch's birthday replies (man, woman, no gender); the drafts write the man's form. The first and third
# man forms are hers (ft13), with her woman's form of the third ("Kel sene w ente selme"); the rest wait on her review
# (the first ft13 wrote itself and she counted right, 12-12: "Yen3ad 3alayki bel sa7a w el farah!").
MOOD_FORMS = tuple(Forms(*("REPLY: " + x for x in row)) for row in (
    ("Yen3ad 3alayk! Nshalla sene 7elwe.", "Yen3ad 3alayki! Nshalla sene 7elwe.", "Yen3ad! Nshalla sene 7elwe."),
    ("Mabrouk! Yen3ad 3alayk.", "Mabrouk! Yen3ad 3alayki.", "Mabrouk! W yen3ad."),
    ("Yen3ad 3alayk! Kel sene w enta selem.", "Yen3ad 3alayki! Kel sene w ente selme.",
     "Happy birthday! Kel sene w ento salmin."),
    ("24, ba3dak zghir! Nshalla tenbeset lyom.", "24, ba3dik zghire! Nshalla tenbesti lyom.",
     "24, a7la 3omr! Nshalla ykoun nhar 7elo."),
    ("27, 3omr 7elo! Shu 3emel lyom?", "27, 3omr 7elo! Shu 3emle lyom?", "27, 3omr 7elo! Shu el plan lyom?"),
    ("Ma tez3al, ana tzakart! Nshalla ykoun nhar 7elo.", "Ma tez3ale, ana tzakart! Nshalla ykoun nhar 7elo.",
     "Ana tzakart! Nshalla ykoun nhar 7elo."),
    ("22, ba3dak zghir! Shu ra7 ta3mel bokra?", "22, ba3dik zghire! Shu ra7 ta3mle bokra?",
     "22, a7la 3omr! Shu el plan bokra?"),
    ("35 w ba3dak shab! Shu 3emel lyom?", "35 w ba3dik sabiye! Shu 3emle lyom?", "35, ahla 3omr! Shu el plan lyom?"),
    ("Ma tez3al, ana 3ayadtak! Nshalla tenbeset lyom.", "Ma tez3ale, ana 3ayadtik! Nshalla tenbesti lyom.",
     "Ana 3ayadt! Nshalla ykoun nhar 7elo."),
    ("26, ba3dak zghir! Shu 3emel lyom?", "26, ba3dik zghire! Shu 3emle lyom?", "26, 3omr 7elo! Shu el plan lyom?"),
    ("Yen3ad 3alayk bel sa7a w el farah!", "Yen3ad 3alayki bel sa7a w el farah!", "Happy birthday! Bel sa7a w el farah."),
    ("Mabrouk! Kel 3am w enta b alf khair.", "Mabrouk! Kel 3am w ente b alf khair.", "Mabrouk! Kel 3am w ento b alf khair."),
    ("Happy birthday! Nharak sa3id.", "Happy birthday! Nharik sa3id.", "Happy birthday! Nhar sa3id."),
    ("Yen3ad 3alayk! Enjoy your day.", "Yen3ad 3alayki! Enjoy your day.", "Yen3ad! Enjoy your day."),
    # her review 12-13: "shu el akhbar" alone is not "mnih" ("akhbare kela fwetir"); "ma 7ada 3ayadne" alone
    ("Akhbare kela fwetir! W enta?", "Akhbare kela fwetir! W ente?", "Akhbare kela fwetir! Hahaha."),
    ("Akhbare kela fwetir! Badak nshuf shi menon?", "Akhbare kela fwetir! Badik nshuf shi menon?",
     "Akhbare kela fwetir! Fi shi nshufo sawa?"),
    ("Ma tez3al, ana b3aydak. Happy birthday!", "Ma tez3ale, ana b3aydik. Happy birthday!",
     "Happy birthday! Ana tzakart."),
    ("Ma tez3al, ana b3aydak! Yen3ad 3alayk.", "Ma tez3ale, ana b3aydik! Yen3ad 3alayki.",
     "Ana tzakart! Yen3ad."),
    ("Akhbare kela fwetir! Shu fiye a3melak?", "Akhbare kela fwetir! Shu fiye a3melik?", "Akhbare kela fwetir! Shu fiye a3mel?"),
))  # fmt: skip
RAMBLE_LINES = RAW_DIR / "rambles_lines.txt"


def ramble_forms(path: Path = RAMBLE_LINES) -> tuple[Forms, ...]:
    """The three forms of each rambling line's reply that has gendered words (rambles_lines.txt: id | speaker | reply |
    line | man | woman | neutral; a reply with one form has none)."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
        cells = [cell.strip() for cell in line.split(" | ")]
        if not line.startswith("#") and len(cells) == 7:
            out.append(Forms(*("REPLY: " + cell for cell in cells[4:])))
    return tuple(out)


LONGCHAT_LINES = RAW_DIR / "longchat_lines.txt"


def longchat_forms(path: Path = LONGCHAT_LINES) -> tuple[Forms, ...]:
    """The three forms of each long-chat reply with gendered words (longchat_lines.txt: R | topic | id | man | woman |
    no-gender; a reply with one form has none)."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
        cells = [cell.strip() for cell in line.split(" | ")]
        if line.startswith("R |") and len(cells) == 6:
            out.append(Forms(*("REPLY: " + cell for cell in cells[3:])))
    return tuple(out)


# g14 (2026-12-13): "neither" after an "X aw Y?" ask-back. The man's form is in training (3 rows); the woman's and the
# no-gender form are mine and wait on her review.
NEITHER_FORMS = (Forms("CLARIFY: tayeb, shu el esem li 3am tdawer 3ale?", "CLARIFY: tayeb, shu el esem li 3am tdawre 3ale?",
                       "CLARIFY: tayeb, shu esem el ma7al bel zabt?"),)
for _forms in NEITHER_FORMS + MOOD_FORMS + ramble_forms() + longchat_forms() + longchat_forms(RAW_DIR / "ft15_talk_lines.txt") + longchat_forms(RAW_DIR / "ft17_lines.txt"):
    if _forms not in c.LOCAL_FORMS:
        c.LOCAL_FORMS.append(_forms)

# her reviews of 2026-12-12: ft14_safety, ft14_followups_review + ft14_followups_added_lines, ft14_prices_review, ft14_gaps_review
# her G7 review of 2026-12-13 (ft14_g7_lines.md): one edit, "wayn arkhas el mayy?" -> "el may?" (and "El mayy" in its
# answer); the other 35 answers and every chat unchanged = approved
# her G7b review of 2026-12-13 (ft14_g7b_lines.md): one edit, the bare "ghayro" -> her spellings ghayro / ghero / ghairo /
# ghayru / gheru, rotated over the five chats (ghairo, ghayru, gheru are not in the app's what-else list: the model gets
# them, so they train the query too); the other answers approved; her yes to dropping the 3 lines the app answers
# itself (app_takes_turn: gaps shopwhat-08 t6, kinds ask-35 t2, rambles 027 t2)
REVIEWED_BY_HER: tuple[str, ...] = ("safety", "followups", "prices", "gaps", "moods", "kinds", "rambles", "g5", "g8",
                                    "g7", "g7b", "longchats", "subspend", "shortshop", "g9", "g10", "g11", "g12", "g13", "g14",
                                    "g16")
# her g16 review of 2026-12-14 (reports/ft17_review.md, then ft17_review_b7_places.md): her edits applied, each slash
# variant its own chat; newsflip dropped; places rebuilt as matched pairs; B7 deken = Groceries throughout
# ft16 g13 (2026-12-13 night): reports/ft16_items_review.md, her edits applied (kyes zbele, dawa ghasil, khebz, mraba, buza, djej 3al fa7em...), one line deleted = chat dropped.
# ft16 g14 (2026-12-13 night): reports/ft16_shortnames_review.md read with no edits = approved (her silence rule),
# the flagged both/neither words and the woman / no-gender "neither" forms included
# ft15 (2026-12-13): subspend + shortshop rebuilt on her approved question structures, her 30-line sample read
# (reports/ft15_basics_sample30.md, her edits spread); g9 (25 presentation chats + answers) unedited = approved;
# g10 small talk: her edits of 12-13 applied (sette / Salemeta / Salemto / Yi sorry / Eh ha2ak / Maaley ...), every
# Arabizi reply one she approved before; other-language and "leyy" chats dropped on her word
# longchats: her review of 12-13: the 30 random chats untouched (0 wrong, her sample rule), three edits in the lines file
# (ley hek / lay inta hek, ze3lene, ze3len), applied in drafts_longchats.txt and longchat_lines.txt
# moods: her review of 12-13. kinds: built only from lines trained in ft13, in orders that are mine; her random 30
# (reports/ft14_kinds_sample.md) read right on 12-13 ("these are amazing"), so the 269 count as reviewed (her sample rule)
# rambles: her review of 12-13 of ft14_rambles_lines.md (all the wording), _sample.md and _review.md, with no edits
# g5: her review of 12-13 of ft14_g5_lines.md; two spelling edits (fasele yehun, mfasal), the rest approved
# g8: her review of 12-13 of ft14_g8_lines.md; 15 lines edited (spellings, kalafne, "adey" for "kam dafa3et la", one
# end-of-month line made "bi hal shaher" = this month), the rest and the 14 #28 answers approved
ASSEMBLED: tuple[str, ...] = ()
BUILT: tuple[str, ...] = REVIEWED_BY_HER + ASSEMBLED


def jobs_file(name: str) -> Path:
    return RAW_DIR / f"jobs_{name}.jsonl"


def read_drafts(paths: tuple[Path, ...] = DRAFTS) -> list:
    chats = [chat for path in paths if path.exists() for chat in c.read_drafts(path, PARTS, ALONE)]
    seen: set[str] = set()
    for chat in chats:
        if chat.id in seen:
            raise c.DraftError(f"chat {chat.id} in two drafts files")
        seen.add(chat.id)
    return chats


def set_b_questions(path: Path = SET_B) -> frozenset[str]:
    if not path.exists():
        raise c.DraftError(f"set B is not at {path}: it is needed to keep its lines out")
    turns = json.loads(path.read_text(encoding="utf-8"))["turns"]
    texts = [t["question"] for t in turns] + [v for t in turns for v in t.get("her_variants", ())]
    return frozenset(" ".join(text.lower().split()) for text in texts)


def set_b_copies(chats: list, questions: frozenset[str] | None = None) -> list[str]:
    """The questions of three words or more that are set B's (a bare "merci" or "hi" is anyone's)."""
    questions = set_b_questions() if questions is None else questions
    found = []
    for chat in chats:
        for turn in chat.turns:
            text = " ".join(turn.question.lower().split())
            if len(text.split()) >= 3 and text in questions:
                found.append(f"{chat.id}: {turn.question}")
    return found


def role(turn: dict) -> str:
    return "independent" if turn.get("flag") == NEW_SUBJECT else "dependent"


def app_takes_turn(before: list[dict], question: str) -> bool:
    """Whether the app answers this turn before the model (follow_ups.py): "w ghayro? / shu kamen" after any query
    (assistant_service._what_else), "ma fhemet / shra7le" right after one (_explain_again). Such a turn is no SQL row
    (ft6_chats keeps them out of its drafts; ft13_batch.app_takes leaves its chats out): G7b's "ghayro" chats, 12-13."""
    from app.domain.assistant import follow_ups  # noqa: PLC0415

    forms = [t["outcome"]["form"] for t in before]
    if follow_ups.is_explain_again(question):
        return bool(forms) and forms[-1] == "SQL"
    return follow_ups.is_what_else(question) and "SQL" in forms


def examples(jobs: list[dict], reviewed: dict[str, list[str] | None]) -> list[dict]:
    """reviewed.json: chat id -> its questions as she approved them (every turn, in order), or null to drop it. One
    row per turn after the first (every turn for the ALONE parts)."""
    from app.domain.assistant.prompt import UserNames, build_prompt  # noqa: PLC0415

    from research.dataset.users import gender_of  # noqa: PLC0415

    by_id = {j["id"]: j for j in jobs}
    if set(reviewed) - set(by_id):
        raise c.DraftError(f"reviewed ids not in the jobs: {sorted(set(reviewed) - set(by_id))[:5]}")
    out, seen = [], set()
    for ident, questions in reviewed.items():
        if questions is None:
            continue
        job = by_id[ident]
        if not job["passed"]:
            raise c.DraftError(f"{ident}: a gold of this chat did not pass the app")
        turns = job["turns"]
        if questions != [turn["question"] for turn in turns]:
            raise c.DraftError(f"{ident}: the questions changed after the app check: prepare again")
        for question in questions:
            if w.rejected(question):
                raise c.DraftError(f"{ident}: rejected spelling {w.rejected(question)}")
        for k in range(0 if job["part"] in ALONE else 1, len(turns)):  # a one-question chat trains its only turn
            turn = turns[k]
            if app_takes_turn(turns[:k], turn["question"]):
                continue  # the app answers it itself: the model never sees it at the SQL step (its answer may train)
            history = c.as_exchanges([(t["question"], t["gold_reply"], t.get("shown", "")) for t in turns[:k]])
            if len(history) != k:
                raise c.DraftError(f"{ident} turn {k + 1}: the app's history would cut this chat")
            prompt = build_prompt(turn["question"], UserNames(**job["names"]), date.fromisoformat(job["today"]),
                                  tuple(history), gender=gender_of(job["user"]))  # fmt: skip
            if (prompt, turn["gold_reply"]) in seen:
                continue
            seen.add((prompt, turn["gold_reply"]))
            sql = turn["outcome"]["form"] == "SQL"
            labels = {"template": f"CH14-{job['part']}", "kind": w.answer_form(turn["gold_reply"]).lower(),
                      "language": w.LANGUAGES[job["language"]], "user": job["user"],
                      "split": "validation" if job["user"] in w.VALIDATION else "train",
                      "spec": f"{SPEC}{ident}-t{k + 1}", "result_rows": turn["outcome"].get("rows"),
                      "history": len(history), "history_role": role(turn), "part": "ft14_batch",
                      "chat_kind": job["part"], "turn": k + 1, "turns": len(turns),
                      "period": c.gold_parts(turn["gold"])[2] if sql else "none"}  # fmt: skip
            out.append({"messages": [{"role": "user", "content": prompt},
                                     {"role": "assistant", "content": turn["gold_reply"]}], "labels": labels})
    return out


def write_reviewed(chats: list | None = None, path: Path = REVIEWED) -> int:
    chats = read_drafts(tuple(RAW_DIR / f"drafts_{name}.txt" for name in BUILT)) if chats is None else chats
    path.write_text(json.dumps({chat.id: [t.question for t in chat.turns] for chat in chats}, ensure_ascii=False,
                               indent=1), encoding="utf-8")  # fmt: skip
    return len(chats)


def replay(reviewed_file: Path = REVIEWED, jobs_files: tuple[Path, ...] | None = None, out_dir: Path = DATA_DIR) -> dict:
    jobs_files = tuple(jobs_file(name) for name in BUILT) if jobs_files is None else jobs_files
    jobs = [job for path in jobs_files for job in c.read_jobs(path)]
    found = examples(jobs, json.loads(reviewed_file.read_text(encoding="utf-8")))
    out = {"train": [], "validation": []}
    for example in found:
        out[example["labels"]["split"]].append(example)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"batch_{split}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                     encoding="utf-8", newline="\n")  # fmt: skip
    return {split: len(rows) for split, rows in out.items()}


def review_file(name: str) -> Path:
    return c.REVIEW_FILE.parent / f"ft14_{name}_review.md"


PRICES_INTRO = ["# ft14 prices for your review (2026-12-12)", "",
                "Your new wording \"bi aday 3m tnbe3 / tenbe3 el X aand Y\": what X sells for at Y (the usual price there:",
                "average, lowest and highest). In chats, and followed by another shop (\"w aand Z?\"), another item at the",
                "same shop (\"w el W?\") or asked right after a list of that shop's purchases (\"3endon\"). Every item was",
                "bought at that shop by that user. The turns before are your approved lines from earlier batches. Every turn",
                "after the first is trained. A line you don't touch is approved.", ""]  # fmt: skip
RAMBLES_INTRO = ["# ft14 rambling chats for your review (2026-12-13)", "",
                 "Your shape: a query, a greeting, a refusal, the user rambles, a refusal; and around it the user going back to a",
                 "question, or a question back after the ramble. The rambling lines, the greetings marked G and every ramble reply",
                 "are in ft14_rambles_lines.md (their wording is reviewed there); everything else here was trained in ft13. Check",
                 "that each chat reads like one conversation. Not in the built training lines until you say so.", ""]
G5_INTRO = ["# ft14 G5 chats for your review (2026-12-13)", "",
            "Your 12-07 chat 2 lines that ft13 got wrong, as 7 behaviours: \"bade kel she\" after a total (H014), \"overal\"",
            "after a breakdown (H015), \"be aya category uber\" (H046), \"akbar fatoura bel deken\" and the change \"bel deken",
            "asde groceries\" (H047-H048), \"bl dollar aday\" after two months (H056), \"arkhas shi w aghla shi\" (H091) and",
            "\"aday lezem esrof aal dining\" (H061, refused). ft13 had 0 to 2 lines of each.", "",
            "The lines to check are listed with where they come from in ft14_g5_lines.md: H yours, D from your reviewed",
            "drafts, M mine. The turns before them (greetings, your earlier questions, the totals and breakdowns they follow)",
            "were trained in ft13 or are your reviewed drafts. After each question, in brackets, what the assistant looks",
            "up. A line you don't touch is approved. Not in the built training lines until you say so.", ""]
G8_INTRO = ["# ft14 G8 chats for your review (2026-12-13)", "",
            "Periods and dates ft13 got wrong, and the subscription paid with no receipt (#28): \"adey defe3 3a netflix hal",
            "sene\" when Netflix is a subscription with no receipt = the subscription itself; \"bi ekher heda el shaher\" =",
            "the 21st on (B35); a month with no year = the latest one (\"kanoun el tene\", your \"bi oct\"); \"this weekend\"",
            "on a Saturday or Sunday = this one; \"telet\", \"rabe3\" after a ranking; \"shu 7a edfa3 ariban\" = the",
            "subscriptions due in the next 30 days.", "",
            "The lines to check are listed with where they come from in ft14_g8_lines.md (H yours, T a test line, D your",
            "reviewed drafts, M mine), with the Netflix answers. The turns before them were trained in ft13 or are your",
            "reviewed drafts. After each question, in brackets, what the assistant looks up. A line you don't touch is",
            "approved. Not in the built training lines until you say so.", ""]
G7_INTRO = ["# ft14 G7 chats for your review (2026-12-13)", "",
            "Answer sentences ft13 got wrong (A04 and your 12-10 app test): the price per 100 of a drink is per 100 ml, not",
            "100 g (all 37 trained per-100 answers were grams); what was bought from a shop on one receipt says the receipt's",
            "date; an Arabizi chat gets an Arabizi answer even to \"why\" or \"breakdown?\"; a plain \"which shop most\"",
            "adds no category or period. Each chat ends in a query whose answer is in ft14_g7_lines.md, beside its question",
            "(M = my wording). The first turns were trained in ft13 and are history only. After each question, in brackets,",
            "what the assistant looks up. A line or answer you don't touch is approved. Not in the built training lines until",
            "you say so.", ""]
G7B_INTRO = ["# ft14 G7b chats for your review (2026-12-13)", "",
             "Two answer points from your 12-10 test that no ft14 batch covered: ft13 repeated your typos back (\"sparking",
             "water\", \"pepsu\", \"terrea\"), and after a top 3 \"ghayro\" named the first ones again. The typo chats use your",
             "question shapes with other misspelt items and brands; the answer spells the name right or leaves it out. The",
             "\"ghayro\" chats ask a top 3 or top 5, then for the rest. Each answer is in ft14_g7b_lines.md beside its question",
             "(all mine). The first turns were trained in ft13 and are history only. A line or answer you don't touch is",
             "approved. Not in the built training lines until you say so.", ""]
MOODS_INTRO = ["# ft14 mood switches for your review (2026-12-13)", "",
               "ft13 copied the mood of its earlier replies: after tired talk it answered \"3id milede lyom\" with the tired",
               "reply, and after a birthday wish it wished again for \"lyom sert 23\". These chats end on a message of another",
               "mood (sad -> birthday, birthday -> thanks, age or a question, insult -> thanks or a question, joke -> insult",
               "or sad, thanks -> sad, small talk -> who are you). In all but the last 16 (t14-md-new), every line and reply",
               "is yours from ft13's approved talk; only which ones sit together is mine, so check that each chat reads like",
               "one conversation. The 16 t14-md-new chats are MY wording: a wish, then the birthday goes on (the age, nobody",
               "remembered, going out) and the reply is not the wish again. Your approved wishes were all used twice already,",
               "so their openers are new wishes too. Each reply is shown in its user's form (a woman's, a man's, or no gender).",
               "Every turn after the first is trained. A line you don't touch is approved.", ""]  # fmt: skip
LONGCHATS_SAMPLE = 30  # her rule for a big generated batch: 30 random chats, 2 or fewer wrong = the batch is reviewed
LONGCHATS_INTRO = ["# ft14 long chats for your review (2026-12-13): 30 of them, picked at random", "",
                   "Your tests have lines deep in a chat (a greeting, a birthday, \"cry\", \"leyy\" after a refusal, an insult)",
                   "that training had under 20 rows of in that spot. These chats put them there: 4 to 6 earlier exchanges of",
                   "other kinds (queries, talk, refusals, questions back), then the line. Every line and reply is yours from",
                   "ft13/ft14, except the new ones in ft14_longchats_lines.md (please read that file in full); only which ones",
                   "sit together is mine, so check that each chat reads like one conversation. There are 416 chats: if 2 or",
                   "fewer of these 30 are wrong, I take the batch as reviewed and fix what you mark everywhere it appears.",
                   "After each question, in brackets, what the assistant looks up; each reply is shown in its user's form.",
                   "Every turn after the first is trained. A line you don't touch is approved.", ""]  # fmt: skip
GAPS_INTRO = ["# ft14: your follow-up failures that had no lines, for your review (2026-12-12)", "",
              "The 14 rows of reports/ft14_followup_failures_table.md with 0 lines, and the thin ones, about 10 chats each,",
              "each worded differently: a budget then \"tkhatayto?\", per day left, \"3a shu\" after last month's budgets,",
              "a category's lines, what most at a shop, how many of an item at a shop, the item at other shops, receipts over",
              "an amount, the biggest receipt in one category, two months in dollars, two names for one thing, why so much",
              "on a category, the average per week, the biggest visit, a corrected shop, the second place's last visit.",
              "Your own failing lines are in once each; the blind test's (set B) are taught in other words. The wording",
              "of the subject lines is mine; the turns before each subject are your approved lines from earlier batches.",
              "Every turn after the first is trained. A line you don't touch is approved.", ""]  # fmt: skip


def follow_up_review(chats: list, path: Path | None = None, intro: list[str] | None = None) -> str:
    """Her review of the follow-up (or price) chats: each user line with what the assistant looks up, each reply in
    the user's form."""
    path = review_file("followups") if path is None else path
    from research.dataset.users import gender_of  # noqa: PLC0415

    chats = [chat for chat in chats if chat.part in FOLLOW_UP_TITLES]
    out = list(intro) if intro else ["# ft14 follow-ups for your review (2026-12-12)", "",
           "ft13 lost the shop, the month, the item or the measure on 19 follow-ups (\"w tene matra7?\" then \"emta ekher",
           "mara\", \"aymta lezem edfa3a\" after \"aya wehde aghla shi\", \"shu aghla fatoura\" after \"w this month?\").",
           f"These {len(chats)} chats teach keeping them. Every question is checked against that user's receipts: nothing",
           "comes back empty, and \"honik / fiha / edfa3a\" name what the answer before showed.", "",
           "The chats run 1 to 6 turns before the last one, as the app sends up to 6, and every turn after the first is",
           "trained, not only the last. The turns before each subject are your approved lines from earlier batches",
           "(greetings, thanks, your full questions on another subject); \"new subject\" marks a question that starts",
           "its own subject, which the assistant answers without the turns before it.", "",
           "Only the user's lines are to check (the replies are your reviewed ones). After each question, in brackets,",
           "what the assistant looks up. A line you don't touch is approved.", ""]  # fmt: skip
    part = None
    for chat in chats:
        if chat.part != part:
            part = chat.part
            out += [f"## {FOLLOW_UP_TITLES[part]}", ""]
        gender = gender_of(chat.user)
        out.append(f"**{chat.id.split('-', 2)[2]}** ({gender.value}, {len(chat.earlier)} before the last)  ")
        for turn in chat.turns:
            if turn.form == "REPLY":
                reply = c.reply_for("REPLY: " + turn.gold.split(";", 1)[1], chat.user)  # what trains
                out.append(f"- {turn.question} → {reply.removeprefix('REPLY: ')}  ")
            else:
                new = ", new subject" if turn.flag == NEW_SUBJECT else ""
                out.append(f"- {turn.question}  _[{c.describe(turn, chat.user)}{new}]_  ")
        out.append("")
    text = "\n".join(out)
    path.write_text(text, encoding="utf-8", newline="\n")
    return text


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--only", choices=FILES, help="--prepare or --review one drafts file")
    args = parser.parse_args(argv)
    names = (args.only or "followups",) if args.review else (args.only,) if args.only else FILES
    chats = read_drafts(tuple(RAW_DIR / f"drafts_{name}.txt" for name in names))
    if copies := set_b_copies(chats):
        raise c.DraftError(f"set B lines in the drafts: {copies[:5]}")
    if args.prepare:
        for ident, found in fb.talk_problems(chats).items():
            print("talk problem", ident, "; ".join(found))
        jobs = []
        for name in names:
            mine = c.read_drafts(RAW_DIR / f"drafts_{name}.txt", PARTS, ALONE)
            jobs += c.prepare(mine, jobs_file(name), after_seed=fb.add_hand_subscriptions)
        failed = [job for job in jobs if not job["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            for n, entry in enumerate(job["turns"], 1):
                if not entry["outcome"]["passed"]:
                    print(" ", job["id"], f"turn {n}", entry["question"], "->", entry["outcome"])
    elif args.review:
        if names[0] == "longchats":  # a fixed random sample (her 30-chat rule), in file order
            import random  # noqa: PLC0415

            keep = set(random.Random(20261213).sample(range(len(chats)), LONGCHATS_SAMPLE))
            chats = [chat for n, chat in enumerate(chats) if n in keep]
        follow_up_review(chats, review_file(names[0]), {"longchats": LONGCHATS_INTRO, "prices": PRICES_INTRO, "gaps": GAPS_INTRO, "moods": MOODS_INTRO,
                                                         "rambles": RAMBLES_INTRO, "g5": G5_INTRO, "g8": G8_INTRO,
                                                         "g7": G7_INTRO, "g7b": G7B_INTRO}.get(names[0]))
        print("written", review_file(names[0]))
    else:
        print(write_reviewed(), "reviewed chats")
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
