# Phonetic Validator — Complete Documentation

Dec 5, 2026 · @veerendra hari Masina

A standalone tool that validates and regenerates the Sanskrit pronunciation list used by the shiva-vashi YouTube voiceover. It reads a `pronunciations.json` and produces IPA pronunciations for Kokoro TTS.

## Overview

`pronunciations.json` holds \~1,250 hand-written English respellings (e.g. `"Rudra": "Roo-druh"`) for the shiva-vashi YouTube channel's Kokoro TTS voiceover. Problems with hand-written respellings:

- Keys are loose romanizations without diacritics, so vowel length and nasals are lost ("Lalita" is actually *lalitā*)
- The respelling convention can't be applied mechanically — the right answer depends on the word
- Hand review of 1,250+ entries is slow and error-prone

**Key insight:** Kokoro's pronunciation loader accepts IPA between slashes: `"Shiva": "/ʃˈivə/"`. This tool generates **IPA** instead of English respellings, removing all guesswork.

The pipeline for each word:

1. **Resolve** the exact Sanskrit form (IAST) from dictionaries, LLM, or rules
2. **Convert** IAST → IPA deterministically via fixed mapping tables
3. **Map** to Kokoro's phoneme set
4. **Write** the `/…/` value to `validated.json`

**Design principles:**

- **Fully automatic** — the run never stops for a decision; every word gets a value
- **Confidence on every entry** — low-confidence choices go to a review log (optional, non-blocking)
- **Manual entries always win** — words corrected by ear are marked `manual` and never regenerated
- **Independent repo** — no imports from the YouTube Automation repo; only reads and writes JSON
- **Offline and reproducible** — every lookup is cached, so reruns don't go online
- **Version:** 1.0.2 · **License:** MIT · **Python:** ≥3.11 · **Dependencies:** none (Ollama optional)

## Quick Start

### Prerequisites

- Python 3.11+
- Ollama (optional, for LLM-assisted resolution)

### First-Time Setup

**1. Download and index dictionaries** (Monier-Williams \~50 MB, Apte \~10 MB):

```
python main.py --build-dicts
```

**2. Install Ollama and pull the model** (optional):

```
ollama pull qwen3:14b
```

### Run the Validator

Full pipeline (sources + LLM source + LLM picker):

```
python main.py
```

The input defaults to `wordFiles/pronunciations.json` (set via `input_file` in `config.json`). Pass a different file:

```
python main.py "D:\Work\other\pronunciations.json"
```

Skip both LLM steps (fast, dictionaries and rules only):

```
python main.py --no-llm
```

### Typical Workflow

1. `python main.py --build-dicts` (first time only)
2. `python main.py` (or `--no-llm` for a quick run)
3. `python main.py --stats` (see breakdown)
4. Check `output/pronunciations.review.json`
5. Add corrections to `data/known_iast.json` or `data/manual_overrides.json`
6. Re-run (LLM answers are cached, so re-runs are fast)
7. Copy `output/pronunciations.json` to the channel folder

## Commands Reference

| Command | Description |
| --- | --- |
| `python main.py` | Full pipeline: sources, LLM source, LLM picker |
| `python main.py <file>` | Validate a specific pronunciations.json |
| `python main.py --no-llm` | Skip both LLM steps (fast, offline only) |
| `python main.py -v` | Verbose logging (shows each LLM answer) |
| `python main.py -o <dir>` | Custom output directory |
| `python main.py --word <word>` | Show every source's candidates for one word (no LLM) |
| `python main.py --build-dicts` | Download and index dictionaries from config.json |
| `python main.py --stats` | Source and confidence breakdown |
| `python main.py --learn` | Add high-confidence words from meta to learned list |

### Single-Word Lookup

```
python main.py --word bhairava
```

Output:

