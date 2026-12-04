# Phonetic Validator — Logging & Kibana

Every run (`python main.py`, `--build-dicts`, `--learn`) writes structured events in the **same Elastic Common
Schema fields** as the YouTube Automation project, so they go to the same data stream
(`logs-youtube_automation-default`) and are told apart by `service.name: phonetic-validator`. The event format is
a copy of that project's `core/events.py` ([src/phonetic_validator/core/events.py](../src/phonetic_validator/core/events.py));
its field reference is YouTube Automation's `docs/operations/logging.md`. `--word` only prints to the console.

## Where the Logs Go

| File | Contents |
|---|---|
| `<log_dir>\phonetic-validator.log` | One readable line per event, with the run ID |
| `<log_dir>\phonetic-validator-events.jsonl` | One ECS JSON document per event, which Filebeat reads |

`log_dir` is set in `config.json` (default `logs`, relative to the project). Files rotate at midnight and are
kept `log_keep_days` days (default 90). The console shows the same lines; `-v` adds DEBUG.

## Shipping to Elasticsearch

The YouTube Automation Filebeat input reads `${YTA_LOG_DIR}/*events.jsonl*`, which matches this file's name. Either:

- **Same folder (no Filebeat change):** set `log_dir` in `config.local.json` to that project's log folder
  (`<output_root>\logs`). The file name differs from its `events.jsonl`, so the two processes never rotate the
  same file.
- **Own folder:** add a second path to the Filebeat input's `paths`:
  `D:\Work\Orgs\shiva-vashi\Phonetic-Validator\logs\*events.jsonl*`.

No template, data view or policy changes are needed: every field written is already mapped
(`tests/test_logging.py` checks this against `deploy/elastic/index-template.json` in that repo).

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | Nothing failed |
| `1` | An ERROR was logged |
| `2` | The run crashed or was interrupted (Ctrl+C); the stack trace is in the `run.command` event |

## How the Fields Are Used Here

| Field | Value |
|---|---|
| `service.name` | `phonetic-validator` |
| `service.version` | The git commit (`git describe --always --dirty`) |
| `app.run_id` | One command, e.g. `20261203-213309-9cbf` |
| `app.batch_id` | One pass over the input file: `bat-validate-<time>-<random>` |
| `trace.id` | One word: `trk-<hash of input file name / section / word>`, the same on every run |
| `app.channel` | The input file name (`pronunciations.json`) |
| `app.playlist` | The word's section (`_section_deities`), empty if none |
| `app.topic` | The word |
| `app.item_status` | `generated`, or `skipped` (manual override, confirmed section, or a word the LLM source called English/other) |

## Events

| `event.dataset` | `event.action` | When | Metadata keys, in slot order |
|---|---|---|---|
| `run` | `run.start` | Every command | `command`, `python`, `platform`, `log_dir` |
| `run` | `run.finish` | Every command, with its duration | validate: `total`, `manual`, `confirmed`, `generated`, `pending`, `review`, `llm_source`, `llm_picked`, then `errors`, `exit_code`. `--learn`: `learned`, `errors`, `exit_code` |
| `batch` | `batch.start` | Validation begins | `words`, `use_llm` |
| `batch` | `batch.validate` | Validation ends, with its duration | the same counts as `run.finish` |
| `item` | `item.result` | Each word finishes | `status`, `confidence`, `respelling`, `iast`, `sources` (joined with `+`), `candidates`, `picked_by`, `changed` |
| `llm` | `ollama.chat` | Each LLM call (not cached answers) | `prompt_chars`, then `answered` (LLM source) or `candidates` (picker). `app.llm.purpose` is `iast_source` or `iast_pick`; `app.llm.model` the model; `app.attempt` the try (LLM source retries once) |
| `method` | `dictionary.build` | `--build-dicts`, per dictionary, with its duration | `headwords`; `app.provider` is the dictionary name |
| `error` | `run.command` | The command crashed | — |
| `log`, `error` | `<module>.<function>` | Plain log lines, with the IDs of the word they ran for | — |

A failed LLM call is a WARNING with `error.code` (`llm_unreachable`, `timeout`, …), because the run goes on
without that answer.

## Useful KQL

```text
service.name : "phonetic-validator" and event.action : "run.finish"                          # runs and exit codes
service.name : "phonetic-validator" and event.action : "item.result" and app.metadataKey2Value : "low"   # low-confidence words
service.name : "phonetic-validator" and event.dataset : "llm" and event.outcome : "failure"  # failed LLM calls
trace.id : "trk-…"                                                                            # one word across runs
```

The YouTube Automation dashboards are built for videos and filter on its own actions, so they don't show
these events; build panels in Lens with `service.name : "phonetic-validator"` as the base filter (e.g. median
`event.duration` of `ollama.chat` by `app.llm.purpose`, or `item.result` count by `app.metadataKey2Value`).

## Logging in New Code

Same rules as YouTube Automation: functions that do logged work take `logctx: LogContext | None = None` and pass
it down; time an outside call with `with ensure(logctx).span(Category.<X>, "<provider>.<call>", ...) as span:`
and fill `span.event.metadata` inside; keep metadata to the 10 slots; never put prompts or secrets in an event.
If either project changes `core/events.py`, copy the change to the other.
