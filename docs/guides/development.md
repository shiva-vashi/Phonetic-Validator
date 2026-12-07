---
title: Development Guide
type: how-to
version: 1.0.3
last_updated: 2026-12-07
---

[Docs](../INDEX.md) › Guides › Development

# Development Guide

## Local workflow

1. Make a change.
2. Run the tests: `python -m pytest`.
3. If output changes on purpose, regenerate the golden files and review the diff ([testing](testing.md#golden-files)).
4. If you changed prompts, confidence rules or origin handling, run the stress test.
5. Commit. Release with `python scripts/release.py <part>` ([deployment](../operations/deployment.md)).

## Project layout

```text
Phonetic-Validator/
├── main.py                    source-checkout entry (adds src/ to sys.path)
├── config.json                settings (config.local.json overrides, gitignored)
├── config.local.example.json  template for config.local.json (log_dir)
├── pyproject.toml             package metadata, version
├── src/phonetic_validator/    the package (see architecture/05-building-blocks.md)
├── data/                      tables, word lists, prompts, dictionaries, learned list
├── wordFiles/                 default input
├── output/                    results and LLM caches
├── logs/                      run logs (gitignored)
├── scripts/                   release.py, install_release.py, stress_lookup.py
└── tests/                     pytest suite, fixtures, golden files
```

## How to add a source type

1. Create `src/phonetic_validator/sources/<name>.py`:

   ```python
   from phonetic_validator.config import Config, SourceConfig
   from phonetic_validator.core.protocols import Proposal


   class WiktionarySource:
       def __init__(self, src: SourceConfig, cfg: Config):
           self.name = src.name
           self.confidence = src.confidence

       def propose(self, key: str, original: str) -> list[Proposal]:
           iast = self.lookup(key)
           return [Proposal(iast, self.name, self.confidence)] if iast else []
   ```

2. Register it in `sources/registry.py`:

   ```python
   SOURCE_TYPES.register("wiktionary", WiktionarySource)
   ```

3. Add an entry to `resolver.sources` in `config.json`. Order matters on exact ties.
4. Add tests in `tests/test_sources.py`.

Do not compute confidence or merge in the source. That belongs to `ops/resolver.py` and `core/candidates.py`.

## How to add a word list (no code)

Drop `data/sources/<list>.json` (word → IAST or respelling). Each file is its own source named after the file.
List a file in the folder source's `exclude` to turn it off.

## How to add a dictionary (no code)

Add a `"type": "dictionary"` entry with a Cologne `url`, then run `python main.py --build-dicts`.

## How to tune pronunciation (no code)

| To change | Edit |
|---|---|
| IAST → respelling | `data/respelling_mapping.json` |
| Sound-alike groups | `sound_alike` in `data/respelling_mapping.json` |
| IAST → IPA | `data/ipa_mapping.json` |
| Romanization guesses | `data/romanization_rules.json` |
| LLM answer repairs | `data/iast_cleanup.json` (bump `version` to retry rejected answers) |
| LLM prompts | `data/prompts/llm_source.txt`, `data/prompts/llm_picker.txt` |

After a mapping change, regenerate the golden files and review the diff.

## How to swap the LLM backend

Implement `LanguageModel.ask_json(system, user) -> dict | None` in `services/`, raise `LlmUnavailable` /
`LlmError` for failures, and return it from a factory in `bootstrap.py`.

## Code rules

The rules follow the YouTube Automation project's.

| Rule | Why |
|---|---|
| `bootstrap.py` is the only place that picks concrete classes. | Swap parts; test with fakes. |
| Depend on `core/protocols.py` interfaces. | Same. |
| A source type is one module plus one `register()` line. | Never touch the resolver or pipeline. |
| Sources only propose. | One place decides confidence. |
| No data is read at import time. Mapping tables load on first use (`tables()` in each `phonetics/` module). | Importing a module has no side effects, and tests control what is read. |
| Code goes in the folder for its role. | Location tells purpose. |
| No `_`-prefixed functions or methods. Module constants and instance attributes may be private. | Everything can be tested directly. |
| Tunable data lives in `data/*.json`. | Tune without code changes. |
| One `log = logging.getLogger(__name__)` in each module that logs, with `%`-style arguments. `print()` only for a command's own output in `cli.py` (`--word`, the run summary, `--stats`, `--learn`). | Consistent logs. |
| Logged work takes `logctx: LogContext \| None = None` and passes it down; outside calls are timed with `span()`. `core/events.py` is a copy of YouTube Automation's: change both together. See [monitoring](../operations/monitoring.md#logging-in-new-code). | Both projects write the same fields to one data stream. |
| JSON files go through `utilities/files.py`: `load_json` for files the run needs (it raises), `read_json` for optional ones (a default and a warning), `write_json` for every output. The one exception is the dictionary index, written compactly by `sources/dictionary.build`. | Clear failures for missing data, and one atomic write with the Windows file-lock retry. |
| Library errors are turned into this project's own (`core/exceptions.py`) where the library is called. `except Exception` is allowed only there (`services/ollama_client.py`), always re-raised as `LlmUnavailable` or `LlmError`. The one other broad catch is `ops/run_log.run_command`, the run's last stop, which logs a crash once and exits 2. | Callers handle two known errors, not every library's. |
| A refactor keeps the golden check unchanged. | Behavior changes are deliberate. |

## Code review checklist

- [ ] Tests pass; new behavior has tests.
- [ ] Golden diff reviewed if output changed.
- [ ] Stress test run if prompts or confidence changed.
- [ ] No new `except Exception` outside the allowed places.
- [ ] Docs updated (this folder and `CHANGELOG.md`).
