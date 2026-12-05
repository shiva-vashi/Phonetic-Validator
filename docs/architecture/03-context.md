---
title: System Scope and Context
section: arc42-03
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 03 Context

# 3. System Scope and Context

## System context (C4 level 1)

```mermaid
C4Context
    title System Context - Phonetic Validator

    Person(owner, "Channel owner", "Runs validations, reviews doubtful words, adds corrections")
    System_Ext(yta, "YouTube Automation", "Renders voiceovers with Kokoro TTS; uses pronunciations.json and lookup()")

    System(pv, "Phonetic Validator", "Finds the IAST spelling of each word and writes TTS respellings")

    System_Ext(ollama, "Ollama", "Local LLM server (qwen3:14b)")
    System_Ext(cologne, "Cologne Sanskrit Lexicon", "Raw MW and Apte dictionary files on GitHub")
    System_Ext(elastic, "Elasticsearch / Kibana", "Log storage and dashboards, fed by Filebeat")

    Rel(owner, pv, "Runs CLI, edits data/ and config.json")
    Rel(yta, pv, "Calls lookup(word); reads output/pronunciations.json", "Python import / file")
    Rel(pv, ollama, "Asks for IAST and picks", "HTTP, localhost:11434")
    Rel(pv, cologne, "Downloads once (--build-dicts)", "HTTPS")
    Rel(pv, elastic, "Writes ECS events", "JSONL file read by Filebeat")
```

## Actors

| Actor | Interaction |
|---|---|
| Channel owner | Runs the CLI, reads `pronunciations.review.json`, edits `known_iast.json` and `manual_overrides.json`. |
| YouTube Automation | Copies `output/pronunciations.json` to the channel folder, or imports `lookup()`. |

## External systems

| System | Direction | Protocol | Required? | Failure behavior |
|---|---|---|---|---|
| Ollama | Out | HTTP (ollama Python client) | No | LLM steps are skipped with a warning; cached answers still apply. |
| Cologne Lexicon (`raw.githubusercontent.com/sanskrit-lexicon/csl-orig`) | Out, once | HTTPS download | No | Dictionary sources return nothing; a warning names `--build-dicts`. |
| Filebeat → Elasticsearch | Out | File (`*events.jsonl*`) | No | Logs stay local. |

## Business boundary

**Inside:** resolving spellings, converting to IPA and respellings, scoring, caching, writing outputs, logging.

**Outside:** speech synthesis, video rendering, the channel's copy of `pronunciations.json`. The tool never
writes into the YouTube Automation repo. Adopting the output is a manual copy.

## Inputs and outputs

| Input | Output |
|---|---|
| `pronunciations.json` (word → respelling, `_section_*` headers) | `output/pronunciations.json` (drop-in) |
| `config.json`, `config.local.json` | `output/pronunciations.validated.json`, `.meta.json`, `.review.json` |
| `data/*.json` tables and word lists | `output/llm_sources.json`, `output/llm_picks.json` (caches) |
| | `data/learned_iast.json`, `logs/*` |
