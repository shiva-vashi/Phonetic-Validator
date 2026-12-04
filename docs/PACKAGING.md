# Phonetic Validator — Packaging

How the package is built, where it is stored, and how another app installs and calls it. The call itself
is in [USAGE.md](USAGE.md#use-from-another-app-python).

## What is in the package

The wheel holds the code only (`src/phonetic_validator`). Configuration, data, dictionaries, the learned list
and the LLM caches stay in the project folder, `D:\Work\Orgs\shiva-vashi\Phonetic-Validator`, and the
installed package reads them from there through `PHONETIC_VALIDATOR_HOME` (step 3). So one copy of the data
serves both this project and every app that installs the package.

Steps 1 to 3 are one-time setup; after that a new build is one command ([Versioning](#versioning)).

## Step 1: Install the build tool (once)

```powershell
python -m pip install build
```

## Step 2: Build the wheel into the custom packages folder

From the project folder:

```powershell
python -m build --wheel --outdir "D:\Work\cuustom pkgs"
```

This writes `D:\Work\cuustom pkgs\phonetic_validator-<version>-py3-none-any.whl`. The `build\` and
`src\phonetic_validator.egg-info\` folders it leaves are gitignored; delete them if you like.

That is the manual build. For every build after the first, use the release script ([Versioning](#versioning)),
which also raises the version so pip sees the new wheel.

## Step 3: Environment variables (set once, for your Windows user)

| Variable | Value | Why |
|---|---|---|
| `PIP_FIND_LINKS` | `file:///D:/Work/cuustom%20pkgs` | pip looks in the folder for packages, so `pip install phonetic-validator` works anywhere. Written as a URL because pip splits a plain path at the space. |
| `PHONETIC_VALIDATOR_HOME` | `D:\Work\Orgs\shiva-vashi\Phonetic-Validator` | Where the installed package finds `config.json`, `data\`, `output\` and `logs\`. Not needed when running from the source folder. |

They were set with:

```powershell
[Environment]::SetEnvironmentVariable('PIP_FIND_LINKS', 'file:///D:/Work/cuustom%20pkgs', 'User')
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
3. Runs the tests. If they fail, the version is put back and it stops.
4. Commits `pyproject.toml` as `Release vX.Y.Z`.
5. Tags that commit `vX.Y.Z`.
6. Builds the wheel into the `PIP_FIND_LINKS` folder (or `--out <folder>`, or `D:\Work\cuustom pkgs`).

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
