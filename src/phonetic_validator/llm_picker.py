"""LLM-based candidate picker for Sanskrit pronunciation.

Given all candidates from every resolver stage, asks a local Ollama model to pick the best one.
Picks are persisted to output/llm_picks.json so they don't need re-running.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from phonetic_validator.config import get_config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a Sanskrit pronunciation expert. You will be given a romanized Sanskrit word \
and several candidates, each with an English respelling (what a TTS voice will read aloud), \
its IAST transliteration and IPA. \
Pick the single candidate whose respelling, read aloud by an English voice, is closest to how \
this word is actually pronounced in Hindu/Vedic tradition.

Respond with ONLY a JSON object: {"pick": <0-based index>, "reason": "<one sentence>"}"""

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
PICKS_FILE = "llm_picks.json"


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
            f"  {i}: respelling={c['respelling']}  IAST={c['iast']}  IPA={c['ipa']}  "
            f"source={c['source']}  confidence={c['confidence']}"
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


def load_picks(output_dir: Path) -> dict[str, dict]:
    """Load previously saved LLM picks."""
    path = output_dir / PICKS_FILE
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {k: v for k, v in data.items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def save_picks(picks: dict[str, dict], output_dir: Path) -> None:
    """Save LLM picks to disk so they persist across runs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / PICKS_FILE
    data = {
        "_note": "LLM picks for ambiguous entries. Delete a word to re-ask the LLM next run.",
        **dict(sorted(picks.items())),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    log.info("Wrote %s (%d picks)", path, len(picks) - (1 if "_note" in picks else 0))


def pick_batch(entries: list[tuple[str, list[dict]]], output_dir: Path) -> dict[str, LLMPick]:
    """Pick best candidates for multiple words. Skips words already in llm_picks.json."""
    cfg = get_config().llm
    cached = load_picks(output_dir)
    results: dict[str, LLMPick] = {}

    # Restore cached picks
    todo: list[tuple[str, list[dict]]] = []
    for word, candidates in entries:
        if len(candidates) <= 1:
            continue
        prev = cached.get(word)
        if prev and 0 <= prev.get("pick", -1) < len(candidates):
            results[word] = LLMPick(index=prev["pick"], reason=prev.get("reason", ""))
            log.debug("LLM picker: cached pick for %s", word)
        else:
            todo.append((word, candidates))

    if not todo:
        log.info("LLM picker: all %d entries already cached", len(results))
        return results

    log.info("LLM picker: %d cached, %d to ask (model: %s)", len(results), len(todo), cfg.model)

    try:
        import ollama
    except ImportError:
        log.info("ollama package not installed (pip install ollama), skipping LLM picker")
        return results

    try:
        client = ollama.Client(timeout=cfg.timeout_seconds)
    except Exception as e:
        log.info("Ollama client error (%s), skipping LLM picker", e)
        return results

    total = len(todo)
    new_picks: dict[str, dict] = {}

    for i, (word, candidates) in enumerate(todo):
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
                new_picks[word] = {"pick": pick.index, "respelling": candidates[pick.index]["respelling"],
                                   "iast": candidates[pick.index]["iast"], "reason": pick.reason}
                cached[word] = new_picks[word]
                save_picks(cached, output_dir)
        except Exception as e:
            log.warning("LLM picker failed for %s: %s", word, e)

        if (i + 1) % 10 == 0:
            log.info("LLM picker: %d/%d", i + 1, total)

    log.info("LLM picker: resolved %d/%d words (%d new, %d cached)",
             len(results), len(entries), len(new_picks), len(results) - len(new_picks))
    return results
