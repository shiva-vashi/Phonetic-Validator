"""Shared test setup. Every test runs isolated from the live, machine-written data: the learned list and the
sources folder start empty and nothing is written into data/. Hand-maintained data (mappings, rules,
dictionary indexes) is read as usual."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import dataclasses  # noqa: E402

from phonetic_validator import config as config_module  # noqa: E402
from phonetic_validator.bootstrap import build_resolver  # noqa: E402
from phonetic_validator.config import get_config  # noqa: E402
from phonetic_validator.ops.run_log import stop_library_logging  # noqa: E402
from phonetic_validator.sources import dictionary  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """The config with an empty learned list (a temp file), empty sources folders and a temp log folder; returns
    the list's path."""
    learned = tmp_path / "learned_iast.json"
    empty = tmp_path / "empty_sources"
    empty.mkdir()
    cfg = get_config()
    isolated = tuple(dataclasses.replace(s, path=str(empty)) if s.type == "folder" else s
                     for s in cfg.resolver.sources)
    monkeypatch.setattr(config_module, "_config", dataclasses.replace(
        cfg, log_dir=str(tmp_path / "logs"), learning=dataclasses.replace(cfg.learning, file=str(learned)),
        resolver=dataclasses.replace(cfg.resolver, sources=isolated)))
    yield learned
    stop_library_logging()  # a PhoneticLookup's session writes to this test's temp log folder: close it


@pytest.fixture
def resolver(isolated_data):
    """A resolver over the isolated config's sources."""
    return build_resolver(get_config())


def use_config(monkeypatch, **changes):
    """Replace parts of the current config for one test."""
    monkeypatch.setattr(config_module, "_config", dataclasses.replace(get_config(), **changes))


def has_dictionaries() -> bool:
    """Tests that need the Monier-Williams and Apte indexes skip when they haven't been built."""
    return dictionary.index_path("mw").is_file() and dictionary.index_path("apte").is_file()


needs_dictionaries = pytest.mark.skipif(not has_dictionaries(),
                                        reason="dictionary indexes not built (python main.py --build-dicts)")
