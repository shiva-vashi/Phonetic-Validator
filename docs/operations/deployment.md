---
title: Deployment
type: how-to
version: 1.0.2
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Operations › Deployment

# Deployment

"Deploying" means two things here: releasing a wheel for other apps, and adopting a validated
`pronunciations.json` in the channel.

## Prerequisites

- Clean git working tree (the release script refuses a dirty one).
- Tests pass: `uv run pytest`.
- [uv](https://docs.astral.sh/uv/getting-started/installation/) on PATH (the release script locks, tests and
  builds with it).
- Environment variables set (below).

## Environment variables

Set once for your Windows user, then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable('PIP_FIND_LINKS', 'file:///D:/Work/.Python%20Custom%20Pkgs', 'User')
```

```powershell
[Environment]::SetEnvironmentVariable('PHONETIC_VALIDATOR_HOME', 'D:\Work\Orgs\shiva-vashi\Phonetic-Validator', 'User')
```

## Branch flow

Work lands on `stage` first (feature PRs and Dependabot target it). `main` only accepts PRs from `stage`;
the `branch-rule / Source must be stage` check enforces this. Every PR into `main` must also raise
`[project].version` in `pyproject.toml` above `main`'s (run `uv lock` after), or `version-bump / Version bumped`
fails. Make these required status checks in the branch protection (or ruleset) for `main`:

- `branch-rule / Source must be stage`
- `version-bump / Version bumped`
- `Test (Python 3.11)`
- `codeql / Analyze (python)` and `review / Dependency Review` (also on `stage`)

## Release a new version

Releases run entirely in GitHub Actions. Before you start, merge `stage` into `main` (that PR already raised the
version) and make sure `CHANGELOG.md`'s `[Unreleased]` section lists the changes. Release that same version.

1. Actions → **Create Release** → Run workflow.
2. Enter the version without a `v` (e.g. `1.0.3`). Choose it by Semantic Versioning:

   | Part | Example | When |
   |---|---|---|
   | Patch | 1.0.2 → 1.0.3 | Fixes, mapping or data tweaks |
   | Minor | 1.0.3 → 1.1.0 | New features; old calls still work |
   | Major | 1.1.0 → 2.0.0 | Callers must adapt (e.g. `lookup()` keys change) |

3. Keep `release_type` `stable` and `target_branch` `main`. For a pre-release, use a version like `1.1.0rc1`,
   `prerelease`, and `main` or `stage`.

The workflow then:

1. Checks the version format, the branch rules, and that the tag doesn't exist yet.
2. Runs Build and Test.
3. Writes the version into `pyproject.toml`, moves the `[Unreleased]` notes under `## [X.Y.Z] - <date>`,
   updates the compare links, and pushes a `Release vX.Y.Z` commit to the target branch (as
   `github-actions[bot]`).
4. Builds the wheel and checks its version.
5. Tags that commit `vX.Y.Z` and creates the GitHub release: your extra notes, the version's changelog
   section, GitHub's generated notes, and the wheel attached.
6. Fast-forwards `stage` to the release commit. If `stage` has commits `main` doesn't, it warns instead;
   merge `main` into `stage` yourself.

Afterwards, run `python scripts/install_release.py` to install it locally
([From a GitHub release](#from-a-github-release)), then pull `main` and `stage`.

When you add branch protection to `main`, let GitHub Actions push to it (add it to the bypass list), or step 3
is rejected.

### Local release (optional)

`python scripts/release.py patch` still bumps, re-locks, tests, commits, tags and builds the wheel on your machine, for
a release without GitHub. Don't mix the two for one version: the workflow stops if the tag already exists.

## Install in a consuming app

```powershell
python -m pip install --upgrade phonetic-validator
```

Pin a version in that app's requirements (`phonetic-validator==1.0.2`) to upgrade on your schedule.

### From a GitHub release

Run this whenever you want a GitHub release on this machine. It needs the GitHub CLI (`gh`), signed in.

```powershell
python scripts/install_release.py
```

That installs the latest release. For a given version, or into another app's environment:

```powershell
python scripts/install_release.py 1.0.3
```

```powershell
python scripts/install_release.py --python "D:\Work\other-app\.venv\Scripts\python.exe"
```

It downloads the release's wheel into the packages folder (`--dir`, else `PIP_FIND_LINKS`), installs that
exact version and checks it. It stops with a clear message if the release doesn't exist, has no wheel, or
the installed version doesn't match. Then sync tags with `git fetch --tags --force`.

## Adopt a validated pronunciation file

1. `python main.py --stats`
2. Review `output/pronunciations.review.json`; fix via `known_iast.json` or `manual_overrides.json`; rerun.
3. Copy `output/pronunciations.json` to the channel folder.
4. In the YouTube Automation repo, listen to sample sentences:
   `python main.py --test-pronunciation "om namah shivaya"`.

## Rollback

| What | How |
|---|---|
| Package | `python -m pip install phonetic-validator==<previous>` in the app; old wheels stay in the folder |
| Channel file | Restore the previous `pronunciations.json` from the channel repo's git history |
| Learned list | `git checkout <commit> -- data/learned_iast.json`, or delete bad entries |
| LLM answers | Delete affected words from `output/llm_sources.json` / `llm_picks.json` |

## Health check

```powershell
python -m pip show phonetic-validator
```

```powershell
python -c "from phonetic_validator import lookup, __version__; print(__version__, lookup('bhairava')['respelling'])"
```

Expect the new version and `By-ruh-vuh`. `pip show` reports `License-Expression: MIT`.
