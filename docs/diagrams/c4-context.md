---
title: C4 Level 1 - System Context
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Diagrams › C4 Context

# C4 Level 1: System Context

```mermaid
C4Context
    title System Context - Phonetic Validator

    Person(owner, "Channel owner", "Runs validations, reviews doubtful words")
    System_Ext(yta, "YouTube Automation", "Kokoro TTS voiceovers")
    System(pv, "Phonetic Validator", "Sanskrit word → IAST → TTS respelling")
    System_Ext(ollama, "Ollama", "Local LLM (qwen3:14b)")
    System_Ext(cologne, "Cologne Sanskrit Lexicon", "MW and Apte raw files")
    System_Ext(elastic, "Elasticsearch / Kibana", "Logs via Filebeat")

    Rel(owner, pv, "Runs CLI, edits data")
    Rel(yta, pv, "lookup(); copies pronunciations.json")
    Rel(pv, ollama, "IAST + picks", "HTTP")
    Rel(pv, cologne, "Download once", "HTTPS")
    Rel(pv, elastic, "ECS events", "JSONL")
```

Described in [architecture/03-context.md](../architecture/03-context.md).
