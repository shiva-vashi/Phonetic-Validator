"""SLP1 ↔ IAST transliteration.

SLP1 is the 1-to-1 ASCII encoding used by the Cologne Digital Sanskrit Lexicons.
We need SLP1 → IAST to read the Monier-Williams headwords.
"""
from __future__ import annotations

import functools

from phonetic_validator.config import get_config
from phonetic_validator.utilities.files import load_json


@functools.cache
def tables() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """(SLP1 -> IAST, IAST -> SLP1, diacritic -> plain letter), from data/slp1_mapping.json on first use."""
    path = get_config().data_path / "slp1_mapping.json"
    data = load_json(path)
    slp1_to_iast = {k: v for k, v in data["slp1_to_iast"].items() if not k.startswith("_")}
    # Build reverse map; multi-char IAST values need explicit entries.
    iast_to_slp1: dict[str, str] = {v: k for k, v in slp1_to_iast.items()}
    for k, v in slp1_to_iast.items():
        if len(v) > 1:
            iast_to_slp1[v] = k
    diacritics = data["strip_diacritics"]
    return slp1_to_iast, iast_to_slp1, diacritics



def slp1_to_iast(text: str) -> str:
    """Convert an SLP1 string to IAST."""
    to_iast = tables()[0]
    return "".join(to_iast.get(c, c) for c in text)


def iast_to_slp1(text: str) -> str:
    """Convert an IAST string to SLP1."""
    to_slp1 = tables()[1]
    result: list[str] = []
    i = 0
    while i < len(text):
        # Try two-char sequences first.
        if i + 1 < len(text):
            pair = text[i:i + 2]
            if pair in to_slp1:
                result.append(to_slp1[pair])
                i += 2
                continue
        ch = text[i]
        result.append(to_slp1.get(ch, ch))
        i += 1
    return "".join(result)


def strip_diacritics(iast: str) -> str:
    """Strip IAST diacritics to plain ASCII for fuzzy matching.

    'lalitā' → 'lalita', 'śaṅkara' → 'sankara', 'kṛṣṇa' → 'krsna'.
    """
    plain = tables()[2]
    return "".join(plain.get(c, c) for c in iast.lower())
