"""Ollama access shared by the LLM source and the LLM picker, plus their JSON cache files."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path

from phonetic_validator.config import get_config

log = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


class Ollama:
    def __init__(self, model: str = "", think: bool | None = None):
        import ollama
        cfg = get_config().llm
        self.model = model or cfg.model
        self.think = cfg.think if think is None else think
        self._client = ollama.Client(timeout=cfg.timeout_seconds)

    def ask_json(self, system: str, user: str) -> dict | None:
        """Send one chat turn; return the JSON object in the reply, or None."""
        response = self._client.chat(model=self.model, think=self.think, messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ])
        text = strip_thinking(response["message"]["content"])
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            data = json.loads(text[start:end + 1])
        except ValueError:
            return None
        return data if isinstance(data, dict) else None


def connect(model: str = "", think: bool | None = None) -> Ollama | None:
    try:
        return Ollama(model, think)
    except ImportError:
        log.warning("ollama package not installed (pip install ollama), skipping LLM steps")
    except Exception as e:
        log.warning("Ollama unavailable (%s), skipping LLM steps", e)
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
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def save_cache(path: Path, entries: dict[str, dict], note: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"_note": note, **dict(sorted(entries.items()))}, f, indent=2, ensure_ascii=False)
    # Windows refuses the replace while another program has the file open: retry, then keep it in memory
    # (the whole cache is written again on the next save, so nothing is lost).
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.5)
    logging.getLogger(__name__).warning("Could not update %s (open in another program?); "
                                        "will try again on the next save", path)
