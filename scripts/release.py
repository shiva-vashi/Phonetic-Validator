"""Bump the version, commit, tag and build the wheel into the custom packages folder.

    python scripts/release.py patch      # 0.1.0 -> 0.1.1  (fixes)
    python scripts/release.py minor      # 0.1.0 -> 0.2.0  (new features)
    python scripts/release.py major      # 0.1.0 -> 1.0.0  (changes callers must adapt to)
    python scripts/release.py patch --dry-run   # show what would happen, change nothing
    python scripts/release.py set 1.0.3  # only write that version and its CHANGELOG section

Steps: check the working tree is clean, raise `version` in pyproject.toml, refresh uv.lock (it records the
project's version), run the tests with uv, commit "Release vX.Y.Z", tag vX.Y.Z, build the wheel with `uv build`
into the packages folder. Nothing is pushed. Needs uv on PATH.
The folder is --out, else the PIP_FIND_LINKS folder, else D:\\Work\\.Python Custom Pkgs.

`set` only edits files: pyproject.toml's version, and CHANGELOG.md's [Unreleased] notes moved under a new
"## [X.Y.Z] - <date>" heading with the compare links updated. The Create Release workflow runs it, then
`uv lock`, and commits the result.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
LOCKFILE = ROOT / "uv.lock"
CHANGELOG = ROOT / "CHANGELOG.md"
UNRELEASED_LINK = re.compile(r"^\[Unreleased\]: (\S+)/compare/(\S+)\.\.\.HEAD$", re.MULTILINE)
DEFAULT_OUT = Path(r"D:\Work\.Python Custom Pkgs")
VERSION_LINE = re.compile(r'^version\s*=\s*"(\d+\.\d+\.\d+(?:(?:a|b|rc)\d*)?)"', re.MULTILINE)
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)((?:a|b|rc)\d*)?")


def current_version(text: str) -> str:
    m = VERSION_LINE.search(text)
    if not m:
        raise SystemExit('pyproject.toml has no version = "X.Y.Z" line')
    return m.group(1)


def bumped(version: str, part: str) -> str:
    """The next version. A patch release after a pre-release (1.0.1a) is that version's final (1.0.1)."""
    m = VERSION.fullmatch(version)
    major, minor, patch = (int(n) for n in m.groups()[:3])
    if part == "patch" and m.group(4):
        return f"{major}.{minor}.{patch}"
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def with_version(text: str, version: str) -> str:
    return VERSION_LINE.sub(f'version = "{version}"', text, count=1)


def with_changelog_release(text: str, version: str, today: str) -> str:
    """The changelog with its [Unreleased] notes under "## [version] - today" and the compare links updated.
    Unchanged if that version already has a section."""
    if f"## [{version}]" in text:
        return text
    heading = "## [Unreleased]\n"
    if heading not in text:
        raise SystemExit("CHANGELOG.md has no '## [Unreleased]' heading")
    text = text.replace(heading, f"{heading}\n## [{version}] - {today}\n", 1)
    m = UNRELEASED_LINK.search(text)
    if m:
        base, previous = m.groups()
        text = text.replace(m.group(0), f"[Unreleased]: {base}/compare/v{version}...HEAD\n"
                                        f"[{version}]: {base}/compare/{previous}...v{version}", 1)
    return text


def set_version(version: str, today: str) -> None:
    """Write `version` into pyproject.toml and give it a CHANGELOG.md section."""
    if not VERSION.fullmatch(version):
        raise SystemExit(f"'{version}' is not a version like 1.0.3 or 1.1.0rc1")
    PYPROJECT.write_text(with_version(PYPROJECT.read_text(encoding="utf-8"), version), encoding="utf-8")
    CHANGELOG.write_text(with_changelog_release(CHANGELOG.read_text(encoding="utf-8"), version, today),
                         encoding="utf-8")
    print(f"pyproject.toml and CHANGELOG.md set to {version}")


def packages_folder(out: str | None) -> Path:
    if out:
        return Path(out)
    link = os.environ.get("PIP_FIND_LINKS", "")
    if link.startswith("file:"):
        path = unquote(urlparse(link).path).lstrip("/")
        return Path(path)
    return Path(link) if link else DEFAULT_OUT


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def step(dry_run: bool, title: str, cmd: list[str]) -> None:
    print(f"- {title}: {' '.join(cmd)}")
    if not dry_run:
        subprocess.run(cmd, cwd=ROOT, check=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Bump the version, commit, tag and build the wheel.")
    parser.add_argument("part", choices=["major", "minor", "patch", "set"])
    parser.add_argument("version", nargs="?", help="With set: the exact version to write")
    parser.add_argument("--out", help="Folder for the wheel (default: the PIP_FIND_LINKS folder)")
    parser.add_argument("--dry-run", action="store_true", help="Show the steps, change nothing")
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args(argv)
    if args.part == "set":
        if not args.version:
            parser.error("set needs a version, e.g. set 1.0.3")
        set_version(args.version, date.today().isoformat())
        return

    if git("status", "--porcelain"):
        raise SystemExit("The working tree has uncommitted changes: commit or stash them first.")
    text = PYPROJECT.read_text(encoding="utf-8")
    old = current_version(text)
    new = bumped(old, args.part)
    tag = f"v{new}"
    if git("tag", "--list", tag):
        raise SystemExit(f"Tag {tag} already exists.")
    out = packages_folder(args.out)
    print(f"Release {old} -> {new}, wheel to {out}{' (dry run)' if args.dry_run else ''}")

    print(f"- pyproject.toml: version = \"{new}\"")
    lock = LOCKFILE.read_text(encoding="utf-8") if LOCKFILE.exists() else None
    if not args.dry_run:
        PYPROJECT.write_text(with_version(text, new), encoding="utf-8")
    try:
        step(args.dry_run, "lock", ["uv", "lock"])
        if not args.skip_tests:
            step(args.dry_run, "tests", ["uv", "run", "pytest", "-q"])
    except subprocess.CalledProcessError:
        PYPROJECT.write_text(text, encoding="utf-8")
        if lock is not None:
            LOCKFILE.write_text(lock, encoding="utf-8")
        raise SystemExit("Lock or tests failed: version left at " + old)
    step(args.dry_run, "commit", ["git", "commit", "-m", f"Release {tag}", "--", "pyproject.toml", "uv.lock"])
    step(args.dry_run, "tag", ["git", "tag", "-a", tag, "-m", f"Release {tag}"])
    step(args.dry_run, "build", ["uv", "build", "--wheel", "--out-dir", str(out)])
    print(f"Done. Other apps: python -m pip install --upgrade phonetic-validator  (now {new})")


if __name__ == "__main__":
    main()