```
  Word: bhairava
  Candidates (2):
    [0] By-ruh-vaa               IAST=bhairavā  IPA=ˈbaɪɹəvɑː  sources=mw (medium)
    [1] By-ruh-vuh               IAST=bhairava  IPA=ˈbaɪɹəvə  sources=mw,apte,rule (high) <-- best
  Confidence: high
```

### Running in the Background

Start hidden with a log:

```powershell
Start-Process python -ArgumentList '-u','main.py' -RedirectStandardError logs\full_run.log -WindowStyle Hidden
```

Watch progress:

```powershell
Get-Content logs\full_run.log -Tail 5 -Wait
```

Stopping a run loses nothing — a restart reuses every cached LLM answer.

## Pipeline

The pipeline processes **word by word**: each word goes through every step before the next starts. Output files are rewritten at most every `write_interval_seconds` and hold only finished words. Stopping and restarting loses nothing.

### Steps

| Step | What Happens |
| --- | --- |
| **1. Read input** | Load `pronunciations.json`. Keys starting with `_` (notes, `_section_…` headers) are copied unchanged. |
| **2. Manual overrides** | Word in `data/manual_overrides.json` → use that value, skip to step 8. |
| **3. Confirmed sections** | Word under a section in `data/confirmed_sections.json` → keep original, skip to step 8. |
| **4. Sources** | Each enabled source proposes IAST spellings: known → learned → MW → Apte → rules → folder sources → input. |
| **5. LLM source** | If confidence is in `run_on`, the local LLM gives IAST + classifies origin. English/other words are **skipped**. |
| **6. Score** | Each candidate gets IPA + respelling. Best = most confident, then most sources agreeing. |
| **7. LLM picker** | If candidates differ in respelling, the LLM sees all candidates and picks one. |
| **8. Write** | Output files and learned list rewritten. High-confidence words saved to `data/learned_iast.json`. |

### Special Cases

| Case | Example | Handling |
| --- | --- | --- |
| Ambiguous | Kala → *kalā* or *kāla* | LLM picks using section context |
| Not found | Kotwal, Bholenath | Falls back through resolver chain |
| Hindi form | Mahadev, Kedarnath | Tagged `lang: hindi` when not found as Sanskrit |
| Anglicised | Vedas, Upanishads | Stem resolved, English ending added back |
| Phrases | Om Namah Shivaya | Resolved word by word, joined |
| Possessives | Shiva's | Looked up as "Shiva", possessive restored on respelling |

### Timing

| Part | Time |
| --- | --- |
| One LLM call (`think: false`) | \~1–2 seconds |
| One LLM call (`think: true`) | \~10–25 seconds |
| Everything else, all 1,247 words | under 1 second |

A new word needs up to two LLM calls (source + picker). Cached words are instant on re-runs.

## Sources

Each source proposes IAST spellings for a word. The resolver merges proposals into candidates.

| Source | Type | What It Gives | Confidence |
| --- | --- | --- | --- |
| `known` | known | Hand-checked IAST from `data/known_iast.json` | high |
| `learned` | learned | Words earlier runs settled, from `data/learned_iast.json` | medium (configurable) |
| `mw` | dictionary | Monier-Williams headwords matching the spelling | high (1 match) or medium (several) |
| `apte` | dictionary | Apte Practical Sanskrit-English headwords | high (1 match) or medium (several) |
| `llm` | llm | Local Ollama model's IAST for the word | medium |
| `rule` | rule | Letter-by-letter guess from `data/romanization_rules.json` | low |
| `folder` | folder | Every `*.json` in `data/sources/`, each file its own source | medium (configurable) |
| `input` | input | The word's current respelling in the input file | medium (configurable) |

### Source Details

**Known** (`sources/known.py`): Hand-checked IAST forms. Always wins. Add verified words here to lock them in permanently.

**Learned** (`sources/learned.py`): Machine memory from previous runs. Counts as `medium` and never counts as independent agreement. Open `data/learned_iast.json` to fix wrong entries; move verified ones to `known_iast.json`.

