---
title: Deployment View
section: arc42-07
version: 1.0.2
last_updated: 2026-12-05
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
        PKGS[("D:\Work\cuustom pkgs<br/>wheels (PIP_FIND_LINKS)")]
        APP["Other app venv<br/>(YouTube Automation)"]
        OLL["Ollama server<br/>localhost:11434<br/>qwen3:14b"]
        FB[Filebeat]
    end
    GH[(GitHub raw<br/>Cologne lexicon)]
    ES[(Elasticsearch / Kibana)]

    SRC -- "python -m build" --> PKGS
    PKGS -- "pip install" --> APP
    APP -- "reads data via PHONETIC_VALIDATOR_HOME" --> PRJ
    SRC -- HTTP --> OLL
    SRC -- "--build-dicts (once)" --> GH
    LOGS -- "*events.jsonl*" --> FB --> ES
```

## Environments

| Environment | Description |
|---|---|
| Source checkout | `python main.py` in the project folder. Finds `config.json` on its own. |
| Installed package | Wheel installed in another app's environment. Needs `PHONETIC_VALIDATOR_HOME`. |
| Tests | `pytest` with fakes; no Ollama, empty learned list and sources folder. |

There are no separate QA, staging or production environments.

## Artifacts

| Artifact | Built by | Location |
|---|---|---|
| Wheel `phonetic_validator-<ver>-py3-none-any.whl` | `scripts/release.py` / `python -m build` | `D:\Work\cuustom pkgs` |
| Git tag `vX.Y.Z` | `scripts/release.py` | local repo; push with `git push --follow-tags` |
| Dictionary indexes | `--build-dicts` | `data/<name>.txt`, `data/<name>_index.json` (gitignored) |

The wheel holds code only. Configuration, data and caches stay in the project folder and are shared by every
installed copy.

## CI/CD

There is no CI pipeline. The release script is the gate:

```mermaid
flowchart LR
    A([Clean tree]) --> B[Bump version] --> C{pytest passes?}
    C -- No --> D([Revert version, stop])
    C -- Yes --> E[Commit 'Release vX.Y.Z'] --> F[Tag vX.Y.Z] --> G[Build wheel] --> H([Manual: git push --follow-tags])
```

Steps: [operations/deployment.md](../operations/deployment.md).
