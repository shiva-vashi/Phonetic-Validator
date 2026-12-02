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

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _load_known_iast() -> dict[str, str]:
    path = _DATA_DIR / "known_iast.json"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


KNOWN_IAST: dict[str, str] = _load_known_iast()


@dataclass
class Resolution:
    iast: str
    source: str       # "known", "mw", "rule"
    confidence: str   # "high", "medium", "low"
    lang: str = "sanskrit"
    candidates: list[str] | None = None


def resolve(key: str) -> Resolution:
    """Resolve a loose romanized key to its IAST form.

    Chain: known overrides → MW dictionary → rule-based fallback.
    """
    lower = key.lower().strip()

    # 1. Known overrides
    if lower in KNOWN_IAST:
        return Resolution(KNOWN_IAST[lower], "known", "high")

    # 2. Check for English suffixes (Vedas, Upanishads, etc.)
    for suffix in ("s", "es", "ic"):
        stem = lower.rstrip(suffix) if lower.endswith(suffix) else None
        if stem and stem in KNOWN_IAST:
            return Resolution(KNOWN_IAST[stem], "known", "high")

    # 3. Monier-Williams dictionary
    mw_result = _try_mw(lower)
    if mw_result is not None:
        return mw_result

    # 4. Rule-based transliteration
    iast = _rules_to_iast(lower)
    return Resolution(iast, "rule", "low")


_ENGLISH_SUFFIXES = ("s", "es")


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


# --- Rule-based English romanization → IAST ---
# Handles the most common patterns in how Sanskrit words are written in English.

# Sorted longest-first so multi-char patterns match before singles.
_ROMAN_TO_IAST: list[tuple[str, str]] = [
    # Clusters and digraphs first
    ("shri", "śrī"),
    ("shr", "śr"),
    ("sh", "ś"),
    ("chh", "ch"),
    ("ch", "c"),
    ("th", "th"),
    ("dh", "dh"),
    ("bh", "bh"),
    ("ph", "ph"),
    ("gh", "gh"),
    ("kh", "kh"),
    ("jh", "jh"),
    ("jn", "jñ"),
    ("gn", "jñ"),
    ("gy", "jñ"),  # as in "gyaana" for jñāna
    ("ksh", "kṣ"),
    ("ks", "kṣ"),
    ("nh", "ṇh"),
    ("ny", "ñ"),
    ("ng", "ṅg"),
    ("nk", "ṅk"),
    # Retroflex (common romanizations)
    ("tt", "tt"),
    ("dd", "dd"),
    ("nn", "ṇṇ"),
    # Vowels — long forms written in English
    ("aa", "ā"),
    ("ee", "ī"),
    ("oo", "ū"),
    ("ai", "ai"),
    ("au", "au"),
    ("ou", "au"),
    ("ei", "ai"),
    # Single letters
    ("a", "a"),
    ("i", "i"),
    ("u", "u"),
    ("e", "e"),
    ("o", "o"),
    ("k", "k"),
    ("g", "g"),
    ("c", "c"),
    ("j", "j"),
    ("t", "t"),
    ("d", "d"),
    ("n", "n"),
    ("p", "p"),
    ("b", "b"),
    ("m", "m"),
    ("y", "y"),
    ("r", "r"),
    ("l", "l"),
    ("v", "v"),
    ("w", "v"),
    ("s", "s"),
    ("h", "h"),
    ("f", "ph"),
    ("z", "j"),
    ("q", "k"),
    ("x", "kṣ"),
]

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
