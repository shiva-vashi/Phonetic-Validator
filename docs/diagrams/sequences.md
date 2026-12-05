---
title: Sequence Diagrams
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Diagrams › Sequences

# Sequence Diagrams

The main sequences (validate a file, one word through steps 2–7, library lookup, build dictionaries) are in
[architecture/06-runtime-view.md](../architecture/06-runtime-view.md). Additional ones follow.

## LLM source with cache and retry

```mermaid
sequenceDiagram
    autonumber
    participant WS as WordSteps
    participant LS as LlmSource
    participant C as llm_sources.json
    participant O as Ollama

    WS->>LS: suggest(word, section)
    LS->>C: lookup word
    alt English/other verdict with current prompt hash
        C-->>LS: cached verdict
        LS-->>WS: {origin}
    else valid IAST with origin
        C-->>LS: cached answer
        LS-->>WS: {iast, origin}
    else rejected under current cleanup version
        LS-->>WS: None
    else not cached / stale
        LS->>O: ask_json(prompt, "Word: …\nTopic: …")
        O-->>LS: {origin, iast, reason}
        alt origin english/other
            LS->>C: save with prompt hash
        else clean_iast valid
            LS->>C: save
        else invalid
            LS->>O: retry with hint
            O-->>LS: answer
            LS->>C: save (valid) or rejected + version
        end
        LS-->>WS: answer or None
    end
```

## Learn from an existing run

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.learn
    participant B as bootstrap.learn_from_output
    participant LL as LearnedList
    User->>CLI: python main.py --learn
    CLI->>B: learn_from_output(output_dir)
    B->>B: load output/pronunciations.meta.json
    B->>LL: learn_from_meta(meta)
    LL-->>B: added count
    B->>LL: save()
    CLI-->>User: "Added N words to …"
```
