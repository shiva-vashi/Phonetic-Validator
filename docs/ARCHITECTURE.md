# Phonetic Validator — Architecture

How the code fits together. What each step does to a word is in [PIPELINE.md](PIPELINE.md); why the tool
exists is in [DESIGN.md](DESIGN.md); the code rules are in [DEVELOPMENT.md](DEVELOPMENT.md).

## Overview

A plain Python program (no runtime dependencies; Ollama is optional) that reads a `pronunciations.json`,
proposes IAST spellings for each word from several sources, converts them to IPA and English respellings,
scores them, optionally lets a local LLM decide, and writes the results as JSON.

```
            cli.py ── parses arguments
               │
          bootstrap.py ── reads config.json, builds every object (the only place concrete classes are picked)
               │
   ┌───────────▼────────────┐
   │ ops/pipeline.Pipeline  │  loops over the words, saves as it goes
   └───┬─────────┬──────────┘
       │         │
       │   ┌─────▼──────────┐       ┌────────────────────┐
       │   │ ops/steps      │──────►│ ops/resolver       │──► sources/* (known, learned, dictionary,
       │   │ WordSteps      │       │ merges proposals   │              folder, rule, input)
       │   │ (steps 2–7)    │       └────────────────────┘
       │   │                │──────► sources/llm.LlmSource ──┐
       │   │                │──────► ops/picker.LlmPicker ───┼──► services/ollama_client ──► Ollama
       │   └───────┬────────┘                                │
       │           └──► core/candidates (scoring, confidence)│
       │                phonetics/ (IAST → IPA, respelling)  │
       │                                                     │
       ├──► ops/learning.LearnedList ──► data/learned_iast.json
       └──► ops/outputs.OutputWriter ──► output/*.json
```

## Layers

Each folder holds one kind of code. Dependencies point downward only.

| Layer | Folder | Role | May import |
|---|---|---|---|
| Entry | `cli.py`, `__main__.py`, `api.py` | Command line, printing a command's own output; `lookup(word)` for other apps | bootstrap, ops |
| Composition | `bootstrap.py`, `config.py` | Reads config, builds and wires objects | everything below |
| Pipeline | `ops/` | The run: word loop, steps, merging, picker, learning, outputs | core, sources, phonetics, utilities |
| Sources | `sources/` | Each answers "how is this word spelled in IAST?" | core, phonetics, utilities, config |
| Phonetics | `phonetics/` | Pure conversions: IAST ↔ SLP1, IAST → IPA, IAST → respelling | utilities |
| Services | `services/` | Outside systems (Ollama); turns library errors into the project's own | core |
| Core | `core/` | Interfaces, shared types, confidence rules, exceptions | nothing in the project |
| Utilities | `utilities/` | JSON read / atomic write, LLM cache files | nothing in the project |

## Interfaces

Defined in `core/protocols.py`. Everything above `core/` depends on these, not on concrete classes, so any
part can be replaced by a fake in tests.

| Interface | Implemented by | Used by |
|---|---|---|
| `Source.propose(key, original) -> list[Proposal]` | every module in `sources/` except `llm.py` | `ops/resolver.Resolver` |
| `HeadwordSource.has_headword(word)` | `sources/dictionary.DictionarySource` | `Resolver` (English-ending stems) |
| `LanguageModel.ask_json(system, user)` | `services/ollama_client` | `sources/llm.LlmSource`, `ops/picker.LlmPicker` |
| `ModelFactory` (`() -> LanguageModel \| None`) | `bootstrap.ollama_factory` | the two LLM steps; called on the first uncached question only |

`Proposal` is the one value that crosses from sources to the resolver: an IAST form (or a respelling, with
`is_iast=False`), the source name and its confidence.

## Main objects

