---
title: Building Block View
section: arc42-05
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 05 Building Blocks

# 5. Building Block View

## Container view (C4 level 2)

```mermaid
C4Container
    title Container Diagram - Phonetic Validator

    Person(owner, "Channel owner")
    System_Ext(yta, "YouTube Automation")

    Container_Boundary(pv, "Phonetic Validator") {
        Container(cli, "CLI", "Python, argparse", "main.py / phonetic-validator command")
        Container(lib, "Library API", "Python", "phonetic_validator.lookup()")
        Container(core, "Pipeline package", "Python", "src/phonetic_validator")
        ContainerDb(data, "Data folder", "JSON / TXT", "Tables, word lists, dictionaries, learned list")
        ContainerDb(out, "Output folder", "JSON", "Results and LLM caches")
        ContainerDb(logs, "Logs folder", "Text + JSONL", "Readable log and ECS events")
    }

    System_Ext(ollama, "Ollama")

    Rel(owner, cli, "Runs")
    Rel(yta, lib, "Imports")
    Rel(cli, core, "Calls bootstrap.run()")
    Rel(lib, core, "Calls WordSteps.process()")
    Rel(core, data, "Reads; writes learned list")
    Rel(core, out, "Writes")
    Rel(core, logs, "Writes")
    Rel(core, ollama, "HTTP")
```

## Component view (C4 level 3)

```mermaid
C4Component
    title Component Diagram - phonetic_validator package

    Container_Boundary(pkg, "phonetic_validator") {
        Component(cli, "cli.py / api.py", "Entry", "Arguments, summary, lookup()")
        Component(boot, "bootstrap.py", "Composition root", "Builds and wires every object")
        Component(cfg, "config.py", "Config", "config.json + config.local.json")
        Component(pipe, "ops/pipeline.py", "Pipeline", "Word loop, timed saves")
        Component(steps, "ops/steps.py", "WordSteps", "Steps 2-7 for one word")
        Component(res, "ops/resolver.py", "Resolver", "Merges proposals into candidates")
        Component(pick, "ops/picker.py", "LlmPicker", "Step 7")
        Component(learn, "ops/learning.py", "LearnedList", "Learned list")
        Component(outw, "ops/outputs.py", "OutputWriter", "Step 8")
        Component(runlog, "ops/run_log.py", "Run logging", "Log files, exit codes")
        Component(src, "sources/*", "Sources", "known, learned, dictionary, folder, rule, input")
        Component(llmsrc, "sources/llm.py", "LlmSource", "Step 5")
        Component(phon, "phonetics/*", "Converters", "SLP1, IPA, respelling")
        Component(cand, "core/candidates.py", "Scoring", "Agreement, confidence, ranking")
        Component(oll, "services/ollama_client.py", "Ollama client", "LanguageModel impl")
    }

    Rel(cli, boot, "builds")
    Rel(cli, runlog, "wraps commands")
    Rel(boot, cfg, "reads")
    Rel(boot, pipe, "creates")
    Rel(pipe, steps, "process(entry)")
    Rel(pipe, learn, "learn / save")
    Rel(pipe, outw, "write")
    Rel(steps, res, "resolve_all")
    Rel(steps, llmsrc, "suggest")
    Rel(steps, pick, "pick")
    Rel(res, src, "propose")
    Rel(res, phon, "iast_to_ipa / respelling")
    Rel(res, cand, "agree / best")
    Rel(llmsrc, oll, "ask_json")
    Rel(pick, oll, "ask_json")
```

## Layers

