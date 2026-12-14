"""Branch names in the training mix (2026-12-13, after ft15 failed "foodies" 0/4 on her account).

Training users had a shop called exactly "Foodies" (and "Dunkin"), so every "foodies" in training meant vendor =
'Foodies'. Her list says "New Foodies" ("Jnah - Dunkin"), so ft15 looked for 'Foodies', did not find it and answered
"ma la2ayt". No training user ever had a longer name containing another user's shop name (0 pairs), so nothing taught
"the user's own list wins over a name seen before".

When the mix is built, this module renames, in about BRANCH_SHARE of the rows whose question names a listed chain shop,
that shop to a branch name ("Foodies Hamra", "New Spinneys", "Achrafieh - Dunkin"): in the user's shop list, the SQL and
the REPLY/CLARIFY text of the reply and the earlier turns. The questions keep what the user typed ("foodies"), which is
the point: the model must read the list. The row's shop_swap label records {seeded name: branch name}, so the
history results (history_results.py) run with the seeded names and show the branch name.

Not renamed: answer-step rows, pharmacies (the prompt picks pharmacies by name), shops already swapped in the row, a
shop that is also a brand in the row, and a shop the list does not have (a CLARIFY about a shop the user lacks).
"Jnah" is never used: her account's "Jnah - Dunkin" stays a test.
"""

import random
import re

from research.dataset import templates as t
from research.dataset.shop_names import PRINTED, SHOPS, WORD_NAMES, _spellings

SEED = "fyp-dataset/ft16-branch-names"
BRANCH_SHARE = 0.3
PLACES = ("Hamra", "Achrafieh", "Jbeil", "Dbayeh", "Verdun", "Jounieh", "Zalka", "Mar Mikhael", "Badaro", "Kaslik",
          "Antelias", "Saida", "Tripoli", "Zahle", "Batroun", "Sin el Fil", "Baabda", "Aley")  # fmt: skip
NOT_RENAMED_KINDS = {"pharmacy"}
_VENDORS = re.compile(r'^(The user\'s vendors: )(.*)$', re.M)
_QUESTION = re.compile(r"^(Question: |- )", re.M)


def chains() -> list[str]:
    """The catalogue shops a branch name fits: real names of a printed kind, no pharmacies."""
    return sorted(s for s, shop in SHOPS.items() if shop.get("kind") in PRINTED and shop["kind"] not in NOT_RENAMED_KINDS)


CHAINS = frozenset(chains())


def branch_name(shop: str, rng: random.Random) -> str:
    style = rng.randrange(3)
    place = rng.choice(PLACES)
    if style == 0 and len(shop.split()) <= 2 and shop.split()[0] not in ("Le", "La", "Al", "El", "The"):  # not "New Le Charcutier"
        return f"New {shop}"
    if style == 1:
        return f"{place} - {shop}"
    return f"{shop} {place}"


def _said(question: str, spelling: str) -> bool:
    """The question names the shop in any capitalisation ("foodies" for Foodies: the base swap reads some names only
    with their capital, but a user types them in lower case, and that is the case this module teaches)."""
    flags = 0 if spelling in WORD_NAMES - {"Foodies"} else re.IGNORECASE  # "happy" is a word; "foodies" is the shop
    return re.search(rf"(?<![\w']){re.escape(spelling)}(?![\w'])", question, flags) is not None


def _rename_reply(text: str, shop: str, new: str) -> str:
    text = text.replace(t.quoted(shop), t.quoted(new))
    if text.startswith(("CLARIFY:", "REPLY:", "UNSUPPORTED:")):
        text = re.sub(rf"(?<![\w']){re.escape(shop)}(?![\w'])", lambda _: new, text)
    return text


def _split_prompt(prompt: str) -> list[tuple[str, str]]:
    """The prompt as (kind, text) pieces: 'question' lines keep what the user typed, everything else may be renamed."""
    pieces, pos = [], 0
    for m in re.finditer(r"^(?:Question: |- ).*$", prompt, re.M):
        pieces.append(("other", prompt[pos:m.start()]))
        pieces.append(("question", m.group(0)))
        pos = m.end()
    pieces.append(("other", prompt[pos:]))
    return pieces


