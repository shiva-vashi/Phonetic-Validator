# Phonetic Validator — Pipeline

The pipeline reads a `pronunciations.json` (`input_file` in `config.json`, default `wordFiles/pronunciations.json`) (word → respelling, e.g. `"Bhairava": "By-ra-vaa"`),
asks several sources how each word is spelled in Sanskrit (IAST), turns every answer into a respelling the
TTS voice reads as written, and writes the best one back in the same format.

It works **word by word**: each word goes through every step below before the next one starts. The output
files are rewritten at most every `pipeline.write_interval_seconds` (and after the last word); they hold only
finished words (with the notes and section headers before them) and grow as the run goes. Stopping and restarting loses nothing: finished words come back from
the LLM caches in seconds and the run carries on.

```
 input pronunciations.json
          │      ┌──────────────── for each word ────────────────┐
   ┌──────▼──────┐   in data/manual_overrides.json ──► keep, skip to 8
   │ 2. manual   │
   └──────┬──────┘
   ┌──────▼──────┐   section in data/confirmed_sections.json ──► keep, skip to 8
   │ 3. confirmed│
   └──────┬──────┘
   ┌──────▼──────────────────────────────────────────────────────┐
   │ 4. sources (config order)                                   │
   │    known → learned → MW → Apte → rules → sources/ → input   │
   └──────┬──────────────────────────────────────────────────────┘
   ┌──────▼──────┐   ──► output/llm_sources.json (saved after each call)
   │ 5. LLM      │
   │    source   │
   └──────┬──────┘
   ┌──────▼──────┐   IAST → IPA + respelling; agreement raises confidence
   │ 6. score    │
   └──────┬──────┘
   ┌──────▼──────┐   words with 2+ candidates
   │ 7. LLM      │   ──► output/llm_picks.json (saved after each call)
   │    picker   │
   └──────┬──────┘
   ┌──────▼──────┐   ──► output/pronunciations.json, .validated, .meta, .review
   │ 8. write    │   ──► data/learned_iast.json (if the word finished at high confidence)
   └─────────────┘
```

## Steps

| # | Step | What happens | Controlled by |
|---|------|--------------|---------------|
| 1 | Read input | Load the file. Keys starting with `_` (notes, `_section_…` headers) are copied unchanged. | command line |
| 2 | Manual overrides | Word is in `data/manual_overrides.json` → use that value. | `data/manual_overrides.json` |
| 3 | Confirmed sections | Word sits under a section listed in `data/confirmed_sections.json` → keep the original. | `data/confirmed_sections.json` |
| 4 | Sources | Each enabled source in `resolver.sources` proposes IAST spellings (details below). | `resolver.sources` |
| 5 | LLM source | If the word's confidence after step 4 is in the LLM source's `run_on`, the local LLM (prompt: `data/prompts/llm_source.txt`) first says the word's origin, then gives the IAST. If the origin is `english` or `other`, the word is **skipped**: it keeps its input value, isn't learned, and its meta records `origin` and the LLM's reason. This holds even when a dictionary matches, since many English names are also Sanskrit headwords (Samantha, Sahara); the prompt keeps Sanskrit loanwords and Indian names (Mantra, Shaivism, Mumbai) out of `english`. Any other origin (`sanskrit`, `indic`, `hindi`…) counts as Indian. The answer is cleaned up (`data/iast_cleanup.json`); if it still isn't valid IAST the model is asked once more, and an answer rejected twice is cached as rejected and not asked again (until `iast_cleanup.json`'s `version` goes up). A valid answer joins the candidates at `medium`. | `resolver.sources[llm]`, `data/iast_cleanup.json` |
| 6 | Score | Each candidate gets IPA (`phonetics/ipa.py`) and a respelling (`phonetics/respell.py`). The best candidate is the most confident, then the one most sources agree on. | `data/respelling_mapping.json`, `data/ipa_mapping.json` |
| 7 | LLM picker | If the word's confidence is in `llm_picker.run_on` and its candidates differ in respelling, the LLM sees the candidates (respelling, IAST, IPA, agreeing sources, except `learned`, which is this tool's own earlier answer) and picks one. A candidate only the `rule` guess gave isn't offered while any other candidate exists: the model tends to take the first one shown, and the rule guess is only a fallback (prompt: `data/prompts/llm_picker.txt`). The word then has the chosen candidate's own confidence: the picker chooses but adds no evidence, so a picked rule guess stays `low`. | `llm_picker`, `data/prompts/` |
| 8 | Write | A word that finished at `learning.min_confidence` or above (and has an IAST) is added to the learned list. The output files and `data/learned_iast.json` are rewritten at most every `pipeline.write_interval_seconds`, and after the last word. | `output_dir`, `pipeline`, `learning` |

## Sources

