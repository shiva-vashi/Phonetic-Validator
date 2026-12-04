"""The command line: --word, --learn, --build-dicts, a run with --stats, and the input checks."""
from __future__ import annotations

import json

import pytest

from conftest import needs_dictionaries
from phonetic_validator import dictionary
from phonetic_validator.cli import main


def test_word_shows_candidates(capsys):
    main(["--word", "Somethingmadeup"])
    out = capsys.readouterr().out
    assert "Word: Somethingmadeup" in out and "<-- best" in out and "Confidence:" in out


def test_learn_reports_the_count(tmp_path, capsys, isolated_data):
    (tmp_path / "pronunciations.meta.json").write_text(json.dumps(
        {"A": {"status": "generated", "iast": "a", "confidence": "high"}}), encoding="utf-8")
    main(["--learn", "-o", str(tmp_path)])
    assert "Added 1 words" in capsys.readouterr().out


def test_build_dicts(monkeypatch):
    called = []
    monkeypatch.setattr(dictionary, "build_all", lambda: called.append(True))
    main(["--build-dicts"])
    assert called == [True]


@needs_dictionaries
def test_run_with_stats(tmp_path, capsys):
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"_section_x": "", "Shiva": "Shih-vuh"}), encoding="utf-8")
    main([str(path), "-o", str(tmp_path / "out"), "--no-llm", "--stats"])
    out = capsys.readouterr().out
    assert "1 entries processed" in out and "By confidence:" in out
    assert (tmp_path / "out" / "pronunciations.json").exists()


def test_missing_input_file_exits(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        main([str(tmp_path / "nope.json"), "--no-llm"])
    assert e.value.code == 1 and "not found" in capsys.readouterr().err


def test_no_input_anywhere_is_an_error(monkeypatch):
    import dataclasses
    from phonetic_validator import config as config_module
    monkeypatch.setattr(config_module, "_config", dataclasses.replace(config_module.get_config(), input_file=""))
    with pytest.raises(SystemExit) as e:
        main(["--no-llm"])
    assert e.value.code == 2