**Dictionary** (`sources/dictionary.py`): Cologne Sanskrit dictionaries. Downloaded once with `--build-dicts`. Indexes are stripped-ASCII key → list of IAST headwords. Supports multi-word lookups and English stem stripping.

**LLM** (`sources/llm.py`): Asks Ollama for the IAST spelling. Also classifies origin — English/other words are skipped entirely. Answers cleaned via `data/iast_cleanup.json`. Invalid IAST retried once; rejected answers cached to avoid re-asking.

**Rule** (`sources/rule.py`): Best-effort transliteration using `data/romanization_rules.json`. Last resort, always `low` confidence.

**Folder** (`sources/folder.py`): Drop a JSON file into `data/sources/` to add a source (no code change). Values with IAST diacritics used as IAST; others as respellings matched by sound. Each file is its own source for agreement counting.

**Input** (`sources/input.py`): The word's current value in the input file. If another candidate sounds the same, it joins that candidate as an agreeing source.

### Matching Details

- **English endings:** `Puranas`, `Vedantic` — endings in `resolver.english_stem_suffixes` are stripped, the stem is looked up, and the ending is added back.
- **Multi-word names:** `Kala Bhairava` keeps its space; dictionaries look up each word separately when the phrase isn't a headword.

## Confidence and Scoring

Every candidate carries a confidence level: `low`, `medium`, or `high`.

