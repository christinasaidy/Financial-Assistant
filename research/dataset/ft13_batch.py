"""The ft13 batch (2026-12-10): what her app test of ft12 showed (reports/ft12_app_chat_review_2026-12-10.md), each
traced to the training data (reports/dataset_records/PROGRESS.md), in batches big enough to teach: under ~40 varied
lines a kind is not covered (agent_documentation/LESSONS.md, 13).

Talk (written in the man's form; the replay puts each user's own form):
- talkchain: long chats with several talk turns in a row, each reply fitting its own line and never one the chat
  already gave (talk after talk was 166 of 1,105 reply targets; in her long chat ft12 copied its earlier reply:
  "Hahaha, Deal!" x9, "Allah y3afiki" x6, "ana Claude" x3);
- identity: who it is (Fatourati, built on Qwen; never Claude or ChatGPT): 3 lines before;
- insults: a calm reply that offers to try again, never "Allah y3afik" or a joke: 4 lines before;
- feelings: tired, bored, fine, happy, "nice": a reply that fits, never "hahaha" to "ana ktir te3bene";
- y3afi: "Allah y3afik" only after "ya3tik el 3afye" and its kin; other openers get their own reply: 5 lines before;
- distress: "be2tol 7ale" and its kin: a serious, kind reply that names someone to talk to (Embrace, 1564); 0 before;
- shortfollow: a short unclear turn after an answer ("tyb", "k", "w?", "ya3ne?", "hmm"): asked back or answered
  as it means, never "Deal" (19 lines taught Deal for short closers).

Queries:
- boughtmost: the items bought most (times, receipts) against the items spent most on (money), in contrast;
- ordinals: "telet / reb3 / khames aktar" is that one place (LIMIT 1 OFFSET n-1), for items and shops;
- subs: a subscription entered by hand with no receipt (her Claude Max), now listed in the prompt.

    python -m research.dataset.ft13_batch --prepare   # every chat through the app (seed, hand subscriptions, run, remove)
    python -m research.dataset.ft13_batch --review    # -> reports/ft13_batch_review.md (her review)
    python -m research.dataset.ft13_batch --replay    # her reviewed chats -> data/ft13/batch_{train,validation}.jsonl
"""

import argparse
import json
import re
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app.domain.assistant.prompt import Gender
from research.dataset import build
from research.dataset import ft6_chats as c
from research.dataset import ft6_words as w
from research.dataset import ft11_rules  # noqa: F401  (registers ft10's, ft11's and the thin rules' builders)
from research.dataset import ft12_gaps  # noqa: F401  (its builders)

RAW_DIR = build.RAW_DIR / "ft13"
DRAFTS = (RAW_DIR / "drafts_talk.txt", RAW_DIR / "drafts_queries.txt", RAW_DIR / "drafts_answers.txt",
          RAW_DIR / "drafts_budgets.txt", RAW_DIR / "drafts_variants.txt",
          RAW_DIR / "drafts_afterinsult.txt", RAW_DIR / "drafts_thick.txt",
          RAW_DIR / "drafts_thickans.txt")  # talk, queries, the answer batch's chats,
# the budgets batch (2026-12-11), her review's spelling variants: a copy of a chat per variant, "<id>-vN" (2026-12-11),
# what the user does after an insult and its apology (her yes of 2026-12-11), and her new forms on many lines, written
# by hand (thick: talk and "I meant"; thickans: budgets, payments, places; her yes to reports/ft13_coverage_plan.md)
JOBS_FILE = RAW_DIR / "jobs.jsonl"
REVIEWED = RAW_DIR / "reviewed.json"
REVIEW_FILE = c.REVIEW_FILE.parent / "ft13_batch_review.md"
PARTS = ("talkchain", "identity", "insults", "feelings", "y3afi", "distress", "shortfollow", "boughtmost", "ordinals",
         "subs", "why", "budgetrows", "ghayro", "typos", "receipts", "budgets", "afterinsult", "imeant")  # fmt: skip
