"""SLP1 ↔ IAST transliteration.

SLP1 is the 1-to-1 ASCII encoding used by the Cologne Digital Sanskrit Lexicons.
We need SLP1 → IAST to read the Monier-Williams headwords.
"""
from __future__ import annotations

import json
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _load_slp1_mapping() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    path = _DATA_DIR / "slp1_mapping.json"
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    slp1_to_iast = {k: v for k, v in data["slp1_to_iast"].items() if not k.startswith("_")}
    # Build reverse map; multi-char IAST values need explicit entries.
    iast_to_slp1: dict[str, str] = {v: k for k, v in slp1_to_iast.items()}
    for k, v in slp1_to_iast.items():
        if len(v) > 1:
            iast_to_slp1[v] = k
    diacritics = data["strip_diacritics"]
    return slp1_to_iast, iast_to_slp1, diacritics


_SLP1_TO_IAST, _IAST_TO_SLP1, _DIACRITICS_TABLE = _load_slp1_mapping()


def slp1_to_iast(text: str) -> str:
    """Convert an SLP1 string to IAST."""
    return "".join(_SLP1_TO_IAST.get(c, c) for c in text)


def iast_to_slp1(text: str) -> str:
    """Convert an IAST string to SLP1."""
    result: list[str] = []
    i = 0
    while i < len(text):
        # Try two-char sequences first.
        if i + 1 < len(text):
            pair = text[i:i + 2]
            if pair in _IAST_TO_SLP1:
                result.append(_IAST_TO_SLP1[pair])
                i += 2
                continue
        ch = text[i]
        result.append(_IAST_TO_SLP1.get(ch, ch))
        i += 1
    return "".join(result)


def strip_diacritics(iast: str) -> str:
    """Strip IAST diacritics to plain ASCII for fuzzy matching.

    'lalitā' → 'lalita', 'śaṅkara' → 'sankara', 'kṛṣṇa' → 'krsna'.
    """
    return "".join(_DIACRITICS_TABLE.get(c, c) for c in iast.lower())
