---
title: Data Models
type: reference
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Reference › Data Models

# Data Models

## In-memory model

```mermaid
classDiagram
    class Entry {
        +str word
        +str original
        +str section
        +str status
        +list~Candidate~ candidates
        +Candidate chosen
        +str confidence
        +str picked_by
        +str llm_reason
        +str origin
        +str manual_value
        +str possessive
        +value() str
    }
    class Candidate {
        +str iast
        +str ipa
        +str respelling
        +list~str~ sources
        +str confidence
    }
    class Proposal {
        +str value
        +str source
        +str confidence
        +bool is_iast
    }
    class PipelineResult {
        +dict entries
        +dict meta
        +dict review
        +dict stats
    }
    Entry "1" o-- "*" Candidate : candidates
    Entry --> Candidate : chosen
    Proposal ..> Candidate : merged by Resolver
    PipelineResult ..> Entry : collect()
```

### `Entry` (`ops/steps.py`)

| Field | Values |
|---|---|
| `status` | `pending` (not reached), `manual`, `confirmed`, `generated`, `skipped` |
| `value` | `manual_value` if manual; `chosen.respelling + possessive` if generated; else `original` |
| `possessive` | `'s` taken off before lookup and put back (`Shiva's` → `Shih-vuh's`) |

### `Candidate` (`core/candidates.py`)

`iast` and `ipa` are `""` for respelling-only candidates (from `input` / `folder`). Ranking:
confidence, then number of sources, then earliest source order.

## Data flow

```mermaid
flowchart LR
    IN[(input<br/>pronunciations.json)] --> E[Entry]
    D[(data/*.json<br/>dictionaries)] --> PR[Proposal]
    PR --> C[Candidate]
    LLM[(llm caches)] --> C
    C --> E
    E --> LR[(learned_iast.json)]
    E --> R[PipelineResult]
    R --> O1[(pronunciations.json)]
    R --> O2[(.validated.json)]
    R --> O3[(.meta.json)]
    R --> O4[(.review.json)]
```

## File formats

Keys starting with `_` are notes or section headers and are ignored (or copied unchanged in outputs).

### Input `pronunciations.json`

```json
{
  "_note": "Respellings read by Kokoro.",
  "_section_deities": "",
  "Bhairava": "By-ra-vaa",
  "Rudra": "Roo-druh"
}
```

A `_section_*` key starts a section; following words belong to it.

### `output/pronunciations.json`

Same shape as the input. A word takes the new value only if `manual` or at `overwrite_min_confidence`.

### `output/pronunciations.validated.json`

Same shape; every finished word with its new value, plus `_note`.

### `output/pronunciations.meta.json`

```json
{
  "Bhairava": {
    "status": "generated",
    "respelling": "By-ruh-vuh",
    "iast": "bhairava",
    "ipa": "ˈbaɪɹəvə",
    "sources": ["mw", "apte", "rule"],
    "confidence": "high",
    "picked_by": "llm",
    "llm_reason": "…",
    "original": "By-ra-vaa",
    "all_candidates": [
      {"respelling": "By-ruh-vuh", "iast": "bhairava", "ipa": "ˈbaɪɹəvə", "sources": ["mw", "apte", "rule"], "confidence": "high"}
    ]
  },
  "Samantha": {"status": "skipped", "origin": "english", "llm_reason": "…"}
}
```

`picked_by`/`llm_reason` appear when the picker chose; `origin` when skipped; `original` when the value changed;
`all_candidates` when there is more than one.

### `output/pronunciations.review.json`

```json
{
  "Kala": {
    "reason": "ambiguous",
    "generated": "Kaa-luh",
    "original": "Kaa-la",
    "iast": "kāla",
    "confidence": "medium",
    "candidates": ["Kaa-luh (mw,llm)", "Kuh-laa (mw)"]
  }
}
```

`reason`: `ambiguous` (several candidates) or `single_guess`. Deleted when empty.

### `output/llm_sources.json`

| Entry shape | Meaning |
|---|---|
| `{"iast", "origin", "reason"}` | Valid answer |
| `{"iast": "", "origin": "english", "prompt": "<hash>", "reason"}` | Skip verdict, valid for that prompt only |
| `{"iast": "", "rejected": "<raw>", "version": 2}` | Rejected twice under that cleanup version |
| `{"iast", "reason"}` without `origin` | From an older prompt; re-asked |

### `output/llm_picks.json`

```json
{ "Aarti": {"pick": 0, "respelling": "Aar-tee", "iast": "ārti", "reason": "…"} }
```

Reused only while its IAST (or respelling) is still a candidate.

### `data/learned_iast.json`

```json
{ "abhasa": {"iast": "ābhāsa", "respelling": "Aa-baa-suh", "sources": ["mw", "input"], "picked_by": "", "learned_on": "2026-12-03"} }
```

Keys are lowercase.

### Hand-edited data

| File | Shape |
|---|---|
| `data/known_iast.json` | `{"<lowercase word>": "<iast>"}` |
| `data/manual_overrides.json` | `{"<Word>": "<respelling>"}` (exact key match) |
| `data/confirmed_sections.json` | `{"sections": ["_section_schools", …]}` |
| `data/sources/*.json` | `{"<word>": "<iast or respelling>"}` |
| `data/romanization_rules.json` | `{"rules": [["shri", "śrī"], …]}`, longest first |
| `data/respelling_mapping.json` | `vowels`, `closed_vowels`, `open_vowels`, consonants, `english_endings`, `sound_alike` |
| `data/ipa_mapping.json` | `vowels`, `consonants` (IAST → IPA) |
| `data/slp1_mapping.json` | SLP1 → IAST |
| `data/iast_cleanup.json` | `version`, `sequences`, `characters` (LLM answer repairs) |

### Dictionary index `data/<name>_index.json`

```json
{ "bhairava": ["bhairava"], "kala": ["kala", "kalā", "kāla", "kālā"] }
```

Key: lowercase IAST with diacritics stripped. One match → `high`; several → `medium`.
