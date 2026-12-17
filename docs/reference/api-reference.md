---
title: API Reference
type: reference
version: 1.0.4
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Reference › API

# API Reference

## Command line

`python main.py [input] [options]` or, when installed, `phonetic-validator [input] [options]`.

| Argument | Default | Description |
|---|---|---|
| `input` | `input_file` in `config.json` | Path to a `pronunciations.json` |
| `-o`, `--output-dir` | `output_dir` (`output/`) | Output folder (also holds the LLM caches) |
| `-v`, `--verbose` | off | DEBUG logging |
| `--word WORD` | — | Print every source's candidates for one word (no LLM) and exit |
| `--build-dicts` | — | Download and index every enabled dictionary source, then exit |
| `--stats` | off | After a run, print counts by agreeing sources and by confidence |
| `--no-llm` | off | Skip the LLM source and the LLM picker |
| `--learn` | — | Add `high` words from `output/pronunciations.meta.json` to the learned list, then exit |
| `--stress` | — | Run the real-LLM stress test (`scripts/stress_lookup.py`; needs Ollama and a checkout) with `--passes N`, `--min-confidence low\|medium\|high`, `--words W...`, `--words-file PATH`, `--results-dir DIR` ([testing](../guides/testing.md#stress-test-real-llm)) |
| `--status` | — | Print the running task and the last 10 from `<log_dir>/tasks.json`, then exit (not itself a task) |
| `--write-task-manifest` | — | Rewrite `task-manifest.json` from `src/phonetic_validator/tasks.py`, then exit ([ActionHub](#actionhub)) |

Every other command is logged and recorded as a task ([monitoring](../operations/monitoring.md#tasks)).

Exit codes: [error-codes.md](error-codes.md).

Run summary format (numbers illustrative):

```text
1247 entries processed:
  5 manual overrides
  0 confirmed as-is
  1180 generated respellings
  64 LLM source answers
  212 LLM picks
  97 flagged for review
```

## ActionHub

ActionHub, the shared task portal (Project-ActionHub; its contract is in `docs/reference/task-contract.md` there),
runs this CLI's tasks. It reads `task-manifest.json` at the repository root, which lists every task, the arguments
that select it and every input it reads. The tasks and their inputs are declared once, in
`src/phonetic_validator/tasks.py`: the argparse options above are built from the same declarations, and the
manifest is generated from them:

```powershell
uv run python main.py --write-task-manifest
```

Run it after changing a task or an option, and commit the result. `tests/test_actionhub_contract.py` fails while
the committed file is out of date.

| Task | Command line | Inputs | Run lock | Prints only |
|---|---|---|---|---|
| `validate` | `[input]` | `input`, `output_dir`, `no_llm`, `stats`, `verbose` | yes | no |
| `learn` | `--learn` | `output_dir`, `verbose` | no | no |
| `build-dicts` | `--build-dicts` | `verbose` | no | no |
| `word` | `--word WORD` | `word` (required), `verbose` | no | yes |
| `status` | `--status` | — | no | yes |
| `stress` | `--stress` | `passes`, `min_confidence`, `words`, `words_file`, `results_dir`, `verbose` | yes | no |

The manifest maps the [exit codes](error-codes.md) to outcomes: `0` succeeded, `1` failed, `2` crashed, `3` busy,
`130` cancelled.

ActionHub runs every task as `uv run --extra llm python main.py …` from the repository root. The
`llm` extra makes sure the environment has the `ollama` package; without it the LLM steps would be skipped.

ActionHub starts a run with two environment variables:

- **`ACTIONHUB_RUN_ID`** becomes the run's ID, in the log files, `tasks.json` and ActionHub alike.
- **`ACTIONHUB_EVENTS_FILE`** is where the run appends progress events, one JSON line each
  (`src/phonetic_validator/services/actionhub.py`). They are mapped from the run's own log events:

| Run's own event | ActionHub event |
|---|---|
| `run.start` | `run.started` |
| `batch.start` | sets the total to its word count |
| The first event of a new word | `item.started` (the word's `trace.id` and the word) |
| `item.result` | `item.finished` (`failed` only for a failed word, else `succeeded`), then `run.progress` |
| Any other WARNING or ERROR | `log` |
| `run.finish` | `run.finished`, its outcome from the exit code |

When `ACTIONHUB_EVENTS_FILE` isn't set, or the task is `word` or `status`, no events are written, so a run started
by hand behaves as it always did. The schemas and checks are copies in `contract/actionhub/`, kept in step by the
`actionhub-sync` skill; don't edit them here.

## Python API

### `phonetic_validator.lookup`

```python
def lookup(word: str, section: str = "", original: str = "") -> dict
```

Runs steps 2–7 on one word with a shared `PhoneticLookup` (LLM on, `config.json` settings). The first call
loads the dictionaries.

| Parameter | Description |
|---|---|
| `word` | The word as written (`"Bhairava"`, `"Shiva's"`) |
| `section` | A `_section_*` key; only matters for confirmed sections, and is LLM context |
| `original` | A current respelling; used as the `input` source |

Returns:

| Key | Type | Description |
|---|---|---|
| `word` | str | The word passed in |
| `respelling` | str | The value to use |
| `iast` | str | IAST of the chosen candidate; `""` unless `status == "generated"` |
| `ipa` | str | IPA of the chosen candidate; `""` unless generated |
| `confidence` | str | `low` / `medium` / `high`, or the status when not generated |
| `status` | str | `generated`, `manual`, `confirmed`, `skipped` |
| `sources` | list[str] | Agreeing sources; `[]` unless generated |
| `picked_by` | str | `"llm"` if the picker chose, else `""` |
| `origin` | str | `english` / `other` when skipped, else `""` |

Example:

```python
from phonetic_validator import lookup

result = lookup("bhairava")
result["respelling"]   # 'By-ruh-vuh'
result["confidence"]   # 'high'

lookup("Samantha")["status"]   # 'skipped' when the LLM calls it English; respelling is the original
```

Error handling: when Ollama is unavailable, the call still returns a result from the other sources (and
cached LLM answers). A missing required data file raises `FileNotFoundError` / `ValueError` from `load_json`.

### `phonetic_validator.api.PhoneticLookup`

```python
class PhoneticLookup:
    def __init__(self, use_llm: bool = True, cfg: Config | None = None, output_dir: Path | None = None): ...
    def lookup(self, word: str, section: str = "", original: str = "") -> dict: ...
```

Keep one instance so dictionaries load once.

```python
from pathlib import Path
from phonetic_validator.api import PhoneticLookup

offline = PhoneticLookup(use_llm=False, output_dir=Path("scratch"))
offline.lookup("rudra")["respelling"]   # 'Roo-druh'
```

Nothing is learned or written to `pronunciations*.json`. LLM caches in `output_dir` are read and updated.
Each lookup is logged as a `lookup.result` event in this package's own files in `log_dir`. Nothing, not even a
warning, goes to the calling app's log; the app logs its own side. The process is one `lookup` task in
`tasks.json`. `PhoneticLookup(..., client="Project-Rudra")` names the caller in the logs (default: the folder of
the script it runs)
([monitoring](../operations/monitoring.md#library-lookups)).

### `phonetic_validator.__version__`

The installed version (`"1.0.2"`), or `"0+unknown"` in a never-installed source checkout.

### `phonetic_validator.bootstrap`

| Function | Description |
|---|---|
| `run(input_path, output_dir=None, use_llm=True, cfg=None, logctx=None) -> PipelineResult` | Full pipeline |
| `build_pipeline(cfg, output_dir=None, use_llm=True, logctx=None) -> Pipeline` | Wire a pipeline |
| `build_word_steps(cfg, output_dir=None, use_llm=True, logctx=None) -> WordSteps` | Steps 2–7 only |
| `build_resolver(cfg) -> Resolver` | Sources without the LLM |
| `learn_from_output(output_dir=None, cfg=None, logctx=None) -> int` | Same as `--learn`; returns words added |

## Extension interfaces (`core/protocols.py`)

```python
@dataclass(frozen=True)
class Proposal:
    value: str          # IAST, or a respelling when is_iast is False
    source: str
    confidence: str     # "low" | "medium" | "high"
    is_iast: bool = True

class Source(Protocol):
    name: str
    def propose(self, key: str, original: str) -> list[Proposal]: ...

class HeadwordSource(Protocol):
    def has_headword(self, word: str) -> bool: ...

class LanguageModel(Protocol):
    def ask_json(self, system: str, user: str) -> dict | None: ...   # raises LlmError on failure

ModelFactory = Callable[[], LanguageModel | None]
```

## LLM contracts

Prompts: `data/prompts/llm_source.txt`, `data/prompts/llm_picker.txt`. The reply's first `{…}` JSON object is
parsed after removing `<think>` blocks.

| Step | User message | Expected JSON reply |
|---|---|---|
| LLM source | `Word: <word>` and optional `Topic: <section>` | `{"origin": "sanskrit", "iast": "bhairava", "reason": "…"}`; `origin` `english`/`other` means skip |
| LLM picker | `Word:` plus numbered candidates with respelling, IAST, IPA, sources, confidence | `{"pick": 1, "reason": "…"}` |
