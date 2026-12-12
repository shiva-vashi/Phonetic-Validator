"""Download a GitHub release's wheel into the local packages folder and install it.

    python scripts/install_release.py              # the latest release
    python scripts/install_release.py 1.0.3        # a given version (or v1.0.3)
    python scripts/install_release.py --python "D:\\Work\\other-app\\.venv\\Scripts\\python.exe"

Steps: find the release's tag, download its .whl with the GitHub CLI (`gh`) into the packages folder
(--dir, else the PIP_FIND_LINKS folder, else D:\\Work\\.Python Custom Pkgs), pip-install that exact version into
--python (default: the Python running this script), and check the installed version.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path

REPO = "shiva-vashi/Phonetic-Validator"
PACKAGE = "phonetic-validator"

spec = importlib.util.spec_from_file_location("release", Path(__file__).resolve().parent / "release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def run(cmd: list[str]) -> str:
    print("- " + " ".join(cmd))
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()


def tag_for(version: str | None) -> str:
    """The release tag: v<version>, or the latest release's tag."""
    if version:
        return version if version.startswith("v") else f"v{version}"
    return run(["gh", "release", "view", "-R", REPO, "--json", "tagName", "-q", ".tagName"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Download and install a GitHub release of phonetic-validator.")
    parser.add_argument("version", nargs="?", help="Version or tag (default: the latest release)")
    parser.add_argument("--python", default=sys.executable, help="Python to install into (default: this one)")
    parser.add_argument("--dir", help="Packages folder (default: the PIP_FIND_LINKS folder)")
    args = parser.parse_args(argv)

    try:
        tag = tag_for(args.version)
        version = tag.removeprefix("v")
        folder = release.packages_folder(args.dir)
        folder.mkdir(parents=True, exist_ok=True)
        run(["gh", "release", "download", tag, "-R", REPO, "-p", "*.whl", "-D", str(folder), "--clobber"])
        wheels = sorted(folder.glob(f"phonetic_validator-{version}-*.whl"))
        if not wheels:
            raise SystemExit(f"Release {tag} has no wheel for {version} attached.")
        run([args.python, "-m", "pip", "install", "--upgrade", "--find-links", str(folder),
             f"{PACKAGE}=={version}"])
        installed = run([args.python, "-c", "import phonetic_validator as p; print(p.__version__)"])
    except FileNotFoundError as e:
        raise SystemExit(f"Not found: {e.filename}. Install the GitHub CLI (gh) and sign in with: gh auth login")
    except subprocess.CalledProcessError as e:
        raise SystemExit(f"Failed: {' '.join(e.cmd)}\n{(e.stderr or '').strip()}")
    if installed != version:
        raise SystemExit(f"Installed version is {installed}, expected {version}.")
    print(f"Installed {PACKAGE} {installed} from {wheels[-1].name} into {args.python}")


if __name__ == "__main__":
    main()
