"""LLM as a source: asks the local model for a word's IAST spelling.

Answers are saved to output/llm_sources.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from phonetic_validator.config import SourceConfig
from phonetic_validator.ollama_client import Ollama, connect, load_cache, save_cache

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
# Near-IAST letters the model sometimes uses: e and o are always long in Sanskrit, so ē/ō are just e/o.
CLEANUP = str.maketrans({"ē": "e", "ō": "o", "ṁ": "ṃ"})


class LlmSource:
    def __init__(self, source: SourceConfig, output_dir: Path):
        self.source = source
        self.path = output_dir / CACHE_FILE
        self.cache = load_cache(self.path)
        self._client: Ollama | None = None
        self._unavailable = False

    def suggest(self, word: str, section: str) -> dict | None:
        """{"iast", "reason"} for the word, from the cache or a new LLM call (saved immediately)."""
        if word in self.cache:  # a rejected answer is cached too (iast ""), so it isn't re-asked every run
            return self.cache[word] if self.cache[word].get("iast") else None
        client = self._connect()
        if client is None:
            return None
        user = f"Word: {word}"
        if section:
            user += f"\nTopic: {section.removeprefix('_section_').replace('_', ' ')}"
        try:
            data = client.ask_json(SYSTEM_PROMPT, user)
        except Exception as e:
            log.warning("LLM source failed for %s: %s", word, e)
            return None
        raw = str((data or {}).get("iast", "")).strip().lower()
        iast = re.sub(r"\s+", " ", raw.translate(CLEANUP).replace("-", ""))
        if IAST_ONLY.match(iast):
            self.cache[word] = {"iast": iast, "reason": str(data.get("reason", ""))}
        else:
            log.warning("LLM source: rejected answer for %s: %r", word, raw)
            self.cache[word] = {"iast": "", "rejected": raw}
        save_cache(self.path, self.cache, NOTE)
        return self.cache[word] if self.cache[word]["iast"] else None

    def _connect(self) -> Ollama | None:
        if self._client is None and not self._unavailable:
            self._client = connect(self.source.model)
            self._unavailable = self._client is None
        return self._client
