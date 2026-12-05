"""The memory noticer (D082) through the real SDK, against a fake HTTP transport (no network, no paid call): what is
sent (Haiku, the instructions, the JSON schema, low effort, the saved notes and the message) and how the reply is read
(new notes, corrections, tokens, a refusal or a cut-off reply as nothing, failures as ModelFailed). The responses are
written by the tests in the documented shape, so they prove the protocol only, never what Haiku would notice."""

import json
from datetime import UTC, datetime

import anthropic
import httpx2
import pytest

from app.application.assistant.memory_noticing import NOTICING_INSTRUCTIONS, NOTICING_SCHEMA, noticing_input, read_noticed
from app.domain.assistant.errors import ModelFailed
from app.domain.assistant.memory import Memory, MemoryKind
from app.domain.assistant.names import NameKind
from app.infrastructure.language_model.anthropic_memory_noticer import AnthropicMemoryNoticer

KEY = "sk-ant-test-not-a-real-key"
NOW = datetime(2026, 12, 5, tzinfo=UTC)
MEMORIES = (
    Memory(4, MemoryKind.PREFERENCE, "Is 25 and works at a bank", NOW, NOW),
    Memory(7, MemoryKind.ALIAS, '"zwz" means the shop "Zaatar w Zeit"', NOW, NOW, alias="zwz",
           target_kind=NameKind.VENDOR, target_name="Zaatar w Zeit"),
)  # fmt: skip


def _reply(found: dict | None, stop_reason="end_turn", text=None):
    content = [{"type": "text", "text": text if text is not None else json.dumps(found)}]
    body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5", "content": content,
            "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 900, "output_tokens": 60, "cache_creation_input_tokens": 0,
                      "cache_read_input_tokens": 0}}  # fmt: skip
    return httpx2.Response(200, json=body)


class Server:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.bodies: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        step = self.responses.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def _noticer(server):
    client = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(server))
    return AnthropicMemoryNoticer(KEY, "claude-haiku-5-5", http_client=client, max_retries=0)


def test_it_sends_haiku_the_instructions_the_schema_and_low_effort():
    server = Server(_reply({"new": [], "corrections": []}))
    _noticer(server).notice("I'm saving for a car", None, MEMORIES)
    body = server.bodies[0]
    assert body["model"] == "claude-haiku-5-5"
    assert body["system"] == NOTICING_INSTRUCTIONS
    assert body["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": NOTICING_SCHEMA}}
    assert body["max_tokens"] == 1024
    assert "temperature" not in body and "thinking" not in body  # Haiku 5.5 refuses sampling settings
    assert body["messages"] == [{"role": "user", "content": noticing_input("I'm saving for a car", None, MEMORIES)}]
    assert body["messages"][-1]["role"] == "user"  # no prefill: Haiku 5.5 refuses it


def test_it_reads_the_new_notes_the_corrections_and_the_tokens():
    server = Server(_reply({"new": ["Saving for a car", "  "], "corrections": [{"id": 4, "text": "Is 26 and works at a bank"}]}))
    found = _noticer(server).notice("sar 3omre 26, w 3am waffer la seyyara", None, MEMORIES)
    assert found.new == ("Saving for a car",)  # a blank note is dropped
    assert found.corrections == ((4, "Is 26 and works at a bank"),)
    assert found.model == "claude-haiku-5-5"
    assert (found.tokens.input, found.tokens.output) == (900, 60)


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_a_refusal_or_a_cut_off_reply_notices_nothing_but_keeps_its_tokens(stop_reason):
    server = Server(_reply(None, stop_reason=stop_reason, text='{"new": ["Saving'))
    found = _noticer(server).notice("hi", None, ())
    assert (found.new, found.corrections) == ((), ())
    assert found.tokens.input == 900


def test_failures_are_model_failed_without_the_key():
    server = Server(httpx2.Response(500, json={"type": "error", "error": {"type": "api_error", "message": "boom"}}))
    with pytest.raises(ModelFailed) as failed:
        _noticer(server).notice("hi", None, ())
    assert "HTTP 500" in str(failed.value) and KEY not in str(failed.value)
    with pytest.raises(ModelFailed):
        _noticer(Server(_reply(None, text="not json"))).notice("hi", None, ())
    with pytest.raises(ModelFailed):
        _noticer(Server(httpx2.ConnectError("offline"))).notice("hi", None, ())


def test_the_input_lists_the_saved_notes_without_aliases_then_the_previous_answer_and_the_message():
    text = noticing_input("yes, a university student", "Are you a student? " + "x" * 2000, MEMORIES)
    assert text.startswith("[Memories already saved]\n- 4: Is 25 and works at a bank\n\n")
    assert "zwz" not in text  # aliases are changed by the assistant's tools only
    assert text.endswith("[The user's message]\nyes, a university student")
    previous = text.splitlines()[4]  # the previous answer, cut to 800 characters
    assert previous.startswith("Are you a student? x") and previous.endswith("x…") and len(previous) == 801
    assert noticing_input("hi", None, ()).startswith("[Memories already saved]\nnone\n\n[The user's message]")


def test_malformed_items_are_left_out():
    assert read_noticed({"new": ["Saving for a car", 3, None], "corrections": [{"id": "4", "text": "x"},
                         {"id": True, "text": "x"}, {"id": 5}, {"id": 6, "text": " Is 26 "}]}) == (
        ("Saving for a car",), ((6, "Is 26"),))  # fmt: skip
    assert read_noticed([]) == ((), ())
