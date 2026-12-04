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
    monkeypatch.setenv("PIP_FIND_LINKS", "file:///D:/Work/cuustom%20pkgs")
    assert release.packages_folder(None) == Path(r"D:\Work\cuustom pkgs")
    assert release.packages_folder("elsewhere") == Path("elsewhere")
    monkeypatch.delenv("PIP_FIND_LINKS")
    assert release.packages_folder(None) == release.DEFAULT_OUT
