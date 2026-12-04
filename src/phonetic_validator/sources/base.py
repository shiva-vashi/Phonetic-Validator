"""Helpers shared by the source types."""
from __future__ import annotations

import re

IAST_LETTERS = re.compile("[āīūṛṝḷḹṃṁḥśṣṭḍṇñṅ]")


def stems(word: str, suffixes: tuple[str, ...]) -> list[tuple[str, str]]:
    """(stem, english ending) pairs to try: the word itself, then with each English suffix removed."""
    pairs = [(word, "")]
    for suffix in suffixes:
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            pairs.append((word[:-len(suffix)], suffix))
    return pairs


def without_notes(data) -> dict:
    return {k: v for k, v in data.items() if not k.startswith("_")} if isinstance(data, dict) else {}
