"""The source registry and the Source protocol (sources/registry.py)."""
from __future__ import annotations

import pytest

from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.core.protocols import HeadwordSource, Proposal, Source
from phonetic_validator.sources.input import InputSource
from phonetic_validator.sources.registry import SOURCE_TYPES, SourceRegistry, build_sources


def test_every_configured_type_is_registered_except_llm():
    sources = build_sources(get_config())
    assert all(isinstance(s, Source) for s in sources)
    assert [s.name for s in sources] == [c.name for c in get_config().resolver.enabled() if c.type != "llm"]
    assert SOURCE_TYPES.types() == ["dictionary", "folder", "input", "known", "learned", "rule"]


def test_only_known_and_dictionaries_know_headwords():
    sources = build_sources(get_config())
    assert {type(s).__name__ for s in sources if isinstance(s, HeadwordSource)} <= {"KnownSource",
                                                                                   "DictionarySource"}


def test_unknown_type_is_an_error():
    with pytest.raises(ValueError, match="Unknown source type: typo"):
        SOURCE_TYPES.create(SourceConfig("x", "typo"), get_config())


def test_a_new_type_needs_only_registering():
    class Echo:
        def __init__(self, src, cfg):
            self.name = src.name

        def propose(self, key, original):
            return [Proposal(key.lower(), self.name, "low")]

    registry = SourceRegistry()
    assert registry.types() == []
    registry.register("echo", Echo)
    echo = registry.create(SourceConfig("e", "echo"), get_config())
    assert echo.propose("Siva", "") == [Proposal("siva", "e", "low")]


def test_input_source_proposes_a_respelling_only_when_there_is_a_value():
    src = InputSource(SourceConfig("input", "input", confidence="medium"), get_config())
    assert src.propose("Shiva", "Shih-vuh") == [Proposal("Shih-vuh", "input", "medium", is_iast=False)]
    assert src.propose("Shiva", "") == []