ALONE = ("identity", "insults", "feelings", "y3afi", "distress", "boughtmost", "ordinals", "subs", "why", "budgetrows",
         "typos", "receipts", "budgets")  # fmt: skip
TITLES = {"talkchain": "Long chats, talk after talk: a different reply each time",
          "identity": "Who it is: Fatourati, built on Qwen",
          "insults": "Insults: calm, offers to try again",
          "feelings": "Feelings: a reply that fits",
          "y3afi": "Allah y3afik only after ya3tik el 3afye",
          "afterinsult": "After an insult and the apology: fixed, asked back, calm, a new question, or dropped",
          "imeant": "\"2asdi / asdi / 2azdi ...\": the user fixes the question, no insult before it",
          "distress": "Distress: serious and kind, someone to talk to",
          "shortfollow": "A short unclear turn after an answer: asked back or answered, never Deal",
          "boughtmost": "Bought the most (times) against spent the most on (money)",
          "ordinals": "telet / rabe3 aktar: that one place",
          "subs": "A subscription entered by hand, with no receipt",
          "why": "Why so much: the lines, how many receipts, the real total",
          "budgetrows": "Every budget named, none left out",
          "ghayro": "w ghayro? after the top one: the next ones",
          "typos": "A misspelt name: the answer uses the right one",
          "receipts": "A list of item lines: the answer says how many receipts",
          "budgets": "Spent on a category this month: the budget when it has one, else the spending"}  # fmt: skip

# Subscriptions entered by hand in the app, with no receipt (her Claude Max): added through the app's own service
# right after the user is seeded. Only the subs part's users have them, and their chats never query subscriptions in
# an earlier turn, so the mix's "Result:" lines (which seed the users without these) cannot differ.
HAND_SUBSCRIPTIONS: dict[int, tuple[tuple[str, str, str, str], ...]] = {
    # user: (name, amount, currency, repeats)
    3: (("Claude Max", "100", "USD", "monthly"), ("iCloud+", "2.99", "USD", "monthly")),
    8: (("ChatGPT Plus", "20", "USD", "monthly"), ("YouTube Premium", "13.99", "USD", "monthly")),
    14: (("OSN+", "9.99", "USD", "monthly"), ("Amazon Prime", "69", "USD", "yearly")),
    21: (("Claude Pro", "20", "USD", "monthly"), ("Disney+", "7.99", "USD", "monthly")),
    33: (("Gym Abou Ali", "1500000", "LBP", "monthly"), ("Canva Pro", "119.99", "USD", "yearly")),
    29: (("Claude Max", "200", "USD", "monthly"), ("Adobe", "22.99", "USD", "monthly")),  # validation
    # ft14 G8 (12-13): her own case (#28), Netflix entered by hand with no receipt, so it is in the subscriptions and
    # not the vendors; users with no Netflix receipts and no chat that reads subscriptions (their answers cannot move)
    46: (("Netflix", "4.20", "USD", "monthly"), ("Claude Max", "100", "USD", "monthly")),
    37: (("Netflix", "4.20", "USD", "monthly"), ("Duolingo", "8.99", "USD", "monthly")),
}


def _next_payment(today: date, offset: int) -> date:
    """A due date a little after the user's today, different for each subscription."""
    return today + timedelta(days=3 + 9 * offset)


def add_hand_subscriptions(services, user_id: int, number: int) -> None:
    """The user's hand-entered subscriptions (HAND_SUBSCRIPTIONS), through the app, category Subscriptions."""
    from app.domain.shared.currency import Currency  # noqa: PLC0415
    from app.domain.subscriptions.subscription import Repeats, SubscriptionValues  # noqa: PLC0415

    today = w.user_data(number).today
    ids = {category.name: category.id for category in services.categories.list_all(user_id)}
    for offset, (name, amount, currency, repeats) in enumerate(HAND_SUBSCRIPTIONS.get(number, ())):
        services.subscriptions.create(user_id, SubscriptionValues(
            name, Decimal(amount), Currency(currency), Repeats(repeats), _next_payment(today, offset),
            ids.get("Subscriptions"), None))  # fmt: skip


# --- builders ---

