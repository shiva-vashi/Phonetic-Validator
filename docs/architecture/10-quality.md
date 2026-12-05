---
title: Quality Requirements
section: arc42-10
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 10 Quality

# 10. Quality Requirements

## Quality tree (ISO 25010)

```mermaid
flowchart LR
    Q((Quality))
    Q --> F[Functional suitability]
    F --> F1[Correct IAST for known words]
    F --> F2[Manual words never change]
    Q --> R[Reliability]
    R --> R1[Resume without loss]
    R --> R2[Works without Ollama]
    Q --> M[Maintainability]
    M --> M1[Add a source without touching the resolver]
    M --> M2[Refactor without changing output]
    Q --> P[Performance efficiency]
    P --> P1[Cached run under seconds]
    Q --> U[Usability]
    U --> U1[Short review list]
    Q --> C[Compatibility]
    C --> C1[Drop-in output format]
    C --> C2[Shared log schema]
```

## Quality scenarios

| ID | Attribute | Stimulus | Expected response |
|---|---|---|---|
| QS-1 | Correctness | A word in `manual_overrides.json` | Output equals the override, every run. |
| QS-2 | Correctness | Two independent sources agree on IAST | Confidence `high`; destination file updated. |
| QS-3 | Reliability | Run stopped mid-way, then restarted | No LLM answer is asked twice; output completes. |
| QS-4 | Reliability | Ollama not running | Warning; run finishes with dictionaries and rules. |
| QS-5 | Reproducibility | Same input, same caches | Byte-identical output (golden test). |
| QS-6 | Maintainability | New source type | One module plus one `register()` line. |
| QS-7 | Performance | 1,247 words, all cached / `--no-llm` | Under ~1 s of processing. |
| QS-8 | Usability | Run finishes | Only `low` / `medium` generated words appear in `.review.json`. |

## Testing strategy

| Level | Where | What |
|---|---|---|
| Unit | `test_ipa.py`, `test_respell.py`, `test_files.py`, `test_config.py`, `test_dictionary.py` | Conversions, I/O, config merge, index lookup |
| Component | `test_resolver.py`, `test_sources.py`, `test_llm.py` | Merging, agreement, sources, LLM steps with fake models |
| Integration | `test_pipeline.py`, `test_api.py`, `test_cli.py`, `test_logging.py` | Full pipeline, golden files, CLI, ECS fields |
| Release | `test_release.py` | Version bump script |
| Golden | `tests/fixtures/input.json` → `tests/fixtures/golden/` | Every output file compared exactly |
| Stress (real LLM) | `scripts/stress_lookup.py` with `tests/fixtures/stress_words.json` | Prompt and confidence quality on real words |

Rules: no test calls Ollama; dictionary-dependent tests skip until `--build-dicts` has run.
How-to: [guides/testing.md](../guides/testing.md).

## Performance benchmarks

| Operation | Time |
|---|---|
| One LLM call, `think: false` | ~1–2 s |
| One LLM call, `think: true` | ~10–25 s |
| Everything else, 1,247 words | < 1 s |
| First `lookup()` (loads dictionaries) | ~1–2 s |
| Output rewrite interval | `write_interval_seconds` (2 s) |
