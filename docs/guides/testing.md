---
title: Testing Guide
type: how-to
version: 1.0.3
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Guides › Testing

# Testing Guide

## Run the tests

```powershell
uv run pytest
```

With coverage (`coverage` is in the dev group, so `uv sync` already installed it; CI runs the same):

```powershell
uv run coverage run -m pytest tests
```

```powershell
uv run coverage report -m
```

## Isolation rules

- `tests/conftest.py` gives every test an empty learned list and empty sources folders. The live
  `data/learned_iast.json` and `data/sources/` never affect a result and are never written.
- No test calls Ollama. LLM steps get a fake `LanguageModel`; the Ollama client is tested against a fake
  `ollama` package.
- Tests that need the Monier-Williams and Apte indexes skip until `python main.py --build-dicts` has run.

## Test files

| File | Covers |
|---|---|
| `test_config.py` | Loading, local override merge, defaults |
| `test_files.py` | JSON read, atomic write, caches |
| `test_ipa.py`, `test_respell.py` | IAST → IPA and respelling tables |
| `test_dictionary.py` | Index build and lookup |
| `test_sources.py` | Each source type, registry |
| `test_resolver.py` | Merging, agreement, English endings, sound-alike |
| `test_llm.py` | LLM source and picker with fakes, cache rules |
| `test_pipeline.py` | Full pipeline and golden files |
| `test_api.py` | `lookup()` |
| `test_cli.py` | Commands and exit codes |
| `test_logging.py` | ECS fields against the shared index template |
| `test_release.py` | `scripts/release.py` |

## Golden files

`tests/fixtures/input.json` runs without the LLM; every output is compared with `tests/fixtures/golden/`.
After an intended output change, regenerate and review the diff before committing:

```powershell
$env:UPDATE_GOLDEN = "1"; uv run pytest tests/test_pipeline.py; Remove-Item Env:UPDATE_GOLDEN
```

```powershell
git diff tests/fixtures/golden
```

## Stress test (real LLM)

The unit tests can't catch a prompt that misjudges real words. `scripts/stress_lookup.py` runs `lookup()`
with the LLM over `tests/fixtures/stress_words.json` (Sanskrit, Indian names, loanwords, English, foreign
words, gibberish, edge inputs). Each pass starts with an empty cache.

```powershell
python scripts/stress_lookup.py
```

```powershell
python scripts/stress_lookup.py --words Shivaratri Nataraja Spotify
```

| Option | Default | Meaning |
|---|---|---|
| `--min-confidence` | `medium` | What counts as "used" |
| `--passes` | 2 | Fresh passes, to catch unstable answers |
| `--words-file` | `tests/fixtures/stress_words.json` | Word list |
| `--words` | — | Only these words |
| `--out` | new temp folder | Caches and report |

The same run as a logged task, which ActionHub can start (it takes the run lock, like validate). Its options
are the ones above, except that `--out` is `--results-dir`:

```powershell
uv run --extra llm python main.py --stress --passes 1 --words Shivaratri Nataraja Spotify
```

The report lists misses, wrongly used words, crashes and words that differ between passes. Add a reported
mistake to the word file to keep checking it (`must_use` / `must_not_use` groups).

## Writing a test

```python
from phonetic_validator.core.candidates import Candidate, agree


def test_two_independent_sources_make_high():
    c = Candidate(iast="rudra", ipa="", respelling="Roo-druh", sources=["mw"], confidence="medium")
    agree(c, "apte", "medium")
    assert c.confidence == "high"


def test_rule_does_not_count_as_agreement():
    c = Candidate(iast="rudra", ipa="", respelling="Roo-druh", sources=["mw"], confidence="medium")
    agree(c, "rule", "low")
    assert c.confidence == "medium"
```

Unit-test conventions: `D:\Prompts\Coding\unit-tests.prompt.md` (copy in `.github/prompts/`).
