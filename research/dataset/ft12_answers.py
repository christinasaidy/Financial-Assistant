"""Answer lines for a brand named alone in a price question (her decision of 2026-12-10: each item of the brand apart,
never asked back). The query shows each item and size of the brand on its own rows (audit_sql_fixes.per_item), so the
answer says each item's price apart; the mix had two such answers, both for one-item brands, with no item column.

The items are the ft12 gap chats whose last question is such a price question: all 46 whose user's brand covers two
or more items (g-b62..b67, and the 40 of g-b308..b347), and 30 whose brand is one item, spread over the kinds (two shops,
the latest price, a price history, every shop, how much more than the cheapest). The prompts are the app's own, as
for ft11_answers (whose steps these are): the chat's query runs on its seeded user and a recording model keeps the
answer prompt. Genders by position. None is approved until she has reviewed it.

    python -m research.dataset.ft12_answers --inputs   # -> raw/ft12_gaps/answer_inputs.json
    python -m research.dataset.ft12_answers --check    # each draft in raw/ft12_gaps/answers.json through the app
    python -m research.dataset.ft12_answers --build    # -> data/ft12/answers_{train,validation}.jsonl
"""

import argparse

from research.dataset import build
from research.dataset import ft11_answers as a
from research.dataset import ft12_gaps  # noqa: F401  (its builders)

RAW = build.RAW_DIR / "ft12_gaps"
INPUTS, WRITTEN = RAW / "answer_inputs.json", RAW / "answers.json"
OUT = build.DATA_DIR / "ft12"
TWO_ITEMS = ("g-b62", "g-b63", "g-b64", "g-b65", "g-b66", "g-b67", *(f"g-b{n}" for n in range(308, 348)))
ONE_ITEM = (
    "g-b03", "g-b05", "g-b07", "g-b11", "g-b12", "g-b14", "g-b16", "g-b18", "g-b19", "g-b20", "g-b23", "g-b24",
    "g-b25", "g-b26", "g-b28", "g-b29", "g-b34", "g-b41", "g-b263", "g-b267", "g-b268", "g-b271", "g-b277", "g-b285",
    "g-b288", "g-b294", "g-b295", "g-b296", "g-b297", "g-b304",
)  # fmt: skip
ITEMS = TWO_ITEMS + ONE_ITEM
RUN = {"items": ITEMS, "jobs_files": (ft12_gaps.JOBS_FILE,), "talk_jobs": None, "retired": frozenset()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--build", action="store_true")
    args = parser.parse_args(argv)
    if args.inputs:
        print(a.inputs(INPUTS, **RUN))
    elif args.check:
        print(a.check(INPUTS, WRITTEN, **RUN))
    else:
        print(a.build_lines(INPUTS, WRITTEN, OUT, "ft12/answers"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
