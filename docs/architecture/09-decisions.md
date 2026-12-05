---
title: Architecture Decisions
section: arc42-09
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 09 Decisions

# 9. Architecture Decisions

| ADR | Title | Status |
|---|---|---|
| 001 | Plain Python with no runtime dependencies | Accepted |
| 002 | IAST as the intermediate form | Accepted |
| 003 | Respellings instead of IPA as output | Accepted (supersedes the IPA plan in [design notes](../history/design-notes.md)) |
| 004 | Offline Cologne dictionaries | Accepted |
| 005 | Local Ollama LLM with deterministic settings | Accepted |
| 006 | Two LLM roles: source and picker | Accepted |
| 007 | Learned list separate from the known list | Accepted |
| 008 | JSON files with atomic writes | Accepted |
| 009 | Pluggable sources through a registry | Accepted |
| 010 | Overwrite only at high confidence | Accepted |
| 011 | Skip words the LLM calls English or other | Accepted |
| 012 | Shared ECS event schema with YouTube Automation | Accepted |

---

## ADR-001: Plain Python with no runtime dependencies

- **Status:** Accepted
- **Context:** The tool runs by hand on one machine and is installed into other apps.
- **Decision:** Standard library only. Import `ollama` lazily; treat it as optional.
- **Consequences:** Trivial install. Without `ollama`, LLM steps are skipped with a warning. `ollama` is not
  declared in `pyproject.toml`, so you install it yourself.

## ADR-002: IAST as the intermediate form

- **Status:** Accepted
- **Context:** Keys are loose romanizations; vowel length and retroflexes are lost.
- **Decision:** Resolve every word to IAST, then derive IPA and respellings by rule tables.
- **Consequences:** Sources compare on one exact form, so agreement is meaningful. Respelling style is tuned in
  one table. Respellings from `input` and `folder` lack IAST and need sound-alike matching.

## ADR-003: Respellings instead of IPA as output

- **Status:** Accepted. Supersedes the plan in [design notes](../history/design-notes.md) to emit `/IPA/` values.
- **Context:** The design notes found Kokoro accepts `/IPA/` values. The implemented pipeline writes English
  respellings (`By-ruh-vuh`) and keeps IPA in `.meta.json`.
- **Decision:** Output respellings in the existing file format.
- **Consequences:** Drop-in compatible with the current channel file. IPA is still computed for review and for
  the LLM picker. `pyproject.toml`'s description still says "as IPA" (see [11 Risks](11-risks.md)).

## ADR-004: Offline Cologne dictionaries

- **Status:** Accepted
- **Context:** An authoritative IAST source is needed; online lookups are slow and flaky.
- **Decision:** Download Monier-Williams and Apte once; index headwords by diacritic-stripped key.
- **Consequences:** Fast offline lookups. ~60 MB of gitignored data. Many English names are also headwords
  (Samantha, Sahara), so a dictionary hit alone does not prove a word is Sanskrit (see ADR-011).

## ADR-005: Local Ollama LLM with deterministic settings

- **Status:** Accepted
- **Context:** Proper names and rare words are missing from dictionaries. Cloud APIs add cost and keys.
- **Decision:** Ollama, `qwen3:14b`, temperature 0, seed 42, `think: false` by default.
- **Consequences:** Free and private. Repeatable answers. `think: false` was ~14× faster and as good on a small
  check. Quality depends on the local model.

## ADR-006: Two LLM roles: source and picker

- **Status:** Accepted
- **Context:** The LLM is useful both to propose a spelling and to choose between conflicting ones.
- **Decision:** Step 5 (source) adds one `medium` candidate. Step 7 (picker) chooses among candidates but keeps
  the chosen candidate's own confidence. The picker never sees the `learned` source, and rule-only candidates
  are hidden when anything else exists.
- **Consequences:** The LLM cannot vouch for itself. A picked rule guess stays `low` and goes to review.

## ADR-007: Learned list separate from the known list

- **Status:** Accepted
- **Context:** Results from earlier runs speed up later runs but may be wrong.
- **Decision:** `data/learned_iast.json` holds machine results at `high`; read back as `medium`; never counts as
  agreement. `known_iast.json` is human-checked and always `high`.
- **Consequences:** One wrong answer cannot reinforce itself. You promote verified entries by hand.

## ADR-008: JSON files with atomic writes

- **Status:** Accepted
- **Decision:** All state is JSON, written atomically through `utilities/files.write_json`.
- **Consequences:** Human-editable and diffable; safe to stop at any time; no database to manage.

## ADR-009: Pluggable sources through a registry

- **Status:** Accepted
- **Decision:** Each source `type` maps to a class in `sources/registry.py`. Sources only propose; the resolver
  merges.
- **Consequences:** A new source is one module and one `register()` line. Confidence logic stays in one place.

## ADR-010: Overwrite only at high confidence

- **Status:** Accepted
- **Decision:** `output/pronunciations.json` takes a new value only when `manual` or at
  `overwrite_min_confidence` (`high`). Everything is still in `.validated.json`.
- **Consequences:** The drop-in file is conservative. Doubtful words keep the hand-written value.

## ADR-011: Skip words the LLM calls English or other

- **Status:** Accepted
- **Decision:** When the LLM source classifies a word as `english` or `other`, it is `skipped` and keeps its
  input value, even if a dictionary matches. The verdict is tied to the prompt's hash and re-asked after a
  prompt change.
- **Consequences:** English names are not "Sanskritized". A wrong verdict is the costly error, so it expires
  with the prompt. The prompt keeps loanwords and Indian names out of `english`.

## ADR-012: Shared ECS event schema with YouTube Automation

- **Status:** Accepted
- **Decision:** Copy `core/events.py`; write the same ECS fields; distinguish by `service.name`.
- **Consequences:** One Kibana data stream for both projects. Changes must be mirrored by hand.
