"""config.json loading and config.local.json overrides."""
from __future__ import annotations

import json

from phonetic_validator.config import Config


def write(root, name, data):
    (root / name).write_text(json.dumps(data), encoding="utf-8")


def test_defaults_without_a_config_file(tmp_path):
    cfg = Config.load(tmp_path)
    assert cfg.output_path == tmp_path / "output" and cfg.input_path is None
    assert cfg.llm.think is True and cfg.pipeline.write_interval_seconds == 2
    assert [s.name for s in cfg.resolver.sources] == ["known", "rule"]


def test_input_file_is_relative_to_the_project_root(tmp_path):
    write(tmp_path, "config.json", {"input_file": "wordFiles/p.json"})
    assert Config.load(tmp_path).input_path == tmp_path / "wordFiles" / "p.json"


def test_think_per_step_falls_back_to_llm_think(tmp_path):
    write(tmp_path, "config.json", {
        "llm": {"think": False},
        "llm_picker": {"think": True},
        "resolver": {"sources": [{"name": "llm", "type": "llm"}, {"name": "x", "type": "llm", "think": True}]},
    })
    cfg = Config.load(tmp_path)
    assert cfg.llm.think is False and cfg.llm_picker.think is True
    assert cfg.resolver.sources[0].think is None and cfg.resolver.sources[1].think is True


def test_local_config_overrides_and_lists_are_replaced(tmp_path):
    write(tmp_path, "config.json", {"llm": {"model": "a", "think": False},
                                    "resolver": {"english_stem_suffixes": ["s", "es"]}})
    write(tmp_path, "config.local.json", {"llm": {"model": "b"}, "resolver": {"english_stem_suffixes": ["s"]}})
    cfg = Config.load(tmp_path)
    assert cfg.llm.model == "b" and cfg.llm.think is False
    assert cfg.resolver.english_stem_suffixes == ("s",)


def test_source_lists_become_tuples(tmp_path):
    write(tmp_path, "config.json", {"resolver": {"sources": [
        {"name": "f", "type": "folder", "path": "data/sources", "exclude": ["a.json"], "unknown_key": 1}]}})
    src = Config.load(tmp_path).resolver.sources[0]
    assert src.exclude == ("a.json",) and src.path == "data/sources"


def test_enabled_filters_by_type(tmp_path):
    write(tmp_path, "config.json", {"resolver": {"sources": [
        {"name": "a", "type": "rule"}, {"name": "b", "type": "rule", "enabled": False}, {"name": "c", "type": "llm"}]}})
    cfg = Config.load(tmp_path)
    assert [s.name for s in cfg.resolver.enabled()] == ["a", "c"]
    assert [s.name for s in cfg.resolver.enabled("llm")] == ["c"]
