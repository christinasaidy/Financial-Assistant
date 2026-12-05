"""The memory noticer (D082, 2026-12-05): Claude Haiku 5.5 reads one Standard question and returns, as JSON, what is
worth remembering about the user. Called alongside the Standard answer, so the "Noted" line comes with it.

Checked against the Claude API reference on 2026-12-05 (anthropic 2.12.0, pinned in pyproject.toml):
- claude-haiku-5-5: $0.10 / $0.50 per million input / output tokens up to 100K tokens of prompt; adaptive thinking
  only, on by default; effort low ... max (default medium); no assistant prefill and no temperature (both 400);
- JSON outputs: output_config.format {"type": "json_schema", "schema": ...}, every object with additionalProperties
  false; the first text block is then valid JSON, except after a refusal or max_tokens;
- a refusal (stop_reason "refusal") has no server-side fallback on this model: it is read as "nothing noticed".
Prompts under 512 tokens are not cached, so no cache_control is sent.

Any failure becomes ModelFailed with a short message: never the key, the request or the provider's raw response.
"""

import json

import anthropic

from app.application.assistant.dtos import NoticedMemories
from app.application.assistant.memory_noticing import (
    NOTICING_INSTRUCTIONS,
    NOTICING_SCHEMA,
    noticing_input,
    read_noticed,
)
from app.domain.assistant.errors import ModelFailed
from app.domain.assistant.usage import CallTokens

EFFORTS = ("low", "medium", "high", "xhigh", "max")


class AnthropicMemoryNoticer:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        max_output_tokens: int = 1024,
        effort: str = "low",
        timeout: float = 20.0,
        max_retries: int = 1,
        http_client: anthropic.DefaultHttpxClient | None = None,
    ) -> None:
        if effort not in EFFORTS:
            raise ValueError(f"MEMORY_NOTICING_EFFORT must be one of {', '.join(EFFORTS)}")
        self.model = model
        self._max_output_tokens = max_output_tokens
        self._effort = effort
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=max_retries,
                                           http_client=http_client)  # fmt: skip

    def notice(self, message: str, previous_answer: str | None, memories) -> NoticedMemories:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=self._max_output_tokens,
                system=NOTICING_INSTRUCTIONS,
                messages=[{"role": "user", "content": noticing_input(message, previous_answer, memories)}],
                output_config={"effort": self._effort, "format": {"type": "json_schema", "schema": NOTICING_SCHEMA}},
            )
        except anthropic.APITimeoutError as exc:
            raise ModelFailed("The memory model did not answer in time") from exc
        except anthropic.APIConnectionError as exc:
            raise ModelFailed("The memory model could not be reached") from exc
        except anthropic.APIStatusError as exc:
            raise ModelFailed(f"The memory model returned an error (HTTP {exc.status_code})") from exc
        except (anthropic.AnthropicError, ValueError, TypeError) as exc:
            raise ModelFailed(f"The memory model's response could not be used ({type(exc).__name__})") from exc
        tokens = _tokens(response)
        model = getattr(response, "model", None) or self.model
        if response.stop_reason != "end_turn":  # a refusal, or cut off at max_tokens: nothing is saved
            return NoticedMemories(model=model, tokens=tokens)
        text = next((block.text for block in response.content or [] if getattr(block, "type", None) == "text"), "")
        try:
            new, corrections = read_noticed(json.loads(text))
        except ValueError as exc:
            raise ModelFailed("The memory model's JSON could not be read") from exc
        return NoticedMemories(new, corrections, model, tokens)

    def close(self) -> None:
        self._client.close()


def _tokens(response) -> CallTokens | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    return CallTokens(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
                      getattr(usage, "cache_creation_input_tokens", None) or 0, None, None,
                      getattr(usage, "cache_read_input_tokens", None) or 0)  # fmt: skip