| Situation | Confidence |
| --- | --- |
| From the known list | high |
| Two+ independent sources give the same IAST (`rule` and `learned` don't count) | high |
| A dictionary has exactly one match | high |
| A dictionary has several matches, or only the LLM/learned answered | medium |
| Only the rules guessed | low |
| Best candidate tied with another that reads differently | medium (LLM decides) |
| LLM picker chose | the chosen candidate's own confidence |
| LLM source said English/other | none: status `skipped` |

### Ranking

The best candidate is chosen by: highest confidence first, then most sources agreeing, then source order (earlier source wins ties).

### Sound-Alike Matching

The `input` and `folder` sources produce respellings, not IAST. When comparing respellings, the system uses `sound_alike` rules from `data/respelling_mapping.json` to normalize spelling variations (e.g. `uh`/`a`/`aa`/`u`, case, hyphens). If a respelling sounds the same as an existing candidate, the source joins that candidate instead of creating a new one.

### Agreement

Two independent sources agreeing on the same IAST raises confidence to `high`. Sources that only repeat others (`rule`, `learned`) are excluded from agreement counting.

## Architecture

### Layers

Dependencies point downward only:

| Layer | Folder | Role |
| --- | --- | --- |
| Entry | `cli.py`, `__main__.py`, `api.py` | Command line, single-word lookup API |
| Composition | `bootstrap.py`, `config.py` | Reads config, builds and wires objects |
| Pipeline | `ops/` | Word loop, steps, merging, picker, learning, outputs |
| Sources | `sources/` | Each answers "how is this word spelled in IAST?" |
| Phonetics | `phonetics/` | Pure conversions: IAST ↔ SLP1, IAST → IPA, IAST → respelling |
| Services | `services/` | Outside systems (Ollama) |
| Core | `core/` | Interfaces, shared types, confidence rules, exceptions |
| Utilities | `utilities/` | JSON read/write, LLM cache files |

### Interfaces (`core/protocols.py`)

| Interface | Implemented By | Used By |
| --- | --- | --- |
| `Source.propose(key, original)` | every module in `sources/` | `ops/resolver.Resolver` |
| `HeadwordSource.has_headword(word)` | `DictionarySource`, `KnownSource` | `Resolver` (English-ending stems) |
| `LanguageModel.ask_json(system, user)` | `services/ollama_client.Ollama` | `LlmSource`, `LlmPicker` |
| `ModelFactory` | `bootstrap.ollama_factory` | LLM steps; called on first uncached question only |

### Key Objects

- **`Config`** (`config.py`): Frozen dataclasses from `config.json` + `config.local.json`. Resolves all paths.
- **`Resolver`** (`ops/resolver.py`): Merges proposals into `Candidate`s. Strips/restores English endings.
- **`Candidate`** (`core/candidates.py`): IAST, IPA, respelling, agreeing sources, confidence.
- **`Entry`** (`ops/steps.py`): One word's state through the pipeline.
- **`WordSteps`** (`ops/steps.py`): Steps 2–7 for one word.
- **`Pipeline`** (`ops/pipeline.py`): The word loop and timed saves.
- **`LearnedList`** (`ops/learning.py`): Saves high-confidence words to `data/learned_iast.json`.
- **`OutputWriter`** (`ops/outputs.py`): Writes the four `pronunciations.*.json` files.

### Error Handling

- Missing required data: `load_json` raises
- Missing optional data: `read_json` warns and uses a default
- Ollama errors: wrapped as `LlmUnavailable` or `LlmError` in `services/ollama_client.py`
- Unknown source type: `ValueError` before the run starts
- Uncaught exceptions: logged once with stack trace, exit code 2

## Configuration Reference

All settings are in `config.json`; machine-specific overrides go in `config.local.json` (gitignored). Local wins key by key via deep merge.

### Top-Level Settings

| Key | Default | Description |
| --- | --- | --- |
| `input_file` | `""` | Default input file path (relative to project root) |
| `output_dir` | `"output"` | Output directory |
| `data_dir` | `"data"` | Data directory |
| `log_dir` | `"logs"` | Log directory |
| `log_keep_days` | `90` | Days to keep rotated log files |

### `llm` (Ollama Connection)

| Key | Default | Description |
| --- | --- | --- |
| `provider` | `"ollama"` | LLM provider |
| `model` | `"qwen3:14b"` | Ollama model name |
| `timeout_seconds` | `600` | Timeout per call |
| `think` | `true` | Reasoning mode (false = \~10x faster, same quality) |
| `temperature` | `0` | Deterministic answers |
| `seed` | `42` | Fixed seed for reproducibility |

### `llm_picker`

| Key | Default | Description |
| --- | --- | --- |
| `enabled` | `true` | Turn picker on/off |
| `run_on` | `["low", "medium"]` | Confidence levels that trigger the picker |
| `think` | `null` | Override `llm.think` for this step |

### `pipeline`

| Key | Default | Description |
| --- | --- | --- |
| `overwrite_min_confidence` | `"high"` | Minimum confidence to overwrite original in destination file |
| `review_confidences` | `["low", "medium"]` | Confidence levels that go to the review file |
| `write_interval_seconds` | `2` | Max frequency of output file rewrites |

### `learning`

| Key | Default | Description |
| --- | --- | --- |
| `enabled` | `true` | Save high-confidence answers for future runs |
| `file` | `"learned_iast.json"` | Filename in data directory |
| `min_confidence` | `"high"` | Minimum confidence to learn |

### `resolver.sources`

A list of source configurations, run in order. Each entry:

| Key | Description |
| --- | --- |
| `name` | Source name (used in output and agreement counting) |
| `type` | `known`, `learned`, `dictionary`, `llm`, `rule`, `folder`, or `input` |
| `enabled` | `true`/`false` |
| `confidence` | Default confidence for this source's answers |
| `url` | (dictionary) Raw Cologne file URL |
| `run_on` | (llm) Confidence levels that trigger this source |
| `model` | (llm) Override `llm.model` for this step |
| `think` | (llm) Override `llm.think` for this step |
| `path` | (folder) Directory of word → value JSON files |
| `exclude` | (folder) File names to skip |

## Data Files

### Input

| File | Description |
| --- | --- |
| `wordFiles/pronunciations.json` | The hand-written pronunciation list (word → respelling) |

### Output

| File | Description |
| --- | --- |
| `output/pronunciations.json` | Destination file. Manual and high-confidence words get the new respelling; the rest keep their original. |
| `output/pronunciations.validated.json` | Every word with its new respelling, whatever the confidence. |
| `output/pronunciations.meta.json` | Per word: status, chosen respelling/IAST/IPA, sources, confidence, all candidates. |
| `output/pronunciations.review.json` | Words still low/medium confidence, for review. Deleted when nothing needs review. |
| `output/llm_sources.json` | LLM source answers cache. Delete a word to re-ask. |
| `output/llm_picks.json` | LLM picker choices cache. Delete a word to re-ask. |

### Your Decisions (Always Win)

| File | Description |
| --- | --- |
| `data/manual_overrides.json` | Respellings that are never regenerated |
| `data/known_iast.json` | Hand-checked IAST forms (the `known` source) |
| `data/confirmed_sections.json` | Sections kept as-is from the original file |

### Tunable Tables (No Code Changes Needed)

| File | Description |
| --- | --- |
| `data/respelling_mapping.json` | IAST → respelling rules (tune by ear) |
| `data/ipa_mapping.json` | IAST → IPA mapping for Kokoro |
| `data/romanization_rules.json` | English romanization → IAST rules (the `rule` source) |
| `data/iast_cleanup.json` | Repairs for near-IAST LLM answers |
| `data/slp1_mapping.json` | SLP1 → IAST (reads Cologne dictionaries) |

### Machine Memory

| File | Description |
| --- | --- |
| `data/learned_iast.json` | Words earlier runs settled at high confidence |
| `data/sources/*.json` | Extra source lists (one source per file, just drop files in) |

### Dictionaries (Generated)

| File | Description |
| --- | --- |
| `data/<name>.txt` | Downloaded Cologne dictionary raw file |
| `data/<name>_index.json` | Generated index (stripped-ASCII key → IAST headwords) |

### Prompts

| File | Description |
| --- | --- |
| `data/prompts/llm_source.txt` | System prompt for the LLM source step |
| `data/prompts/llm_picker.txt` | System prompt for the LLM picker step |

## Python API

Install with `python -m pip install phonetic-validator` (see Packaging section for setup). Then:

```python
from phonetic_validator import lookup

result = lookup("bhairava")
# {'word': 'bhairava', 'respelling': 'By-ruh-vuh', 'iast': 'bhairava',
#  'ipa': 'ˈbaɪɹəvə', 'confidence': 'high', 'status': 'generated',
#  'sources': ['learned', 'mw', 'apte', 'rule', 'llm'],
#  'picked_by': 'llm', 'origin': ''}
```

Runs the same steps as the pipeline on one word. Manual overrides and confirmed sections win first, then sources, LLM source, scoring, and LLM picker.

### Return Value

| Key | Description |
| --- | --- |
| `word` | The input word |
| `respelling` | English respelling for TTS |
| `iast` | IAST form (empty for manual/confirmed/skipped) |
| `ipa` | IPA pronunciation (empty for manual/confirmed/skipped) |
| `confidence` | `low`, `medium`, `high`, or the status name |
| `status` | `generated`, `manual`, `confirmed`, or `skipped` |
| `sources` | List of agreeing source names |
| `picked_by` | `"llm"` if the LLM picker chose, else empty |
| `origin` | `"english"`/`"other"` if skipped by LLM classification |

### Advanced Usage

```python
from phonetic_validator.api import PhoneticLookup

# Without LLM, custom config/cache
pv = PhoneticLookup(use_llm=False, output_dir=Path("my_cache/"))
pv.lookup("rudra")
```

- First call loads dictionaries (\~1–2 seconds); later calls reuse them.
- LLM answers come from `output/llm_*.json` caches; uncached words ask Ollama.
- Nothing is learned, logged, or written to output files.
- Optional arguments: `section` (for confirmed sections), `original` (a current respelling, used as the `input` source).

## Logging and Monitoring

Every run writes structured events in **Elastic Common Schema** fields, compatible with the YouTube Automation project's data stream (`logs-youtube_automation-default`), told apart by `service.name: phonetic-validator`.

### Log Files

| File | Contents |
| --- | --- |
| `logs/phonetic-validator.log` | One readable line per event |
| `logs/phonetic-validator-events.jsonl` | ECS JSON documents for Filebeat/Kibana |

Files rotate at midnight, kept for `log_keep_days` (default 90). The console shows the same lines; `-v` adds DEBUG.

### Exit Codes

| Code | Meaning |
| --- | --- |
| `0` | Nothing failed |
| `1` | An ERROR was logged |
| `2` | Crashed or interrupted (Ctrl+C) |

### ECS Fields

| Field | Value |
| --- | --- |
| `service.name` | `phonetic-validator` |
| `app.run_id` | One command invocation |
| `app.batch_id` | One pass over the input file |
| `trace.id` | One word (stable across runs, derived from input file/section/word) |
| `app.channel` | Input file name |
| `app.playlist` | The word's section |
| `app.topic` | The word |

### Events

| Dataset | Action | When |
| --- | --- | --- |
| `run` | `run.start` | Every command |
| `run` | `run.finish` | Every command, with counts and exit code |
| `batch` | `batch.start` | Validation begins |
| `batch` | `batch.validate` | Validation ends, with duration |
| `item` | `item.result` | Each word finishes |
| `llm` | `ollama.chat` | Each LLM call (not cached) |
| `method` | `dictionary.build` | `--build-dicts`, per dictionary |
| `error` | `run.command` | The command crashed |

### Shipping to Elasticsearch

Set `log_dir` in `config.local.json` to the YouTube Automation log folder, or add this project's log path to the Filebeat input's `paths`. No template or data view changes needed.

## Development

### Running Tests

```powershell
pip install -e ".[dev]"
python -m pytest
```

- Tests run against empty learned list and empty sources folders
- Tests needing dictionary indexes are skipped until `--build-dicts` has run
- No test calls Ollama: LLM steps get a fake model
- **Golden check:** `tests/fixtures/input.json` is run without the LLM and compared with `tests/fixtures/golden/`

Regenerate golden files after an intended output change:

```powershell
$env:UPDATE_GOLDEN = "1"; python -m pytest tests/test_pipeline.py; Remove-Item Env:UPDATE_GOLDEN
```

Coverage:

```powershell
pip install pytest-cov
python -m pytest --cov=phonetic_validator --cov-report=term-missing
```

### Stress Test (Real LLM)

`scripts/stress_lookup.py` runs the lookup API with the LLM over words in `tests/fixtures/stress_words.json`: Sanskrit, Indian names, loanwords, English, foreign words, gibberish, and edge inputs. Each pass starts with an empty LLM cache.

```powershell
python scripts/stress_lookup.py
python scripts/stress_lookup.py --words Shivaratri Nataraja Spotify
```

Options: `--min-confidence`, `--passes` (default 2), `--words-file`, `--out`.

### Code Rules

- `bootstrap.py` is the only place that picks concrete classes
- Depend on interfaces in `core/protocols.py`, not concrete classes
- A new source type is a module in `sources/`, registered in `registry.py`
- A source only proposes answers; merging and confidence live in `ops/resolver.py` and `core/candidates.py`
- No data is read at import time (mapping tables load on first use)
- Code goes in the folder for its role
- Tunable data lives in `data/*.json`, not in code
- One `log = logging.getLogger(__name__)` per module; `%`-style arguments
- JSON files go through `utilities/files.py` for atomic writes
- Library errors wrapped in `core/exceptions.py` where the library is called
- A refactor must not change output: golden check passes unchanged

## Packaging and Versioning

The wheel holds the code only (`src/phonetic_validator`). Data, dictionaries, caches, and config stay in the project folder and are found via `PHONETIC_VALIDATOR_HOME`.

### Build

```powershell
python -m pip install build
python -m build --wheel --outdir "D:\Work\cuustom pkgs"
```

### Environment Variables (Set Once)

| Variable | Value | Why |
| --- | --- | --- |
| `PIP_FIND_LINKS` | `file:///D:/Work/cuustom%20pkgs` | pip finds local wheels |
| `PHONETIC_VALIDATOR_HOME` | `D:\Work\Orgs\shiva-vashi\Phonetic-Validator` | Installed package finds config, data, output |

### Install in Another App

```powershell
python -m pip install phonetic-validator
```

The `phonetic-validator` CLI command is installed too (same options as `python main.py`).

### Release Script

Commit your work first, then:

```powershell
python scripts/release.py patch   # or minor, or major
```

It does:

1. Checks clean working tree and tag doesn't exist
2. Raises `version` in `pyproject.toml`
3. Runs the tests (if they fail, version is put back)
4. Commits as `Release vX.Y.Z`
5. Tags that commit `vX.Y.Z`
6. Builds the wheel into the `PIP_FIND_LINKS` folder

Dry run: `python scripts/release.py patch --dry-run`

Then push: `git push --follow-tags`

### Version Parts

| Part | When |
| --- | --- |
| `patch` | Fixes, mapping tweaks; callers change nothing |
| `minor` | New features; old calls still work |
| `major` | Breaking changes callers must adapt to |

## Phonetics Background

### IAST (International Alphabet of Sanskrit Transliteration)

The academic standard for representing Devanagari in Roman script. Key distinctions:

- **Vowel length:** `a` (short) vs. `ā` (long), `i` vs. `ī`, `u` vs. `ū`
- **Retroflex vs. dental:** `ṭ, ṭh, ḍ, ḍh, ṇ` vs. `t, th, d, dh, n`
- **Sibilants:** `ś` (श), `ṣ` (ष), `s` (स)
- **Special marks:** `ṃ` (anusvāra), `ḥ` (visarga)

### IAST → Kokoro IPA Mapping

Kokoro has no aspirates or retroflex consonants, so they fold to the nearest English sound:

| Sanskrit | Kokoro IPA | Note |
| --- | --- | --- |
| a (short) | ə | schwa |
| ā | ɑ | long a |
| i / ī | ɪ / i |  |
| u / ū | ʊ / u |  |
| e | eɪ |  |
| o | oʊ |  |
| ai / au | aɪ / aʊ |  |
| ṛ | ɹɪ |  |
| kh gh ch jh ṭh ḍh th dh ph bh | k ɡ ʃ ʤ t d t d p b | aspiration dropped |
| ṭ ḍ ṇ | t d n | retroflex → dental |
| ś ṣ | ʃ |  |
| jñ | ɡj | said "gya" |

### Stress Placement

Sanskrit weight rule: heavy penultimate syllable → stress penult, else stress antepenultimate. A syllable is heavy if it has a long vowel or ends in a consonant.

### IAST → English Respelling

The respelling module (`phonetics/respell.py`) converts IAST to syllable-by-syllable English approximations that TTS reads naturally. Rules vary by position: word-initial, open/closed syllable, word-final. All rules are in `data/respelling_mapping.json`.

Example: `bhairava` → `By-ruh-vuh`

### SLP1

SLP1 (Sanskrit Library Phonetic Basic) is a one-character-per-phoneme ASCII encoding used by the Cologne dictionaries. The `phonetics/slp1.py` module converts between SLP1 and IAST for reading dictionary files.

### Sanskrit vs. Hindi

In Sanskrit, every consonant without a virama carries an inherent `a` vowel (`राम` → `rāma`). In spoken Hindi, schwa deletion drops the final `a` (`राम` → `rām`). This tool defaults to Sanskrit pronunciation; Hindi forms are used only when the word isn't found as Sanskrit, or the key itself is clearly Hindi (Mahadev vs Mahadeva).
