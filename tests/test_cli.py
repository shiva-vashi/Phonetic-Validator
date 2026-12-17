"""The command line: --word, --learn, --build-dicts, --stress, a run with --stats, and the input checks."""
from __future__ import annotations

import json
import sys

import pytest

from conftest import needs_dictionaries, use_config
from phonetic_validator import cli
from phonetic_validator.cli import main
from phonetic_validator.sources import dictionary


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
    monkeypatch.setattr(dictionary, "build_all", lambda logctx: called.append(True))
    main(["--build-dicts"])
    assert called == [True]


def test_stress_runs_the_stress_script_with_the_given_options(tmp_path, monkeypatch):
    # Arrange: stand in for scripts/stress_lookup.py, which needs Ollama
    script = tmp_path / "stress_lookup.py"
    script.write_text("from __future__ import annotations\nimport json\n"
                      "from dataclasses import dataclass\n"
                      "@dataclass(frozen=True)\n"  # the real script has one: it needs the module in sys.modules
                      "class Lists:\n"
                      "    words: list\n"
                      f"def main(argv): open({str(tmp_path / 'argv.json')!r}, 'w').write(json.dumps(argv))\n",
                      encoding="utf-8")
    monkeypatch.delitem(sys.modules, "stress_lookup", raising=False)
    monkeypatch.setattr(cli, "STRESS_SCRIPT", script)

    # Act
    main(["--stress", "--passes", "1", "--min-confidence", "high", "--words", "Shiva", "Spotify",
          "--words-file", "w.json", "--results-dir", "res"])

    # Assert
    assert json.loads((tmp_path / "argv.json").read_text(encoding="utf-8")) == [
        "--passes", "1", "--min-confidence", "high", "--words", "Shiva", "Spotify", "--words-file", "w.json",
        "--out", "res"]


def test_stress_without_the_script_fails_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "STRESS_SCRIPT", tmp_path / "missing.py")
    with pytest.raises(SystemExit) as e:
        main(["--stress"])
    assert e.value.code == 1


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
    use_config(monkeypatch, input_file="")
    with pytest.raises(SystemExit) as e:
        main(["--no-llm"])
    assert e.value.code == 1  # a logged run with an input.missing ERROR (tests/test_logging.py)
