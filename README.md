# Phonetic Validator

![version](https://img.shields.io/github/v/release/shiva-vashi/Phonetic-Validator)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![dependencies](https://img.shields.io/badge/runtime%20deps-none-lightgrey)

Phonetic Validator checks and regenerates Sanskrit word → respelling lists (for example
`"Bhairava": "By-ruh-vuh"`) so the Kokoro TTS voice reads them correctly. It resolves each word to its exact
IAST spelling from hand-checked lists, the Monier-Williams and Apte dictionaries, romanization rules and a
local LLM, scores the answers by agreement, and writes a drop-in `pronunciations.json` plus a short review list.

## Quick start

Needs [uv](https://docs.astral.sh/uv/getting-started/installation/) (`winget install astral-sh.uv`).
`uv sync` creates `.venv` with the package and the dev tools; `uv run` runs a command in it (or activate it
with `.venv\Scripts\Activate.ps1` and drop the `uv run`).

```powershell
uv sync
```

```powershell
uv run python main.py --build-dicts
```

```powershell
uv run python main.py --word bhairava
```

```powershell
uv run python main.py --stats
```

| Command | What it does |
|---|---|
| `python main.py [input.json]` | Full run on a word list (default: `input_file` in `config.json`) |
| `python main.py --word <word>` | Show every source's candidates for one word (no LLM) |
| `python main.py --build-dicts` | Download and index the enabled dictionaries |
| `python main.py --stats` | Source and confidence breakdown |
| `python main.py --learn` | Add high-confidence words from the last run to `data/learned_iast.json` |
| `--no-llm`, `-o <dir>`, `-v` | Skip LLM steps, set output folder, verbose logging |

Results land in `output/`. For the LLM steps, install [Ollama](https://ollama.com), run `ollama pull qwen3:14b`
and `uv sync --extra llm`; otherwise add `--no-llm`.

From another Python app:

```python
from phonetic_validator import lookup
lookup("bhairava")["respelling"]   # 'By-ruh-vuh'
```

To install a published GitHub release (wheel) on this machine:

```powershell
python scripts/install_release.py
```

Add a version (`python scripts/install_release.py 1.0.3`) for a specific release, or
`--python <path to python.exe>` to install into another app's environment.

## Fix a wrong word

If the IAST spelling is wrong, add the correct spelling to `data/known_iast.json`.
If the word must sound exactly a certain way, add its respelling to `data/manual_overrides.json`.
See [docs/guides/usage.md](docs/guides/usage.md) for details.

## Documentation

| Area | Link |
|---|---|
| Documentation home | [docs/INDEX.md](docs/INDEX.md) |
| Getting started | [docs/guides/getting-started.md](docs/guides/getting-started.md) |
| Everyday usage | [docs/guides/usage.md](docs/guides/usage.md) |
| Architecture (Arc42) | [docs/architecture/01-introduction.md](docs/architecture/01-introduction.md) |
| CLI and Python API | [docs/reference/api-reference.md](docs/reference/api-reference.md) |
| Configuration | [docs/reference/configuration.md](docs/reference/configuration.md) |
| Deployment and releases | [docs/operations/deployment.md](docs/operations/deployment.md) |
| Troubleshooting | [docs/guides/troubleshooting.md](docs/guides/troubleshooting.md) |

## Project structure

```text
Phonetic-Validator/
├── main.py                  entry point for a source checkout
├── config.json              settings (config.local.json overrides)
├── src/phonetic_validator/  package: core, ops, sources, phonetics, services, utilities
├── data/                    mappings, word lists, prompts, dictionaries, learned list
├── wordFiles/               default input
├── output/                  results and LLM caches
├── scripts/                 release.py, install_release.py, stress_lookup.py
├── tests/                   pytest suite and golden files
├── docs/                    documentation
└── .github/                 CI, release and Dependabot workflows; doc/test prompts
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE). Downloaded dictionary data from the Cologne Digital Sanskrit Lexicon keeps its
own terms.
