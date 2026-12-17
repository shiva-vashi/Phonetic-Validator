---
title: Monitoring
type: reference
version: 1.0.4
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Operations › Monitoring

# Monitoring

Every command, and every `lookup()` another app makes, writes structured events in the shared Elastic Common
Schema fields (the same as Project-Rudra), with `service.name: Phonetic-Validator`. Every command, and each
process that uses the library, is also recorded as a task in `tasks.json`.

## Log files

`log_dir` is `D:\Work\Meta data\Phonetic-Validator\Logs` on this machine (set in the git-ignored
`config.local.json`; `config.json` keeps `logs`). It sits next to `D:\Work\Meta data\Project-Rudra\Logs`.

| File (in `log_dir`) | Written by | Contents |
|---|---|---|
| `phonetic-validator.log` | Every command | One readable line per event, with the run ID |
| `phonetic-validator-events.jsonl` | Every command | One ECS document per event, read by Filebeat |
| `phonetic-validator-lookup-<pid>.log` | An app calling `lookup()` | The same, for that process's lookups |
| `phonetic-validator-lookup-<pid>-events.jsonl` | An app calling `lookup()` | The same, read by Filebeat |
| `tasks.json` | Both | The last `task_history_keep` (200) tasks, newest last |
| `tasks.lock` | A validate run | The run lock, while one runs |

The files rotate at midnight and keep `log_keep_days` (90) days. A library process writes its own files because
two processes rotating one file conflict on Windows. When a process starts, it deletes lookup files that other
processes left more than `log_keep_days` days ago.

The files always get DEBUG events, including each word's steps. The console shows INFO and up, or DEBUG with `-v`.

## Tasks

Every command is a task in `tasks.json`, with its run ID (the same as `app.run_id`), its command, input file,
PID, host, status, start and finish times, exit code and counts. `python main.py --status` prints the running
task and the last 10.

| Task | Command | Exclusive |
|---|---|---|
| `validate` | `python main.py [input]` | Yes |
| `learn` | `--learn` (still safe during a validate run) | No |
| `build-dicts` | `--build-dicts` | No |
| `word` | `--word WORD` | No |
| `lookup` | An app's process calling `lookup()` (one task per process, not per word) | No |

Only one validate run goes at a time, because two would compete for Ollama and the output files. A second one
is recorded as `busy` and exits with code 3. The task's status is `running`, then `done` (exit 0), `failed`
(1), `crashed` (2), `busy` (3) or `interrupted` (130, Ctrl+C). A task whose process died (killed, power loss) is
marked `abandoned` when the next task starts, with a `task.abandoned` WARNING that carries the dead task's own
`run_id`, so filtering on that run shows how it ended. `--status` shows such a task as abandoned but changes
nothing. A `lookup` task stays `running` until its process exits, then gets the counts `lookups` and one per
status (`generated`, `manual`, `failed`, …). Every task's counts include its `errors` and `warnings` (when not
zero): a run that finished `done` with warnings (failed LLM calls, for example) shows them there.

## Library lookups

When another app (a client such as Project-Rudra) calls `phonetic_validator.lookup()` or `PhoneticLookup`,
everything this package logs, warnings and errors included, goes only to its own
`phonetic-validator-lookup-<pid>` files in its own `log_dir`. Nothing reaches the client's handlers or its log
folder. The client logs its own side of each call in its own logs.

Each lookup is one `lookup.result` event, with its steps and LLM calls under the same `trace.id`. A process's
lookups share one `app.run_id` and one `app.batch_id` (`bat-lookup-…`). `app.channel` is the client's name: the
folder of the script it runs (`Project-Rudra` for its `main.py`), else its working folder's name. A client can
name itself with `PhoneticLookup(client="…")`.

The installed package reads `log_dir` from `config.local.json` in `PHONETIC_VALIDATOR_HOME`. A `lookup()` that
runs inside one of this package's own commands logs to that command's run instead.

## Shipping to Elasticsearch

Metrics-Nest's Filebeat reads `<APP_LOGS_ROOT>\*\Logs\*events.jsonl*`, so it picks up both events files with no
config change. Its onboarding guide and dashboards are in `D:\Work\Orgs\shiva-vashi\Metrics-Nest`.

Every field written must be mapped in Metrics-Nest's `elasticsearch/index-template.json`. `tests/test_logging.py`
checks this against a copy of that file, `tests/data/index-template.json`. Copy the file again when the template
changes.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Nothing failed |
| `1` | An ERROR was logged |
| `2` | The run crashed; the stack trace is in the `run.command` event |
| `3` | Skipped: another validate run was running (`task.busy` event, task status `busy`) |
| `130` | Stopped with Ctrl+C (`run.interrupted` event, task status `interrupted`) |

Warnings don't change the exit code. They're counted in `run.finish` (in the message, and in a `warnings` slot
when one is free: not for validate, whose counts fill all 10), `session.finish` and `tasks.json`.

Full list: [error codes](../reference/error-codes.md).

## Correlation IDs

