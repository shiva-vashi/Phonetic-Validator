# Phonetic Validator — Pipeline

The pipeline reads the channel's `pronunciations.json` (word → respelling, e.g. `"Bhairava": "By-ra-vaa"`),
asks several sources how each word is spelled in Sanskrit (IAST), turns every answer into a respelling the
TTS voice reads as written, and writes the best one back in the same format.

```
 input pronunciations.json
          │
   ┌──────▼──────┐   in data/manual_overrides.json ──► keep, stop
   │ 2. manual   │
   └──────┬──────┘
   ┌──────▼──────┐   section in data/confirmed_sections.json ──► keep, stop
   │ 3. confirmed│
   └──────┬──────┘
   ┌──────▼─────────────────────────────────────────────┐
   │ 4. sources (config order)                          │
   │    known list → Monier-Williams → Apte → rules     │
   └──────┬─────────────────────────────────────────────┘
   ┌──────▼──────┐   only if the sources didn't settle the word
   │ 5. LLM      │   ──► output/llm_sources.json (saved after each call)
   │    source   │
   └──────┬──────┘
   ┌──────▼──────┐   IAST → IPA + respelling; agreement raises confidence
   │ 6. score    │
   └──────┬──────┘
   ┌──────▼──────┐   only uncertain words with 2+ candidates
   │ 7. LLM      │   ──► output/llm_picks.json (saved after each call)
   │    picker   │
   └──────┬──────┘
   ┌──────▼──────┐
   │ 8. write    │   ──► output/pronunciations.json, .validated, .meta, .review
   └─────────────┘
```

## Steps

| # | Step | What happens | Controlled by |
|---|------|--------------|---------------|
| 1 | Read input | Load the file. Keys starting with `_` (notes, `_section_…` headers) are copied unchanged. | command line |
| 2 | Manual overrides | Word is in `data/manual_overrides.json` → use that value, stop. | `data/manual_overrides.json` |
| 3 | Confirmed sections | Word sits under a section listed in `data/confirmed_sections.json` → keep the original, stop. | `data/confirmed_sections.json` |
| 4 | Sources | Each enabled source in `resolver.sources` proposes IAST spellings (details below). | `resolver.sources` |
| 5 | LLM source | For words whose confidence after step 4 is in the LLM source's `run_on`, the local LLM is asked for the IAST. Its answer joins the candidates. | `resolver.sources[llm]` |
| 6 | Score | Each candidate gets IPA (`ipa.py`) and a respelling (`respell.py`). The best candidate is the most confident, then the one most sources agree on. | `data/respelling_mapping.json`, `data/ipa_mapping.json` |
| 7 | LLM picker | For words still at a confidence in `llm_picker.run_on` with 2+ candidates, the LLM sees every candidate (respelling, IAST, IPA, agreeing sources) and picks one. The word becomes `high`. | `llm_picker` |
| 8 | Write outputs | See [Output files](#output-files). | `output_dir`, `pipeline` |

## Sources

| Source | Type | Internal / external | What it gives | Confidence |
|--------|------|---------------------|---------------|------------|
| `known` | known | internal | Hand-checked IAST from `data/known_iast.json` | high |
| `mw` | dictionary | external (offline index) | Monier-Williams headwords matching the spelling | high if 1 match, medium if several |
| `apte` | dictionary | external (offline index) | Apte Practical Sanskrit-English headwords | high if 1 match, medium if several |
| `llm` | llm | external (local Ollama) | The model's IAST for the word, using its section as context | medium |
| `rule` | rule | internal | Letter-by-letter guess from `data/romanization_rules.json` | low |

Matching details:

- **English endings.** `Puranas`, `Vedantic`: if the whole word isn't found, the endings in
  `resolver.english_stem_suffixes` are removed, the stem is looked up, and the ending is added back (`purāṇas`).
- **Multi-word names.** `Kala Bhairava` keeps its space even when a source joins it (`kāla bhairava`), and
  dictionaries look up each word separately when the phrase isn't a headword.

## Confidence

| Situation | Confidence |
|-----------|------------|
| From the known list | high |
| Two or more sources (not counting `rule`) give the same IAST | high |
| A dictionary has exactly one match | high |
| A dictionary has several matches, or only the LLM source answered | medium |
| Only the rules guessed | low |
| The best candidate is tied with another equally strong one (e.g. both dictionaries list `pūraṇa` and `purāṇa`) | medium (a real tie, so the LLM steps decide) |
| The LLM picker chose | high |

## Output files

| File | Contents |
|------|----------|
| `output/pronunciations.json` | **Destination file.** Same format as the input. Manual and `high` words get the new respelling; the rest keep their original value. |
| `output/pronunciations.validated.json` | Every word with its new respelling, whatever the confidence. |
| `output/pronunciations.meta.json` | Per word: status, chosen respelling / IAST / IPA, agreeing sources, confidence, LLM reason, all candidates. |
| `output/pronunciations.review.json` | Words still `low` / `medium` (per `pipeline.review_confidences`), with every candidate and its sources. |
| `output/llm_sources.json` | Cache of the LLM source's answers. Delete a word to ask again. |
| `output/llm_picks.json` | Cache of the LLM picker's choices. Delete a word to ask again. A pick is reused only while its IAST is still a candidate. |

## config.json

```json
{
  "llm":        {"provider": "ollama", "model": "qwen3:14b", "timeout_seconds": 600},
  "llm_picker": {"enabled": true, "run_on": ["low", "medium"]},
  "pipeline":   {"overwrite_min_confidence": "high", "review_confidences": ["low", "medium"]},
  "resolver": {
    "english_stem_suffixes": ["s", "es", "ic"],
    "sources": [
      {"name": "known", "type": "known",      "enabled": true},
      {"name": "mw",    "type": "dictionary", "enabled": true, "url": ".../mw/mw.txt"},
      {"name": "apte",  "type": "dictionary", "enabled": true, "url": ".../ap90/ap90.txt"},
      {"name": "llm",   "type": "llm",        "enabled": true, "run_on": ["low", "medium"]},
      {"name": "rule",  "type": "rule",       "enabled": true}
    ]
  }
}
```

- **Turn a source off:** set its `"enabled": false`.
- **Order:** sources run in list order; on an exact tie the earlier source's candidate wins.
- **Add a dictionary:** add another `"type": "dictionary"` entry with a Cologne `url`
  (`https://raw.githubusercontent.com/sanskrit-lexicon/csl-orig/master/v02/<code>/<code>.txt`), then run
  `python main.py --build-dicts`.
- **LLM source on every word:** set its `run_on` to `["low", "medium", "high"]`. A different model for this
  step only: add `"model": "<name>"` to the `llm` source entry.
- **LLM picker on more words:** widen `llm_picker.run_on`; turn it off with `"enabled": false`.
- **Skip both LLM steps for one run:** `python main.py <file> --no-llm`.

## Timing

qwen3:14b takes about 25 s per LLM call. Each LLM step only asks about uncertain words and never re-asks a
cached word, so the first full run is the slow one; later runs reuse `llm_sources.json` and `llm_picks.json`.
