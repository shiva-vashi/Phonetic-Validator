"""Ollama access shared by the LLM source and the LLM picker."""
from __future__ import annotations

import json
import logging
import re
from contextlib import contextmanager
from typing import Iterator

from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, LlmInfo, LogContext, ensure
from phonetic_validator.core.exceptions import LlmError, LlmUnavailable
from phonetic_validator.core.protocols import LanguageModel

log = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


class Ollama:
    def __init__(self, model: str = "", think: bool | None = None):
        try:
            import ollama
        except ImportError as e:
            raise LlmUnavailable("ollama package not installed (pip install ollama)") from e
        cfg = get_config().llm
        self.model = model or cfg.model
        self.think = cfg.think if think is None else think
        self.options = {"temperature": cfg.temperature, "seed": cfg.seed}
        try:
            self._client = ollama.Client(timeout=cfg.timeout_seconds)
        except Exception as e:  # the library raises several types; all mean "can't connect"
            raise LlmUnavailable(f"Ollama unavailable ({e})") from e

    def ask_json(self, system: str, user: str) -> dict | None:
        """Send one chat turn; return the JSON object in the reply, or None if the reply has none.
        Raises LlmError if the call itself fails."""
        try:
            response = self._client.chat(model=self.model, think=self.think, options=self.options, messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ])
        except Exception as e:  # network, timeout and server errors from the ollama/httpx libraries
            raise LlmError(str(e)) from e
        return parse_json_reply(response["message"]["content"])


def parse_json_reply(content: str) -> dict | None:
    """The JSON object in a model reply (after removing <think> blocks), or None."""
    text = strip_thinking(content)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


@contextmanager
def timed_chat(logctx: LogContext | None, client: LanguageModel, purpose: str, user: str,
               attempt: int | None = None) -> Iterator[LogContext]:
    """A span for one LLM call: an ollama.chat event (dataset llm) with its duration and outcome, like the
    YouTube Automation project's. Fill span.event.metadata inside the block."""
    with ensure(logctx).span(Category.LLM, "ollama.chat", provider="ollama", attempt=attempt,
                             llm=LlmInfo(model=getattr(client, "model", ""), purpose=purpose)) as span:
        span.event.metadata["prompt_chars"] = len(user)
        yield span


def connect(model: str = "", think: bool | None = None) -> Ollama | None:
    """An Ollama client, or None (with a warning) if the LLM can't be used."""
    try:
        return Ollama(model, think)
    except LlmUnavailable as e:
        log.warning("%s; skipping LLM steps", e)
        return None


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks from reasoning models like qwen3."""
    text = THINK_BLOCK.sub("", text)
    lower = text.lower()
    if "</think>" in lower:
        text = text[lower.rindex("</think>") + len("</think>"):]
    elif "<think>" in lower:
        text = text[:lower.index("<think>")]
    return text.strip()
