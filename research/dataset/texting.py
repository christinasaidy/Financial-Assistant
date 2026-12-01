"""Batch 5: approved questions typed the way people text (the audit's sloppy-English gap, 2026-11-23).

    python -m research.dataset.texting --plan     # the approved lines drawn, to write versions for
    python -m research.dataset.texting --replay   # -> data/batch5/texting_{split}.jsonl

Real users type on an iPhone: "how much spnt at spinnys last mnth", "wat did i buy 2day??". The training English was
clean, so approved English and mixed questions (batches 2-4; SQL, CLARIFY and UNSUPPORTED, no earlier turn) are
typed again with the SAME meaning, on the same row: same user, split, day, names and stored answer; only the
question changes. The written versions are in raw/batch5/texting/written.json, one style each, rotated:

- lower: all lower case, no punctuation;            - short: texting short forms (u, ur, pls, wat, 2day, mnth ...);
- dropped: little words left out ("how much spent at spinneys last month"; English lines only);
- typo: doubled / swapped / missing letters (spnt, mounth, recipts);
- shop: the shop typed loosely (lower case, or a spelling the catalogue has, so the shop swap still finds it);
- spam: "??" / "..." / "?!".

Meaning first (`problems`): after undoing the short forms, typos and loose shop names, every word of the approved
question is still there (only little words may go, and only in English lines), nothing new comes in but "pls" /
"thx"-like fillers, the numbers are the same, no typo is a real word ("lost" for "last"), and in a mixed line only
English words change. A version that fails is refused, never written. Arabizi-only lines are out of scope.
"""

import argparse
import json
import math
import random
import re
from collections import Counter
from pathlib import Path

from app.domain.assistant.prompt import build_prompt

from research.dataset import build
from research.dataset.answers_build import REJECTED
from research.dataset.fixes import wrong_gold
from research.dataset.genders import UnformedReply
from research.dataset.rerender import UnreadablePrompt, read_prompt, rerender
from research.dataset.shop_names import SHOPS, WORD_NAMES, referenced
from research.dataset.users import gender_of

RAW_DIR = build.RAW_DIR / "batch5" / "texting"
WRITTEN_FILE = RAW_DIR / "written.json"
DATA_DIR = build.DATA_DIR / "batch5"
SEED = "fyp-dataset/batch5-texting"
BATCHES = ("batch2", "batch3", "batch4")
KINDS = ("sql", "clarify", "unsupported")
# Lines wanted per (split, language): about 135 train / 15 validation, two thirds English, kinds as in the data.
QUOTAS = {("train", "english"): {"sql": 63, "clarify": 16, "unsupported": 11},
          ("train", "mixed"): {"sql": 31, "clarify": 8, "unsupported": 6},
          ("validation", "english"): {"sql": 7, "clarify": 2, "unsupported": 1},
          ("validation", "mixed"): {"sql": 3, "clarify": 1, "unsupported": 1}}  # fmt: skip
SPARE = 0.25  # drawn beyond the quota, for lines that cannot be typed loosely without a doubt
STYLES = ("lower", "short", "dropped", "typo", "shop", "spam")
MOST_SHARE = 0.25  # no style in more than a quarter of the lines
_PHARMACY = re.compile(r"pharmac|saydali", re.IGNORECASE)  # "the pharmacy" turns on the question's words: left out
_DROPPED_LABELS = ("user", "split", "spec", "part", "history")
ECHOED = ("C1", "C2", "C5")  # "I couldn't find halloumi / Grand Cinemas / gifts": the name the user typed

