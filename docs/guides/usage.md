---
title: Usage
type: how-to
version: 1.0.3
last_updated: 2026-12-07
---

[Docs](../INDEX.md) › Guides › Usage

# Usage

Everyday commands. First-time setup is in [getting started](getting-started.md); every option is in the
[API reference](../reference/api-reference.md).

## Everyday workflow

1. `python main.py --build-dicts` (first time only).
2. `python main.py --stats`.
3. Check `output/pronunciations.review.json`.
4. Add corrections to `data/known_iast.json` (right IAST) or `data/manual_overrides.json` (exact respelling).
5. Re-run. LLM answers are cached, so re-runs are fast.
6. Copy `output/pronunciations.json` to the channel folder.
7. Listen in the YouTube Automation repo: `python main.py --test-pronunciation "om namah shivaya"`.

## Validate pronunciations

Full pipeline (sources, LLM source, LLM picker) on `input_file` from `config.json`, output to `output/`:

```powershell
python main.py
```

Another input file:

```powershell
python main.py "D:\Work\other\pronunciations.json"
```

Skip both LLM steps (fast; dictionaries and rules only):

```powershell
python main.py --no-llm
```

Verbose logging (shows each LLM answer as it arrives):

```powershell
python main.py -v
```

Custom output folder (it also holds the LLM caches, so a new folder starts with empty caches):

```powershell
python main.py -o my_output
```

Counts by agreeing sources (e.g. `mw+apte`) and by confidence after the run:

```powershell
python main.py --stats
```

## Check one word

Shows every source's candidates (without the LLM), the best one and the settled confidence:

```powershell
python main.py --word bhairava
```

```text
  Word: bhairava
  Candidates (2):
    [0] By-ruh-vaa               IAST=bhairavā  IPA=ˈbaɪɹəvɑː  sources=mw (medium)
    [1] By-ruh-vuh               IAST=bhairava  IPA=ˈbaɪɹəvə  sources=mw,apte,rule (high) <-- best
  Confidence: high
```

## Fill the learned list without re-running

Adds every high-confidence word in `output/pronunciations.meta.json` to `data/learned_iast.json`. No LLM calls;
safe while a run is still going, and again after it finishes:

```powershell
python main.py --learn
```

## See what ran

Every command is recorded in `tasks.json` in the log folder. A second validate run while one is going is
skipped with exit code 3.

```powershell
python main.py --status
```

```text
Nothing is running.
Last runs:
  DONE      validate [pronunciations.json] 2026-12-07T08:19:51-05:00 → 2026-12-07T08:31:02-05:00 exit 0 — 112 total, … (run 20261207-081951-0836, pid 40032)
```

Logs and events: [monitoring](../operations/monitoring.md).

## Long runs in the background

Start hidden, watch, check, and stop: see the [runbook](../operations/runbook.md#routine-full-validation).
Stopping loses nothing; a restart reuses every cached LLM answer.

## Use from another Python app

Install with `python -m pip install phonetic-validator` ([packaging](../operations/packaging.md)), then:

```python
from phonetic_validator import lookup

lookup("bhairava")
# {'word': 'bhairava', 'respelling': 'By-ruh-vuh', 'iast': 'bhairava', 'ipa': 'ˈbaɪɹəvə',
#  'confidence': 'high', 'status': 'generated', 'sources': [...], 'picked_by': 'llm', 'origin': ''}
```

- The first call loads the dictionaries (a second or two); later calls reuse them.
- LLM answers come from `output/llm_*.json`; an uncached word asks Ollama (slow) and is added to the cache.
- Nothing is learned, logged or written to `pronunciations*.json`.
- Without the LLM, or with another config or cache folder:
  `PhoneticLookup(use_llm=False, cfg=..., output_dir=...).lookup(word)` from `phonetic_validator.api`.

## Where things are

| You want | Look at |
|---|---|
| What each output file holds | [Pipeline reference](../reference/pipeline.md#output-files) |
| What each data file is for | [Data models](../reference/data-models.md#hand-edited-data) |
| Settings | [Configuration](../reference/configuration.md) |
| Logs and exit codes | [Monitoring](../operations/monitoring.md) |
