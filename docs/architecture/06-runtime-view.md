---
title: Runtime View
section: arc42-06
version: 1.0.2
last_updated: 2026-12-08
---

[Docs](../INDEX.md) › Architecture › 06 Runtime View

# 6. Runtime View

## Scenario 1: Validate a file

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant CLI as cli.main
    participant RL as run_log.run_command
    participant B as bootstrap
    participant P as Pipeline
    participant WS as WordSteps
    participant LL as LearnedList
    participant OW as OutputWriter

    User->>CLI: python main.py [file] [--no-llm]
    CLI->>RL: run_command(validate)
    RL->>RL: open logs, emit run.start
    RL->>B: run(input, output_dir, use_llm)
    B->>P: build_pipeline(cfg).run(input)
    P->>P: read_input() → entries + sections
    loop each word
        P->>WS: process(entry)
        P->>LL: learn(entry)
        alt last word or write interval elapsed
            P->>LL: save()
            P->>OW: write(collect(...))
        end
        P->>P: emit item.result
    end
    P-->>RL: PipelineResult
    RL->>RL: emit run.finish, compute exit code
    RL-->>User: summary, exit 0 / 1 / 2
```

## Scenario 2: One word through steps 2–7

```mermaid
sequenceDiagram
    autonumber
    participant WS as WordSteps
    participant R as Resolver
    participant S as Sources
    participant LS as LlmSource
    participant PK as LlmPicker
    participant O as Ollama

    WS->>WS: strip possessive ('s)
    alt word in manual_overrides
        WS-->>WS: status=manual, stop
    else section in confirmed_sections
        WS-->>WS: status=confirmed, stop
    end
    WS->>R: resolve_all(word, original)
    R->>S: propose(word, original)
    S-->>R: Proposal[]
    R-->>WS: Candidate[] (merged, agreement)
    opt confidence in llm.run_on
        WS->>LS: suggest(word, section)
        alt cached
            LS-->>WS: cached answer
        else not cached
            LS->>O: ask_json(prompt, word + topic)
            O-->>LS: {origin, iast, reason}
            LS->>LS: clean_iast, retry once if invalid, save cache
        end
        alt origin is english / other
            WS-->>WS: status=skipped, stop
        else IAST given
            WS->>R: add_candidate(iast, "llm", medium)
        end
    end
    WS->>WS: best() + settled_confidence()
    opt confidence in picker.run_on and respellings differ
        WS->>PK: pick(word, choices)
        PK->>O: ask_json (unless cached)
        O-->>PK: {pick, reason}
        PK-->>WS: chosen index
    end
```

## Scenario 3: Library lookup

```mermaid
sequenceDiagram
    actor App as Other app
    participant API as api.lookup
    participant PL as PhoneticLookup
    participant WS as WordSteps

    App->>API: lookup("bhairava")
    API->>PL: create once (loads config, sources)
    PL->>WS: process(Entry(word, original, section))
    WS-->>PL: Entry finished
    PL-->>App: {word, respelling, iast, ipa, confidence, status, sources, picked_by, origin}
```

Nothing is learned and no `pronunciations*.json` is written. LLM caches in `output/` are read and updated.

## Scenario 4: Build dictionaries

```mermaid
sequenceDiagram
    actor User
    participant D as dictionary.build_all
    participant C as Cologne (GitHub raw)
    User->>D: python main.py --build-dicts
    loop each enabled dictionary source
        alt data/<name>.txt missing
            D->>C: download url
        end
        D->>D: parse <k1> headwords (SLP1) → IAST
        D->>D: write data/<name>_index.json (plain key → IAST list)
    end
```

## Scenario 5: Stop and resume

1. You stop a run. Ctrl+C exits with code 130 (task `interrupted`, a `run.interrupted` event). `Stop-Process`
   kills it outright: the task stays `running` until the next run marks it `abandoned` and logs `task.abandoned`.
2. Every LLM answer obtained so far is already in `output/llm_sources.json` and `output/llm_picks.json`.
3. Output files hold every word finished up to the last timed write.
4. You start the run again. Cached words finish in milliseconds; the run continues with uncached words.

More flows: [diagrams/flowcharts.md](../diagrams/flowcharts.md), [diagrams/sequences.md](../diagrams/sequences.md).
