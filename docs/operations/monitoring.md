---
title: Monitoring
type: reference
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Operations › Monitoring

# Monitoring

Every command except `--word` writes structured events in the same Elastic Common Schema fields as YouTube
Automation, distinguished by `service.name: phonetic-validator`.

## Log files

| File (in `log_dir`) | Contents |
|---|---|
| `phonetic-validator.log` | One readable line per event, with the run ID |
| `phonetic-validator-events.jsonl` | One ECS document per event, read by Filebeat |

Both rotate at midnight and keep `log_keep_days` (90) days. `-v` adds DEBUG lines.

## Shipping to Elasticsearch

The YouTube Automation Filebeat input reads `${YTA_LOG_DIR}/*events.jsonl*`. Either:

- Set `log_dir` in `config.local.json` to that project's log folder (`<output_root>\logs`). The file names
  differ from its `events.jsonl`, so the two processes never rotate the same file. Or:
- Add `D:\Work\Orgs\shiva-vashi\Phonetic-Validator\logs\*events.jsonl*` to Filebeat's `paths`.

No template, data view or policy changes are needed: every field written is already mapped.
`tests/test_logging.py` checks this against `deploy/elastic/index-template.json` in the YouTube Automation repo.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Nothing failed |
| `1` | An ERROR was logged |
| `2` | The run crashed or was interrupted (Ctrl+C); the stack trace is in the `run.command` event |

Full list: [error codes](../reference/error-codes.md).

## Correlation IDs

| Field | Scope | Example |
|---|---|---|
| `app.run_id` | One command | `20261203-213309-9cbf` |
| `app.batch_id` | One pass over the file | `bat-validate-<time>-<random>` |
| `trace.id` | One word, stable across runs | `trk-<hash of file/section/word>` |
| `app.channel` | Input file name | `pronunciations.json` |
| `app.playlist` | Section | `_section_deities` |
| `app.topic` | Word | `Bhairava` |
| `service.version` | Git commit | `git describe --always --dirty` |
| `app.item_status` | Word outcome | `generated`, or `skipped` (manual, confirmed section, or English/other) |

## Events

| `event.dataset` | `event.action` | When | Metadata |
|---|---|---|---|
| `run` | `run.start` | Every command | `command`, `python`, `platform`, `log_dir` |
| `run` | `run.finish` | Every command, with its duration | validate: `total`, `manual`, `confirmed`, `generated`, `pending`, `review`, `llm_source`, `llm_picked`, `errors`, `exit_code`. `--learn`: `learned`, `errors`, `exit_code` |
| `batch` | `batch.start` | Validation begins | `words`, `use_llm` |
| `batch` | `batch.validate` | Validation ends, with its duration | The same counts as `run.finish` |
| `item` | `item.result` | Each word | `status`, `confidence`, `respelling`, `iast`, `sources`, `candidates`, `picked_by`, `changed` |
| `llm` | `ollama.chat` | Each uncached LLM call | `prompt_chars`, `answered` / `candidates`; `app.llm.purpose` `iast_source` / `iast_pick` |
| `method` | `dictionary.build` | `--build-dicts` per dictionary | `headwords` |
| `error` | `run.command` | Crash | Stack trace |
| `log`, `error` | `<module>.<function>` | Plain log lines | Carry the IDs of the word they ran for |

A failed LLM call is a WARNING with `error.code` (`llm_unreachable`, `timeout`, …), because the run goes on
without that answer.

## Useful KQL

```text
service.name : "phonetic-validator" and event.action : "run.finish"
service.name : "phonetic-validator" and event.action : "item.result" and app.metadataKey2Value : "low"
service.name : "phonetic-validator" and event.dataset : "llm" and event.outcome : "failure"
trace.id : "trk-…"
```

## Suggested Lens panels

The YouTube Automation dashboards filter on that project's own actions, so they don't show these events.
Build panels in Lens with `service.name : "phonetic-validator"` as the base filter, for example:

- Median `event.duration` of `ollama.chat` by `app.llm.purpose`.
- `item.result` count by confidence (`app.metadataKey2Value`).
- `run.finish` by `exit_code` over time.

## Logging in new code

Take `logctx: LogContext | None = None` and pass it down. Time outside calls with
`ensure(logctx).span(Category.<X>, "<provider>.<call>", ...)`. Keep metadata to 10 slots. Never log prompts or
secrets. Mirror any `core/events.py` change in YouTube Automation.
