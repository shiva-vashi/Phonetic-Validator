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

from phonetic_validator.config import get_config

_INDEX_PATH_CACHED: Path | None = None


def _index_path() -> Path:
    global _INDEX_PATH_CACHED
    if _INDEX_PATH_CACHED is None:
        _INDEX_PATH_CACHED = get_config().data_path / "mw_index.json"
    return _INDEX_PATH_CACHED
_index: dict[str, list[str]] | None = None


def _load() -> dict[str, list[str]]:
    global _index
    if _index is None:
        path = _index_path()
        if not path.is_file():
            log.warning("MW index not found at %s — run: python -m phonetic_validator.mw_build", path)
            _index = {}
        else:
            with open(path, encoding="utf-8") as f:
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