| Object | Module | Holds | Does |
|---|---|---|---|
| `Config` | `config.py` | `config.json` merged with `config.local.json` (frozen dataclasses) | Resolves data, input and output paths |
| `SourceRegistry` | `sources/registry.py` | `type` → source class | Builds the enabled sources in config order |
| `Resolver` | `ops/resolver.py` | The sources, English stem suffixes | Merges proposals into `Candidate`s; strips and restores English endings |
| `Candidate` | `core/candidates.py` | IAST, IPA, respelling, agreeing sources, confidence | Ranking, agreement, sound-alike matching |
| `Entry` | `ops/steps.py` | One word's state: original value, section, candidates, result | — |
| `WordSteps` | `ops/steps.py` | Resolver, manual overrides, confirmed sections, LLM steps | Runs steps 2–7 on one `Entry` |
| `LlmSource` / `LlmSourceStep` | `sources/llm.py`, `ops/steps.py` | Model factory, `output/llm_sources.json` cache | Step 5 |
| `LlmPicker` / `PickerStep` | `ops/picker.py`, `ops/steps.py` | Model factory, `output/llm_picks.json` cache | Step 7 |
| `LearnedList` | `ops/learning.py` | `data/learned_iast.json` | Saves words that finished at `learning.min_confidence` |
| `OutputWriter` | `ops/outputs.py` | Output folder, overwrite threshold | Writes the four `pronunciations.*.json` files |
| `Pipeline` | `ops/pipeline.py` | All of the above | The word loop and timed saves |

## Data flow for one word

```
Entry(word, original, section)
  │
  ├─ manual / confirmed? ───────────────────────────────► value fixed
  │
  ├─ Resolver: each Source.propose() ─► Proposal[] ─► merged into Candidate[]
  │                                      (same IAST → one candidate, sources agree)
  ├─ LlmSource (if confidence in run_on) ─► one more Proposal
  │
  ├─ phonetics: each Candidate gets IPA + respelling; core/candidates ranks them
  │
  ├─ LlmPicker (if candidates differ in respelling) ─► choice, confidence +1 level
  │
  └─ Entry finished ─► LearnedList.learn() ─► collect() ─► OutputWriter.write()
```

## State and files

| Kind | Where | Written by | Notes |
|---|---|---|---|
| Configuration | `config.json`, `config.local.json` | you | Local file is gitignored and wins key by key |
| Tunable tables | `data/*_mapping.json`, `romanization_rules.json`, `iast_cleanup.json` | you | Loaded on first use, never at import |
| Your decisions | `data/manual_overrides.json`, `known_iast.json`, `confirmed_sections.json` | you | Always win over generated answers |
| Extra sources | `data/sources/*.json` | you | One source per file |
| Dictionaries | `data/<name>.txt`, `data/<name>_index.json` | `--build-dicts` | Generated, gitignored |
| Machine memory | `data/learned_iast.json` | `LearnedList` | Counts as `medium`, never as agreement |
| Logs | `logs/phonetic-validator.log`, `logs/phonetic-validator-events.jsonl` | `ops/run_log` | ECS events for Kibana ([LOGGING.md](LOGGING.md)) |
| LLM caches | `output/llm_sources.json`, `output/llm_picks.json` | LLM steps, after every call | Makes reruns offline and fast |
| Results | `output/pronunciations*.json` | `OutputWriter`, at most every `write_interval_seconds` | Hold only finished words |

All JSON writes go through `utilities/files.write_json` (atomic, with a retry for Windows file locks), so a
stopped run never leaves a half-written file.

## Errors

- Missing required data: `load_json` raises; optional data: `read_json` warns and uses a default.
- Ollama: `services/ollama_client` is the only place with `except Exception`, re-raised as `LlmUnavailable`
  (no server or model) or `LlmError` (a failed call). The LLM steps handle those two only.
- Unknown source `type` in config: `SourceRegistry.create` raises `ValueError` before the run starts.
- Anything uncaught: `ops/run_log.run_command` logs it once as a `run.command` event with its stack trace and
  exits 2.

## Logging

`cli.py` wraps every command but `--word` in `ops/run_log.run_command`, which opens the log files and passes
a root `LogContext` (from `core/events.py`, shared with YouTube Automation) down: `Pipeline.run` makes a batch,
each word an item with a stable `trace.id`, and the LLM steps time each call through
`services/ollama_client.timed_chat`. See [LOGGING.md](LOGGING.md).

## Extension points

| To add | Change |
|---|---|
| A source type | New module in `sources/` implementing `Source`; one `register()` line in `sources/registry.py` |
| A word list | Drop a JSON file into `data/sources/` (no code) |
| A dictionary | New `"type": "dictionary"` entry in `config.json`, then `--build-dicts` (no code) |
| A different LLM backend | New client in `services/` implementing `LanguageModel`; pick it in `bootstrap.py` |
| A new output file | `ops/outputs.OutputWriter` |
| A pronunciation tweak | `data/respelling_mapping.json` or `data/ipa_mapping.json` (no code) |
