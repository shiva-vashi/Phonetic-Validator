"""LLM as a source: asks the local model for a word's IAST spelling.

Answers are saved to output/llm_sources.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from phonetic_validator.config import SourceConfig
from phonetic_validator.ollama_client import connect, load_cache, save_cache

log = logging.getLogger(__name__)

CACHE_FILE = "llm_sources.json"
NOTE = "LLM answers for the 'llm' source. Delete a word to ask again next run."
SYSTEM_PROMPT = """\
You are a Sanskrit scholar. Given a loosely romanized Sanskrit (or Hindu/Vedic) word or name, \
give its correct IAST spelling as used in Sanskrit, with all diacritics (ā ī ū ṛ ṃ ḥ ś ṣ ṭ ḍ ṇ ñ ṅ). \
Keep spaces between words. If it is an English plural or adjective of a Sanskrit word \
(e.g. Puranas, Vedantic), give the IAST of the Sanskrit word followed by the English ending.

Respond with ONLY a JSON object: {"iast": "<spelling>", "reason": "<one short sentence>"}"""

IAST_ONLY = re.compile(r"^[a-zāīūṛṝḷḹṃṁḥśṣṭḍṇñṅ ]+$")


def suggest_batch(words: list[tuple[str, str]], source: SourceConfig, output_dir: Path) -> dict[str, dict]:
    """IAST suggestions for (word, section) pairs: {word: {"iast", "reason"}}. Cached words are not re-asked."""
    path = output_dir / CACHE_FILE
    cache = load_cache(path)
    todo = [(w, s) for w, s in words if w not in cache]
    log.info("LLM source: %d cached, %d to ask", len(words) - len(todo), len(todo))

    if todo:
        client = connect(source.model)
        if client is not None:
            for i, (word, section) in enumerate(todo, 1):
                user = f"Word: {word}"
                if section:
                    user += f"\nTopic: {section.removeprefix('_section_').replace('_', ' ')}"
                try:
                    data = client.ask_json(SYSTEM_PROMPT, user)
                except Exception as e:
                    log.warning("LLM source failed for %s: %s", word, e)
                    continue
                iast = str((data or {}).get("iast", "")).strip().lower()
                if not IAST_ONLY.match(iast):
                    log.warning("LLM source: rejected answer for %s: %r", word, iast)
                    continue
                cache[word] = {"iast": iast, "reason": str(data.get("reason", ""))}
                save_cache(path, cache, NOTE)
                log.info("LLM source %d/%d: %s -> %s", i, len(todo), word, iast)

    return {w: cache[w] for w, _ in words if w in cache}
