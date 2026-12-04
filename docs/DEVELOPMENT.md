# Phonetic Validator — Development

How the code is organised and the rules it follows. The module list is in
[PIPELINE.md](PIPELINE.md#code-layout). The rules follow the Youtube Automation project's.

## Tests

```powershell
pip install -e ".[dev]"
python -m pytest
```

- Every test runs against an empty learned list and empty sources folders (`tests/conftest.py`), so the live
  `data/learned_iast.json` and `data/sources/` never change a result and are never written.
- Tests that need the Monier-Williams and Apte indexes are skipped until `python main.py --build-dicts` has run.
- No test calls Ollama: the LLM steps get a fake model, and the Ollama client is tested against a fake
  `ollama` package.
- **Golden check:** `tests/fixtures/input.json` is run without the LLM and every output file is compared with
  `tests/fixtures/golden/`. After an intended output change (a new mapping rule, say), regenerate it and
  review the diff before committing:

  ```powershell
  $env:UPDATE_GOLDEN = "1"; python -m pytest tests/test_pipeline.py; Remove-Item Env:UPDATE_GOLDEN
  ```

- Coverage: `pip install pytest-cov`, then `python -m pytest --cov=phonetic_validator --cov-report=term-missing`.

## Stress test (real LLM)

The tests never call Ollama, so a prompt or confidence change can pass them and still misjudge real words.
`scripts/stress_lookup.py` runs the lookup API with the LLM on over the words in
`tests/fixtures/stress_words.json`: Sanskrit with a known IAST, Indian names, loanwords, English, foreign
words, gibberish and edge inputs. Add a word there (a reported mistake, say) to keep checking it; the file's
`must_use` and `must_not_use` say which groups the report holds to what. Each pass starts with an
empty LLM cache, and the report shows misses, wrongly used words, crashes, and words that differ between
passes. Run it after changing `data/prompts/`, the confidence rules or origin handling:

```powershell
python scripts/stress_lookup.py
```

```powershell
python scripts/stress_lookup.py --words Shivaratri Nataraja Spotify
```

`--min-confidence` sets what counts as used (default `medium`), `--passes` the number of fresh passes
(default 2), `--words-file` another word list, `--out` where caches and the report go (default: a new temp
folder). A full run takes a while.

## Code Rules

| Rule | Why |
|---|---|
| `bootstrap.py` is the only place that picks concrete classes (Ollama, source types, output writer). Everything else gets what it needs passed in. | Parts can be swapped and tested with fakes. |
| Depend on the interfaces in `core/protocols.py` (`Source`, `HeadwordSource`, `LanguageModel`), not on concrete classes. | Same. |
| A new source type is a module in `sources/`, registered in `sources/registry.py`. Nothing else changes. | Adding a source never touches the resolver or the pipeline. |
| A source only proposes answers. Merging, agreement and confidence live in `ops/resolver.py` and `core/candidates.py`. | One place decides confidence. |
| No data is read at import time. Mapping tables load on first use (`tables()` in each `phonetics/` module). | Importing a module has no side effects, and tests control what is read. |
| Code goes in the folder for its role (see [Code layout](PIPELINE.md#code-layout)): a new step in `ops/`, a new outside system in `services/`. | You can tell what a file is for from where it is. |
| No `_`-prefixed functions or methods. Module constants and instance attributes may be private. | Everything can be tested directly. |
| Tunable data (mappings, rules, cleanup tables) lives in `data/*.json`, not in code. | Tuned without editing code. |
| One `log = logging.getLogger(__name__)` in each module that logs, with `%`-style arguments. `print()` only for a command's own output in `cli.py` (`--word`, the run summary, `--stats`, `--learn`). | Consistent logs. |
| Logged work takes `logctx: LogContext \| None = None` and passes it down; outside calls are timed with `span()`. `core/events.py` is a copy of YouTube Automation's: change both together. See [LOGGING.md](LOGGING.md). | Both projects write the same fields to one data stream. |
| JSON files go through `utilities/files.py`: `load_json` for files the run needs (it raises), `read_json` for optional ones (a default and a warning), `write_json` for every output. The one exception is the dictionary index, written compactly by `sources/dictionary.build`. | Clear failures for missing data, and one atomic write with the Windows file-lock retry. |
| Library errors are turned into this project's own (`core/exceptions.py`) where the library is called. `except Exception` is allowed only there (`services/ollama_client.py`), and is always re-raised as `LlmUnavailable` or `LlmError`. The one other broad catch is `ops/run_log.run_command`, the run's last stop, which logs a crash once and exits 2. | Callers handle two known errors, not every library's. |
| A refactor must not change the output: the golden check passes unchanged. | Behaviour changes are deliberate and reviewed. |
