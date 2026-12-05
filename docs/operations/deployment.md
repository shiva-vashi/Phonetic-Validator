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

Two tools take part: `scripts/release.py` bumps the version, runs the tests, commits and builds the wheel
locally; the **Create Release** workflow tags the commit on GitHub and publishes the release notes from
`CHANGELOG.md`, with the wheel attached as a download. Push the release commit **without** its local tag (`git push`, not `--follow-tags`), merge
`stage` into `main`, then run the workflow with the same version; it fails if the tag already exists on GitHub.

Choose the part by Semantic Versioning:

| Part | When |
|---|---|
| `patch` | Fixes, mapping or data tweaks |
| `minor` | New features; old calls still work |
| `major` | Callers must adapt (e.g. `lookup()` keys change) |

Preview:

```powershell
python scripts/release.py patch --dry-run
```

Release:

```powershell
python scripts/release.py patch
```

The script checks the tree and tag, bumps `pyproject.toml`, runs the tests (reverting on failure), commits
`Release vX.Y.Z`, tags `vX.Y.Z`, and builds the wheel into `PIP_FIND_LINKS` (or `--out <folder>`).

Then publish on GitHub: Actions → **Create Release** → Run workflow, with the version (e.g. `1.0.3`),
`release_type` `stable` and `target_branch` `main`. The workflow stops if that version differs from
`pyproject.toml`'s.

Update `CHANGELOG.md` in the same release.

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
