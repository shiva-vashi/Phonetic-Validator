# Phonetic Validator — Commands

How the pipeline works, step by step: [PIPELINE.md](PIPELINE.md). How the code fits together:
[ARCHITECTURE.md](ARCHITECTURE.md).

## First-time Setup

Download and index the dictionaries listed in `config.json` (Monier-Williams ~50 MB, Apte ~10 MB):

```
python main.py --build-dicts
```

Install Ollama and pull the model used by the LLM steps:

```
ollama pull qwen3:14b
```

## Validate Pronunciations

Full pipeline (sources, LLM source, LLM picker), output to `output/`:

```
python main.py
```

The input is `input_file` in `config.json` (default `wordFiles/pronunciations.json`). To use another file, pass its path:

```
python main.py "D:\Work\other\pronunciations.json"
```

Skip both LLM steps (fast, dictionaries and rules only):

```
python main.py --no-llm
```

Verbose logging (shows each LLM answer as it arrives):

```
python main.py -v
```

Custom output directory:

```
python main.py -o my_output/
```

## Run in the Background

The validator is a plain Python program: it needs Python and Ollama (running, tray icon visible), not Claude.
Start it from your own PowerShell window. To keep it running after the window closes, run it hidden with a log:

```powershell
Start-Process python -ArgumentList '-u','main.py' -RedirectStandardError logs\full_run.log -WindowStyle Hidden
```

Watch progress (Ctrl+C stops watching, not the run):

```powershell
Get-Content logs\full_run.log -Tail 5 -Wait
```

Check it's running, and that only one run is going:

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' } | Select ProcessId, CreationDate
```

Stop it (nothing is lost; a restart reuses every cached LLM answer):

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId }
```

## Fill the Learned List Without Re-running

Add every high-confidence word in `output/pronunciations.meta.json` to `data/learned_iast.json`
(no LLM calls; safe to run while a pipeline run is still going, and again after it finishes):

```
python main.py --learn
```

## Stats

```
python main.py --stats
```

Prints the counts, then a breakdown by agreeing sources (e.g. `mw+apte`) and by confidence.

## Test a Single Word

Shows every source's candidates (without the LLM), the best one, and the settled confidence:

```
python main.py --word bhairava
```

```
  Word: bhairava
  Candidates (2):
    [0] By-ruh-vaa               IAST=bhairavā  IPA=ˈbaɪɹəvɑː  sources=mw (medium)
    [1] By-ruh-vuh               IAST=bhairava  IPA=ˈbaɪɹəvə  sources=mw,apte,rule (high) <-- best
  Confidence: high
```

## Use From Another App (Python)

Install the package into the other app's environment with `python -m pip install phonetic-validator` (built
into `D:\Work\cuustom pkgs`; how, and the environment variables it needs: [PACKAGING.md](PACKAGING.md)), then:

```python
from phonetic_validator import lookup

lookup("bhairava")
# {'word': 'bhairava', 'respelling': 'By-ruh-vuh', 'iast': 'bhairava', 'ipa': 'ˈbaɪɹəvə',
#  'confidence': 'high', 'status': 'generated', 'sources': ['learned', 'mw', 'apte', 'rule', 'llm'],
#  'picked_by': 'llm'}
```

It runs the same steps as a pipeline run on that one word: manual overrides and confirmed sections win
(`status` `manual` / `confirmed`, no IAST), then sources, LLM source, scoring and the LLM picker. Optional
arguments: `section` (for confirmed sections) and `original` (a current respelling, used as the `input` source).

- The first call loads the dictionaries (a second or two); later calls reuse them.
- LLM answers come from `output/llm_*.json`; a word not cached there asks Ollama (slow) and is added to the cache.
- Without the LLM, or with another config or cache folder:
  `PhoneticLookup(use_llm=False, cfg=..., output_dir=...).lookup(word)` from `phonetic_validator.api`.
- Nothing is learned, logged or written to `pronunciations*.json`.

## Output Files

| File | Description |
|------|-------------|
| `output/pronunciations.json` | Destination file, same format as the input. Manual and high-confidence words get the new respelling; the rest keep their original value. |
| `output/pronunciations.validated.json` | Every word with its new respelling |
| `output/pronunciations.meta.json` | Per word: chosen respelling, IAST, IPA, agreeing sources, confidence, all candidates |
| `output/pronunciations.review.json` | Words still low/medium confidence, for you to check |
| `output/llm_sources.json` | LLM source answers (saved after each call; delete a word to re-ask) |
| `output/llm_picks.json` | LLM picker choices (saved after each call; delete a word to re-ask) |

## Logs

Every command except `--word` writes `logs/phonetic-validator.log` and `logs/phonetic-validator-events.jsonl`
(ECS events for Kibana, same fields as YouTube Automation) and exits 0 (OK), 1 (an error was logged) or
2 (crashed). Details and Filebeat setup: [LOGGING.md](LOGGING.md).

## Data Files

| File | Description |
|------|-------------|
| `data/sources/*.json` | Extra source lists, one source per file (word → IAST or respelling); just drop files in |
| `data/known_iast.json` | Hand-checked IAST forms (the `known` source) |
| `data/manual_overrides.json` | Respellings that are never regenerated |
| `data/confirmed_sections.json` | Sections kept as-is from the original file |
| `data/respelling_mapping.json` | IAST → respelling rules (tune by ear) |
| `data/ipa_mapping.json` | IAST → IPA mapping |
| `data/romanization_rules.json` | English romanization → IAST rules (the `rule` source) |
| `data/slp1_mapping.json` | SLP1 → IAST, used to read the dictionaries |
| `data/<name>.txt`, `data/<name>_index.json` | Downloaded dictionaries and their indexes (generated, gitignored) |

## Configuration

All settings are in `config.json`; machine-specific overrides go in `config.local.json` (gitignored).
The full reference, including how to switch sources on/off and add dictionaries, is in
[PIPELINE.md](PIPELINE.md#configjson).

## Workflow

1. `python main.py --build-dicts` (first time only)
2. `python main.py --stats`
3. Check `output/pronunciations.review.json`
4. Add corrections to `data/known_iast.json` or `data/manual_overrides.json`
5. Re-run (LLM answers are cached, so re-runs are fast)
6. Copy `output/pronunciations.json` to the channel folder
7. Test with `python main.py --test-pronunciation "om namah shivaya"` in the automation repo
