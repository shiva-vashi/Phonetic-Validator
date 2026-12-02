# Phonetic Validator — Commands

## First-time Setup

Build the Monier-Williams dictionary index (downloads ~50 MB, builds a 6 MB index):

```
python main.py --build-mw
```

## Validate Pronunciations

Run the full pipeline on a pronunciations.json file — output goes to `output/`:

```
python main.py "D:\Work\Orgs\shiva-vashi\Youtube Automation\channels\shiva-vashi\pronunciations.json"
```

With verbose logging:

```
python main.py "D:\Work\Orgs\shiva-vashi\Youtube Automation\channels\shiva-vashi\pronunciations.json" -v
```

Write output to a custom directory:

```
python main.py pronunciations.json -o my_output/
```

## Stats

Show source and confidence breakdown after validation:

```
python main.py pronunciations.json --stats
```

Example output:

```
1247 entries processed:
  7 manual overrides
  0 confirmed as-is
  1240 generated IPA
  775 flagged for review

By source:
  mw         724
  rule       430
  known      86
  unknown    7

By confidence:
  high       465
  low        430
  medium     345
  unknown    7
```

## LLM Picking (Ambiguous Entries)

Use a local LLM (via Ollama) to automatically pick the best candidate for entries with multiple possible transliterations:

```
python main.py pronunciations.json --llm
```

Requires Ollama running locally (default: `http://localhost:11434`). Uses `qwen3:14b` by default — override with `OLLAMA_MODEL` env var. Evaluates all candidates from every resolver stage and picks the best one for Hindu/Vedic tradition pronunciation. Entries resolved by the LLM get `confidence: "high"` and are removed from the review list.

Combine with verbose to see progress:

```
python main.py pronunciations.json --llm -v
```

Use a different model:

```
$env:OLLAMA_MODEL="llama3.2"; python main.py pronunciations.json --llm
```

## Test a Single Word

Check how any word resolves and what IPA is generated:

```
python main.py --word shiva
```

Shows all candidates from every resolver stage:

```
  Word: shiva
  Candidates (3):
    [0] IAST=śiva  IPA=ˈʃɪvə  source=known (high) <-- best
    [1] IAST=śivā  IPA=ʃɪˈvɑː  source=mw (medium)
    [2] IAST=śiva  IPA=ˈʃɪvə  source=rule (low)
  Kokoro:     [shiva](/ˈʃɪvə/)
```

Test a word not in the known list (uses MW dictionary or rule fallback):

```
python main.py --word dharma
python main.py --word vairagya
python main.py --word pranayama
```

## Output Files

| File | Description |
|------|-------------|
| `output/pronunciations.json` | Overwrite file — only high-confidence entries replaced, rest keep original values |
| `output/pronunciations.validated.json` | All entries with generated IPA values |
| `output/pronunciations.meta.json` | Metadata per entry: source, confidence, IAST, all candidates |
| `output/pronunciations.review.json` | Entries flagged for human review (ambiguous MW matches, rule-based fallbacks) |
| `output/llm_picks.json` | Cached LLM picks (delete a word to re-ask next run) |

## Data Files

| File | Description |
|------|-------------|
| `data/known_iast.json` | Hand-verified IAST forms for important/ambiguous words |
| `data/manual_overrides.json` | Ear-corrected respellings that are never regenerated |
| `data/confirmed_sections.json` | Sections kept as-is from the original pronunciations |
| `data/ipa_mapping.json` | IAST to Kokoro IPA mapping (tune by ear) |
| `data/romanization_rules.json` | English romanization to IAST rules |
| `data/slp1_mapping.json` | SLP1 to IAST transliteration + diacritics stripping |
| `data/mw_index.json` | MW dictionary index (generated, gitignored) |

## Configuration

All settings live in `config.json` at the project root. Machine-specific overrides go in `config.local.json` (gitignored).

```json
{
  "output_dir": "output",
  "data_dir": "data",
  "llm": {
    "provider": "ollama",
    "model": "qwen3:14b",
    "timeout_seconds": 600
  },
  "pipeline": {
    "overwrite_min_confidence": "high",
    "review_confidences": ["low", "medium"]
  },
  "resolver": {
    "sources": ["known", "mw", "rule"],
    "english_stem_suffixes": ["s", "es", "ic"]
  }
}
```

| Setting | Description |
|---------|-------------|
| `output_dir` | Where output files are written |
| `data_dir` | Where linguistic data files live |
| `llm.model` | Ollama model name |
| `llm.timeout_seconds` | Per-request timeout for Ollama calls |
| `pipeline.overwrite_min_confidence` | Minimum confidence for the overwrite file |
| `pipeline.review_confidences` | Confidence levels that get flagged for review |
| `resolver.english_stem_suffixes` | Suffixes stripped when looking up known/MW entries |

## Workflow

1. `python main.py --build-mw` (first time only)
2. `python main.py pronunciations.json --stats` (validate and check stats)
3. Review `output/pronunciations.review.json` for ambiguous entries
4. Add corrections to `data/known_iast.json` or `data/manual_overrides.json`
5. Re-run until satisfied
6. Copy `output/pronunciations.validated.json` to the channel folder as `pronunciations.json`
7. Test with `python main.py --test-pronunciation "om namah shivaya"` in the automation repo
