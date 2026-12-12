---
title: Packaging
type: how-to
version: 1.0.2
last_updated: 2026-12-11
---

[Docs](../INDEX.md) › Operations › Packaging

# Packaging

How the package is built, where it is stored, and how another app installs and calls it. The call itself
is in the [API reference](../reference/api-reference.md#python-api). The short release checklist is in
[deployment](deployment.md).

## What is in the package

The wheel holds the code only (`src/phonetic_validator`). Configuration, data, dictionaries, the learned list
and the LLM caches stay in the project folder, `D:\Work\Orgs\shiva-vashi\Phonetic-Validator`, and the
installed package reads them from there through `PHONETIC_VALIDATOR_HOME` (step 3). So one copy of the data
serves both this project and every app that installs the package.

Steps 1 to 3 are one-time setup; after that a new build is one command ([Versioning](#versioning)).

## Step 1: Install uv (once)

```powershell
winget install astral-sh.uv
```

## Step 2: Build the wheel into the custom packages folder

From the project folder:

```powershell
uv build --wheel --out-dir "D:\Work\.Python Custom Pkgs"
```

This writes `D:\Work\.Python Custom Pkgs\phonetic_validator-<version>-py3-none-any.whl`. uv builds it with the
setuptools backend from `pyproject.toml`, in an isolated environment, so the wheel is the same as before.

That is the manual build. For every build after the first, use the release script ([Versioning](#versioning)),
which also raises the version so pip sees the new wheel.

## Step 3: Environment variables (set once, for your Windows user)

| Variable | Value | Why |
|---|---|---|
| `PIP_FIND_LINKS` | `file:///D:/Work/.Python%20Custom%20Pkgs` | pip looks in the folder for packages, so `pip install phonetic-validator` works anywhere. Written as a URL because pip splits a plain path at the space. |
| `PHONETIC_VALIDATOR_HOME` | `D:\Work\Orgs\shiva-vashi\Phonetic-Validator` | Where the installed package finds `config.json`, `data\`, `output\` and `logs\`. Not needed when running from the source folder. |

They were set with:

```powershell
[Environment]::SetEnvironmentVariable('PIP_FIND_LINKS', 'file:///D:/Work/.Python%20Custom%20Pkgs', 'User')
```

```powershell
[Environment]::SetEnvironmentVariable('PHONETIC_VALIDATOR_HOME', 'D:\Work\Orgs\shiva-vashi\Phonetic-Validator', 'User')
```

Open a new terminal (or restart the IDE) to pick them up. Check with `$env:PIP_FIND_LINKS`.

## Step 4: Install it in another app

In that app's environment:

```powershell
python -m pip install phonetic-validator
```

To take a newer build: `python -m pip install --upgrade phonetic-validator`. Add `phonetic-validator` to that
app's requirements so it is installed with the rest.

## Step 5: Call it

```python
from phonetic_validator import lookup
lookup("bhairava")["respelling"]   # "By-ruh-vuh"
```

The `phonetic-validator` command is installed too (same options as `python main.py`).

The installed version is `phonetic_validator.__version__` (`0+unknown` in a source checkout that was never
pip-installed).

## License

The project is MIT-licensed. How it was set up, step by step:

1. **License text:** `LICENSE` at the project root holds the standard MIT text with the copyright line
   `Copyright (c) 2026 Veerendra Hari`. Change the name there if the copyright should sit with someone else
   (an organisation, say); the year is when the code was first published and doesn't need bumping.
2. **Package metadata:** `pyproject.toml` has

   ```toml
   [project]
   license = "MIT"               # SPDX expression, shown by pip show and on PyPI
   license-files = ["LICENSE"]   # copied into the wheel
   ```

   and a `[build-system]` that asks for `setuptools>=77`, the first version that reads these two fields.
3. **Check it:** after a build, the wheel holds `phonetic_validator-<version>.dist-info/licenses/LICENSE`, and
   its `METADATA` has `License-Expression: MIT`. In an app that installed it:

   ```powershell
   python -m pip show phonetic-validator
   ```

   shows `License-Expression: MIT`.

The data the tool downloads keeps its own terms: the Monier-Williams and Apte files come from the Cologne
Digital Sanskrit Lexicon (`--build-dicts`); they are not in the package or the repo and MIT doesn't cover them.

## Versioning

The version is `version = "X.Y.Z"` in `pyproject.toml`, and the only thing that changes it is
`scripts/release.py`. Pick the part by what changed:

| Part | Example | When |
|---|---|---|
| `patch` | 0.1.0 → 0.1.1 | Fixes, mapping or data tweaks; callers change nothing |
| `minor` | 0.1.0 → 0.2.0 | New features; old calls still work |
| `major` | 0.1.0 → 1.0.0 | A change callers must adapt to (say, `lookup()` returns different keys) |

Commit your work first (the script refuses a dirty working tree), then:

```powershell
python scripts/release.py patch
```

It does, in order:

1. Checks the working tree is clean and the tag doesn't exist yet.
2. Raises `version` in `pyproject.toml`.
3. Refreshes `uv.lock` with `uv lock` (the lock records the project's own version).
4. Runs the tests with `uv run pytest`. If the lock or the tests fail, `pyproject.toml` and `uv.lock` are put
   back and it stops.
5. Commits `pyproject.toml` and `uv.lock` as `Release vX.Y.Z`.
6. Tags that commit `vX.Y.Z`.
7. Builds the wheel with `uv build` into the `PIP_FIND_LINKS` folder (or `--out <folder>`, or
   `D:\Work\.Python Custom Pkgs`).

uv must be on PATH ([Step 1](#step-1-install-uv-once)).

Nothing is pushed: run `git push --follow-tags` when you want it on GitHub.

See the steps without changing anything:

```powershell
python scripts/release.py patch --dry-run
```

Then, in each app that uses it:

```powershell
python -m pip install --upgrade phonetic-validator
```

Old wheels stay in the folder, so an app can pin one (`phonetic-validator==0.1.0` in its requirements) and
upgrade when ready. Delete old wheels from the folder whenever you like.

## Checked

A fresh virtual environment, started outside the project folder, installed the wheel from the folder with
`pip install --no-index phonetic-validator` and returned the same answer for `bhairava` as the source checkout.
