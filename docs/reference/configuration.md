---
title: Configuration
type: reference
version: 1.0.3
last_updated: 2026-12-11
---

[Docs](../INDEX.md) › Reference › Configuration

# Configuration

## Files and precedence

1. Code defaults (`config.py` dataclasses).
2. `config.json` at the project root (committed).
3. `config.local.json` (gitignored) — deep-merged key by key on top. Start from the committed
   `config.local.example.json`, which sets this machine's `log_dir`:

```powershell
Copy-Item config.local.example.json config.local.json
```

The project root is `PHONETIC_VALIDATOR_HOME` if set, else the source checkout's folder.

## Environment variables

| Variable | Purpose |
|---|---|
| `PHONETIC_VALIDATOR_HOME` | Project folder for an installed package (`config.json`, `data/`, `output/`, `logs/`) |
| `PIP_FIND_LINKS` | Local wheel folder (`file:///D:/Work/.Python%20Custom%20Pkgs`) |
| `UPDATE_GOLDEN` | `1` regenerates golden test files |

## Top level

| Key | Default | Description |
|---|---|---|
| `input_file` | `""` | Default input; `config.json` sets `wordFiles/pronunciations.json` |
| `output_dir` | `output` | Results and LLM caches |
| `data_dir` | `data` | Data tables and lists |
| `log_dir` | `logs` | Log files and `tasks.json`. On this machine `config.local.json` sets `D:/Work/Meta data/Phonetic-Validator/Logs`, which Metrics-Nest's Filebeat reads. An app's `lookup()` calls log here too ([monitoring](../operations/monitoring.md)) |
| `log_keep_days` | `90` | Days of rotated logs kept |
| `task_history_keep` | `200` | Tasks kept in `<log_dir>/tasks.json` |

Relative paths resolve against the project root.

## `llm`

| Key | Code default | `config.json` | Description |
|---|---|---|---|
| `provider` | `ollama` | `ollama` | Only Ollama is implemented |
| `model` | `qwen3:14b` | `qwen3:14b` | Model for both LLM steps |
| `timeout_seconds` | `600` | `600` | Per call |
| `think` | `true` | `false` | Reasoning step for qwen3; `false` is ~10× faster |
| `temperature` | `0` | — | Deterministic answers |
| `seed` | `42` | — | Deterministic answers |

## `llm_picker`

| Key | Code default | `config.json` | Description |
|---|---|---|---|
| `enabled` | `true` | `true` | Turn step 7 on/off |
| `run_on` | `["low","medium"]` | `["low","medium","high"]` | Confidence levels that trigger a pick |
| `think` | `null` (use `llm.think`) | `false` | Per-step override |

## `pipeline`

| Key | Default | Description |
|---|---|---|
| `overwrite_min_confidence` | `high` | Minimum for a new value in `output/pronunciations.json` |
| `review_confidences` | `["low","medium"]` | Levels listed in `.review.json` |
| `write_interval_seconds` | `2` | Minimum seconds between output rewrites |

## `learning`

| Key | Default | Description |
|---|---|---|
| `enabled` | `true` | Save finished words to the learned list |
| `file` | `learned_iast.json` | File in `data_dir` |
| `min_confidence` | `high` | Minimum to learn |

## `resolver`

| Key | Default | Description |
|---|---|---|
| `english_stem_suffixes` | `["s","es","ic"]` | English endings stripped to find a stem |
| `sources` | `known`, `rule` | Ordered list; order breaks exact ties |

### Source entries

| Key | Applies to | Default | Description |
|---|---|---|---|
| `name` | all | required | Name shown in `sources` |
| `type` | all | required | `known`, `learned`, `dictionary`, `llm`, `rule`, `folder`, `input` |
| `enabled` | all | `true` | |
| `label` | all | `""` | Description only |
| `confidence` | learned, folder, input | `medium` | Confidence of its answers |
| `url` | dictionary | — | Raw Cologne file URL |
| `run_on` | llm | `["low","medium"]` | Levels after step 4 that trigger the LLM source |
| `model` | llm | `""` (use `llm.model`) | Model override |
| `think` | llm | `null` | Think override |
| `path` | folder | — | Folder of JSON lists |
| `exclude` | folder | `[]` | File names to skip |

## Common recipes

| Goal | Change |
|---|---|
| Faster runs | `run_on: ["low","medium"]` for the `llm` source and `llm_picker` |
| Skip LLM once | `--no-llm` |
| Different source model | `"model": "<name>"` on the `llm` source |
| Stop learning | `learning.enabled: false` |
| Stop using learned answers | `enabled: false` on the `learned` source |
| Ship logs to Kibana | `log_dir` in `config.local.json` → `D:/Work/Meta data/Phonetic-Validator/Logs` (Metrics-Nest's Filebeat reads every app's `Logs` folder there) |

## Feature flags

There are no separate feature flags; the `enabled` keys above serve that role.

## Secrets

None are needed. Keep machine-specific paths in `config.local.json`.
