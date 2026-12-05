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

- Set `log_dir` in `config.local.json` to that project's log folder, or
- Add `D:\Work\Orgs\shiva-vashi\Phonetic-Validator\logs\*events.jsonl*` to Filebeat's `paths`.

No template or data view changes are needed.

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
| `run` | `run.finish` | Every command | Counts, `errors`, `exit_code` |
| `batch` | `batch.start` | Validation begins | `words`, `use_llm` |
| `batch` | `batch.validate` | Validation ends | Counts |
| `item` | `item.result` | Each word | `status`, `confidence`, `respelling`, `iast`, `sources`, `candidates`, `picked_by`, `changed` |
| `llm` | `ollama.chat` | Each uncached LLM call | `prompt_chars`, `answered` / `candidates`; `app.llm.purpose` `iast_source` / `iast_pick` |
| `method` | `dictionary.build` | `--build-dicts` per dictionary | `headwords` |
| `error` | `run.command` | Crash | Stack trace |

## Useful KQL

```text
service.name : "phonetic-validator" and event.action : "run.finish"
service.name : "phonetic-validator" and event.action : "item.result" and app.metadataKey2Value : "low"
service.name : "phonetic-validator" and event.dataset : "llm" and event.outcome : "failure"
trace.id : "trk-…"
```

## Suggested Lens panels

- Median `event.duration` of `ollama.chat` by `app.llm.purpose`.
- `item.result` count by confidence (`app.metadataKey2Value`).
- `run.finish` by `exit_code` over time.

## Logging in new code

Take `logctx: LogContext | None = None` and pass it down. Time outside calls with
`ensure(logctx).span(Category.<X>, "<provider>.<call>", ...)`. Keep metadata to 10 slots. Never log prompts or
secrets. Mirror any `core/events.py` change in YouTube Automation.