# --- what a texting spelling stands for (undone before the meaning checks) ---
SHORT_FORMS = {
    "u": "you", "ur": "your", "pls": "please", "plz": "please", "hw": "how", "wat": "what", "wht": "what",
    "whats": "what is", "wats": "what is", "whts": "what is", "thx": "thanks", "rn": "now", "2day": "today",
    "mnth": "month", "mnths": "months", "wk": "week", "wks": "weeks", "wknd": "weekend", "yr": "year", "yrs": "years",
    "b4": "before", "w/": "with", "coz": "because", "cuz": "because", "abt": "about", "hv": "have", "smth": "something",
    "yday": "yesterday", "r": "are", "avg": "average", "min": "minimum", "max": "maximum", "thru": "through",
    "jan": "january", "feb": "february", "apr": "april", "aug": "august", "sept": "september", "oct": "october",
    "nov": "november", "dec": "december", "sat": "saturday", "sun": "sunday",
}  # fmt: skip
# Typos used in the versions (doubled / swapped / missing letters), each of one English word: typo -> the word.
TYPOS = {
    "detergant": "detergent", "recipts": "receipts", "reciepts": "receipts", "novmber": "november", "recnt": "recent",
    "purchse": "purchase", "purchace": "purchase", "rnage": "range", "peice": "piece", "teusday": "tuesday",
    "bougth": "bought", "subscripton": "subscription", "yesteday": "yesterday", "todya": "today", "todday": "today",
    "sumary": "summary", "wieght": "weight", "semster": "semester", "beter": "better", "budjet": "budget",
    "buyng": "buying", "salry": "salary", "salery": "salary", "yaer": "year", "spendng": "spending", "tme": "time",
    "strat": "start", "higest": "highest", "resturant": "restaurant", "octobr": "october", "payed": "paid",
    "spnt": "spent", "mounth": "month", "thng": "thing", "wnat": "want", "mony": "money",
}  # fmt: skip
FILLERS = {"please", "thanks", "ok", "hey", "hi", "lol"}  # may be added to a line
# Little words an English line may leave out (never a period, item, shop, number or "that").
DROPPABLE = {"i", "did", "do", "does", "the", "a", "an", "at", "on", "in", "for", "my", "of", "to", "is", "was", "have",
             "has", "had", "me", "from", "can", "could", "you", "please", "tell", "are", "were", "been", "be", "its",
             "it", "just", "so", "there", "any", "what", "show"}  # fmt: skip
# An auxiliary verb is never left out while its subject stays ("how many kilos of hummus i buy yesterday" is broken
# English, not texting: her review, 2026-11-23); "how much spent on deodorant" leaves out both and is fine (approved).
AUXILIARIES = {"did", "do", "does", "have", "has", "was", "were", "am", "is", "are"}
SUBJECTS = {"i", "you", "we"}
# Real words a typo must never become (they change or blur the meaning).
NEVER = {"lost", "least", "lest", "list", "lust", "mouth", "moth", "weak", "yer", "ear", "spend", "pent", "rent",
         "test", "fist", "past", "post", "cost", "most", "pay", "pain", "bye", "buy", "by"}  # fmt: skip
# Loose shop spellings: only ones the catalogue has for the shop, so the mix's shop swap replaces them too.
LOOSE_SHOPS = {"spinnys": "Spinneys", "spinis": "Spinneys", "carfour": "Carrefour", "kerfour": "Carrefour",
               "starbux": "Starbucks", "starbacks": "Starbucks", "mcdo": "McDonald's", "macdo": "McDonald's",
               "macdonalds": "McDonald's", "boukhalil": "Bou Khalil", "zwz": "Zaatar w Zeit", "7allab": "Hallab",
               "fahd": "Fahed Supermarket", "wooden": "Wooden Bakery", "bk": "Burger King",
               "aoun": "Charcutier Aoun", "rifai": "Al Rifai", "kassab": "Boucherie Kassab", "younes": "Cafe Younes",
               "antoine": "Librairie Antoine", "malak": "Malak el Tawouk", "hawa": "Hawa Chicken",
               "roadster": "Roadster Diner", "vox": "Vox Cinemas", "khoury": "Khoury Home"}  # fmt: skip


class TextingError(ValueError):
    """A written version that is not the plan's line, or not safe to keep."""


