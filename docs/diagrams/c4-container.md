---
title: C4 Level 2 - Containers
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Diagrams › C4 Container

# C4 Level 2: Containers

```mermaid
C4Container
    title Container Diagram - Phonetic Validator

    Person(owner, "Channel owner")
    System_Ext(yta, "YouTube Automation")

    Container_Boundary(pv, "Phonetic Validator") {
        Container(cli, "CLI", "Python argparse", "main.py / phonetic-validator")
        Container(lib, "Library API", "Python", "lookup()")
        Container(pkg, "Pipeline package", "Python 3.11", "src/phonetic_validator")
        ContainerDb(data, "data/", "JSON, TXT", "Tables, lists, dictionaries, learned list, prompts")
        ContainerDb(out, "output/", "JSON", "Results, LLM caches")
        ContainerDb(logs, "logs/", "Text, JSONL", "Run logs, ECS events")
    }

    System_Ext(ollama, "Ollama")

    Rel(owner, cli, "Runs")
    Rel(yta, lib, "Imports")
    Rel(cli, pkg, "bootstrap.run")
    Rel(lib, pkg, "WordSteps.process")
    Rel(pkg, data, "Reads / writes learned")
    Rel(pkg, out, "Writes")
    Rel(pkg, logs, "Writes")
    Rel(pkg, ollama, "HTTP")
```

Described in [architecture/05-building-blocks.md](../architecture/05-building-blocks.md).
