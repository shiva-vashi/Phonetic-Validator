"""LLM as the final picker: chooses the best candidate among all sources' answers.

Picks are saved to output/llm_picks.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

import logging
from pathlib import Path

from phonetic_validator.core.events import LogContext
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.core.protocols import LanguageModel, ModelFactory
from phonetic_validator.services.ollama_client import timed_chat
from phonetic_validator.utilities.files import load_cache, save_cache

log = logging.getLogger(__name__)

PICKS_FILE = "llm_picks.json"
NOTE = "LLM picks for ambiguous entries. Delete a word to re-ask the LLM next run."
SYSTEM_PROMPT = """\
You are a Sanskrit pronunciation expert. You will be given a romanized Sanskrit word \
and several candidates, each with an English respelling (what a TTS voice will read aloud), \
its IAST transliteration, IPA, and which sources proposed it (more agreeing sources is stronger evidence). \
Pick the single candidate whose respelling, read aloud by an English voice, is closest to how \
this word is actually pronounced in Hindu/Vedic tradition.

Respond with ONLY a JSON object: {"pick": <0-based index>, "reason": "<one sentence>"}"""


def build_user_msg(word: str, candidates: list[dict]) -> str:
    lines = [f"Word: {word}", "Candidates:"]
    for i, c in enumerate(candidates):
        if not c["iast"]:  # the "input" source: the channel file's current value, a respelling only
            lines.append(f"  {i}: respelling={c['respelling']}  (current value in the channel's file; no IAST)  "
                         f"sources={','.join(c['sources'])}  confidence={c['confidence']}")
            continue
        lines.append(f"  {i}: respelling={c['respelling']}  IAST={c['iast']}  IPA={c['ipa']}  "
                     f"sources={','.join(c['sources'])}  confidence={c['confidence']}")
    return "\n".join(lines)


def same_candidate(c: dict, prev: dict) -> bool:
    """A cached pick still matches a candidate: same IAST, or same respelling for the IAST-less input one."""
    if c["iast"] or prev.get("iast"):
        return c["iast"] == prev.get("iast")
    return c["respelling"] == prev.get("respelling")


class LlmPicker:
    def __init__(self, output_dir: Path, connect: ModelFactory):
        self.path = output_dir / PICKS_FILE
        self.cache = load_cache(self.path)
        self.connect = connect
        self._client: LanguageModel | None = None
        self._unavailable = False

    def pick(self, word: str, candidates: list[dict], logctx: LogContext | None = None) -> dict | None:
        """{"pick", "respelling", "iast", "reason"}, from the cache or a new LLM call (saved immediately).

        A cached pick is reused only while it is still one of the candidates (by IAST, or by respelling
        for the IAST-less input candidate).
        """
        prev = self.cache.get(word)
        if prev:
            idx = next((i for i, c in enumerate(candidates) if same_candidate(c, prev)), None)
            if idx is not None:
                return {**prev, "pick": idx}

        client = self.client()
        if client is None:
            return None
        user = build_user_msg(word, candidates)
        try:
            with timed_chat(logctx, client, "iast_pick", user) as span:
                data = client.ask_json(SYSTEM_PROMPT, user)
                span.event.metadata["candidates"] = len(candidates)
            idx = int((data or {}).get("pick", -1))
        except (LlmError, ValueError, TypeError) as e:  # call failed, or "pick" isn't a number
            log.warning("LLM picker failed for %s: %s", word, e)
            return None
        if not 0 <= idx < len(candidates):
            log.warning("LLM picker: invalid pick for %s: %r", word, data)
            return None
        chosen = candidates[idx]
        self.cache[word] = {"pick": idx, "respelling": chosen["respelling"], "iast": chosen["iast"],
                            "reason": str(data.get("reason", ""))}
        save_cache(self.path, self.cache, NOTE)
        return self.cache[word]

    def client(self) -> LanguageModel | None:
        if self._client is None and not self._unavailable:
            self._client = self.connect()
            self._unavailable = self._client is None
        return self._client
