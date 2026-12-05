---
title: API Reference
type: reference
version: 1.0.2
last_updated: 2026-12-05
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
| `--word WORD` | — | Print every source's candidates for one word (no LLM, no log files) and exit |
| `--build-dicts` | — | Download and index every enabled dictionary source, then exit |
| `--stats` | off | After a run, print counts by agreeing sources and by confidence |
| `--no-llm` | off | Skip the LLM source and the LLM picker |
| `--learn` | — | Add `high` words from `output/pronunciations.meta.json` to the learned list, then exit |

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

Nothing is learned, logged or written to `pronunciations*.json`. LLM caches in `output_dir` are read and updated.

### `phonetic_validator.__version__`

The installed version (`"1.0.2"`), or `"0+unknown"` in a never-installed source checkout.

### `phonetic_validator.bootstrap`

| Function | Description |
|---|---|
| `run(input_path, output_dir=None, use_llm=True, cfg=None, logctx=None) -> PipelineResult` | Full pipeline |
| `build_pipeline(cfg, output_dir=None, use_llm=True) -> Pipeline` | Wire a pipeline |
| `build_word_steps(cfg, output_dir=None, use_llm=True) -> WordSteps` | Steps 2–7 only |
| `build_resolver(cfg) -> Resolver` | Sources without the LLM |
| `learn_from_output(output_dir=None, cfg=None) -> int` | Same as `--learn`; returns words added |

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
