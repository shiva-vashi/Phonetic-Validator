"""scripts/release.py: version bumping and the packages folder."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "release.py"
spec = importlib.util.spec_from_file_location("release", SCRIPT)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


@pytest.mark.parametrize("part, expected", [("patch", "1.2.4"), ("minor", "1.3.0"), ("major", "2.0.0")])
def test_bumped(part, expected):
    assert release.bumped("1.2.3", part) == expected


@pytest.mark.parametrize("part, expected", [("patch", "1.0.1"), ("minor", "1.1.0"), ("major", "2.0.0")])
def test_bumped_from_a_pre_release(part, expected):
    assert release.bumped("1.0.1a", part) == expected


def test_pre_release_version_line_is_read():
    assert release.current_version('version = "1.0.1rc2"\n') == "1.0.1rc2"


def test_version_line_is_read_and_replaced():
    text = '[project]\nname = "x"\nversion = "0.1.0"\n[tool.other]\nversion = "9.9.9"\n'
    assert release.current_version(text) == "0.1.0"
    assert release.with_version(text, "0.2.0") == text.replace('"0.1.0"', '"0.2.0"')


def test_real_pyproject_has_a_version():
    assert release.current_version(release.PYPROJECT.read_text(encoding="utf-8"))


def test_packages_folder(monkeypatch):
    monkeypatch.setenv("PIP_FIND_LINKS", "file:///D:/Work/.Python%20Custom%20Pkgs")
    assert release.packages_folder(None) == Path("D:/Work/.Python Custom Pkgs")
    assert release.packages_folder("elsewhere") == Path("elsewhere")
    monkeypatch.delenv("PIP_FIND_LINKS")
    assert release.packages_folder(None) == release.DEFAULT_OUT


CHANGELOG = """# Changelog

## [Unreleased]

### Added
- New thing.

## [1.0.2] - 2026-12-05

### Fixed
- Old fix.

[Unreleased]: https://github.com/o/r/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/o/r/compare/v1.0.1...v1.0.2
"""


def test_changelog_release_moves_unreleased_notes_under_the_version():
    out = release.with_changelog_release(CHANGELOG, "1.0.3", "2026-12-06")
    assert "## [Unreleased]\n\n## [1.0.3] - 2026-12-06\n\n### Added\n- New thing.\n\n## [1.0.2]" in out
    assert "[Unreleased]: https://github.com/o/r/compare/v1.0.3...HEAD\n" in out
    assert "[1.0.3]: https://github.com/o/r/compare/v1.0.2...v1.0.3\n" in out
    assert "[1.0.2]: https://github.com/o/r/compare/v1.0.1...v1.0.2" in out


def test_changelog_release_leaves_an_existing_version_alone():
    once = release.with_changelog_release(CHANGELOG, "1.0.3", "2026-12-06")
    assert release.with_changelog_release(once, "1.0.3", "2026-12-07") == once


def test_changelog_release_needs_an_unreleased_heading():
    with pytest.raises(SystemExit):
        release.with_changelog_release("# Changelog\n", "1.0.3", "2026-12-06")


def test_set_writes_version_and_changelog(tmp_path, monkeypatch):
    pyproject, changelog = tmp_path / "pyproject.toml", tmp_path / "CHANGELOG.md"
    pyproject.write_text('[project]\nversion = "1.0.2"\n', encoding="utf-8")
    changelog.write_text(CHANGELOG, encoding="utf-8")
    monkeypatch.setattr(release, "PYPROJECT", pyproject)
    monkeypatch.setattr(release, "CHANGELOG", changelog)
    release.main(["set", "1.0.3"])
    assert release.current_version(pyproject.read_text(encoding="utf-8")) == "1.0.3"
    assert "## [1.0.3] - " in changelog.read_text(encoding="utf-8")


@pytest.mark.parametrize("argv", [["set"], ["set", "v1.0.3"], ["set", "1.0"]])
def test_set_rejects_a_missing_or_bad_version(argv):
    with pytest.raises(SystemExit):
        release.main(argv)


def test_dry_run_locks_tests_and_builds_with_uv(tmp_path, monkeypatch, capsys):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nversion = "1.0.2"\n', encoding="utf-8")
    monkeypatch.setattr(release, "PYPROJECT", pyproject)
    monkeypatch.setattr(release, "LOCKFILE", tmp_path / "uv.lock")
    monkeypatch.setattr(release, "git", lambda *args: "")
    release.main(["patch", "--dry-run", "--out", str(tmp_path / "pkgs")])
    out = capsys.readouterr().out
    assert "- lock: uv lock\n" in out
    assert "- tests: uv run pytest -q\n" in out
    assert "-- pyproject.toml uv.lock\n" in out
    assert f"- build: uv build --wheel --out-dir {tmp_path / 'pkgs'}\n" in out
    assert release.current_version(pyproject.read_text(encoding="utf-8")) == "1.0.2"
