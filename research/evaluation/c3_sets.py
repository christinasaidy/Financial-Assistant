"""The C3 evaluation sets (approved by the user on 2026-11-26), for the report:
- her chat (data/c3_her_chat.json): her own 25 November chat with fine-tune 5 + checks on test user T1, as a
  regression set. Every turn is asked with the earlier turns' gold replies as history, trimmed the way the app trims
  it (the last 6 exchanges, at most 6,000 characters). 'App' turns ("w ghayro?", "ma fhemet") are answered by the
  app, not the model: they are left out of the SQL-step score and scored only in the full chat;
- list vs top and two readings (data/c3_list_top*.json, data/c3_two_readings.json): written by the blind examiner,
  in the format of fine-tune 5's behaviours and answers sets (ft5_sets.load_behaviours / load_answers).
"""

import json
from dataclasses import replace
from pathlib import Path

from app.domain.assistant.prompt import Exchange

from research.evaluation.ft5_sets import (
    Chat,
    SetError,
    _history_reply,
    _question,
    _unique,
)
from research.evaluation.questions import DATA_DIR

HER_CHAT_FILE = DATA_DIR / "c3_her_chat.json"
APP_TURNS = ("what_else", "explain_again")
HISTORY_EXCHANGES, HISTORY_CHARACTERS = 6, 6000  # as the app: assistant_service.DEFAULT_HISTORY_*


def load_her_chat(path: Path = HER_CHAT_FILE) -> tuple[list[Chat], dict[str, str]]:
    """Her chats, and the app turns (turn id -> what the app does). A turn's id is HC + her turn number."""
    data = json.loads(path.read_text(encoding="utf-8"))
    chats, app_turns = [], {}
    for entry in data["chats"]:
        history: list[Exchange] = []
        turns = []
        for number, turn in enumerate(entry["turns"], 1):
            ident = f"HC{int(turn['her_turn']):02d}"
            question = _question(turn, ident, entry["user"], turn.get("language", entry["language"]),
                                 tuple(trimmed(history)))  # fmt: skip
            turns.append(replace(question, chat=entry["id"], turn=number))
            if "app" in turn:
                if turn["app"] not in APP_TURNS:
                    raise SetError(f"{ident}: unknown app turn {turn['app']}")
                app_turns[ident] = turn["app"]
            history.append(Exchange(turn["question"], _history_reply(turn, question, ident)))
        chats.append(Chat(entry["id"], entry["user"], entry["language"], (), tuple(turns)))
    _unique([t.id for c in chats for t in c.turns], "turn")
    return chats, app_turns


def run_her_chat(settings, model) -> list:
    """Every model turn of her chat (app turns left out), asked with its gold history; ft5_run Reports, in order.
    With ft5_run.ExpectedFt5Model (free) every turn must be right: that checks the set, not a model."""
    import tempfile

    from research.dataset.catalogue import (
        BATCH3_EXTENSION,
        BATCH4_EXTENSION,
        load_catalogue,
    )
    from research.evaluation.ft5_run import _ask, _remove, seeded
    from research.evaluation.ft5_sets import load_users

    chats, app_turns = load_her_chat()
    catalogue = load_catalogue(extension=(BATCH3_EXTENSION, BATCH4_EXTENSION))
    reports = []
    with tempfile.TemporaryDirectory() as storage:
        run = seeded(settings, model, load_users()[chats[0].user], Path(storage), catalogue)
        try:
            for chat in chats:
                reports += [_ask(run, turn, model, turn.history) for turn in chat.turns if turn.id not in app_turns]
        finally:
            _remove(run.evaluation, run.user_id)
    return reports


def trimmed(history: list[Exchange]) -> list[Exchange]:
    """The earlier exchanges the app would send: the last 6, dropping the oldest while over 6,000 characters."""
    kept = history[-HISTORY_EXCHANGES:]
    while kept and sum(len(e.question) + len(e.reply) for e in kept) > HISTORY_CHARACTERS:
        kept = kept[1:]
    return kept