def renamed(row: dict, index: int, split: str) -> dict:
    """The row with chain shops renamed to branch names (or the row as it was)."""
    labels = row["labels"]
    if labels.get("kind") == "answer":
        return row
    prompt, reply = row["messages"][0]["content"], row["messages"][-1]["content"]
    m = _VENDORS.search(prompt)
    if not m:
        return row
    vendors = re.findall(r'"([^"]+)"', m.group(2))
    questions = [p for kind, p in _split_prompt(prompt) if kind == "question"]
    brands_line = re.search(r"^The user's brands: (.*)$", prompt, re.M)
    brands = set(re.findall(r'"([^"]+)"', brands_line.group(1))) if brands_line else set()
    already = set((labels.get("shop_swap") or {}).values()) | set(labels.get("shop_swap") or {})
    rng = random.Random(f"{SEED}/{split}/{index}/{labels.get('spec', '')}")
    if rng.random() >= BRANCH_SHARE:
        return row
    mapping = {}
    for shop in vendors:
        if shop not in CHAINS or shop in already or shop in brands:
            continue
        if not any(_said(q.split(': ', 1)[-1], sp) for q in questions for sp in _spellings(shop)):
            continue  # the lesson is "the question's word -> the listed branch": only shops the user names
        if t.quoted(shop) not in reply and not any(t.quoted(shop) in p for k, p in _split_prompt(prompt) if k == "other"):
            continue  # no SQL names it: nothing to learn from the rename
        new = branch_name(shop, rng)
        if new in vendors or new in mapping.values():
            continue
        mapping[shop] = new
    if not mapping:
        return row
    out = []
    for kind, piece in _split_prompt(prompt):
        if kind == "question":
            out.append(piece)
            continue
        for shop, new in mapping.items():
            piece = _VENDORS.sub(lambda v, s=shop, n=new: v.group(1) + v.group(2).replace(f'"{s}"', f'"{n}"'), piece)  # the list only
            piece = re.sub(r"^(Reply: )(.*)$", lambda r, s=shop, n=new: r.group(1) + _rename_reply(r.group(2), s, n),
                           piece, flags=re.M)  # earlier replies
        out.append(piece)
    new_reply = reply
    for shop, new in mapping.items():
        new_reply = _rename_reply(new_reply, shop, new)
    swap = {**(labels.get("shop_swap") or {}), **mapping}
    return {**row, "messages": [{**row["messages"][0], "content": "".join(out)}, *row["messages"][1:-1],
                                {**row["messages"][-1], "content": new_reply}],
            "labels": {**labels, "shop_swap": swap, "branch_names": mapping}}


BOTH_SHARE = 0.15  # of the eligible one-question rows: about 100 rows in mix15
EXACT_SHARE = 2 / 3  # of those copies, the exact-name side: users mostly type a listed name, and exam S09 tests it


def _plain(text: str) -> str:
    """For comparing what was typed with a listed name: case, apostrophes and dashes do not count."""
    return re.sub(r"[\s\-]+", " ", re.sub(r"['’]", "", text.lower())).strip()


def _typed_exactly(question: str, shop: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(_plain(shop))}(?!\w)", _plain(question)) is not None


def both_listed(row: dict, index: int, split: str) -> dict | None:
    """A copy of a one-question row whose query names the shop the question names, with a second name of that shop
    in the list. The rule (her warning of 2026-12-13; ft16 asked on both sides and fell from 375 to 178 of 380 on exam
    S09): the name the user typed, when it IS a listed name, wins -> the same query; a word that is part of two listed
    names and equals neither -> ask which.
      exact side (branch_exact): the list has the shop and a branch of it ("Foodies", "New Foodies"), the user typed
        the shop's own name -> the original query, unchanged. Only when the question has the exact name, not a nickname.
      ask side (branch_both): the list has two branches and no plain shop ("New Foodies", "Foodies Hamra") -> ask.
    The original row stays. No earlier turns (no results to keep right)."""
    from research.dataset.users import gender_of  # noqa: PLC0415

    labels = row["labels"]
    if labels.get("kind") != "sql":
        return None
    prompt, reply = row["messages"][0]["content"], row["messages"][-1]["content"]
    if prompt.count("\nQuestion: ") + prompt.startswith("Question: ") != 1:
        return None
    m = _VENDORS.search(prompt)
    if not m:
        return None
    vendors = re.findall(r'"([^"]+)"', m.group(2))
    question = re.findall(r"^Question: (.*)$", prompt, re.M)[-1]
    rng = random.Random(f"{SEED}/both/{split}/{index}/{labels.get('spec', '')}")
    if rng.random() >= BOTH_SHARE:
        return None
    named = [s for s in vendors if s in CHAINS and t.quoted(s) in reply and any(_said(question, sp) for sp in _spellings(s))]
    if len(named) != 1:
        return None
    shop = named[0]
    exact = _typed_exactly(question, shop)
    if exact and rng.random() < EXACT_SHARE:
        new = branch_name(shop, rng)
        if new in vendors or _typed_exactly(question, new):
            return None
        listed = list(vendors)
        listed.insert(rng.randint(0, len(listed)), new)
        gold, extra = reply, {"branch_exact": [shop, new]}
    else:
        first, second = branch_name(shop, rng), branch_name(shop, rng)
        if first == second or {first, second} & set(vendors) or any(_typed_exactly(question, n) for n in (first, second)):
            return None
        language = labels.get("language", "")
        if language in ("en", "english"):
            gold = f"CLARIFY: Do you mean {first} or {second}?"
        else:
            gender = labels.get("gender")
            if not gender:
                try:
                    gender = getattr(gender_of(labels["user"]), "value", "")
                except KeyError:  # a user outside the gender table: the no-gender form
                    gender = ""
            lead = {"man": "azdak ", "woman": "azdik "}.get(gender, rng.choice(["ya3ne ", ""]))
            gold = f"CLARIFY: {lead}{first} aw {second}?"
        listed = [first if v == shop else v for v in vendors]
        listed.insert(rng.randint(0, len(listed)), second)
        extra = {"kind": "clarify", "branch_both": [first, second], "result_rows": 0}
    new_line = m.group(1) + ", ".join(f'"{v}"' for v in listed)
    new_prompt = prompt[:m.start()] + new_line + prompt[m.end():]
    side = "exact" if "branch_exact" in extra else "both"
    return {"messages": [{**row["messages"][0], "content": new_prompt}, *row["messages"][1:-1],
                         {**row["messages"][-1], "content": gold}],
            "labels": {**labels, "spec": f"{labels.get('spec', '')}-{side}", **extra}}
