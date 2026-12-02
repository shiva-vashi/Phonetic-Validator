"""SLP1 ↔ IAST transliteration.

SLP1 is the 1-to-1 ASCII encoding used by the Cologne Digital Sanskrit Lexicons.
We need SLP1 → IAST to read the Monier-Williams headwords.
"""
from __future__ import annotations

# SLP1 → IAST character map (single characters only; SLP1 is 1-to-1).
_SLP1_TO_IAST: dict[str, str] = {
    # Vowels
    "a": "a", "A": "ā", "i": "i", "I": "ī", "u": "u", "U": "ū",
    "f": "ṛ", "F": "ṝ", "x": "ḷ", "X": "ḹ",
    "e": "e", "E": "ai", "o": "o", "O": "au",
    # Anusvara, visarga, avagraha
    "M": "ṃ", "H": "ḥ", "'": "'",
    # Velars
    "k": "k", "K": "kh", "g": "g", "G": "gh", "N": "ṅ",
    # Palatals
    "c": "c", "C": "ch", "j": "j", "J": "jh", "Y": "ñ",
    # Retroflex
    "w": "ṭ", "W": "ṭh", "q": "ḍ", "Q": "ḍh", "R": "ṇ",
    # Dental
    "t": "t", "T": "th", "d": "d", "D": "dh", "n": "n",
    # Labial
    "p": "p", "P": "ph", "b": "b", "B": "bh", "m": "m",
    # Semivowels
    "y": "y", "r": "r", "l": "l", "v": "v",
    # Sibilants
    "S": "ś", "z": "ṣ", "s": "s",
    # Aspirate
    "h": "h",
    # Candrabindu (rare)
    "~": "m̐",
}

# IAST → SLP1 (reverse map).
_IAST_TO_SLP1: dict[str, str] = {v: k for k, v in _SLP1_TO_IAST.items()}
# Multi-char IAST values need longest-first matching.
_IAST_TO_SLP1["ai"] = "E"
_IAST_TO_SLP1["au"] = "O"
_IAST_TO_SLP1["kh"] = "K"
_IAST_TO_SLP1["gh"] = "G"
_IAST_TO_SLP1["ch"] = "C"
_IAST_TO_SLP1["jh"] = "J"
_IAST_TO_SLP1["ṭh"] = "W"
_IAST_TO_SLP1["ḍh"] = "Q"
_IAST_TO_SLP1["th"] = "T"
_IAST_TO_SLP1["dh"] = "D"
_IAST_TO_SLP1["ph"] = "P"
_IAST_TO_SLP1["bh"] = "B"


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
    table: dict[str, str] = {
        "ā": "a", "ī": "i", "ū": "u", "ṛ": "r", "ṝ": "r", "ḷ": "l", "ḹ": "l",
        "ṅ": "n", "ñ": "n", "ṭ": "t", "ḍ": "d", "ṇ": "n",
        "ś": "s", "ṣ": "s", "ṃ": "m", "ḥ": "h",
    }
    return "".join(table.get(c, c) for c in iast.lower())
