---
title: Cross-cutting Concepts
section: arc42-08
version: 1.0.2
last_updated: 2026-12-07
---

[Docs](../INDEX.md) › Architecture › 08 Cross-cutting

# 8. Cross-cutting Concepts

## Confidence model

Three levels: `low` < `medium` < `high` (`core/candidates.CONFIDENCE_RANK`).

| Situation | Confidence |
|---|---|
| `known` list | high |
| Two or more **independent** sources give the same IAST (`rule`, `learned` don't count) | high |
| A dictionary has exactly one match | high |
| A dictionary has several matches; LLM source; learned; folder; input | medium |
| Only the `rule` guess | low |
| Best candidate tied with an equally strong one that reads differently | medium |
| LLM picker chose | the chosen candidate's own confidence (no boost) |
| LLM source said English / other | none — status `skipped` |

Confidence drives three decisions: whether the LLM steps run (`run_on`), whether the destination file takes the
new value (`overwrite_min_confidence`), and whether the word goes to review (`review_confidences`).

## Sound-alike matching

Respellings without IAST (from `input` and `folder`) join an existing candidate when they sound the same.
`core/candidates.sound()` normalizes by the `sound_alike` rules in `data/respelling_mapping.json`, per syllable.

## Configuration management

- `config.json` (committed) deep-merged with `config.local.json` (gitignored, per machine).
- Loaded once into frozen dataclasses (`get_config()`).
- Project root: `PHONETIC_VALIDATOR_HOME`, else the source checkout.
- Details: [reference/configuration.md](../reference/configuration.md).

## Caching

| Cache | Key | Invalidated when |
|---|---|---|
| `output/llm_sources.json` | word | You delete the word; an English/other verdict's `prompt` hash differs from the current prompt; a rejected answer's `version` is below `iast_cleanup.json`'s |
| `output/llm_picks.json` | word | You delete the word; the cached IAST (or respelling) is no longer among the candidates |
| Dictionary index | — | You delete `data/<name>_index.json` and rerun `--build-dicts` |
| Mapping tables | process | Process restart (`functools.cache`) |

The LLM client connects lazily, so a fully cached run never contacts Ollama.

## Logging and monitoring

- `ops/run_log.run_command` wraps every command except `--status`, and records it as a task in
  `<log_dir>/tasks.json` (`ops/task_tracker.py`); only one validate run goes at a time.
- Two files in `log_dir` (`D:/Work/Meta data/Phonetic-Validator/Logs` on this machine): a readable
  `phonetic-validator.log` and ECS `phonetic-validator-events.jsonl`. An app calling `lookup()` writes its own
  `phonetic-validator-lookup-<pid>` pair (`start_library_logging`) and is one `lookup` task.
- Every step sends an event; each word's steps are DEBUG (in the files, on the console with `-v`).
- Rotate at midnight, keep `log_keep_days` (90).
- Correlation: `app.run_id` (command) → `app.batch_id` (pass) → `trace.id` (word, stable across runs).
- Event schema shared with Project-Rudra and Metrics-Nest (`service.name: Phonetic-Validator`).
- Details: [operations/monitoring.md](../operations/monitoring.md).

## Error handling

| Error | Raised by | Handling |
|---|---|---|
| Missing required file | `utilities/files.load_json` | Raises; the run crashes (exit 2). |
| Missing optional file | `utilities/files.read_json` | Warning, default value. |
| Unknown source `type` | `SourceRegistry.create` | `ValueError` before the run starts. |
| No Ollama / package | `Ollama.__init__` → `LlmUnavailable` | `connect()` warns and returns `None`; LLM steps skipped. |
| One LLM call fails | `Ollama.ask_json` → `LlmError` | Warning; that word goes on without the answer. |
| Invalid IAST from LLM | `LlmSource.suggest` | One retry with a hint; then cached as `rejected`. |
| Invalid pick index | `LlmPicker.pick` | Warning; the scored best stays. |
| Anything uncaught | `run_command` | Logged once with a stack trace; exit 2. |

`except Exception` appears only in `services/ollama_client.py` and `ops/run_log.py`.

## State and files

| Kind | Where | Written by | Notes |
|---|---|---|---|
| Configuration | `config.json`, `config.local.json` | you | Local file is gitignored and wins key by key |
| Tunable tables | `data/*_mapping.json`, `romanization_rules.json`, `iast_cleanup.json` | you | Loaded on first use, never at import |
| Your decisions | `data/manual_overrides.json`, `known_iast.json`, `confirmed_sections.json` | you | Always win over generated answers |
| Extra sources | `data/sources/*.json` | you | One source per file |
| Prompts | `data/prompts/*.txt` | you | Changing the source prompt re-asks English/other verdicts |
| Dictionaries | `data/<name>.txt`, `data/<name>_index.json` | `--build-dicts` | Generated, gitignored |
| Machine memory | `data/learned_iast.json` | `LearnedList` | Counts as `medium`, never as agreement |
| LLM caches | `output/llm_sources.json`, `output/llm_picks.json` | LLM steps, after every call | Makes reruns offline and fast |
| Results | `output/pronunciations*.json` | `OutputWriter` | Hold only finished words |
| Logs | `<log_dir>/phonetic-validator.log`, `phonetic-validator-events.jsonl`, `phonetic-validator-lookup-<pid>*` | `ops/run_log` | ECS events for Kibana |
| Task history | `<log_dir>/tasks.json`, `tasks.lock` | `ops/task_tracker` | Every command and library session; the run lock |

## Persistence and atomicity

All writes go through `utilities/files.write_json`: write to a temp file, then replace, with a retry for
Windows file locks. A stopped run never leaves a half-written file.

## Security

- No secrets: Ollama is local and needs no key. `.gitignore` still excludes `secrets.json`, `.env`, `token*.json`.
- Network calls: Ollama on localhost; one HTTPS download per dictionary from a URL in `config.json`.
- No prompts or secrets are written into log events.
- Input files are trusted local JSON.

## Testability

Protocols and the composition root let tests inject fake models and sources. `tests/conftest.py` isolates the
learned list and sources folder. A golden-output test pins behavior.
