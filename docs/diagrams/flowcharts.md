---
title: Flowcharts
last_updated: 2026-12-08
---

[Docs](../INDEX.md) › Diagrams › Flowcharts

# Flowcharts

## End-to-end pipeline

```mermaid
flowchart LR
    A([CLI: python main.py]) --> B[Load config]
    B --> C[Read input<br/>words + sections]
    C --> D[Drop folder copies of input]
    D --> E[[For each word]]
    E --> F[Steps 2-7]
    F --> G[Learn if high]
    G --> H{Last word or<br/>interval elapsed?}
    H -- Yes --> I[Save learned list<br/>write 4 output files]
    H -- No --> J[Log item.result]
    I --> J
    J --> K{More words?}
    K -- Yes --> E
    K -- No --> L([run.finish, exit code])
    style A fill:#dbeafe
    style L fill:#dcfce7
```

## Per-word steps (2–7)

```mermaid
flowchart TD
    A([Entry]) --> B[Strip possessive 's]
    B --> C{In manual overrides?}
    C -- Yes --> C1([status=manual])
    C -- No --> D{Section confirmed?}
    D -- Yes --> D1([status=confirmed])
    D -- No --> E[Sources propose<br/>Resolver merges]
    E --> F{LLM source on and<br/>confidence in run_on?}
    F -- No --> J
    F -- Yes --> G[LlmSource.suggest]
    G --> H{Answer}
    H -- english/other --> H1([status=skipped<br/>keep original])
    H -- IAST --> I[Add 'llm' candidate, medium]
    H -- none / failed --> J
    I --> J[best + settled_confidence]
    J --> K{Picker on, confidence in run_on,<br/>2+ different respellings?}
    K -- No --> Z([status=generated])
    K -- Yes --> L[LlmPicker.pick<br/>rule-only hidden, learned hidden]
    L --> M{Valid pick?}
    M -- Yes --> N[chosen = pick<br/>confidence = its own]
    M -- No --> Z
    N --> Z
```

## Confidence and agreement

```mermaid
flowchart TD
    A([Proposal]) --> B{IAST?}
    B -- Yes --> C{Same IAST already a candidate?}
    B -- No --> D{Same letters or<br/>sounds alike?}
    C -- Yes --> E[agree]
    D -- Yes --> E
    C -- No --> F[New candidate<br/>with IPA + respelling]
    D -- No --> G[New respelling-only candidate]
    E --> H{2+ independent sources?<br/>excluding rule, learned}
    H -- Yes --> I([high])
    H -- No --> J([max of both confidences])
```

## Output decision per word

```mermaid
flowchart TD
    A([Finished word]) --> B{status}
    B -- manual --> W([new value in pronunciations.json])
    B -- confirmed / skipped --> K([original value])
    B -- generated --> C{confidence ≥ overwrite_min?}
    C -- Yes --> W
    C -- No --> K
    B -- generated --> R{confidence in review_confidences?}
    R -- Yes --> RV([listed in review.json])
```

## Error handling and recovery

```mermaid
flowchart TD
    A([LLM step needed]) --> B{Client created?}
    B -- No: LlmUnavailable --> C[Warn once<br/>skip LLM steps for run]
    B -- Yes --> D[ask_json]
    D --> E{LlmError?}
    E -- Yes --> F[Warn, skip this word's answer]
    E -- No --> G[Use answer, cache it]
    H([Uncaught exception]) --> I[run.command event<br/>stack trace] --> J([exit 2])
    H2([Ctrl+C]) --> I2[run.interrupted event] --> J2([exit 130])
    K([Restart]) --> L[Cached answers reused] --> M([Continue])
```