| Field | Scope | Example |
|---|---|---|
| `app.run_id` | One command, or one library process; the same as `task_id` in `tasks.json` | `20261203-213309-9cbf` |
| `app.batch_id` | One pass over the file, or one library process | `bat-validate-<time>-<random>`, `bat-lookup-…` |
| `trace.id` | One word, stable across runs | `trk-<hash of file/section/word>` |
| `app.channel` | Input file name; the client's name for library lookups; `word` for `--word` | `pronunciations.json`, `Project-Rudra` |
| `app.playlist` | Section | `_section_deities` |
| `app.topic` | Word | `Bhairava` |
| `service.version` | Git commit (commands) or package version (library) | `git describe --always --dirty` |
| `app.item_status` | Word outcome | `generated`, or `skipped` (manual, confirmed section, or English/other) |

Every event carries `app.run_id`, so one filter shows a whole run or library session from start to end. In a
validate run, every event from loading the sources to the stats line also carries the batch's `app.batch_id` and
the input file as `app.channel`; only `run.start`, `task.start`, the task record's writes and `run.finish` are the
run's alone. Every event of one word (its steps, its `ollama.chat` calls, `item.result` / `lookup.result`) carries
its `trace.id`.

## Events

| `event.dataset` | `event.action` | Level | When | Metadata |
|---|---|---|---|---|
| `run` | `run.start` | INFO | Every command | `command`, `python`, `platform`, `log_dir`, `task`, `pid`, `cwd`, `package_version`, `verbose` |
| `run` | `config.load` | INFO | Every command and library session: the settings it uses | `root` (with `(PHONETIC_VALIDATOR_HOME)` when set), `files` (`config.json, config.local.json`), `default_output`, `model`, `think`, `picker`, `sources`, `overwrite_min`, `review`, `learning` |
| `run` | `task.abandoned` | WARNING | A task still marked running whose process is gone, found when the next task starts. Carries the dead task's `run_id` | `task`, `command`, `inputs`, `pid`, `host`, `started_at`, `found_by` (the run that found it) |
| `run` | `task.start` | DEBUG | The task was recorded | `task`, `exclusive`, `inputs`, `pid`, `host`, `history` |
| `run` | `task.busy` | WARNING | Skipped: another validate or stress run is going | `running_task`, `running_run_id` |
| `run` | `run.finish` | INFO | Every command, with its duration | validate: `total`, `manual`, `confirmed`, `generated`, `skipped`, `review`, `llm_source`, `llm_picked`, `errors`, `exit_code` (10 slots; warnings are in the message). `--learn`: `learned`, `errors`, `exit_code`, `warnings` |
| `run` | `run.interrupted` | WARNING | Ctrl+C stopped the run (exit 130) | — |
| `error` | `input.missing` | ERROR | Validate with no input, or an input file that doesn't exist (exit 1, task `failed`); `error.code` `input_missing` | — |
| `error` | `stress.missing` | ERROR | `--stress` without `scripts/stress_lookup.py` (an installed package, not a checkout; exit 1); `error.code` `stress_missing` | — |
| `run` | `session.start` | INFO | A process's first `PhoneticLookup` | `client`, `host_program`, `pid`, `cwd`, `package_version`, `python`, `platform`, `log_dir`, `task` |
| `run` | `session.finish` | INFO | That process exits, with its duration | `lookups`, a count per status (up to 7 in all), `warnings`, `errors`, `exit_code` |
| `error` | `lookup.failed` | ERROR | A `lookup()` raised: counted as `failed`, and the session ends `failed` (exit 1). The exception still reaches the caller | Stack trace in `error.*` |
| `method` | `source.load` | DEBUG; WARNING for a dictionary whose index isn't built | Each source as it loads (validate, `--word`, library), and the LLM source's and picker's caches | `name`, `type`, `entries`; dictionaries: `path`, `found`; folders: `files`, `file_names`; LLM: `path`, `model`, `prompt`; picker: `path`, `run_on` |
| `method` | `steps.build` | INFO | Sources and LLM steps loaded | `sources`, `llm_source`, `llm_picker`, `manual`, `confirmed_sections` |
| `method` | `input.read` | INFO | The input file is read | `words`, `sections`, `path`, `bytes`, `keys` |
| `method` | `sources.drop_copies` | DEBUG; WARNING when it drops one | A folder source's file that is a copy of the input is skipped | `dropped`, `files` (`<source>/<file>`) |
| `batch` | `batch.start` | INFO | Validation begins | `words`, `use_llm` |
| `method` | `step.manual` / `step.confirmed` | DEBUG | Step 2-3: a manual override or confirmed section ends the word | `ran`, `respelling` |
| `method` | `step.sources` | DEBUG | Step 4, with its duration | `ran`, `candidates`, `sources`, `confidence`, `respellings` (each with its sources and confidence), `best`, `iast`, `lookup_key`, `original` |
| `method` | `step.llm_source` | DEBUG | Step 5, with its duration | `ran`, `result` (`answered`, `not_sanskrit`, `no_answer`), `iast`, `origin`, `reason` (the LLM's), `sources_confidence`, `answer_from`; or `ran` false and `reason` |
| `method` | `step.score` | DEBUG | Step 6 | `ran`, `confidence`, `respelling`, `candidates`, `iast`, `ipa`, `sources`, `candidate_confidence` |
| `method` | `step.pick` | DEBUG | Step 7, with its duration | `ran`, `choices`, `picked`, `confidence_before`, `options`, `answer_from`, `respelling`, `confidence`, `pick`, `reason` (the LLM's); or `ran` false and `reason` |
| `method` | `step.learn` | DEBUG | After each word of a validate run | `ran`, `result` (`added`, `updated`, or why not: `learning off`, `status <status>`, `no IAST`, `confidence <level>`), `confidence`, `min_confidence` |
| `method` | `outputs.write` | DEBUG, INFO for the last | Step 8: learned list and output files written | `words`, `of`, `review`, `learned_saved`, `final`, `output_dir`, `files` (the names written), `review_removed` |
| `item` | `item.result` | INFO | Each word of a validate run | `status`, `confidence`, `respelling`, `iast`, `sources`, `candidates`, `picked_by`, `changed`, `origin`, `llm_reason` |
| `item` | `lookup.result` | INFO | Each library lookup, with its duration | The same 10 as `item.result` |
| `batch` | `batch.validate` | INFO | Validation ends, with its duration | `total`, `manual`, `confirmed`, `generated`, `skipped`, `pending`, `review`, `llm_source`, `llm_picked` |
| `llm` | `ollama.chat` | INFO | Each uncached LLM call, with its duration | `prompt_chars`, `answered` / `candidates`, `response_chars`, `reasoning_chars`, `load_ms`, `think`, `prompt_version` (`<purpose>@<prompt fingerprint>`). Also `app.llm.model`, `purpose` (`iast_source` / `iast_pick`), `prompt_tokens`, `completion_tokens`, `tokens_per_sec`; `app.attempt`; `url.full` (the Ollama endpoint), `http.request.method`, `http.request.bytes`, `http.response.status_code` |
| `method` | `word.candidates` | INFO | `--word` | `candidates`, `confidence`, `respelling` |
| `method` | `learn.from_output` | INFO | `--learn` | `words_read`, `added`, `learned_total` |
| `method` | `dictionary.build` | INFO | `--build-dicts` per dictionary, with its duration | `headwords`, `downloaded`, `raw_bytes`, `keys`, `index_bytes`, `label`; `app.provider` (the dictionary). When it downloads: `url.full`, `http.request.method`, `http.response.status_code`, `http.response.bytes` |
| `method` | `llm_source.failed` / `llm_source.rejected` | WARNING | The LLM source's call failed, or both answers weren't valid IAST | `word`, `error` and `attempt`, or `answer` and `attempts` |
| `method` | `picker.failed` / `picker.invalid` | WARNING | The picker's call failed, or it picked a number out of range | `word`, `error` or `answer`, `candidates` |
| `error` | `run.command` | ERROR | Crash | Stack trace |
| `log`, `error` | `<module>.<function>` | Any | Plain log lines | Carry the IDs of the word they ran for |

Every word sends an event for every step, even when an earlier step settled it: a step that doesn't run sends
its event with `ran` false and the `reason` (`manual override`, `section confirmed`, `not Sanskrit (english)`,
`LLM source off`, `sources already high`, `candidates agree`, …). `answer_from` says where an LLM answer came
from: `llm` (a new call, with its `ollama.chat` event), `cache`, `repaired` (a cached answer fixed by the current
cleanup), `cache_rejected` (rejected before, not asked again), `llm_rejected`, `llm_failed`, `llm_invalid` or
`llm_unavailable`. A failed LLM call is a WARNING with `error.code` (`llm_unreachable`,
`timeout`, …), because the run goes on without that answer.

## Useful KQL

```text
service.name : "Phonetic-Validator" and event.action : "run.finish"
service.name : "Phonetic-Validator" and event.action : "item.result" and app.metadataKey2Value : "low"
service.name : "Phonetic-Validator" and event.action : "lookup.result"
service.name : "Phonetic-Validator" and event.dataset : "llm" and event.outcome : "failure"
trace.id : "trk-…"
```

## Dashboards

Metrics-Nest builds this app's dashboards (`kibana/apps/phonetic_validator.py`, on its
`onboarding/phonetic-validator` branch). They filter on `service.name`, which is now `Phonetic-Validator`.

## Logging in new code

Fill every mapped field that fits (see Metrics-Nest's `elasticsearch/index-template.json`; never invent new
ones) and use the metadata slots for the rest. Take `logctx: LogContext | None = None` and pass it down. Time each step with
`ensure(logctx).span(Category.<X>, "<area>.<step>", ...)` and fill it in through `span.span_event`. Send per-word
detail at DEBUG (`span.span_event.level = "DEBUG"`, or `logctx.debug(...)`). A new command needs a task name in
`cli.py`. Keep metadata to 10 slots. Never log prompts or secrets. Mirror any `core/events.py` change in
Project-Rudra.
