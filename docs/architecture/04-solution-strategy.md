---
title: Solution Strategy
section: arc42-04
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 04 Solution Strategy

# 4. Solution Strategy

## Core idea

Resolve every word to its exact Sanskrit form (**IAST**) first, then derive everything else from it with
deterministic rules. Many independent sources propose IAST forms. Agreement between independent sources raises
confidence. A local LLM fills gaps and breaks ties, but never adds evidence on its own.

```mermaid
flowchart LR
    K([Loose key<br/>"Bhairava"]) --> S[Sources propose IAST]
    S --> M[Merge + agreement]
    M --> P[IAST → IPA + respelling]
    P --> R[Rank by confidence]
    R --> L{Tie or doubt?}
    L -- Yes --> LLM[LLM picker]
    L -- No --> O([Respelling<br/>"By-ruh-vuh"])
    LLM --> O
```

## Technology decisions

| Decision | Rationale | ADR |
|---|---|---|
| Plain Python, no runtime dependencies | Easy to install and package; nothing to break. | [ADR-001](09-decisions.md#adr-001-plain-python-with-no-runtime-dependencies) |
| IAST as the pivot form | One exact spelling; IPA and respellings follow by rule. | [ADR-002](09-decisions.md#adr-002-iast-as-the-intermediate-form) |
| Respellings, not IPA, as output | Superseded the original IPA plan. | [ADR-003](09-decisions.md#adr-003-respellings-instead-of-ipa-as-output) |
| Offline Cologne dictionaries | Authoritative, free, offline after one download. | [ADR-004](09-decisions.md#adr-004-offline-cologne-dictionaries) |
| Local Ollama LLM, deterministic | No API keys or cost; temperature 0 and seed 42 for repeatable answers. | [ADR-005](09-decisions.md#adr-005-local-ollama-llm-with-deterministic-settings) |
| JSON files for all state | Human-editable, diffable, no database. | [ADR-008](09-decisions.md#adr-008-json-files-with-atomic-writes) |

## Architecture pattern

A **layered pipeline** with a **composition root** and **pluggable sources**:

- **Layers** (`core` → `utilities`/`phonetics`/`services` → `sources` → `ops` → `bootstrap` → `cli`/`api`).
  Dependencies point downward only.
- **Strategy + registry** for sources: each `type` in `config.json` maps to a class in `sources/registry.py`.
- **Protocols** (structural interfaces) in `core/protocols.py`, so tests substitute fakes.
- **Composition root** in `bootstrap.py`; nothing else instantiates concrete classes.

## Achieving the quality goals

| Goal | Approach |
|---|---|
| Correctness | Manual overrides and confirmed sections short-circuit the pipeline. `known` is always `high`. Only `high` values overwrite the destination file. `rule` and `learned` never count as agreement. |
| Reproducibility | Deterministic LLM options; LLM caches; a golden-output test for every refactor. |
| Resilience | Word-by-word processing; LLM caches saved after each call; atomic writes; `LlmUnavailable` degrades gracefully. |
| Tunability | `data/*.json` tables, `data/prompts/*.txt`, sources listed and ordered in `config.json`. |
| Transparency | `.meta.json` per word; `.review.json` for doubtful words; ECS events per word and per LLM call. |

## Organizational decisions

- Keep the tool independent from YouTube Automation; share only the event schema.
- Release with `scripts/release.py` (tests must pass before a version is tagged).
- Verify prompt and confidence changes with the real-LLM stress run (`scripts/stress_lookup.py`).
