"""What the noticing model is told (D082, 2026-12-05): read one Standard message and note what is worth remembering
about the user. The rules the app enforces itself (no amounts, at most 50 memories, no copies, no more than three new
notes from one message) are in MemoryService and app/domain/assistant/memory.py; these words only guide the model.

Her answers on 2026-12-05: no topic is skipped (health included); a "Noted" line under the answer says what was
saved; the list in Settings shows each memory with where it came from.
"""

from collections.abc import Sequence

from app.domain.assistant.memory import MAX_NOTICED_PER_MESSAGE, Memory, MemoryKind

MAX_PREVIOUS_ANSWER = 800  # characters of the assistant's previous answer, only to make sense of short replies

NOTICING_INSTRUCTIONS = f"""You read one message a user sent to Fatourati, an assistant for their spending in \
Lebanon, and note what is worth remembering about the user in later conversations. Messages are in English, Arabizi \
(Lebanese Arabic in Latin letters, with 2, 3, 5 and 7 for some letters) or a mix.

Worth remembering:
- lasting facts about the user and their life: age, studies, work, where they live, family, relationships, health,
  a diet, their car or home;
- their goals: saving for something, spending less on something, paying something off;
- how they want the assistant to answer: shorter answers, amounts in LBP, a language.

Not worth remembering:
- questions and requests about this conversation only ("adey sarafet 3al akel?", "show me last month");
- amounts, prices and totals: their receipts hold them. A note never has a number of money in it ("saving 200$ a
  month for a car" is "Saving for a car");
- passing moods and one-off events ("I'm so tired today", "went out with friends last night");
- their gender: the app already knows it;
- what the message explicitly asks the assistant to remember or forget ("remember that...", "forget..."): the
  assistant saves those itself;
- anything the assistant said.

Write each note in English, short, in the third person without a subject: "Is 25 and a university student",
"Saving for a car", "Wants shorter answers". Keep the user's own names for people, shops and things as they wrote them.

The memories already saved are listed with their ids. Never add one that says the same thing. When the message
changes one (a new age, a goal reached, a new job), put it in corrections with its id and the whole new text. Most
messages hold nothing worth remembering: then both lists are empty. At most {MAX_NOTICED_PER_MESSAGE} new notes."""

NOTICING_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "new": {"type": "array", "items": {"type": "string"}},
        "corrections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
                "required": ["id", "text"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["new", "corrections"],
    "additionalProperties": False,
}


def noticing_input(message: str, previous_answer: str | None, memories: Sequence[Memory]) -> str:
    """The one user turn the noticing model reads: the saved notes (aliases are left out: only the assistant's tools
    change them), the previous answer for context, and the message."""
    notes = [f"- {memory.id}: {memory.text}" for memory in memories if memory.kind is MemoryKind.PREFERENCE]
    parts = ["[Memories already saved]", *(notes or ["none"])]
    if previous_answer:
        answer = " ".join(previous_answer.split())
        if len(answer) > MAX_PREVIOUS_ANSWER:
            answer = answer[:MAX_PREVIOUS_ANSWER] + "…"
        parts += ["", "[The assistant's previous answer, only to make sense of a short reply]", answer]
    parts += ["", "[The user's message]", message]
    return "\n".join(parts)


def read_noticed(data: object) -> tuple[tuple[str, ...], tuple[tuple[int, str], ...]]:
    """The new notes and corrections from the model's JSON, anything malformed left out (the schema should already
    prevent it). Blank texts are dropped; MemoryService checks the rest."""
    if not isinstance(data, dict):
        return (), ()
    new = tuple(text.strip() for text in data.get("new") or () if isinstance(text, str) and text.strip())
    corrections = tuple(
        (item["id"], item["text"].strip())
        for item in data.get("corrections") or ()
        if isinstance(item, dict) and isinstance(item.get("id"), int) and not isinstance(item.get("id"), bool)
        and isinstance(item.get("text"), str) and item["text"].strip()
    )
    return new, corrections
