"""Shared JSON reading/writing and the LLM cache files."""
from __future__ import annotations

import json
import os

import pytest

from phonetic_validator import files
from phonetic_validator.files import load_json, read_json, write_json
from phonetic_validator.ollama_client import load_cache, save_cache


def test_write_json_is_utf8_indented_and_leaves_no_temp_file(tmp_path):
    path = tmp_path / "sub" / "out.json"
    assert write_json(path, {"Śiva": "Shih-vuh"})
    text = path.read_text(encoding="utf-8")
    assert '"Śiva": "Shih-vuh"' in text and text.startswith("{\n  ")
    assert not path.with_suffix(".json.tmp").exists()


def test_write_json_retries_while_the_file_is_locked(tmp_path, monkeypatch):
    path = tmp_path / "out.json"
    calls = []
    real_replace = os.replace

    def locked_twice(src, dst):
        calls.append(dst)
        if len(calls) <= 2:
            raise PermissionError("locked")
        real_replace(src, dst)

    monkeypatch.setattr(files.os, "replace", locked_twice)
    monkeypatch.setattr(files, "REPLACE_DELAY_SECONDS", 0)
    assert write_json(path, {"a": 1}) and len(calls) == 3
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}


def test_write_json_gives_up_without_raising(tmp_path, monkeypatch):
    def always_locked(src, dst):
        raise PermissionError("locked")

    monkeypatch.setattr(files.os, "replace", always_locked)
    monkeypatch.setattr(files, "REPLACE_DELAY_SECONDS", 0)
    assert write_json(tmp_path / "out.json", {"a": 1}) is False


def test_read_json_defaults(tmp_path):
    assert read_json(tmp_path / "missing.json", default={}) == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{", encoding="utf-8")
    assert read_json(bad, default=[]) == []


def test_cache_round_trip_sorts_and_hides_the_note(tmp_path):
    path = tmp_path / "cache.json"
    save_cache(path, {"b": {"iast": "b"}, "a": {"iast": "a"}}, "note")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert list(data) == ["_note", "a", "b"]
    assert load_cache(path) == {"a": {"iast": "a"}, "b": {"iast": "b"}}
    assert load_cache(tmp_path / "missing.json") == {}


def test_load_json_raises_for_required_files(tmp_path):
    (tmp_path / "ok.json").write_text('{"a": 1}', encoding="utf-8")
    assert load_json(tmp_path / "ok.json") == {"a": 1}
    with pytest.raises(FileNotFoundError):
        load_json(tmp_path / "missing.json")
