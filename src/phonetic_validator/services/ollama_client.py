"""Ollama access shared by the LLM source and the LLM picker."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from contextlib import contextmanager
from typing import Iterator

from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, HttpInfo, LlmInfo, LogContext, ensure
from phonetic_validator.core.exceptions import LlmError, LlmUnavailable
from phonetic_validator.core.protocols import LanguageModel

log = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
DEFAULT_HOST = "http://127.0.0.1:11434"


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
        self.host = os.environ.get("OLLAMA_HOST") or DEFAULT_HOST
        self.last_call: dict = {}   # the last reply's token counts and sizes, read by timed_chat for its event
        try:
            self._client = ollama.Client(timeout=cfg.timeout_seconds)
        except Exception as e:  # the library raises several types; all mean "can't connect"
            raise LlmUnavailable(f"Ollama unavailable ({e})") from e

    def ask_json(self, system: str, user: str) -> dict | None:
        """Send one chat turn; return the JSON object in the reply, or None if the reply has none.
        Raises LlmError if the call itself fails."""
        self.last_call = {}
        try:
            response = self._client.chat(model=self.model, think=self.think, options=self.options, messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ])
        except Exception as e:  # network, timeout and server errors from the ollama/httpx libraries
            raise LlmError(str(e)) from e
        message = response["message"]
        content = message["content"] or ""
        thinking = message.get("thinking") or ""
        completion, eval_ns = response_field(response, "eval_count"), response_field(response, "eval_duration")
        load_ns = response_field(response, "load_duration")
        self.last_call = {
            "prompt_tokens": response_field(response, "prompt_eval_count"),
            "completion_tokens": completion,
            "tokens_per_sec": round(completion / (eval_ns / 1e9), 1) if completion and eval_ns else None,
            "response_chars": len(content),
            "reasoning_chars": len(thinking) + len(content) - len(strip_thinking(content)),
            "load_ms": round(load_ns / 1e6, 1) if load_ns else None,
        }
        return parse_json_reply(content)


def response_field(response, name: str) -> int | None:
    """A numeric field of an ollama reply (a dict, or the library's ChatResponse object), or None."""
    value = response.get(name) if isinstance(response, dict) else getattr(response, name, None)
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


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
               attempt: int | None = None, system: str = "") -> Iterator[LogContext]:
    """A span for one LLM call: an ollama.chat event (dataset llm) with its duration and outcome, like
    Project-Rudra's. Fill span.span_event.metadata inside the block (slot 2: the call's own result).

    After the block it adds what the reply reported: token counts and speed (app.llm.*), the endpoint
    (url.full, http.*), and the metadata response_chars, reasoning_chars, load_ms, think, prompt_version
    (`purpose`@ the system prompt's fingerprint, so a prompt change shows up in Kibana)."""
    llm = LlmInfo(model=getattr(client, "model", ""), purpose=purpose)
    host = getattr(client, "host", "")
    http = HttpInfo(method="POST", url=f"{host}/api/chat", request_bytes=len(system.encode()) + len(user.encode())) \
        if host else None
    with ensure(logctx).span(Category.LLM, "ollama.chat", provider="ollama", attempt=attempt, llm=llm,
                             http=http) as span:
        event = span.span_event
        event.metadata["prompt_chars"] = len(user)
        try:
            yield span
        finally:
            call = getattr(client, "last_call", None) or {}
            llm.prompt_tokens = call.get("prompt_tokens")
            llm.completion_tokens = call.get("completion_tokens")
            llm.tokens_per_sec = call.get("tokens_per_sec")
            if http is not None and call:
                http.status_code = 200
            for key in ("response_chars", "reasoning_chars", "load_ms"):
                if call.get(key) is not None:
                    event.metadata[key] = call[key]
            think = getattr(client, "think", None)
            if call and think is not None:
                event.metadata["think"] = think
            if system:
                event.metadata["prompt_version"] = prompt_version(purpose, system)


def prompt_version(purpose: str, system: str) -> str:
    """`purpose@fingerprint` of a system prompt: the same text always gives the same value."""
    return f"{purpose}@{hashlib.sha256(system.encode('utf-8')).hexdigest()[:8]}"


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
