"""Global sweeps for the patterns the full audit's reviewers kept finding (2026-12-09), over EVERY record, so a pattern
is counted everywhere and not only in the batches where a reviewer happened to see it. Each pattern names its ruling.
Hits are candidates: the semantic review and her judgment decide. Writes reports/full_audit/auto_patterns.jsonl.

    python -m research.dataset.full_audit_patterns
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict

from research.dataset.full_audit import MIX, OUT, SPLITS
from research.dataset.genders import SPEAKER_WORDS

# the user's own gendered words: the project's table plus the pairs her rulings name that it lacks
PAIRS = list(SPEAKER_WORDS) + [("zbounet", "zboun"), ("mahwouse", "mahwous"), ("m2ademne", "m2admin"),
                               ("sarfe", "saref")]  # "shu sert sarfe (f) / saref (m)", 2026-11-14


def _words(ws) -> re.Pattern:
    return re.compile(r"(?<![\w'])(" + "|".join(sorted(ws, key=len, reverse=True)) + r")(?![\w'])", re.I)


WOMAN, MAN = _words({w for w, _ in PAIRS}), _words({m for _, m in PAIRS})
RIDES = r"(uber|bolt|allo taxi|careem|yalla taxi)"
PAYEES = r"(edl|ogero|touch|alfa|spotify|netflix|anghami|shahid|osn|youtube premium|disney\+?|icloud|apple music)"
QWORD = r"(aday|adday|adde|addeh|adesh|addesh|2adesh|adeysh|adaysh|kam|shu|sho)"
PERIOD_WORDS = re.compile(r"shaher|shahr|jem3a|jemaa|jem3ten|sene|mbere|mberha|lyom|hal |he el|hay el|ekher|awal|"
                          r"week|month|year|today|yesterday|20\d\d|kanoun|shbat|adar|nisan|ayar|7zayran|tammouz|ab |"
                          r"aylul|ayloul|teshreen|tishreen|january|february|march|april|may|june|july|august|"
                          r"september|october|november|december", re.I)

QUESTION_PATTERNS = {  # on the user's lines
    "word-for-word mix: Arabizi question word + English clause (ruling 2026-11-16 'never shu can you do', "
    "2026-11-20 'never shu was')": re.compile(rf"\b{QWORD}\s+(did|do|does|is|are|was|were|have|has|my)\b", re.I),
    "a bill or subscription with 3and/aand (2026-11-25: la for companies you pay; 2026-12-08: a subscription "
    "takes 3a)": re.compile(rf"\b(3and|aand|3end|eend|3endon)\s+{PAYEES}\b", re.I),
    "a ride app as a place (2026-12-08: sta3malt a ride app, never reht 3a Uber)":
        re.compile(rf"\b(re7|reh|ro7|ruh|ru7|rou7)\w*\s+(3a|aa|la|3al|aal)\s+{RIDES}\b", re.I),
}
TARGET_PATTERNS = {  # on the assistant's targets (answers and replies)
    "a ride app as a place in the target (2026-12-08)":
        re.compile(rf"\b(re7|reh|ro7|ruh|ru7|rou7)\w*\s+(3a|aa|la|3al|aal)\s+{RIDES}\b|\bwent to {RIDES}\b", re.I),
    "a bill or subscription with 3and/aand in the target (2026-11-25)":
        re.compile(rf"\b(3and|aand|3end|eend)\s+{PAYEES}\b", re.I),
}


def fronted(line: str) -> bool:
    """English-style topic fronting (2026-11-23): a thing, a comma, then the question. A time first is fine."""
    m = re.match(rf"^\s*([^,?]{{2,40}}),\s*(w\s+)?({QWORD}|aya|ayya|wen|wayn|wain|aymta|emta|b kam|bi kam|mn wen|"
                 r"men wen|3a aya|aa aya|kif|ade|ady|addeh)\b", line, re.I)
    if not m:
        return False
    head = m.group(1).lower()
    if PERIOD_WORDS.search(head) or len(head.split()) > 5:
        return False
    # a lead-in sentence (her approved ones: "emme bet2ele eno ...", "7esa hale aayshe ...", "3ende 2edmen ...",
    # greetings, "bala ma t2elle ...", "men kel fwatire, ...") has a verb, a greeting or a preposition: only a bare
    # thing (a noun phrase) in front is fronting
    return not LEAD_IN.search(head)


LEAD_IN = re.compile(
    r"(^|\s)(ok|okay|tayeb|tab|tb|merci|eh|la2|yalla|hi|hii|hello|ahlen|marhaba|sabah|ya|sorry|saraha|ana|w|bas|bs|"
    r"bala|ma|badi|bade|baddi|3ende|eende|emme|ahle|hase|7esa|hesa|7ase|hases|hasis|7eses|heses|aam|3am|ken|kent|"
    r"sert|soret|seret|arart|khalas|i|i'm|im|trying|on|shouf|shuf|shefle|3tine|a3tine|khaberne|2ele|2elle|ele|"
    r"t2elle|t2ele|everytime|every|when|lamma|iza|eza|kel|kl|men|mn|bel|bi|b|lal|3al|aal|fi|fiye|fik|baddak|baddik|"
    r"please|plz|law|halla2|hala2|nhar|hedek|hayda|heda|se3er|se3r)(\s|$)")


def main() -> int:
    hits, lines_seen = [], defaultdict(set)
    for split in SPLITS:
        with (MIX / f"{split}.jsonl").open(encoding="utf-8") as f:
            for number, raw in enumerate(f, 1):
                row = json.loads(raw)
                rid, prompt, target = f"{split[0]}{number:05d}", row["messages"][0]["content"], row["messages"][-1]["content"]
                gender = ("woman" if "The user is a woman." in prompt else "man" if "The user is a man." in prompt
                          else "not given")
                questions = re.findall(r"^(?:Question: |- )(.*)$", prompt, re.M)
                for k, q in enumerate(questions):
                    where = "question" if k == len(questions) - 1 else "earlier turn"
                    found = []
                    if gender == "man":
                        found += [f"a woman's own word '{w}' from a man (rulings 2026-11-19)" for w in WOMAN.findall(q)]
                    if gender == "woman":
                        found += [f"a man's own word '{w}' from a woman (rulings 2026-11-19)" for w in MAN.findall(q)]
                    found += [name for name, pat in QUESTION_PATTERNS.items() if pat.search(q)]
                    if fronted(q):
                        found.append("English-style topic fronting (ruling 2026-11-23)")
                    for name in found:
                        key = re.sub(r"'.*'", "", name)
                        hits.append({"rid": rid, "spec": row["labels"].get("spec"), "pattern": name, "where": where,
                                     "line": q})
                        lines_seen[key].add(q)
                if not target.startswith(("SELECT", "WITH")):
                    for name, pat in TARGET_PATTERNS.items():
                        if pat.search(target):
                            hits.append({"rid": rid, "spec": row["labels"].get("spec"), "pattern": name,
                                         "where": "target", "line": target[:240]})
                            lines_seen[name].add(target)
                # the rule: amounts in two currencies -> also the combined total of the USD column, which the app
                # gives as "Column totals: ..._usd = X"; price comparisons have no such line
                if not prompt.startswith("You answer") and re.search(r"^Column totals: .*_usd = ", prompt, re.M):
                    rows = re.findall(r"^Row: (.*)$", prompt, re.M)
                    both = any("| USD |" in f" {r} " for r in rows) and any("| LBP |" in f" {r} " for r in rows)
                    if both and not re.search(r"about \$|ta2riban \$|ta2riban|in total|bel majmou3|majmou3", target, re.I):
                        name = "two currencies, no combined total in USD (answer rules)"
                        hits.append({"rid": rid, "spec": row["labels"].get("spec"), "pattern": name,
                                     "where": "target", "line": target[:240]})
                        lines_seen[name].add(target)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "auto_patterns.jsonl").open("w", encoding="utf-8") as f:
        f.writelines(json.dumps(h, ensure_ascii=False) + "\n" for h in hits)
    by = Counter((re.sub(r"'.*'", "", h["pattern"]), h["where"]) for h in hits)
    records = defaultdict(set)
    for h in hits:
        records[re.sub(r"'.*'", "", h["pattern"])].add(h["rid"])
    for name in sorted(records):
        print(f"{len(records[name]):5d} records, {len(lines_seen[name]):4d} distinct lines | {name}")
        for where in ("question", "earlier turn", "target"):
            if by[(name, where)]:
                print(f"        {by[(name, where)]:5d} in the {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