| Source | Type | Internal / external | What it gives | Confidence |
|--------|------|---------------------|---------------|------------|
| `known` | known | internal | Hand-checked IAST from `data/known_iast.json` | high |
| `learned` | learned | internal | What earlier runs settled, from `data/learned_iast.json` | its `confidence` (default medium) |
| `mw` | dictionary | external (offline index) | Monier-Williams headwords matching the spelling | high if 1 match, medium if several |
| `apte` | dictionary | external (offline index) | Apte Practical Sanskrit-English headwords | high if 1 match, medium if several |
| `llm` | llm | external (local Ollama) | The model's IAST for the word, using its section as context | medium |
| `rule` | rule | internal | Letter-by-letter guess from `data/romanization_rules.json` | low |
| `folder` | folder | internal | Every `*.json` in `data/sources/` (word → value, `_` keys ignored). **Each file is its own source**, named after the file (`b_list.json` → `b_list`), so two files agreeing counts as agreement. A file without the word is skipped. Values with IAST letters (ā, ś, ṇ…) are used as IAST; anything else as a respelling, matched by sound like `input`. A file identical to the input file, or that isn't valid JSON, is skipped with a warning. Drop a file in to add a source; list a file name in `exclude` to turn it off. | its `confidence` (default medium) |
| `input` | input | internal | The word's current respelling in the input file (e.g. `By-ra-vaa`). If another candidate sounds the same (case, hyphens, `uh`/`a`/`aa`/`u` ignored), it joins that one as an agreeing source; otherwise it is its own candidate with no IAST, which the LLM picker can choose to keep the current value. Never saved to the learned list (no IAST). | its `confidence` (default medium) |

Matching details:

- **English endings.** `Puranas`, `Vedantic`: if the whole word isn't found, the endings in
  `resolver.english_stem_suffixes` are removed, the stem is looked up, and the ending is added back (`purāṇas`).
- **Multi-word names.** `Kala Bhairava` keeps its space even when a source joins it (`kāla bhairava`), and
  dictionaries look up each word separately when the phrase isn't a headword.

## Confidence

