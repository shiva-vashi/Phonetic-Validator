"""LLM-based candidate picker for Sanskrit pronunciation.

Given all candidates from every resolver stage, asks a local Ollama model to pick the best one.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from phonetic_validator.config import get_config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a Sanskrit pronunciation expert. You will be given a romanized Sanskrit word \
and several candidate IAST transliterations with their IPA pronunciations. \
Pick the single best candidate for how this word is actually pronounced in Hindu/Vedic tradition.

Respond with ONLY a JSON object: {"pick": <0-based index>, "reason": "<one sentence>"}"""

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)


@dataclass
class LLMPick:
    index: int
    reason: str


def _strip_thinking(text: str) -> str:
    """Remove <think>...</think> blocks from reasoning models like qwen3."""
    text = THINK_BLOCK.sub("", text)
    lower = text.lower()
    if "</think>" in lower:
        text = text[lower.rindex("</think>") + len("</think>"):]
    elif "<think>" in lower:
        text = text[:lower.index("<think>")]
    return text.strip()


def _build_user_msg(word: str, candidates: list[dict]) -> str:
    lines = [f"Word: {word}", "Candidates:"]
    for i, c in enumerate(candidates):
        lines.append(
            f"  {i}: IAST={c['iast']}  IPA={c['ipa']}  source={c['source']}  confidence={c['confidence']}"
        )
    return "\n".join(lines)


def _parse_response(raw: str, num_candidates: int) -> LLMPick | None:
    text = _strip_thinking(raw)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    data = json.loads(text[start:end + 1])
    idx = int(data["pick"])
    if 0 <= idx < num_candidates:
        return LLMPick(index=idx, reason=data.get("reason", ""))
    return None


def _get_client():
    cfg = get_config().llm
    try:
        import ollama
    except ImportError:
        log.info("ollama package not installed (pip install ollama), skipping LLM picker")
        return None, cfg
    try:
        client = ollama.Client(timeout=cfg.timeout_seconds)
        client.list()
        return client, cfg
    except Exception as e:
        log.info("Ollama not reachable (%s), skipping LLM picker", e)
        return None, cfg


def pick_best(word: str, candidates: list[dict]) -> LLMPick | None:
    """Ask a local LLM to pick the best candidate. Returns None if unavailable."""
    client, cfg = _get_client()
    if client is None:
        return None
    try:
        response = client.chat(
            model=cfg.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_msg(word, candidates)},
            ],
        )
        raw = response["message"]["content"]
        return _parse_response(raw, len(candidates))
    except Exception as e:
        log.warning("LLM picker failed for %s: %s", word, e)
        return None


def pick_batch(entries: list[tuple[str, list[dict]]]) -> dict[str, LLMPick]:
    """Pick best candidates for multiple words. Returns word -> LLMPick."""
    results: dict[str, LLMPick] = {}
    client, cfg = _get_client()
    if client is None:
        return results

    log.info("Using Ollama model: %s", cfg.model)
    total = len(entries)

    for i, (word, candidates) in enumerate(entries):
        if len(candidates) <= 1:
            continue

        try:
            response = client.chat(
                model=cfg.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": _build_user_msg(word, candidates)},
                ],
            )
            raw = response["message"]["content"]
            pick = _parse_response(raw, len(candidates))
            if pick is not None:
                results[word] = pick
        except Exception as e:
            log.warning("LLM picker failed for %s: %s", word, e)

        if (i + 1) % 50 == 0:
            log.info("LLM picker: %d/%d", i + 1, total)

    log.info("LLM picker: resolved %d/%d words", len(results), total)
    return results
