---
title: Introduction and Goals
section: arc42-01
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 01 Introduction

# 1. Introduction and Goals

## Purpose

Phonetic Validator checks and regenerates a list of Sanskrit words and their English respellings, so the
Kokoro text-to-speech voice reads each word correctly.

```json
{ "Bhairava": "By-ruh-vuh", "Rudra": "Roo-druh", "Lalita": "Laa-li-taa" }
```

The input is a `pronunciations.json` file used by the shiva-vashi YouTube voiceover. For each word, the tool
finds the exact Sanskrit spelling in IAST, converts it to IPA and a respelling, scores the answers, and writes
a new file in the same format.

## Business context

The hand-written list holds about 1,250 entries. Its keys are loose romanizations without diacritics, so vowel
length and nasals are lost (*Lalita* is `lalitā`). Each respelling was guessed, so they drift. Manual review of
1,250 entries is slow. This tool automates the guesswork and flags only the doubtful words for review.

## Capabilities

| Capability | Entry point |
|---|---|
| Validate a whole pronunciation file | `python main.py [file]` |
| Inspect one word's candidates | `python main.py --word <word>` |
| Download and index Sanskrit dictionaries | `python main.py --build-dicts` |
| Fill the learned list from a finished run | `python main.py --learn` |
| Look up one word from another Python app | `from phonetic_validator import lookup` |

## Quality goals

| Priority | Quality goal | What it means here |
|---|---|---|
| 1 | **Correctness** | Hand-checked words always win. A new value replaces the original only at `high` confidence. |
| 2 | **Reproducibility** | LLM temperature 0 and a fixed seed; every LLM answer is cached; a golden-file test pins the output. |
| 3 | **Resilience** | A stopped run loses nothing. Writes are atomic. A missing LLM only skips the LLM steps. |
| 4 | **Tunability** | Mappings, rules, prompts and sources live in `data/` and `config.json`, not in code. |
| 5 | **Transparency** | Every word records its sources, candidates and confidence; ECS events go to Kibana. |

## Stakeholders

| Role | Concern |
|---|---|
| Channel owner / voiceover producer | Words sound right in the final video. |
| Reviewer | A short, focused list of doubtful words (`pronunciations.review.json`). |
| Developer | Clear layers, easy to add sources, safe refactors (golden check). |
| Consuming apps (YouTube Automation) | A stable `lookup()` API and a drop-in `pronunciations.json`. |
| Operator | Long runs can be stopped, resumed and monitored in Kibana. |

## Related

- [02 Constraints](02-constraints.md) · [03 Context](03-context.md) · [12 Glossary](12-glossary.md)
