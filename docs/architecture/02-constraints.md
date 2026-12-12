---
title: Architecture Constraints
section: arc42-02
version: 1.0.2
last_updated: 2026-12-11
---

[Docs](../INDEX.md) › Architecture › 02 Constraints

# 2. Architecture Constraints

## Technical constraints

| Constraint | Detail |
|---|---|
| Language | Python 3.11 or later (`requires-python = ">=3.11"`). |
| Runtime dependencies | None declared. The `ollama` package is imported lazily and is optional. |
| LLM | A **local** Ollama server only. Default model `qwen3:14b`. No cloud API keys. |
| Platform | Developed and run on Windows. JSON writes retry on Windows file locks. |
| Target voice | Kokoro TTS (misaki English G2P). Output values must be respellings the voice reads as written. |
| Dictionaries | Cologne Digital Sanskrit Lexicon raw files (Monier-Williams, Apte), in SLP1 encoding. |
| Storage | Plain JSON files. No database. |
| Packaging | setuptools ≥ 77 wheel, built with `uv build` and installed from a local folder (`PIP_FIND_LINKS`). |
| Development tooling | [uv](https://docs.astral.sh/uv/): `uv sync` from the committed `uv.lock`, `uv run` for commands. Other apps still install the wheel with pip. |

## Organizational constraints

| Constraint | Detail |
|---|---|
| Independent repo | No imports from the YouTube Automation repo. It only reads and writes JSON. |
| Shared logging schema | `core/events.py` is a copy of YouTube Automation's. Change both together. |
| Manual operation | Run by hand over the whole file. Not wired into the video pipeline. |
| Single maintainer | Process is light: commit, tag with `scripts/release.py`, push by hand. |

## Conventions

| Convention | Rule |
|---|---|
| Composition root | `bootstrap.py` is the only place that picks concrete classes. |
| Interfaces | Depend on `core/protocols.py` (`Source`, `HeadwordSource`, `LanguageModel`). |
| No private functions | No `_`-prefixed functions or methods, so everything is testable. Private attributes are fine. |
| No import-time I/O | Data tables load on first use. |
| Data over code | Tunable tables live in `data/*.json`. |
| Logging | One `log = logging.getLogger(__name__)` per module, `%`-style args. `print()` only in `cli.py`. |
| JSON I/O | Always through `utilities/files.py` (`load_json`, `read_json`, `write_json`). |
| Errors | Library errors become `core/exceptions.py` types at the call site. |
| Refactors | Must not change output: the golden check passes unchanged. |
| Versioning | Semantic Versioning, bumped only by `scripts/release.py`. |

Full rules with reasons: [Development guide](../guides/development.md#code-rules).
