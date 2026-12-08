"""Audit of a batch of drafts before her review (build-arabizi-dataset skill §2-§4, §6), 2026-12-08.

    python -m research.dataset.draft_audit raw/ft11/drafts.txt raw/ft11/talk/drafts.txt

For each family (a chat id's prefix, "x-du"):
- the chats;
- the distinct target shapes (builder or reply key; many chats of one shape are variants, not new scenarios);
- the users, languages and history lengths;
- the split (users 28-30 are validation; a family must sit wholly in one split).

Across the batch:
- final questions already in mix10_plain word for word;
- the same final question twice in the batch;
- the spread of each spelling group (no group taken mostly by one form).

These are automated checks; they do not judge the Arabizi.
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from research.dataset import build
from research.dataset import ft6_words as w

VALIDATION_USERS = w.VALIDATION  # the users the replay puts in validation (ft6_chats uses this set)
SPELLINGS = {
    "how much": ("adesh", "aday", "adey", "ade", "adde", "adeysh"),
    "spent / paid": ("sarafet", "saraft", "sarafte", "dafa3et", "dafa3t", "def3a", "defe3", "sarfe", "saref"),
    "this month": ("hal shaher", "heda shaher", "he l shaher", "he el shaher"),
    "when": ("aymta", "emta", "aymata", "emtin"),
    "where": ("wain", "wein", "wen", "mn wein", "mn wen"),
    "bought": ("jebt", "jebet", "shtarayt", "shtrit", "eshtarayt", "meshtriye", "meshtre"),
    "on / at": (" 3al ", " aal ", " 3a ", " aa ", " 3and ", " aand "),
}


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", text.lower()))


def read(path: Path) -> list[dict]:
    chats, current = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("@ "):
            ident, part, user, language = [p.strip() for p in line[2:].split(" | ")[:4]]
            current = {"id": ident, "user": int(user), "language": language, "turns": [], "file": path.name}
            chats.append(current)
        elif line[:2] in ("> ", "= ") and current is not None:
            question, gold = [p.strip() for p in line[2:].split(" | ")[:2]]
            current["turns"].append({"question": question, "gold": gold, "final": line.startswith("=")})
    return chats


def shape(gold: str) -> str:
    return gold.split(";")[0] if not gold.startswith("reply:") else "reply:" + gold.split(":", 1)[1]


def audit(chats: list[dict]) -> dict:
    families = defaultdict(list)
    for chat in chats:
        families[re.sub(r"\d+[a-z]?$", "", chat["id"]).rstrip("-")].append(chat)  # "x-du01", "r-an01", "f10-mr-01"
    rows = []
    for family, group in sorted(families.items()):
        finals = [next(t for t in c["turns"] if t["final"]) for c in group]
        splits = {"validation" if c["user"] in VALIDATION_USERS else "train" for c in group}
        rows.append({"family": family, "chats": len(group), "shapes": len({shape(t["gold"]) for t in finals}),
                     "users": len({c["user"] for c in group}), "languages": dict(Counter(c["language"] for c in group)),
                     "with_history": sum(len(c["turns"]) > 1 for c in group),
                     "max_turns": max(len(c["turns"]) for c in group), "split": "/".join(sorted(splits))})  # fmt: skip
    mix_questions = set()
    for split in ("train", "validation"):
        for line in (build.DATA_DIR / "mix10_plain" / f"{split}.jsonl").open(encoding="utf-8"):
            questions = re.findall(r"^Question: (.*)$", json.loads(line)["messages"][0]["content"], re.M)
            if questions:
                mix_questions.add(_norm(questions[-1]))
    finals = [(c["id"], next(t for t in c["turns"] if t["final"])["question"]) for c in chats]
    in_mix = [(i, q) for i, q in finals if _norm(q) in mix_questions]
    twice = [q for q, n in Counter(_norm(q) for _, q in finals).items() if n > 1]
    text = " " + " ".join(_norm(t["question"]) for c in chats for t in c["turns"]) + " "
    spellings = {group: {form.strip(): len(re.findall(rf"(?<![a-z0-9]){re.escape(form.strip())}(?![a-z0-9])", text))
                         for form in forms} for group, forms in SPELLINGS.items()}  # fmt: skip
    mixed_split = [r["family"] for r in rows if "/" in r["split"]]
    return {"chats": len(chats), "family_count": len(rows), "families_in_both_splits": mixed_split,
            "validation_families": [r["family"] for r in rows if r["split"] == "validation"],
            "single_shape_families": [r["family"] for r in rows if r["shapes"] == 1 and r["chats"] >= 4],
            "final_questions_already_in_the_mix": in_mix, "same_final_question_twice": twice,
            "spellings": spellings, "by_family": rows}  # fmt: skip


def main(argv=None) -> int:
    paths = [Path(p) for p in (sys.argv[1:] if argv is None else argv)]
    chats = [chat for path in paths for chat in read(path)]
    print(json.dumps(audit(chats), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
