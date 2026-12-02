"""LLM-based candidate picker for Sanskrit pronunciation.

Given all candidates from every resolver stage, asks Claude to pick the best one.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a Sanskrit pronunciation expert. You will be given a romanized Sanskrit word \
and several candidate IAST transliterations with their IPA pronunciations. \
Pick the single best candidate for how this word is actually pronounced in Hindu/Vedic tradition.

Respond with ONLY a JSON object: {"pick": <0-based index>, "reason": "<one sentence>"}"""


@dataclass
class LLMPick:
    index: int
    reason: str


def pick_best(word: str, candidates: list[dict]) -> LLMPick | None:
    """Ask an LLM to pick the best candidate. Returns None if unavailable."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        return None

    try:
        import anthropic
    except ImportError:
        log.debug("anthropic package not installed, skipping LLM picker")
        return None

    candidate_lines = []
    for i, c in enumerate(candidates):
        candidate_lines.append(
            f"  {i}: IAST={c['iast']}  IPA={c['ipa']}  source={c['source']}  confidence={c['confidence']}"
        )

    user_msg = f"Word: {word}\nCandidates:\n" + "\n".join(candidate_lines)

    try:
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=256,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )

        text = next((b.text for b in response.content if b.type == "text"), "")
        data = json.loads(text)
        return LLMPick(index=int(data["pick"]), reason=data.get("reason", ""))
    except Exception as e:
        log.warning("LLM picker failed for %s: %s", word, e)
        return None


def pick_batch(entries: list[tuple[str, list[dict]]]) -> dict[str, LLMPick]:
    """Pick best candidates for multiple words. Returns word -> LLMPick."""
    results: dict[str, LLMPick] = {}
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        log.info("No ANTHROPIC_API_KEY set, skipping LLM picker")
        return results

    try:
        import anthropic
    except ImportError:
        log.info("anthropic package not installed, skipping LLM picker")
        return results

    client = anthropic.Anthropic(api_key=api_key)
    total = len(entries)

    for i, (word, candidates) in enumerate(entries):
        if len(candidates) <= 1:
            continue

        candidate_lines = []
        for j, c in enumerate(candidates):
            candidate_lines.append(
                f"  {j}: IAST={c['iast']}  IPA={c['ipa']}  source={c['source']}  confidence={c['confidence']}"
            )

        user_msg = f"Word: {word}\nCandidates:\n" + "\n".join(candidate_lines)

        try:
            response = client.messages.create(
                model="claude-haiku-5-5",
                max_tokens=256,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )
            text = next((b.text for b in response.content if b.type == "text"), "")
            data = json.loads(text)
            idx = int(data["pick"])
            if 0 <= idx < len(candidates):
                results[word] = LLMPick(index=idx, reason=data.get("reason", ""))
        except Exception as e:
            log.warning("LLM picker failed for %s: %s", word, e)

        if (i + 1) % 50 == 0:
            log.info("LLM picker: %d/%d", i + 1, total)

    log.info("LLM picker: resolved %d/%d words", len(results), total)
    return results