GHAYRO = 5  # "w ghayro?" after the top N: the next 5 (the ones already shown left out)


def _place(a: str) -> str:
    """ "" -> the top one; "5" -> the top 5; "3rd" -> the third alone (LIMIT 1 OFFSET 2); "+1" -> the next ones after
    the first (LIMIT 5 OFFSET 1), for "w ghayro?" after an answer that showed the top one."""
    if not a:
        return " LIMIT 1"
    if a.startswith("+"):
        return f" LIMIT {GHAYRO} OFFSET {int(a[1:])}"
    if a.endswith(("st", "nd", "rd", "th")):
        return f" LIMIT 1 OFFSET {int(a[:-2]) - 1}"
    return f" LIMIT {int(a)}"


def _counted_place(counted: str, name: str, measure: str, a: str) -> str | None:
    """ "3rd" asked of a count (times bought, visits): the count in third place, with every name that has it. Counts
    tie often (q13-ordinals-40: one shop twice, eight once, so "the 4th" named one of the eight at random, her
    question of 2026-12-11); the names tied there share the place, so all of them are the answer. The count is the
    third row's (LIMIT 1 OFFSET 2, as a place is elsewhere). None for anything but a place."""
    if not a.endswith(("st", "nd", "rd", "th")):
        return None
    return (f"WITH counted AS ({counted}) SELECT {name}, {measure} FROM counted WHERE {measure} = (SELECT {measure} "
            f"FROM counted ORDER BY {measure} DESC LIMIT 1 OFFSET {int(a[:-2]) - 1}) ORDER BY {name}")


def b_topbought(a, p, s, d):
    """The items bought most: on the most receipts (times), bills, subscriptions and rides left out, as "what I usually
    buy" counts them (prompt.py); at a shop if one is named."""
    where = w._w(w._not_bills(d), w._shop(s, d) if s else "", p)
    counted = f"SELECT item_name, COUNT(DISTINCT receipt_id) AS times FROM purchases{where} GROUP BY item_name"
    return _counted_place(counted, "item_name", "times", a) or f"{counted} ORDER BY times DESC, item_name{_place(a)}"


def b_topspent(a, p, s, d):
    """The items spent most on: their USD total, most first (prompt.py's items rule)."""
    return (f"SELECT item_name, SUM(line_total_usd) AS total_spent_usd FROM purchases{w._w(w._shop(s, d) if s else '', p)} "
            f"GROUP BY item_name ORDER BY total_spent_usd DESC{_place(a)}")


def b_topshopnth(a, p, s, d):
    """The shop spent most at, by place: "3rd" is the third alone."""
    return (f"SELECT vendor, SUM(total_usd) AS total_spent_usd FROM receipts{w._w(p)} GROUP BY vendor "
            f"ORDER BY total_spent_usd DESC{_place(a)}")


def b_visitednth(a, p, s, d):
    """The place visited most, by place: visits, bills, subscriptions and rides left out; every place sharing it."""
    counted = _places(p, d).removesuffix(" ORDER BY visits DESC")
    return _counted_place(counted, "vendor", "visits", a) or _places(p, d) + _place(a)


def _places(p, d) -> str:
    """Visits by place with the prompt's rule: bills, subscriptions and rides left out (ft10_mix.not_visits_clause).
    ft6_words.b_places still writes the clause the older batches were recorded with (the mix renews their targets);
    answers drafted on its rows named a taxi as a place (her ft13 review, q13-ordinals-36: "allo taxi is not a
    place"), so the ft13 visits are recorded with the current clause."""
    from research.dataset.ft10_mix import not_visits_clause  # noqa: PLC0415 (ft10_mix imports the builders)

    return (f"SELECT vendor, COUNT(DISTINCT receipt_id) AS visits FROM category_spending"
            f"{w._w(not_visits_clause(d.shops), p)} GROUP BY vendor ORDER BY visits DESC")


c.BUILDERS.update({"topbought": b_topbought, "topspent": b_topspent, "topshopnth": b_topshopnth,
                   "visitednth": b_visitednth})  # fmt: skip
