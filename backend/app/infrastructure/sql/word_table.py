"""The word table asset (assistant_assets/names/word_table.json, made by research/dataset/word_table.py)."""

import json
from functools import lru_cache
from pathlib import Path

from app.domain.assistant.mentions import WordTable

WORD_TABLE_FILE = Path(__file__).resolve().parents[2] / "assistant_assets" / "names" / "word_table.json"


@lru_cache(maxsize=4)
def load_word_table(path: Path = WORD_TABLE_FILE) -> WordTable:
    return WordTable.from_dict(json.loads(path.read_text(encoding="utf-8")))