| Layer | Folder | Responsibility | May import |
|---|---|---|---|
| Entry | `cli.py`, `__main__.py`, `api.py`, `main.py` | Command line and library entry | bootstrap, ops |
| Composition | `bootstrap.py`, `config.py` | Read config, build and wire objects | everything below |
| Pipeline | `ops/` | Word loop, steps, merging, picker, learning, outputs, run logging | core, sources, phonetics, utilities |
| Sources | `sources/` | Answer "how is this word spelled in IAST?" | core, phonetics, utilities, config |
| Phonetics | `phonetics/` | Pure conversions: SLP1 ↔ IAST, IAST → IPA, IAST → respelling | utilities |
| Services | `services/` | Outside systems (Ollama) | core |
| Core | `core/` | Interfaces, shared types, confidence rules, events, exceptions | nothing in the project |
| Utilities | `utilities/` | JSON read and atomic write, LLM cache files, prompts | nothing in the project |

## Modules

| Module | Key types / functions | Responsibility |
|---|---|---|
| `cli.py` | `main`, `validate`, `learn`, `build_dicts`, `print_summary` | Parse arguments, dispatch, print summaries |
| `api.py` | `PhoneticLookup`, `lookup` | One word in, one result dict out |
| `bootstrap.py` | `build_pipeline`, `build_word_steps`, `build_resolver`, `run`, `learn_from_output` | Composition root |
| `config.py` | `Config`, `LlmConfig`, `SourceConfig`, … , `get_config` | Frozen config dataclasses; deep merge of local overrides |
| `core/protocols.py` | `Proposal`, `Source`, `HeadwordSource`, `LanguageModel`, `ModelFactory` | Interfaces |
| `core/candidates.py` | `Candidate`, `agree`, `best`, `settled_confidence`, `sound`, `match_spaces` | Scoring rules |
| `core/events.py` | `LogContext`, `LogEvent`, `Category`, `ItemStatus` | ECS event model (shared with YouTube Automation) |
| `core/exceptions.py` | `ValidatorError`, `LlmUnavailable`, `LlmError` | Project errors |
| `ops/pipeline.py` | `Pipeline`, `read_input` | Read input, run each word, save on an interval |
| `ops/steps.py` | `Entry`, `WordSteps`, `picker_choices` | Steps 2–7 |
| `ops/resolver.py` | `Resolver` | Merge proposals; English endings |
| `ops/picker.py` | `LlmPicker` | Step 7 with `output/llm_picks.json` cache |
| `ops/learning.py` | `LearnedList` | `data/learned_iast.json` |
| `ops/outputs.py` | `PipelineResult`, `collect`, `OutputWriter` | Step 8 |
| `ops/run_log.py` | `run_command`, `RunReport`, `console_only` | Log setup, run events, exit codes |
| `sources/registry.py` | `SourceRegistry`, `SOURCE_TYPES`, `build_sources` | `type` → class |
| `sources/*.py` | `KnownSource`, `LearnedSource`, `DictionarySource`, `FolderSource`, `RuleSource`, `InputSource` | Proposals |
| `sources/llm.py` | `LlmSource`, `clean_iast` | Step 5 with `output/llm_sources.json` cache |
| `phonetics/ipa.py` · `respell.py` · `slp1.py` | `iast_to_ipa`, `iast_to_respelling`, `slp1_to_iast` | Conversions driven by `data/*_mapping.json` |
| `services/ollama_client.py` | `Ollama`, `connect`, `timed_chat`, `parse_json_reply` | Ollama access |
| `utilities/files.py` | `load_json`, `read_json`, `write_json`, `load_cache`, `save_cache`, `load_prompt` | File I/O |

## Interfaces

| Interface | Implemented by | Used by |
|---|---|---|
| `Source.propose(key, original) -> list[Proposal]` | every `sources/` module except `llm.py` | `Resolver` |
| `HeadwordSource.has_headword(word)` | `DictionarySource` | `Resolver` (English endings) |
| `LanguageModel.ask_json(system, user)` | `services/ollama_client.Ollama` | `LlmSource`, `LlmPicker` |
| `ModelFactory: () -> LanguageModel \| None` | `bootstrap.ollama_factory` | both LLM steps, called lazily |

Diagram sources: [c4-container](../diagrams/c4-container.md), [c4-components](../diagrams/c4-components.md).