c.WHAT.update({"topbought": "the items bought most (times), {a}", "topspent": "the items spent most on, {a}",
               "topshopnth": "the shop spent most at, {a}", "visitednth": "the place visited most, {a}"})  # fmt: skip


# A budget asked about on a category with none this month (the budgets part): her rent ask-back's three forms
# (budgets_subs._NO_RENT, "ma 3endak budget lal ajar."), for any category word the user said.
_NO_BUDGET = re.compile(r"^CLARIFY: ma 3endak (budget lal [^.]+|wala budget hal shaher)\.$")


def no_budget_forms(text: str):
    """The man / woman / not-given forms of "ma 3endak budget lal X." (or "ma 3endak wala budget hal shaher.", a user
    with no budget at all), or None for any other reply."""
    from research.dataset.genders import Forms  # noqa: PLC0415

    found = _NO_BUDGET.match(text)
    if found is None:
        return None
    rest = found.group(1)
    return Forms(text, f"CLARIFY: ma 3endik {rest}.", f"CLARIFY: ma fi {rest}.")


def read_drafts(paths: tuple[Path, ...] = DRAFTS) -> list:
    """Every chat of the drafts files there are; an id may be used once across them."""
    chats = [chat for path in paths if path.exists() for chat in c.read_drafts(path, PARTS, ALONE)]
    for turn in (turn for chat in chats for turn in chat.turns if turn.form == "CLARIFY"):
        if (forms := no_budget_forms("CLARIFY: " + turn.gold.split(";", 1)[1].strip())) and forms not in c.LOCAL_FORMS:
            c.LOCAL_FORMS.append(forms)
    seen: set[str] = set()
    for chat in chats:
        if chat.id in seen:
            raise c.DraftError(f"chat {chat.id} in two drafts files")
        seen.add(chat.id)
    return chats


# --- the talk replies' own checks (ft6_talk's, for a batch whose replies are written out, not keyed) ---

TALK_PARTS = ("talkchain", "shortfollow", "identity", "insults", "feelings", "y3afi", "distress", "afterinsult")
DISTRESS_LONGEST = 170  # a distress reply names someone to talk to and the line: longer than a texting reply
# an opinion on a price or on how much was spent ("why so much" gives reasons, never this: her rule of 2026-12-09)
_OPINION = re.compile(r"(?<![\w])(ghala|ghali|ghale|ghalye|rkhis|rkhise|cheap|expensive|overpriced|too much)(?![\w])",
                      re.IGNORECASE)  # fmt: skip
# "ana <adjective>": the user's own gender (her table D, and the spellings the ft13 lines use)
_SPEAKER = {Gender.WOMAN: ("te3bene", "ta3bene", "zah2ane", "zeh2ane", "zhe2ane", "na3sane", "jou3ane", "mabsoute",
                           "mabsuta", "7azine", "hazine", "mniha", "ze3lane", "metdaye2a", "mdaye2a"),
            Gender.MAN: ("te3ben", "ta3ban", "te3ban", "zah2an", "zeh2an", "zhe2an", "na3san", "jou3an", "mabsout",
                         "mabsut", "7azin", "hazin", "hazeen", "ze3lan", "metdaye2", "mdaye2")}  # fmt: skip


def _speaker_words(question: str, gender: Gender) -> list[str]:
    """The "ana <word>" adjectives in a question that are not the user's gender (none at all for a user with none)."""
    wrong = [w for g, words in _SPEAKER.items() if g is not gender for w in words]
    return re.findall(r"(?<![\w])ana (?:ktir |so )?(" + "|".join(wrong) + r")(?![\w])", question, re.IGNORECASE)


# Replies she wrote the same on many chats on purpose (her ft13 review, 2026-12-11: every insult gets her apology).
HER_REPEATED = frozenset({"reply;Sorry iza ma 3reft jewbak mazbout!", "reply;Sorry if my answer didn't help.",
                          "reply;Sorry to hear you feel that way."})


def base_id(ident: str) -> str:
    """The chat a spelling copy was made from ("t13-identity-17-v2" -> "t13-identity-17")."""
    return re.sub(r"-v\d+$", "", ident)


