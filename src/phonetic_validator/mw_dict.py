"""Monier-Williams dictionary lookup.

Uses the index built by mw_build.py: a JSON mapping from stripped-ASCII keys
to lists of IAST headwords. Loaded once, stays in memory.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from phonetic_validator.slp1 import strip_diacritics

log = logging.getLogger(__name__)

_INDEX_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "mw_index.json"
_index: dict[str, list[str]] | None = None


def _load() -> dict[str, list[str]]:
    global _index
    if _index is None:
        if not _INDEX_PATH.is_file():
            log.warning("MW index not found at %s — run: python -m phonetic_validator.mw_build", _INDEX_PATH)
            _index = {}
        else:
            with open(_INDEX_PATH, encoding="utf-8") as f:
                _index = json.load(f)
            log.debug("Loaded MW index: %d keys", len(_index))
    return _index


def lookup(word: str) -> list[str]:
    """Look up a word (loose romanization) in the MW dictionary.

    Returns a list of IAST headwords that match, or [] if not found.
    The word is stripped of diacritics and lowercased for matching.
    """
    index = _load()
    key = _normalize(word)
    return index.get(key, [])


def _normalize(word: str) -> str:
    """Normalize a word for index lookup: lowercase, strip diacritics, remove spaces/hyphens."""
    word = word.lower().strip().replace("-", "").replace(" ", "")
    return strip_diacritics(word)
