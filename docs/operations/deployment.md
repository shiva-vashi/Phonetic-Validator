---
title: Deployment
type: how-to
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Operations › Deployment

# Deployment

"Deploying" means two things here: releasing a wheel for other apps, and adopting a validated
`pronunciations.json` in the channel.

## Prerequisites

- Clean git working tree (the release script refuses a dirty one).
- Tests pass: `python -m pytest`.
- `python -m pip install build` (once).
- Environment variables set (below).

## Environment variables

Set once for your Windows user, then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable('PIP_FIND_LINKS', 'file:///D:/Work/cuustom%20pkgs', 'User')
```

```powershell
[Environment]::SetEnvironmentVariable('PHONETIC_VALIDATOR_HOME', 'D:\Work\Orgs\shiva-vashi\Phonetic-Validator', 'User')
```

## Branch flow

Work lands on `stage` first (feature PRs and Dependabot target it). `main` only accepts PRs from `stage`;
the `Source must be stage` check enforces this. Make it a required status check in the repository's branch
protection for `main`, along with `Test (Python 3.11)`.

## Release a new version

Releases run entirely in GitHub Actions. Before you start, merge `stage` into `main` and make sure
`CHANGELOG.md`'s `[Unreleased]` section lists the changes.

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

Afterwards, install the wheel locally ([From a GitHub release](#from-a-github-release)) and pull `main` and
`stage`.

When you add branch protection to `main`, let GitHub Actions push to it (add it to the bypass list), or step 3
is rejected.

### Local release (optional)

`python scripts/release.py patch` still bumps, tests, commits, tags and builds the wheel on your machine, for
a release without GitHub. Don't mix the two for one version: the workflow stops if the tag already exists.

## Install in a consuming app

```powershell
python -m pip install --upgrade phonetic-validator
```

Pin a version in that app's requirements (`phonetic-validator==1.0.2`) to upgrade on your schedule.

### From a GitHub release

To install the wheel attached to a GitHub release (for example on a machine that didn't run
`scripts/release.py`), download it into the packages folder, then install that version:

```powershell
gh release download v1.0.3 -R shiva-vashi/Phonetic-Validator -p "*.whl" -D "D:\Work\cuustom pkgs" --clobber
```

```powershell
python -m pip install --upgrade "phonetic-validator==1.0.3"
```

Leave out the tag (`v1.0.3`) to get the latest release. Then sync tags with `git fetch --tags --force`.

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
