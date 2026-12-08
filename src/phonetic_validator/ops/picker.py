"""LLM as the final picker: chooses the best candidate among all sources' answers.

Picks are saved to output/llm_picks.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, LogContext, ensure
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.core.protocols import LanguageModel, ModelFactory
from phonetic_validator.services.ollama_client import timed_chat
from phonetic_validator.utilities.files import load_cache, load_prompt, save_cache


PICKS_FILE = "llm_picks.json"
NOTE = "LLM picks for ambiguous entries. Delete a word to re-ask the LLM next run."
PROMPT_FILE = "llm_picker.txt"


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
    def __init__(self, output_dir: Path, connect: ModelFactory, data_path: Path | None = None):
        self.system_prompt = load_prompt((data_path or get_config().data_path) / "prompts" / PROMPT_FILE)
        self.path = output_dir / PICKS_FILE
        self.cache = load_cache(self.path)
        self.connect = connect
        self._client: LanguageModel | None = None
        self._unavailable = False
        # Where the last pick() answer came from, for the step.pick event: cache, llm, llm_invalid, llm_failed
        # or llm_unavailable.
        self.last_from = ""

    def pick(self, word: str, candidates: list[dict], logctx: LogContext | None = None) -> dict | None:
        """{"pick", "respelling", "iast", "reason"}, from the cache or a new LLM call (saved immediately).

        A cached pick is reused only while it is still one of the candidates (by IAST, or by respelling
        for the IAST-less input candidate).
        """
        prev = self.cache.get(word)
        if prev:
            idx = next((i for i, c in enumerate(candidates) if same_candidate(c, prev)), None)
            if idx is not None:
                self.last_from = "cache"
                return {**prev, "pick": idx}

        client = self.client()
        if client is None:
            self.last_from = "llm_unavailable"
            return None
        self.last_from = "llm"
        user = build_user_msg(word, candidates)
        try:
            with timed_chat(logctx, client, "iast_pick", user, system=self.system_prompt) as span:
                data = client.ask_json(self.system_prompt, user)
                span.span_event.metadata["candidates"] = len(candidates)
            idx = int((data or {}).get("pick", -1))
        except (LlmError, ValueError, TypeError) as e:  # call failed, or "pick" isn't a number
            self.last_from = "llm_failed"
            ensure(logctx).warning(f"LLM picker failed for {word}: {e}", "picker.failed", Category.METHOD,
                                   metadata={"word": word, "error": str(e), "candidates": len(candidates)})
            return None
        if not 0 <= idx < len(candidates):
            self.last_from = "llm_invalid"
            ensure(logctx).warning(f"LLM picker: invalid pick for {word}: {data!r}", "picker.invalid",
                                   Category.METHOD, metadata={"word": word, "answer": str(data),
                                                              "candidates": len(candidates)})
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
