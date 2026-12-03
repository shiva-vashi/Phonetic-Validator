"""LLM as the final picker: chooses the best candidate among all sources' answers.

Picks are saved to output/llm_picks.json after every call, so a stopped run loses nothing.
"""
from __future__ import annotations

import logging
from pathlib import Path

from phonetic_validator.ollama_client import connect, load_cache, save_cache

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


def _build_user_msg(word: str, candidates: list[dict]) -> str:
    lines = [f"Word: {word}", "Candidates:"]
    for i, c in enumerate(candidates):
        lines.append(f"  {i}: respelling={c['respelling']}  IAST={c['iast']}  IPA={c['ipa']}  "
                     f"sources={','.join(c['sources'])}  confidence={c['confidence']}")
    return "\n".join(lines)


def pick_batch(entries: list[tuple[str, list[dict]]], output_dir: Path) -> dict[str, dict]:
    """Pick the best candidate per word: {word: {"pick", "respelling", "iast", "reason"}}.

    A cached pick is reused only if it still names one of the current candidates (matched by IAST).
    """
    path = output_dir / PICKS_FILE
    cache = load_cache(path)
    results: dict[str, dict] = {}
    todo: list[tuple[str, list[dict]]] = []

    for word, candidates in entries:
        prev = cache.get(word)
        idx = next((i for i, c in enumerate(candidates) if prev and c["iast"] == prev.get("iast")), None)
        if idx is not None:
            results[word] = {**prev, "pick": idx}
        else:
            todo.append((word, candidates))

    log.info("LLM picker: %d cached, %d to ask", len(results), len(todo))
    if not todo:
        return results

    client = connect()
    if client is None:
        return results

    for i, (word, candidates) in enumerate(todo, 1):
        try:
            data = client.ask_json(SYSTEM_PROMPT, _build_user_msg(word, candidates))
            idx = int((data or {}).get("pick", -1))
        except Exception as e:
            log.warning("LLM picker failed for %s: %s", word, e)
            continue
        if not 0 <= idx < len(candidates):
            log.warning("LLM picker: invalid pick for %s: %r", word, data)
            continue
        chosen = candidates[idx]
        results[word] = cache[word] = {
            "pick": idx, "respelling": chosen["respelling"], "iast": chosen["iast"],
            "reason": str(data.get("reason", "")),
        }
        save_cache(path, cache, NOTE)
        log.info("LLM picker %d/%d: %s -> %s", i, len(todo), word, chosen["respelling"])

    return results
