---
title: Deployment View
section: arc42-07
version: 1.0.2
last_updated: 2026-12-11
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

GitHub Actions workflows in `.github/workflows/`, copied from Project-Rudra:

| Workflow | Trigger | What it does |
|---|---|---|
| `build-and-test.yml` | Push or PR to `main` / `stage`; manual; called by release | Installs the package and dev tools with `uv sync --locked`, runs pytest with coverage (gate: `fail_under` in `.coveragerc`, 75%), publishes test results and a coverage comment on PRs |
| `enforce-branch-rule.yml` | PR into `main` | Fails unless the PR comes from this repo's `stage` branch |
| `release.yml` | Manual (`workflow_dispatch`) | Validates the version, runs build-and-test, writes the version into `pyproject.toml` and `CHANGELOG.md`, refreshes `uv.lock` and commits them, builds the wheel with `uv build`, tags `v<version>`, creates a GitHub release with that version's CHANGELOG section and the wheel attached, and fast-forwards `stage` |

`.github/dependabot.yml` opens one PR every two months (uv lockfile and GitHub Actions together) against `stage`.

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
