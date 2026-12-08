"""LLM as a source: asks the local model for a word's IAST spelling.

Answers are saved to output/llm_sources.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

import functools
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.core.events import Category, LogContext, ensure
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.services.ollama_client import timed_chat
from phonetic_validator.core.protocols import LanguageModel, ModelFactory
from phonetic_validator.utilities.files import load_cache, load_json, load_prompt, save_cache


CACHE_FILE = "llm_sources.json"
NOTE = "LLM answers for the 'llm' source. Delete a word to ask again next run."
PROMPT_FILE = "llm_source.txt"

# Only an explicit English/other answer skips a word: any other origin the model writes ("hindi", "pali",
# "Sanskrit (Vedic)") is an Indian-language word and keeps its IAST.
NOT_SANSKRIT_ORIGINS = frozenset({"english", "other"})

IAST_ONLY = re.compile(r"^[a-zāīūṛṝḷḹṃṁḥśṣṭḍṇñṅ ]+$")
DEVANAGARI = re.compile("[ऀ-ॿ]")


@dataclass(frozen=True)
class Cleanup:
    """Repairs for near-IAST answers, from data/iast_cleanup.json (see its _note). Answers rejected under an
    older `version` are tried again with the current repairs."""
    version: int
    sequences: list[tuple[str, str]]
    characters: dict


@functools.cache
def cleanup() -> Cleanup:
    path = get_config().data_path / "iast_cleanup.json"
    if not path.is_file():
        return Cleanup(1, [], {})
    data = load_json(path)
    sequences = [(unicodedata.normalize("NFC", k), v) for k, v in data.get("sequences", {}).items()
                 if not k.startswith("_")]
    chars = str.maketrans({k: v for k, v in data.get("characters", {}).items() if not k.startswith("_")})
    return Cleanup(int(data.get("version", 1)), sequences, chars)


def clean_iast(raw: str) -> str:
    """The model's answer in plain IAST, as far as it can be repaired."""
    c = cleanup()
    s = unicodedata.normalize("NFC", raw.strip().lower())
    for seq, rep in c.sequences:
        s = s.replace(seq, rep)
    return re.sub(r"\s+", " ", s.translate(c.characters)).strip()


class LlmSource:
    def __init__(self, source: SourceConfig, output_dir: Path, connect: ModelFactory, data_path: Path | None = None):
        self.source = source
        self.system_prompt = load_prompt((data_path or get_config().data_path) / "prompts" / PROMPT_FILE)
        # Skipping a word is the costly mistake, so an English/other verdict holds only for the prompt it came from.
        self.prompt_id = hashlib.sha256(self.system_prompt.encode("utf-8")).hexdigest()[:12]
        self.path = output_dir / CACHE_FILE
        self.cache = load_cache(self.path)
        self.connect = connect
        self._client: LanguageModel | None = None
        self._unavailable = False
        # Where the last suggest() answer came from, for the step.llm_source event: cache, cache_rejected,
        # repaired, llm, llm_rejected, llm_failed or llm_unavailable.
        self.last_from = ""

    def suggest(self, word: str, section: str, logctx: LogContext | None = None) -> dict | None:
        """{"iast", "origin", "reason"} for the word, from the cache or a new LLM call.
        Returns a dict with origin but no iast for non-Sanskrit words, or None if the LLM failed."""
        prev = self.cache.get(word)
        self.last_from = "cache"
        if prev and prev.get("origin") in NOT_SANSKRIT_ORIGINS:
            if prev.get("prompt") == self.prompt_id:
                return prev  # cached as English/other: origin but no iast
            prev = None  # an English/other verdict under an older prompt: asked again
        if prev and prev.get("iast") and prev.get("origin"):
            return prev
        # An answer with IAST but no origin is from the prompt before origin classification: asked again below.
        if prev and not prev.get("iast") and prev.get("version", 1) >= cleanup().version:
            self.last_from = "cache_rejected"
            return None  # rejected under the current cleanup: not asked again every run
        if prev and prev.get("rejected"):  # rejected under an older cleanup: maybe repairable now, for free
            iast = clean_iast(prev["rejected"])
            if IAST_ONLY.match(iast):
                self.last_from = "repaired"
                return self.save(word, {"iast": iast, "origin": "sanskrit",
                                        "reason": "repaired: " + prev["rejected"]})

        client = self.client()
        if client is None:
            self.last_from = "llm_unavailable"
            return None
        self.last_from = "llm"
        user = f"Word: {word}"
        if section:
            user += f"\nTopic: {section.removeprefix('_section_').replace('_', ' ')}"
        raw, data = "", {}
        for attempt in range(2):  # one retry, telling the model what was wrong with its answer
            try:
                with timed_chat(logctx, client, "iast_source", user, attempt + 1, self.system_prompt) as span:
                    data = client.ask_json(self.system_prompt, user) or {}
                    span.span_event.metadata["answered"] = bool(data)
            except LlmError as e:
                self.last_from = "llm_failed"
                ensure(logctx).warning(f"LLM source failed for {word}: {e}", "llm_source.failed", Category.METHOD,
                                       metadata={"word": word, "error": str(e), "attempt": attempt + 1})
                return None
            origin = str(data.get("origin") or "").strip().lower()
            if origin in NOT_SANSKRIT_ORIGINS:
                return self.save(word, {"iast": "", "origin": origin, "prompt": self.prompt_id,
                                        "reason": str(data.get("reason") or "")})
            raw = str(data.get("iast") or "").strip()
            iast = clean_iast(raw)
            if IAST_ONLY.match(iast):
                return self.save(word, {"iast": iast, "origin": origin or "sanskrit",
                                        "reason": str(data.get("reason", ""))})
            hint = "It is in Devanagari script. " if DEVANAGARI.search(raw) else ""
            user += (f"\n\nYour previous answer {raw!r} is not valid IAST. {hint}"
                     "Give the IAST spelling in Latin letters with IAST diacritics only.")
        self.last_from = "llm_rejected"
        ensure(logctx).warning(f"LLM source: rejected answer for {word}: {raw!r}", "llm_source.rejected",
                               Category.METHOD, metadata={"word": word, "answer": raw, "attempts": 2})
        self.save(word, {"iast": "", "rejected": raw, "version": cleanup().version})
        return None

    def save(self, word: str, entry: dict) -> dict:
        self.cache[word] = entry
        save_cache(self.path, self.cache, NOTE)
        return entry

    def client(self) -> LanguageModel | None:
        if self._client is None and not self._unavailable:
            self._client = self.connect()
            self._unavailable = self._client is None
        return self._client