| Situation | Confidence |
|-----------|------------|
| From the known list | high |
| Two or more sources give the same IAST (`rule` and `learned` don't count, since they repeat other sources) | high |
| A dictionary has exactly one match | high |
| A dictionary has several matches, or only the LLM source or the learned list answered | medium |
| Only the rules guessed | low |
| The best candidate is tied with another equally strong one that reads differently (e.g. both dictionaries list `pūraṇa` and `purāṇa`) | medium (a real tie, so the LLM steps decide) |
| The LLM picker chose | the chosen candidate's own confidence |
| The LLM source said English/other | none: status `skipped` |

## Learned list

`data/learned_iast.json` collects every word a run settled at `learning.min_confidence` (default `high`),
saved right after the word finishes, with its IAST, respelling, agreeing sources, whether the LLM picked it,
and the date. It is written together with the output files (at most every `pipeline.write_interval_seconds`).
Words whose chosen candidate has no IAST (the `input` value kept by the picker) are never learned. The next run
reads it back as the `learned` source.

It is kept apart from `data/known_iast.json` on purpose: `known` is what **you** checked and always wins;
`learned` is what the machine decided, counts only as `medium`, and never counts as agreement. Open it, delete
or fix anything wrong, and move entries you've verified into `known_iast.json`.

## Output files

| File | Contents |
|------|----------|
| `output/pronunciations.json` | **Destination file.** Same format as the input. Manual and `high` words get the new respelling; the rest keep their original value. |
| `output/pronunciations.validated.json` | Every finished word with its new respelling, whatever the confidence. |
| `output/pronunciations.meta.json` | Per word: status, chosen respelling / IAST / IPA, agreeing sources, confidence, LLM reason, all candidates. |
| `output/pronunciations.review.json` | Generated words still `low` / `medium` (per `pipeline.review_confidences`), with every candidate and its sources. Manual and confirmed words never appear. Deleted when nothing needs review. |
| `output/llm_sources.json` | Cache of the LLM source's answers. Delete a word to ask again. |
| `output/llm_picks.json` | Cache of the LLM picker's choices. Delete a word to ask again. A pick is reused only while its IAST is still a candidate. |
| `data/learned_iast.json` | The learned list (see above). |

## config.json

```json
{
  "llm":        {"provider": "ollama", "model": "qwen3:14b", "timeout_seconds": 600, "think": false,
                 "temperature": 0, "seed": 42},
  "llm_picker": {"enabled": true, "run_on": ["low", "medium", "high"], "think": false},
  "pipeline":   {"overwrite_min_confidence": "high", "review_confidences": ["low", "medium"],
                 "write_interval_seconds": 2},
  "learning":   {"enabled": true, "file": "learned_iast.json", "min_confidence": "high"},
  "resolver": {
    "english_stem_suffixes": ["s", "es", "ic"],
    "sources": [
      {"name": "known",   "type": "known",      "enabled": true},
      {"name": "learned", "type": "learned",    "enabled": true, "confidence": "medium"},
      {"name": "mw",      "type": "dictionary", "enabled": true, "url": ".../mw/mw.txt"},
      {"name": "apte",    "type": "dictionary", "enabled": true, "url": ".../ap90/ap90.txt"},
      {"name": "llm",     "type": "llm",        "enabled": true, "run_on": ["low", "medium", "high"],
       "think": false},
      {"name": "rule",    "type": "rule",       "enabled": true},
      {"name": "folder",  "type": "folder",     "enabled": true, "path": "data/sources",
       "confidence": "medium", "exclude": ["pronunciations.run1.json"]},
      {"name": "input",   "type": "input",      "enabled": true, "confidence": "medium"}
    ]
  }
}
```

- **Turn a source off:** set its `"enabled": false`.
- **Order:** sources run in list order; on an exact tie the earlier source's candidate wins.
- **Unknown type:** a `type` that isn't one of the types above stops the run with an error naming it.
- **New source type (code):** write a module in `sources/` with a class that takes `(source config, config)` and has `name`
  and `propose(key, original)`, returning `Proposal`s (an IAST form, or a respelling with `is_iast=False`), and
  register it in `sources/registry.py`. Merging, agreement and confidence stay in `ops/resolver.py` and
  `core/candidates.py`.
- **Add a dictionary:** add another `"type": "dictionary"` entry with a Cologne `url`
  (`https://raw.githubusercontent.com/sanskrit-lexicon/csl-orig/master/v02/<code>/<code>.txt`), then run
  `python main.py --build-dicts`.
- **LLM steps on fewer words:** narrow `run_on` (e.g. `["low", "medium"]` skips words the dictionaries already
  agree on, which is much faster). A different model for the source step only: add `"model": "<name>"` to the
  `llm` source entry. Turn the picker off with `llm_picker.enabled: false`.
- **Skip both LLM steps for one run:** `python main.py <file> --no-llm`.
- **Stop learning:** `learning.enabled: false`. Stop *using* what was learned: disable the `learned` source.

## Timing

| Part | Time |
|------|------|
| One LLM call, `llm.think: false` (default) | about 1–2 s |
| One LLM call, `llm.think: true` (qwen3 reasons first) | about 10–25 s |
| Everything else, all 1,247 words | under 1 s |

A new word needs up to two LLM calls (source and picker). Neither step re-asks a cached word, so re-runs are
fast. Output files are rewritten at most every `pipeline.write_interval_seconds` (and after the last word), so
they lag the log by a couple of seconds at most; LLM answers are saved right after each call regardless.
The log prints one `item.result` line per word, ending in `[i/total] word -> respelling (confidence)`. Logs and
the events shipped to Kibana: [LOGGING.md](LOGGING.md).

`think: false` was picked after a small check (3 words) where its answers were as good or better and ~14x
faster. Set it to `true` to compare; answers cached with one setting are not re-asked with the other.

**Thinking per step:** `llm.think` is the default for both LLM steps. Override it for one step with `"think"`
on the `llm` source entry (the LLM source) or in `llm_picker` (the picker), e.g. thinking on for the picker only.
Leave a step's `think` out to use `llm.think`. If `llm.think` itself is left out of `config.json`, the code
default is `true`; likewise a missing `run_on` defaults to `["low", "medium"]` for both LLM steps, not the
`["low", "medium", "high"]` shown above.

## Code layout

Layers, interfaces and data flow are in [ARCHITECTURE.md](ARCHITECTURE.md). Folders follow the Youtube Automation project: each one holds one kind of code.

```
src/phonetic_validator/
├── cli.py            command line
├── bootstrap.py      builds everything from config.json; the only place that picks concrete classes
├── config.py         config.json and config.local.json
├── core/             interfaces, types and rules used across the project
│   ├── protocols.py      interfaces: Source, HeadwordSource, LanguageModel
│   ├── events.py         LogEvent / LogContext, the ECS log events (copied from YouTube Automation)
│   ├── candidates.py     Candidate, agreement, confidence, ranking, sound-alike matching
│   └── exceptions.py     LlmUnavailable, LlmError
├── ops/              the pipeline
│   ├── pipeline.py       reads the input, runs each word, saves as it goes
│   ├── steps.py          steps 2–7 for one word (WordSteps), and Entry, a word's state
│   ├── resolver.py       merges the sources' answers into candidates; English endings
│   ├── picker.py         step 7, the LLM picker
│   ├── outputs.py        step 8, the output files
│   ├── learning.py       the learned list
│   └── run_log.py        log files, run.start / run.finish, exit codes
├── sources/          one module per source type (step 4), plus the LLM source (step 5)
│   ├── registry.py       which class handles each `type` in config.json
│   ├── base.py           helpers shared by the sources
│   ├── input.py, known.py, learned.py, dictionary.py, folder.py, rule.py
│   └── llm.py            the LLM source and its IAST cleanup
├── phonetics/        IAST conversions; tables read from data/ on first use
│   ├── ipa.py            IAST → IPA
│   ├── respell.py        IAST → English respelling
│   └── slp1.py           SLP1 ↔ IAST (the Cologne dictionaries' encoding)
├── services/         outside systems
│   └── ollama_client.py  Ollama
└── utilities/
    └── files.py          JSON reading and atomic writing, the LLM cache files
```