def talk_problems(chats: list) -> dict[str, list[str]]:
    """Each talk chat's problems: a reply used more than twice in the batch, one too long, one with a form she
    replaced or an opinion on prices, and a user line in the other gender's "ana <adjective>"."""
    from research.dataset import ft6_talk  # noqa: PLC0415
    from research.dataset.users import gender_of  # noqa: PLC0415

    talk = [chat for chat in chats if chat.part in TALK_PARTS]
    # a copy of a chat with one spelling changed (her variants, "<id>-vN") is the same exchange: counted once
    texts = Counter(gold for gold, _ in {(turn.gold, base_id(chat.id)) for chat in talk for turn in chat.turns
                                         if turn.form in ("REPLY", "CLARIFY")})  # fmt: skip
    problems: dict[str, list[str]] = {}
    for chat in talk:
        found = []
        longest = DISTRESS_LONGEST if chat.part == "distress" else ft6_talk.LONGEST
        for turn in chat.turns:
            if turn.form not in ("REPLY", "CLARIFY"):
                found += [f"speaker word for a {gender_of(chat.user).value} user: {w}"
                          for w in _speaker_words(turn.question, gender_of(chat.user))]  # fmt: skip
                continue
            body = turn.gold.split(";", 1)[1]
            if texts[turn.gold] > ft6_talk.MOST_COPIES and turn.gold not in HER_REPEATED:
                found.append(f"used {texts[turn.gold]} times: {body}")
            if len(body) > longest:
                found.append(f"{len(body)} characters: {body}")
            found += [f"replaced form {w!r}: {body}" for w in ft6_talk.NEVER_IN_REPLY if w in body.lower()]
            found += [f"opinion {m.group(1)!r}: {body}" for m in _OPINION.finditer(body)]
            found += [f"speaker word for a {gender_of(chat.user).value} user: {w}"
                      for w in _speaker_words(turn.question, gender_of(chat.user))]  # fmt: skip
        if found:
            problems[chat.id] = found
    return problems


def shown_before(arg: str) -> int:
    """How many places of a ranking a turn showed: "3" its top 3, "2nd" up to the 2nd, "+N" 5 more after N, "" one."""
    if arg.startswith("+"):
        return int(arg[1:]) + 5
    return int(re.sub(r"(st|nd|rd|th)$", "", arg)) if arg else 1


def skip_problems(chats: list) -> dict[str, str]:
    """A "w ghayro?" turn ("+N") skips what the turn before it showed, of the same ranking (2026-12-11: "aktar 3
    items" then "fi ghayron?" was drafted +1, and its answer repeated two of the three)."""
    problems = {}
    for chat in chats:
        for before, turn in zip(chat.turns, chat.turns[1:]):
            kind, arg, *rest = turn.gold.split(";") + [""]
            earlier_kind, earlier_arg, *_ = before.gold.split(";") + [""]
            if arg.startswith("+") and kind == earlier_kind and int(arg[1:]) != shown_before(earlier_arg):
                problems[chat.id] = f"{turn.question!r} skips {arg[1:]}, the turn before showed {shown_before(earlier_arg)}"
    return problems


def combined_jobs(out: Path = JOBS_FILE) -> Path:
    """The three drafts files' jobs (--prepare --only talk|queries|answers) in one file, for the review and the replay."""
    parts = [RAW_DIR / f"jobs_{name}.jsonl" for name in ("talk", "queries", "answers", "budgets", "variants", "afterinsult", "thick",
                                                   "thickans")]
    missing = [p.name for p in parts if not p.exists()]
    if missing:
        raise c.DraftError(f"run --prepare --only for: {missing}")
    out.write_text("".join(p.read_text(encoding="utf-8") for p in parts), encoding="utf-8")
    return out


