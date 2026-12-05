---
title: Glossary
section: arc42-12
version: 1.0.2
last_updated: 2026-12-05
---

[Docs](../INDEX.md) › Architecture › 12 Glossary

# 12. Glossary

| Term | Definition |
|---|---|
| **Agreement** | Two or more sources giving the same IAST (or a sound-alike respelling). Two independent sources make a candidate `high`. |
| **Anusvāra (ṃ)** | Sanskrit nasal; rendered as the nasal matching the next consonant. |
| **Apte** | V. S. Apte's *Practical Sanskrit-English Dictionary* (Cologne code `ap90`). |
| **Batch** | One pass over the input file in the logs (`app.batch_id`). |
| **Candidate** | One possible pronunciation: IAST, IPA, respelling, agreeing sources and confidence. |
| **Cologne** | The Cologne Digital Sanskrit Lexicon, source of the dictionary files. |
| **Confidence** | `low`, `medium` or `high`; how sure the tool is of a word. |
| **Confirmed section** | A `_section_*` in the input whose words are kept as-is (`data/confirmed_sections.json`). |
| **Destination file** | `output/pronunciations.json`; takes new values only at `high` confidence. |
| **ECS** | Elastic Common Schema; the log event format. |
| **English ending** | A suffix like `s`, `es`, `ic` added to a Sanskrit stem (*Vedas*, *Vedantic*). |
| **Entry** | One word's state as it moves through the pipeline. |
| **Golden files** | Expected outputs in `tests/fixtures/golden/`, compared exactly by the tests. |
| **Headword** | A dictionary's main entry word. |
| **IAST** | International Alphabet of Sanskrit Transliteration (`śiva`, `bhairava`). The pivot form. |
| **Independent source** | Any source except `rule` and `learned`. |
| **IPA** | International Phonetic Alphabet. Computed for each candidate, kept in metadata. |
| **Kokoro** | The text-to-speech engine used by the channel (misaki English G2P). |
| **Known list** | `data/known_iast.json`: hand-checked IAST, always `high`. |
| **Learned list** | `data/learned_iast.json`: machine results from earlier runs, read back as `medium`. |
| **LLM picker** | Step 7: the local model chooses among differing candidates. |
| **LLM source** | Step 5: the local model proposes an IAST form and classifies the word's origin. |
| **Manual override** | A respelling in `data/manual_overrides.json`; never regenerated. |
| **MW** | Monier-Williams *Sanskrit-English Dictionary*. |
| **Origin** | The LLM's classification of a word: `sanskrit`, `indic`, `hindi`, …, or `english` / `other`. |
| **Proposal** | One source's answer: a value, the source name, a confidence, and whether it is IAST. |
| **Respelling** | An English-style spelling the TTS reads as written (`By-ruh-vuh`). |
| **Review file** | `output/pronunciations.review.json`: generated words still `low` or `medium`. |
| **Rule source** | Letter-by-letter IAST guess from `data/romanization_rules.json`; `low`. |
| **Settled confidence** | The best candidate's confidence, lowered to `medium` on a real tie. |
| **SLP1** | ASCII Sanskrit encoding used in the Cologne files. |
| **Skipped** | Status of a word the LLM source called English/other; keeps its input value. |
| **Sound-alike** | Two respellings that normalize to the same sound by `respelling_mapping.json`. |
| **Trace ID** | `trk-<hash>`; stable per word across runs. |
| **Visarga (ḥ)** | Sanskrit final breath; `h`, or dropped at word end. |

## Abbreviations

| Abbreviation | Meaning |
|---|---|
| ADR | Architecture Decision Record |
| CLI | Command-line interface |
| G2P | Grapheme-to-phoneme |
| KQL | Kibana Query Language |
| TTS | Text-to-speech |
