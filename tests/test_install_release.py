"""scripts/install_release.py: downloading and installing a GitHub release, with gh and pip faked."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "install_release.py"
spec = importlib.util.spec_from_file_location("install_release", SCRIPT)
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


class FakeTools:
    """Stands in for gh and pip: records each command and 'downloads' the wheel on gh release download."""

    def __init__(self, folder: Path, latest: str = "v1.0.3", installed: str = "1.0.3", wheel: bool = True):
        self.folder, self.latest, self.installed, self.wheel = folder, latest, installed, wheel
        self.calls: list[list[str]] = []

    def __call__(self, cmd: list[str]) -> str:
        self.calls.append(cmd)
        if cmd[:3] == ["gh", "release", "view"]:
            return self.latest
        if cmd[:3] == ["gh", "release", "download"] and self.wheel:
            (self.folder / f"phonetic_validator-{cmd[3].removeprefix('v')}-py3-none-any.whl").write_text("")
        if "-c" in cmd:
            return self.installed
        return ""


@pytest.mark.parametrize("given, tag", [("1.0.3", "v1.0.3"), ("v1.0.3", "v1.0.3")])
def test_tag_for_a_given_version(given, tag):
    assert install.tag_for(given) == tag


def test_tag_for_the_latest_release(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "run", FakeTools(tmp_path, latest="v2.0.0"))
    assert install.tag_for(None) == "v2.0.0"


def test_installs_the_latest_release(monkeypatch, tmp_path, capsys):
    tools = FakeTools(tmp_path)
    monkeypatch.setattr(install, "run", tools)
    install.main(["--dir", str(tmp_path), "--python", "py"])
    download = next(c for c in tools.calls if c[:3] == ["gh", "release", "download"])
    assert download[3] == "v1.0.3" and str(tmp_path) in download
    pip = next(c for c in tools.calls if "pip" in c)
    assert pip[0] == "py" and pip[-1] == "phonetic-validator==1.0.3"
    assert "Installed phonetic-validator 1.0.3" in capsys.readouterr().out


def test_a_release_without_a_wheel_stops(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "run", FakeTools(tmp_path, wheel=False))
    with pytest.raises(SystemExit, match="no wheel"):
        install.main(["1.0.3", "--dir", str(tmp_path)])


def test_a_wrong_installed_version_stops(monkeypatch, tmp_path):
    monkeypatch.setattr(install, "run", FakeTools(tmp_path, installed="1.0.2"))
    with pytest.raises(SystemExit, match="expected 1.0.3"):
        install.main(["1.0.3", "--dir", str(tmp_path)])


def test_a_failed_command_stops_with_its_error(monkeypatch, tmp_path):
    def fail(cmd):
        raise subprocess.CalledProcessError(1, cmd, stderr="release not found")
    monkeypatch.setattr(install, "run", fail)
    with pytest.raises(SystemExit, match="release not found"):
        install.main(["9.9.9", "--dir", str(tmp_path)])


def test_missing_gh_says_how_to_get_it(monkeypatch, tmp_path):
    def missing(cmd):
        raise FileNotFoundError(2, "not found", "gh")
    monkeypatch.setattr(install, "run", missing)
    with pytest.raises(SystemExit, match="gh auth login"):
        install.main(["--dir", str(tmp_path)])