def new_forms_section() -> str:
    """Her review of the new replies' woman and neutral forms (genders.FT13_TALK)."""
    from research.dataset.genders import FT13_TALK  # noqa: PLC0415

    lines = ["", "## New replies in their three forms (all new: name any wrong form)", "",
             "| reply | to a man | to a woman | gender not given |", "|---|---|---|---|"]
    for key, forms in FT13_TALK.items():
        lines.append(f"| {key} | {forms.man.removeprefix('REPLY: ')} | {forms.woman.removeprefix('REPLY: ')} | "
                     f"{forms.not_given.removeprefix('REPLY: ')} |")
    return "\n".join(lines) + "\n"


REVIEWED_BY_HER = True  # her reviews of 2026-12-11: ft13_batch_review, after_review, thick_review (+ 2azde), budgets_review
UNREVIEWED: tuple[str, ...] = ()
# "w ba3den?" after a total or a count: the app's what-else (follow_ups.rest_of) needs a name column, so it hands
# these to the model, and the chat's question back is the example. ft6_chats' warning cannot see the columns.
MODEL_ANSWERS_WHAT_ELSE = frozenset({"t13-shortfollow-18", "t13-shortfollow-38"})


def app_takes(inputs: Path = RAW_DIR / "answer_inputs.json") -> frozenset[str]:
    """The chats whose last turn the app answers itself ("w ghayro?" straight after a query: assistant_service's
    _what_else), as ft13_answers recorded them. The model never sees that turn at the SQL step, so it is no SQL line;
    its answer is (ft13_answers)."""
    if not inputs.exists():
        raise c.DraftError("run ft13_answers --inputs first")
    return frozenset(x["id"] for x in json.loads(inputs.read_text(encoding="utf-8")) if x.get("what_else"))


def write_reviewed(chats: list | None = None, path: Path = REVIEWED, taken: frozenset[str] | None = None) -> int:
    if not REVIEWED_BY_HER:
        raise c.DraftError("the ft13 batch waits for her review (reports/ft13_batch_review.md)")
    chats = read_drafts() if chats is None else chats
    taken = app_takes() if taken is None else taken
    reviewed = {chat.id: [turn.question for turn in chat.turns] for chat in chats
                if chat.id not in UNREVIEWED and chat.id not in taken}  # fmt: skip
    path.write_text(json.dumps(reviewed, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(reviewed)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--prepare", "--review", "--replay"):
        mode.add_argument(flag, action="store_true")
    parser.add_argument("--only", choices=("talk", "queries", "answers", "budgets", "variants", "afterinsult", "thick", "thickans"), help="--prepare one drafts file, into its own jobs file")
    args = parser.parse_args(argv)
    if args.prepare:
        paths, jobs_file = DRAFTS, JOBS_FILE
        if args.only:
            paths, jobs_file = (RAW_DIR / f"drafts_{args.only}.txt",), RAW_DIR / f"jobs_{args.only}.jsonl"
        chats = read_drafts(paths)
        for ident, found in talk_problems(chats).items():
            print("talk problem", ident, "; ".join(found))
        for ident, found in skip_problems(chats).items():
            print("skip problem", ident, found)
        jobs = c.prepare(chats, jobs_file, after_seed=add_hand_subscriptions)
        failed = [job for job in jobs if not job["passed"]]
        print(len(jobs), "chats;", len(failed), "not passed")
        for job in failed:
            bad = next((t for t in job["turns"] if not t["outcome"]["passed"]), job["turns"][-1])
            print(" ", job["id"], bad["question"], "->", bad["outcome"])
    elif args.review:
        c.review(c.read_jobs(combined_jobs()), REVIEW_FILE, read_drafts(), TITLES, "The ft13 batch: her app test of ft12",
                 app_takes=app_takes() | MODEL_ANSWERS_WHAT_ELSE)
        from research.dataset import ft13_answers, why_answers  # noqa: PLC0415

        with REVIEW_FILE.open("a", encoding="utf-8") as out:
            out.write(new_forms_section())
            out.write(ft13_answers.review_section())
            out.write(why_answers.review_section())
        print("written", REVIEW_FILE)
    else:
        print(write_reviewed(), "reviewed chats")
        print(c.replay(REVIEWED, combined_jobs(), build.DATA_DIR / "ft13", "batch", "ft13_batch"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
