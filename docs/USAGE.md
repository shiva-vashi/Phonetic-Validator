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

## Test a Single Word

Check how any word resolves and what IPA is generated:

```
python main.py --word shiva
```

```
  Key:        shiva
  IAST:       śiva
  Source:     known (high)
  IPA:        ˈʃɪvə
  Kokoro:     /ˈʃɪvə/
```

```
python main.py --word shankaracharya
```

```
  Key:        shankaracharya
  IAST:       śaṅkarācārya
  Source:     known (high)
  IPA:        ʃəŋkəɹɑːˈtʃɑːɹjə
  Kokoro:     /ʃəŋkəɹɑːˈtʃɑːɹjə/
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
| `output/pronunciations.validated.json` | All entries with IPA values — drop-in replacement for the channel's `pronunciations.json` |
| `output/pronunciations.review.json` | Entries flagged for human review (ambiguous MW matches, rule-based fallbacks) |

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

## Workflow

1. `python main.py --build-mw` (first time only)
2. `python main.py pronunciations.json --stats` (validate and check stats)
3. Review `output/pronunciations.review.json` for ambiguous entries
4. Add corrections to `data/known_iast.json` or `data/manual_overrides.json`
5. Re-run until satisfied
6. Copy `output/pronunciations.validated.json` to the channel folder as `pronunciations.json`
7. Test with `python main.py --test-pronunciation "om namah shivaya"` in the automation repo
