"""Resolve loose romanized Sanskrit spellings to IAST.

The resolver chain tries sources in order; the first confident answer wins:
1. Known overrides (hand-verified IAST forms, from data/known_iast.json)
2. Monier-Williams dictionary (data/mw_index.json)
3. Rule-based transliteration from common English romanization patterns

Future: Wiktionary, LLM.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from phonetic_validator.config import get_config


def _load_known_iast() -> dict[str, str]:
    path = get_config().data_path / "known_iast.json"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


KNOWN_IAST: dict[str, str] = _load_known_iast()


@dataclass
class Candidate:
    iast: str
    ipa: str
    kokoro: str
    source: str       # "known", "mw", "rule"
    confidence: str   # "high", "medium", "low"
    respelling: str = ""


@dataclass
class Resolution:
    iast: str
    source: str       # "known", "mw", "rule", "llm"
    confidence: str   # "high", "medium", "low"
    lang: str = "sanskrit"
    candidates: list[Candidate] | None = None
    picked_by: str = ""  # "llm" if LLM chose, else ""


def resolve(key: str) -> Resolution:
    """Resolve a loose romanized key to its IAST form (first-match, no LLM)."""
    lower = key.lower().strip()

    if lower in KNOWN_IAST:
        return Resolution(KNOWN_IAST[lower], "known", "high")

    for suffix in get_config().resolver.english_stem_suffixes:
        stem = lower.rstrip(suffix) if lower.endswith(suffix) else None
        if stem and stem in KNOWN_IAST:
            return Resolution(KNOWN_IAST[stem], "known", "high")

    mw_result = _try_mw(lower)
    if mw_result is not None:
        return mw_result

    iast = _rules_to_iast(lower)
    return Resolution(iast, "rule", "low")


def resolve_all(key: str) -> list[Candidate]:
    """Run every resolver stage and collect all candidates."""
    from phonetic_validator.ipa import iast_to_ipa, format_kokoro
    from phonetic_validator.respell import iast_to_respelling

    lower = key.lower().strip()
    candidates: list[Candidate] = []
    seen_iast: set[str] = set()

    def _add(iast: str, source: str, confidence: str) -> None:
        if iast and iast not in seen_iast:
            seen_iast.add(iast)
            ipa = iast_to_ipa(iast)
            candidates.append(Candidate(
                iast=iast, ipa=ipa, kokoro=format_kokoro(key, ipa),
                source=source, confidence=confidence, respelling=iast_to_respelling(iast),
            ))

    # 1. Known overrides
    if lower in KNOWN_IAST:
        _add(KNOWN_IAST[lower], "known", "high")
    for suffix in get_config().resolver.english_stem_suffixes:
        if lower.endswith(suffix):
            stem = lower[:-len(suffix)]
            if stem and stem in KNOWN_IAST:
                _add(KNOWN_IAST[stem], "known", "high")

    # 2. MW dictionary — all candidates
    from phonetic_validator.mw_dict import lookup
    mw_candidates = lookup(lower)
    if not mw_candidates:
        for suffix in _ENGLISH_SUFFIXES:
            if lower.endswith(suffix) and len(lower) > len(suffix) + 2:
                mw_candidates = lookup(lower[:-len(suffix)])
                if mw_candidates:
                    break
    for mw_iast in (mw_candidates or []):
        conf = "high" if len(mw_candidates) == 1 else "medium"
        _add(mw_iast, "mw", conf)

    # 3. Rule-based
    rule_iast = _rules_to_iast(lower)
    _add(rule_iast, "rule", "low")

    return candidates


def _try_mw(key: str) -> Resolution | None:
    """Look up in the MW dictionary. Returns None if not found."""
    from phonetic_validator.mw_dict import lookup

    # Try the key directly.
    candidates = lookup(key)

    # Try stripping English plural suffixes.
    suffix_stripped = ""
    if not candidates:
        for suffix in _ENGLISH_SUFFIXES:
            if key.endswith(suffix) and len(key) > len(suffix) + 2:
                stem = key[:-len(suffix)]
                candidates = lookup(stem)
                if candidates:
                    suffix_stripped = suffix
                    break

    # For multi-word phrases, try resolving word by word.
    if not candidates and " " in key:
        words = key.split()
        per_word = [lookup(w) for w in words]
        if all(per_word):
            combined = " ".join(pw[0] for pw in per_word)
            return Resolution(combined, "mw", "high")
        return None

    if not candidates:
        return None

    if len(candidates) == 1:
        return Resolution(candidates[0], "mw", "high")

    # Multiple matches — ambiguous. Pick the first (most common) but flag it.
    return Resolution(
        candidates[0], "mw", "medium",
        candidates=candidates,
    )


def _load_romanization_rules() -> tuple[list[tuple[str, str]], tuple[str, ...]]:
    path = get_config().data_path / "romanization_rules.json"
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    rules = [(r[0], r[1]) for r in data["rules"]]
    suffixes = tuple(data["english_suffixes"])
    return rules, suffixes


_ROMAN_TO_IAST, _ENGLISH_SUFFIXES = _load_romanization_rules()

_ROMAN_PATTERN = re.compile(
    "|".join(re.escape(rom) for rom, _ in _ROMAN_TO_IAST),
    re.IGNORECASE,
)
_ROMAN_MAP = {rom: iast for rom, iast in _ROMAN_TO_IAST}


def _rules_to_iast(text: str) -> str:
    """Best-effort rule-based transliteration of loose English romanization to IAST."""
    result: list[str] = []
    pos = 0
    text = text.lower()

    while pos < len(text):
        if text[pos] == " ":
            result.append(" ")
            pos += 1
            continue

        matched = False
        # Try longest patterns first.
        for rom, iast in _ROMAN_TO_IAST:
            if text[pos:pos + len(rom)] == rom:
                result.append(iast)
                pos += len(rom)
                matched = True
                break

        if not matched:
            result.append(text[pos])
            pos += 1

    return "".join(result)
