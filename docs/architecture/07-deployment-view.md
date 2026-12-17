---
title: Deployment View
section: arc42-07
version: 1.0.2
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Architecture › 07 Deployment View

# 7. Deployment View

Phonetic Validator runs on a single Windows workstation. There is no server, cloud resource or container.

## Topology

```mermaid
flowchart TB
    subgraph WS["Windows workstation"]
        subgraph PRJ["D:\Work\Orgs\shiva-vashi\Phonetic-Validator (PHONETIC_VALIDATOR_HOME)"]
            CFG[config.json<br/>config.local.json]
            DATA[(data/)]
            OUT[(output/)]
            LOGS[(logs/)]
            SRC[src/phonetic_validator]
        end
        PKGS[("D:\Work\.Python Custom Pkgs<br/>wheels (PIP_FIND_LINKS)")]
        APP["Other app venv<br/>(YouTube Automation)"]
        OLL["Ollama server<br/>localhost:11434<br/>qwen3:14b"]
        FB[Filebeat]
    end
    GH[(GitHub raw<br/>Cologne lexicon)]
    ES[(Elasticsearch / Kibana)]

    SRC -- "uv build" --> PKGS
    PKGS -- "pip install" --> APP
    APP -- "reads data via PHONETIC_VALIDATOR_HOME" --> PRJ
    SRC -- HTTP --> OLL
    SRC -- "--build-dicts (once)" --> GH
    LOGS -- "*events.jsonl*" --> FB --> ES
```

## Environments

| Environment | Description |
|---|---|
| Source checkout | `uv sync`, then `uv run python main.py` in the project folder. Finds `config.json` on its own. |
| Installed package | Wheel installed in another app's environment. Needs `PHONETIC_VALIDATOR_HOME`. |
| Tests | `uv run pytest` with fakes; no Ollama, empty learned list and sources folder. |

There are no separate QA, staging or production environments.

## Artifacts

| Artifact | Built by | Location |
|---|---|---|
| Wheel `phonetic_validator-<ver>-py3-none-any.whl` | `scripts/release.py` / `uv build` | `D:\Work\.Python Custom Pkgs` |
| Git tag `vX.Y.Z` | `scripts/release.py` | local repo; push with `git push --follow-tags` |
| Dictionary indexes | `--build-dicts` | `data/<name>.txt`, `data/<name>_index.json` (gitignored) |

The wheel holds code only. Configuration, data and caches stay in the project folder and are shared by every
installed copy.

## CI/CD

GitHub Actions workflows in `.github/workflows/`. Those marked *(shared)* are short callers of
[shiva-vashi/shared-workflows](https://github.com/shiva-vashi/shared-workflows), pinned at `@v1`; the others stay
local because the shared versions don't fit (the shared Build and Test needs ruff, strict mypy and pytest-cov; the
shared Create Release attaches no wheel).

| Workflow | Trigger | What it does | Check |
|---|---|---|---|
| `build-and-test.yml` | Push or PR to `main` / `stage`; manual; called by release | Installs the package and dev tools with `uv sync --locked`, runs pytest with coverage (gate: `fail_under` in `.coveragerc`, 75%), publishes test results and a coverage comment on PRs | `Test (Python 3.11)` |
| `enforce-branch-rule.yml` *(shared)* | PR into `main` | Fails unless the PR comes from this repo's `stage` branch | `branch-rule / Source must be stage` |
| `version-bump.yml` *(shared)* | PR into `main` | Fails unless `[project].version` is higher than `main`'s | `version-bump / Version bumped` |
| `actionlint.yml` *(shared)* | Push or PR touching `.github/workflows/` | Lints the workflow files (Workflow Lint) | `lint / actionlint` |
| `codeql.yml` *(shared)* | Push or PR to `main` / `stage`; weekly | CodeQL security scan of the Python code | `codeql / Analyze (python)` |
| `dependency-review.yml` *(shared)* | PR to `main` / `stage` | Fails a PR that adds a dependency with a high or critical vulnerability | `review / Dependency Review` |
| `dependabot-auto-merge.yml` *(shared)* | PR to `stage` | Approves and auto-merges Dependabot patch and minor updates | – |
| `create-pr.yml` *(shared)* | Manual (`workflow_dispatch`) | Opens a PR whose body follows the PR template, with the branch's CHANGELOG entries | – |
| `pr-body.yml` *(shared)* | `workflow_run` of the workflows above | Keeps a PR body's CHANGELOG entries and checks list current (runs only once it is on `main`) | – |
| `release.yml` | Manual (`workflow_dispatch`) | Validates the version, runs build-and-test, writes the version into `pyproject.toml` and `CHANGELOG.md`, refreshes `uv.lock` and commits them, builds the wheel with `uv build`, tags `v<version>`, creates a GitHub release with that version's CHANGELOG section and the wheel attached, and fast-forwards `stage` | – |

`.github/dependabot.yml` opens one PR every two months (uv lockfile and GitHub Actions together) against `stage`.
There is no dependency audit: the package has no runtime dependencies to audit.

```mermaid
flowchart LR
    F([Feature branch]) -- PR --> S[stage]
    S -- "build-and-test" --> S
    S -- "PR (only source allowed)" --> M[main]
    M -- "Create Release: bump, tag, wheel" --> R([GitHub release + wheel])
    D([Dependabot]) -- PR --> S
```

CI runs without the dictionary indexes (gitignored), so dictionary-dependent tests skip there; coverage in CI is
about 94%. Releases run in GitHub Actions; `scripts/release.py` remains for an optional local release.

Steps: [operations/deployment.md](../operations/deployment.md).
