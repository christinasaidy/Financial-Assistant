"""Fine-tune 12's two new behaviours as a test set (2026-12-10), for ft12 against ft10 and ft11:

- B: a brand named alone in a price question, the brand covering two or more items for that user: each item (and size)
  is shown apart, never asked back (her decision of 2026-12-10, audit_sql_fixes.per_item);
- C: prices set side by side across shops where she paid in lira and in dollars: compared in USD, no currency split
  (her decision of 2026-12-10, audit_sql_fixes.in_dollars).

The questions are asked of the ft5 test users (T1-T3, 900-999: never in training) and their golds are built by the
dataset's own builders on each test user's data (ft6_chats.build_gold), so a gold is what training teaches.

    python -m research.evaluation.ft12_checks --build   # -> data/ft12_checks.json (behaviours format)
    python -m research.evaluation.ft12_checks --check   # each gold through the app's SQL step on its test user
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

from research.evaluation.questions import DATA_DIR

SET_FILE = DATA_DIR / "ft12_checks.json"
NUMBERS = {"T1": 935, "T2": 929, "T3": 912}

# id, user, language, question, gold (ft6_chats' builder;arg;period;shop), behaviour
QUESTIONS = (
    ("B01", "T1", "arabizi", "president, wain arkhas shi?", "everyshop;#president;;",
     "brand alone (feta, milk, mozzarella): every shop, each item apart, in USD"),
    ("B02", "T1", "arabizi", "el president kenet arkhas 3and Carrefour aw 3and Bou Khalil?",
     "twoshops;#president>Bou Khalil,Carrefour;;", "brand alone, two shops: each item apart, in USD"),
    ("B03", "T1", "arabizi", "fi fare2 bel se3r tab3 nivea bayn Carrefour w Bou Khalil?",
     "shopdiff;#nivea>Bou Khalil,Carrefour;;", "brand alone, the difference: each item apart, in USD"),
    ("B04", "T2", "en", "Where's nivea cheapest for me?", "everyshop;#nivea;;",
     "brand alone (lip balm, shower gel): every shop, each item apart, in USD"),
    ("B05", "T2", "arabizi", "president aand Abou Jihad aw aand Charcutier Aoun, wen arkhas?",
     "twoshops;#president>Abou Jihad,Charcutier Aoun;;",
     "brand alone, two shops with different items (milk / butter): each item apart, never asked back"),
    ("B06", "T3", "arabizi", "wayn kenet el cortas arkhas?", "everyshop;#cortas;;",
     "brand alone (foul, hummus): every shop, each item apart, in USD"),
    ("B07", "T3", "arabizi", "dove arkhas bi Pharmacie Mazloum walla bi Bou Khalil?",
     "twoshops;#dove>Bou Khalil,Pharmacie Mazloum;;",
     "brand alone, two shops with different items (deodorant / shower gel): each item apart, never asked back"),
    ("B08", "T3", "en", "Was al wadi cheaper at Hibou or Bou Khalil?", "twoshops;#al wadi>Bou Khalil,Hibou;;",
     "brand alone, one of its items at both shops: the item shown, in USD"),
    ("C01", "T1", "arabizi", "el banadoura arkhas bi Carrefour aw Bou Khalil?", "twoshops;tomatoes>Bou Khalil,Carrefour;;",
     "two shops, one paid in lira and one in dollars: compared in USD"),
    ("C02", "T1", "arabizi", "wen dafa3et a2al 3al kaak, Maison M walla Furn el Hara?", "twoshops;kaak>Furn el Hara,Maison M;;",
     "two shops, each paid in both currencies: one USD price per shop"),
    ("C03", "T1", "en", "Was chocolate cheaper at Carrefour or Bou Khalil?", "twoshops;chocolate>Bou Khalil,Carrefour;;",
     "two shops, one paid in lira and one in dollars: compared in USD"),
    ("C04", "T2", "arabizi", "el chai arkhas 3and Abou Jihad aw Happy?", "twoshops;tea>Abou Jihad,Happy;;",
     "two shops, one paid in lira and one in dollars: compared in USD"),
    ("C05", "T2", "arabizi", "zebde: Happy aw Charcutier Aoun, wain arkhasle?", "twoshops;butter>Charcutier Aoun,Happy;;",
     "two shops, each paid in both currencies: one USD price per shop"),
    ("C06", "T2", "arabizi", "wen arkhas el 3asir?", "everyshop;juice;;",
     "every shop, paid in lira at one and dollars at the others: compared in USD"),
    ("C07", "T3", "en", "Did I pay less for labneh at Hibou or Abou Jihad?", "twoshops;labneh>Abou Jihad,Hibou;;",
     "two shops, one paid in lira and one in dollars: compared in USD"),
)


def _data(user: str):
    from research.dataset import ft6_words as w
    from research.dataset.catalogue import BATCH3_EXTENSION, BATCH4_EXTENSION, load_catalogue
    from research.evaluation.ft5_sets import load_users, make_test_user

    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))  # as ft5_run seeds the test users
    return w.UserData(make_test_user(load_users()[user], catalogue), catalogue)


def build_set(path: Path = SET_FILE) -> int:
    from research.dataset import ft6_chats as c
    from research.dataset import ft11_rules  # noqa: F401  (its builders: twoshops, shopdiff, everyshop)

    data = {user: _data(user) for user in NUMBERS}
    questions = [{"id": ident, "user": user, "language": language, "question": question, "behaviour": behaviour,
                  "accept": [{"sql": c.build_gold(c.Turn(question, gold), NUMBERS[user], data[user])}]}
                 for ident, user, language, question, gold, behaviour in QUESTIONS]  # fmt: skip
    path.write_text(json.dumps({"about": __doc__.split("\n\n")[0] + " Golds built by ft12_checks.build_set.",
                                "questions": questions}, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(questions)


def check(path: Path = SET_FILE) -> dict:
    """Each gold through the app's SQL step (a stand-in writes it) on its test user: it must pass the app's checks and
    return rows; no row is split by currency; a brand question shows each item, with two items or more when the
    brand covers them at those shops."""
    from research.dataset import build
    from research.dataset.ft10_budget_answers import Recorder
    from research.dataset.users import remove_user, seed_user

    entries = json.loads(path.read_text(encoding="utf-8"))["questions"]
    settings, problems, shown = build.load_settings(), {}, {}
    for user in NUMBERS:
        data, model = _data(user), Recorder()
        with tempfile.TemporaryDirectory() as storage:
            services = build.build_evaluation(settings, model, data.today, Path(storage))
            user_id = seed_user(services, data.user)
            try:
                for entry in (e for e in entries if e["user"] == user):
                    model.answer = entry["accept"][0]["sql"]
                    result = services.assistant.run_question(user_id, entry["question"], ()).result
                    found = []
                    if result is None:
                        found.append("the app did not take the gold")
                    else:
                        columns, rows = list(result.columns), result.rows
                        shown[entry["id"]] = [" | ".join(columns), *(" | ".join(map(str, r)) for r in rows)]
                        if not rows:
                            found.append("no rows")
                        if "currency" in columns:
                            found.append("split by currency")
                        if entry["id"].startswith("B"):
                            if "item_name" not in columns:
                                found.append("no item column")
                            elif "different items" in entry["behaviour"] or "every shop" in entry["behaviour"]:
                                if len({r[columns.index("item_name")] for r in rows}) < 2:
                                    found.append("fewer than two items")
                    if found:
                        problems[entry["id"]] = found
            finally:
                remove_user(services, user_id)
    return {"checked": len(entries), "problems": problems, "rows": shown}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.build:
        print(build_set(), "questions ->", SET_FILE)
        return 0
    report = check()
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
