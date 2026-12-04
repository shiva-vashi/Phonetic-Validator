"""Ollama access shared by the LLM source and the LLM picker, plus their JSON cache files."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.exceptions import LlmError, LlmUnavailable
from phonetic_validator.files import read_json, write_json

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
        try:
            self._client = ollama.Client(timeout=cfg.timeout_seconds)
        except Exception as e:  # the library raises several types; all mean "can't connect"
            raise LlmUnavailable(f"Ollama unavailable ({e})") from e

    def ask_json(self, system: str, user: str) -> dict | None:
        """Send one chat turn; return the JSON object in the reply, or None if the reply has none.
        Raises LlmError if the call itself fails."""
        try:
            response = self._client.chat(model=self.model, think=self.think, messages=[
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


def load_cache(path: Path) -> dict[str, dict]:
    """A cache file's entries, without its `_note`; {} if it is missing or unreadable."""
    data = read_json(path, default={})
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def save_cache(path: Path, entries: dict[str, dict], note: str) -> None:
    """Write a cache file sorted by word, with `note` first. If the file is locked by another program the
    entries stay in memory and the next save writes them all."""
    write_json(path, {"_note": note, **dict(sorted(entries.items()))})