def _said(word: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


def candidates(data_dir: Path = build.DATA_DIR) -> dict[tuple[str, str, str], list[dict]]:
    """Her approved English and mixed lines that can be typed again, by (split, language, kind)."""
    found, seen = {}, set()
    for batch in BATCHES:
        for split in ("train", "validation"):
            lines = (data_dir / batch / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
            for number, line in enumerate(lines):
                row = json.loads(line)
                labels = row["labels"]
                if labels["kind"] not in KINDS or labels["language"] not in ("english", "mixed"):
                    continue
                try:
                    parts = read_prompt(row["messages"][0]["content"])
                    rebuilt = rerender(row)
                except (UnreadablePrompt, UnformedReply):
                    continue
                q = parts.question
                if parts.history or labels.get("history") or any(_said(w, q) for w in REJECTED) or _PHARMACY.search(q):
                    continue
                if wrong_gold(read_prompt(rebuilt["messages"][0]["content"]).question, rebuilt["messages"][1]["content"]):
                    continue
                if (labels["user"], q) in seen:
                    continue
                seen.add((labels["user"], q))
                found.setdefault((split, labels["language"], labels["kind"]), []).append(
                    {"from_line": f"{batch}/{split}/{number}", "from_spec": labels.get("spec"), "split": split,
                     "user": labels["user"], "language": labels["language"], "kind": labels["kind"], "question": q,
                     "reply": row["messages"][1]["content"], "names": parts.names, "today": parts.today,
                     "labels": {k: v for k, v in labels.items() if k not in _DROPPED_LABELS}})  # fmt: skip
    return found


def plan(data_dir: Path = build.DATA_DIR) -> list[dict]:
    """Per (split, language, kind), a seeded draw of its quota and some spares, in a fixed order."""
    pool = candidates(data_dir)
    jobs = []
    for (split, language), kinds in QUOTAS.items():
        for kind, quota in kinds.items():
            lines = sorted(pool.get((split, language, kind), []), key=lambda c: c["from_line"])
            random.Random(f"{SEED}/{split}/{language}/{kind}").shuffle(lines)
            for c in lines[: quota + math.ceil(quota * SPARE)]:
                jobs.append({**c, "job_id": f"tx-{len(jobs)}"})
    return jobs


# --- the meaning checks ---
_SHOP_SPELLINGS = {}
for _shop, _entry in SHOPS.items():
    for _s in (_shop, *_entry.get("nicknames", ()), *_entry.get("suggested", ())):
        _SHOP_SPELLINGS.setdefault(_s.lower(), set()).add(_shop)


def _shop_token(shop: str) -> str:
    return f"zzshop{sorted(SHOPS).index(shop)}zz"


_SHOP_PHRASES = sorted({**{s.lower().replace("'", ""): s for s in SHOPS}, **LOOSE_SHOPS}.items(), key=lambda p: -len(p[0]))
_SHOP_PATTERN = re.compile(r"(?<![\w])(" + "|".join(re.escape(p) for p, _ in _SHOP_PHRASES) + r")(?![\w])")
_SHOP_OF = dict(_SHOP_PHRASES)


def words(text: str, undo: bool = True) -> list[str]:
    """The words of a question in lower case, apostrophes dropped ("what's" -> whats); with `undo`, a shop however
    it is typed (its name or a loose spelling) reads as one word, short forms and typos as the words they stand
    for, and spend / spent / spending as one word."""
    text = text.lower().replace("’", "'").replace("'", "")
    if undo:
        text = _SHOP_PATTERN.sub(lambda m: f" {_shop_token(_SHOP_OF[m.group(1)])} ", text)
        text = re.sub(r"(?<!\w)w/", " with ", text)
    found = re.findall(r"[a-z0-9&éè]+", text)
    if not undo:
        return found
    out = []
    for w in found:
        w = TYPOS.get(w, w)
        out += SHORT_FORMS.get(w, w).split()
    return ["spend" if w in ("spent", "spending") else w for w in out]


def numbers(text: str) -> list[str]:
    """The numbers said ("1st" -> 1, "100 g" -> 100), short forms undone first (2day is not a 2)."""
    return [n for w in words(text) if not w.startswith("zzshop") for n in re.findall(r"\d+", w)]


def shops_named(question: str, vendors=(), reply: str = "") -> dict[str, str]:
    """The shops a question names, each with the spelling it uses: the user's shops as listed and any catalogue shop
    by its name or nickname. A shop whose name is a word ("Total my spending") counts only with its capital and only
    when the reply names it, as the shop swap reads them."""
    found = {}
    for shop in sorted({*vendors, *SHOPS}, key=len, reverse=True):
        entry = SHOPS.get(shop, {})
        for spelling in (shop, *entry.get("nicknames", ())):
            if spelling in WORD_NAMES and shop not in referenced([reply]):
                continue
            if spelling in WORD_NAMES:
                hit = re.search(rf"(?<![\w']){re.escape(spelling)}(?![\w'])", question)
            else:
                hit = re.search(rf"(?<![\w']){re.escape(spelling)}(?![\w'])", question, re.IGNORECASE)
            if hit and not any(hit.group(0) in s for s in found.values()):
                found[shop] = hit.group(0)
                break
    return found


def problems(job: dict, version: str, style: str) -> list[str]:
    """Why a written version cannot be kept ([] when it can)."""
    source, english = job["question"], job["language"] == "english"
    found = []
    if style not in STYLES:
        found.append(f"unknown style {style!r}")
    if any(_said(w, version) for w in REJECTED):
        found.append("a rejected spelling")
    before, after = words(source), words(version)
    lost = Counter(before) - Counter(after)
    added = Counter(after) - Counter(before)
    if not english and lost:
        found.append(f"a mixed line may only respell English words, lost {sorted(lost)}")
    if bad := sorted(w for w in lost if w not in DROPPABLE):
        found.append(f"words lost {bad}")
    pairs = {(a, b) for a, b in zip(before, before[1:]) if a in AUXILIARIES and b in SUBJECTS}
    if bad := sorted(f"{a} {b}" for a, b in pairs if lost[a] and not lost[b]):
        found.append(f"an auxiliary left out while its subject stays {bad}: broken English, not texting")
    if bad := sorted(w for w in added if w not in FILLERS):
        found.append(f"words added {bad}")
    if numbers(source) != numbers(version):
        found.append(f"numbers changed {numbers(source)} -> {numbers(version)}")
    raw_before = set(words(source, undo=False))
    if bad := sorted(w for w in words(version, undo=False) if w in NEVER and w not in raw_before):
        found.append(f"a typo that is a real word {bad}")
    for typo in (w for w in words(version, undo=False) if w in TYPOS):
        if not english and TYPOS[typo] not in raw_before:
            found.append(f"a mixed line's typo {typo!r} is not of one of its English words")
    vendors = job["names"].vendors if hasattr(job["names"], "vendors") else job["names"]["vendors"]
    for shop, said in shops_named(source, vendors, job["reply"]).items():
        if said in WORD_NAMES and said not in version:  # matched by the shop swap only as written
            found.append(f"{shop} must keep its capital")
        spellings = {s for s, of in _SHOP_SPELLINGS.items() if shop in of} | {shop.lower()}
        if not any(_said(s, version) for s in spellings):
            found.append(f"{shop} is not named as the catalogue spells it")
    if not english:
        for w in words(version, undo=False):
            if w in SHORT_FORMS and SHORT_FORMS[w] not in raw_before and w not in raw_before and SHORT_FORMS[w] not in FILLERS:
                found.append(f"a mixed line's short form {w!r} is not of one of its English words")
    if job["labels"].get("template") in ECHOED and job["reply"].startswith("CLARIFY:"):
        kept = set(words(version, undo=False))
        if bad := sorted(w for w in set(words(job["reply"], undo=False)) & raw_before if len(w) > 2 and w not in kept):
            found.append(f"the question back repeats {bad}: keep them as typed")
    found += _style_problems(source, version, style, vendors, job["reply"])
    return found


def _style_problems(source: str, version: str, style: str, vendors, reply: str) -> list[str]:
    raw, raw_source = words(version, undo=False), words(source, undo=False)
    if style == "lower" and (version != version.lower() or re.search(r"[?.!,]", version)):
        return ["lower: not all lower case without punctuation"]
    if style == "short" and not any(w in SHORT_FORMS and w not in raw_source and SHORT_FORMS[w] != w for w in raw) \
            and "w/" not in version:
        return ["short: no short form"]
    if style == "dropped" and len(words(version)) >= len(words(source)):
        return ["dropped: no word left out"]
    if style == "typo" and not any(w in TYPOS for w in raw):
        return ["typo: no typo"]
    if style == "shop":
        named = shops_named(source, vendors, reply)
        if not named or all(said in version for said in named.values()):
            return ["shop: no shop typed loosely"]
    if style == "spam" and not re.search(r"\?\?|\.\.\.|\?!|!\?", version):
        return ['spam: no "??" or "..."']
    return []


def _same_answer(a: str, b: str) -> bool:
    """The same stored answer, or the same kind of question back where the mix picks the form by the question's own
    words (the period, the place / thing asked about, "no receipt from")."""
    if a == b:
        return True
    from research.dataset import genders as g

    groups = [g.PERIOD_QUESTIONS, g.PLACE_QUESTIONS, g.THING_QUESTIONS]
    for group in groups:
        forms = {f for x in group for f in (x.man, x.woman, x.not_given)}
        if a in forms and b in forms:
            return True
    for opening in g.NO_RECEIPT_AT:
        a = a.replace(f"CLARIFY: {opening} ", "CLARIFY: <no receipt> ", 1)
        b = b.replace(f"CLARIFY: {opening} ", "CLARIFY: <no receipt> ", 1)
    return a == b


def load_written(path: Path = WRITTEN_FILE) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def example(job: dict, version: str, style: str) -> dict:
    prompt = build_prompt(version, job["names"], job["today"], (), gender=gender_of(job["user"]))
    labels = {**job["labels"], "kind": job["kind"], "language": job["language"], "user": job["user"],
              "split": job["split"], "spec": job["job_id"], "part": "texting", "from_spec": job["from_spec"],
              "from_line": job["from_line"], "style": style}  # fmt: skip
    return {"messages": [{"role": "user", "content": prompt}, {"role": "assistant", "content": job["reply"]}],
            "labels": labels}


def source_example(job: dict) -> dict:
    """The approved line itself, as stored (for comparing what the mix makes of both)."""
    batch, split, number = job["from_line"].split("/")
    lines = (build.DATA_DIR / batch / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()
    return json.loads(lines[int(number)])


def replay(written_file: Path = WRITTEN_FILE, out_dir: Path = DATA_DIR) -> dict:
    jobs = {j["job_id"]: j for j in plan()}
    out, left = {"train": [], "validation": []}, []
    for entry in load_written(written_file):
        job = jobs.get(entry["job_id"])
        if job is None or job["question"] != entry["source"]:
            raise TextingError(f"{entry['job_id']}: not the plan's line: {entry['source']!r}")
        if entry["question"] is None:  # left out: could not be typed loosely without a doubt (entry["note"])
            left.append(entry["job_id"])
            continue
        if bad := problems(job, entry["question"], entry["style"]):
            raise TextingError(f"{entry['job_id']}: {bad} in {entry['question']!r}")
        row = example(job, entry["question"], entry["style"])
        mine, theirs = rerender(row), rerender(source_example(job))
        if not _same_answer(mine["messages"][1]["content"], theirs["messages"][1]["content"]):
            raise TextingError(f"{entry['job_id']}: the mix would answer it differently: "
                               f"{mine['messages'][1]['content']!r} / {theirs['messages'][1]['content']!r}")  # fmt: skip
        if wrong_gold(read_prompt(mine["messages"][0]["content"]).question, mine["messages"][1]["content"]):
            raise TextingError(f"{entry['job_id']}: the mix would leave it out (fixes.wrong_gold)")
        out[job["split"]].append(row)
    out_dir.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        (out_dir / f"texting_{split}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")  # fmt: skip
    return {split: dict(sorted(Counter(r["labels"]["style"] for r in rows).items())) for split, rows in out.items()} | {
        "left out": left}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--plan", "--replay"):
        mode.add_argument(flag, action="store_true")
    args = parser.parse_args(argv)
    if args.plan:
        for j in plan():
            shops = sorted(shops_named(j["question"], j["names"].vendors, j["reply"]))
            print(j["job_id"], j["split"], j["language"], j["kind"], "|", j["question"], "|", shops)
    else:
        print(replay())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
