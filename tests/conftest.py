"""Shared test setup. Every test runs isolated from the live, machine-written data: the learned list and the
sources folder start empty and nothing is written into data/. Hand-maintained data (mappings, rules,
dictionary indexes) is read as usual."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from phonetic_validator import dictionary, pipeline, resolver  # noqa: E402
from phonetic_validator.config import get_config  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """Empty learned list and sources folders, and the learned list written to a temp file."""
    learned = tmp_path / "learned_iast.json"
    monkeypatch.setattr(resolver, "learned_path", lambda: learned)
    monkeypatch.setattr(pipeline, "learned_path", lambda: learned)
    monkeypatch.setattr(resolver, "_learned", {})
    monkeypatch.setattr(resolver, "_folders", {s.name: {} for s in get_config().resolver.enabled("folder")})
    resolver.english_ending.cache_clear()
    yield learned
    resolver.english_ending.cache_clear()


def has_dictionaries() -> bool:
    """Tests that need the Monier-Williams and Apte indexes skip when they haven't been built."""
    return dictionary.index_path("mw").is_file() and dictionary.index_path("apte").is_file()


needs_dictionaries = pytest.mark.skipif(not has_dictionaries(),
                                        reason="dictionary indexes not built (python main.py --build-dicts)")
