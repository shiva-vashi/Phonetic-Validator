---
title: C4 Level 3 - Components
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Diagrams › C4 Components

# C4 Level 3: Components

## Package components

```mermaid
C4Component
    title Components - phonetic_validator

    Container_Boundary(pkg, "phonetic_validator") {
        Component(entry, "cli.py / api.py", "Entry")
        Component(boot, "bootstrap.py", "Composition root")
        Component(pipe, "ops/pipeline.py", "Pipeline")
        Component(steps, "ops/steps.py", "WordSteps")
        Component(res, "ops/resolver.py", "Resolver")
        Component(pick, "ops/picker.py", "LlmPicker")
        Component(learn, "ops/learning.py", "LearnedList")
        Component(outw, "ops/outputs.py", "OutputWriter")
        Component(src, "sources/*", "Sources")
        Component(llmsrc, "sources/llm.py", "LlmSource")
        Component(cand, "core/candidates.py", "Scoring")
        Component(phon, "phonetics/*", "Converters")
        Component(oll, "services/ollama_client.py", "Ollama client")
    }

    Rel(entry, boot, "builds")
    Rel(boot, pipe, "creates")
    Rel(pipe, steps, "process")
    Rel(pipe, learn, "learn/save")
    Rel(pipe, outw, "write")
    Rel(steps, res, "resolve_all")
    Rel(steps, llmsrc, "suggest")
    Rel(steps, pick, "pick")
    Rel(res, src, "propose")
    Rel(res, cand, "agree/best")
    Rel(res, phon, "convert")
    Rel(llmsrc, oll, "ask_json")
    Rel(pick, oll, "ask_json")
```

## Layer dependencies

```mermaid
flowchart TD
    E[Entry: cli, api, __main__] --> B[Composition: bootstrap, config]
    B --> O[Pipeline: ops/]
    O --> S[Sources: sources/]
    O --> P[Phonetics: phonetics/]
    O --> C[Core: core/]
    S --> P
    S --> C
    S --> U[Utilities: utilities/]
    B --> SV[Services: services/]
    SV --> C
    P --> U
    O --> U
```

## Source classes

```mermaid
classDiagram
    class Source {
        <<Protocol>>
        +str name
        +propose(key, original) list~Proposal~
    }
    class HeadwordSource {
        <<Protocol>>
        +has_headword(word) bool
    }
    Source <|.. KnownSource
    Source <|.. LearnedSource
    Source <|.. DictionarySource
    Source <|.. FolderSource
    Source <|.. RuleSource
    Source <|.. InputSource
    HeadwordSource <|.. DictionarySource
    class SourceRegistry {
        +register(type, builder)
        +create(src, cfg) Source
    }
    SourceRegistry ..> Source : builds
```
