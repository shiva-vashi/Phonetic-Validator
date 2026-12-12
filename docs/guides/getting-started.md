---
title: Getting Started
type: tutorial
version: 1.0.2
last_updated: 2026-12-11
---

[Docs](../INDEX.md) › Guides › Getting Started

# Getting Started

This tutorial takes you from a fresh clone to your first validated file.

## Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Windows | 10 / 11 | The documented commands use PowerShell |
| Python | 3.11 or later | Everything |
| Git | any | Cloning |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | current | Environment, dependencies, tests (`winget install astral-sh.uv`) |
| Ollama | current | LLM steps (optional) |
| `ollama` Python package | current | LLM steps (optional) |
| Disk space | ~100 MB | Dictionaries and indexes |

## Step 1: Install the package

From the project folder, create `.venv` with the package and the dev tools (pytest, coverage), as `uv.lock`
pins them:

```powershell
uv sync
```

With the LLM steps (adds the `ollama` package):

```powershell
uv sync --extra llm
```

Run the commands below with `uv run` in front (`uv run python main.py …`), or activate the environment once
with `.venv\Scripts\Activate.ps1`.

## Step 2: Build the dictionaries (once)

Downloads Monier-Williams (~50 MB) and Apte (~10 MB) and indexes their headwords:

```powershell
python main.py --build-dicts
```

## Step 3: Pull the LLM model (optional)

Start Ollama (tray icon visible), then:

```powershell
ollama pull qwen3:14b
```

Skip this step and use `--no-llm` if you don't need the LLM steps.

## Step 4: Check one word

```powershell
python main.py --word bhairava
```

Expected output:

```text
  Word: bhairava
  Candidates (2):
    [0] By-ruh-vaa               IAST=bhairavā  IPA=ˈbaɪɹəvɑː  sources=mw (medium)
    [1] By-ruh-vuh               IAST=bhairava  IPA=ˈbaɪɹəvə  sources=mw,apte,rule (high) <-- best
  Confidence: high
```

## Step 5: Validate the file

The input is `input_file` in `config.json` (`wordFiles/pronunciations.json`):

```powershell
python main.py --stats
```

The run prints a summary and writes to `output/`:

| File | Use it to |
|---|---|
| `pronunciations.json` | Drop into the channel folder |
| `pronunciations.review.json` | Review doubtful words |
| `pronunciations.meta.json` | See why each word got its value |

## Step 6: Verify

- The command exits with code `0`. Check with `$LASTEXITCODE`.
- `output/pronunciations.json` exists and has the same keys as the input.
- `logs/phonetic-validator.log` ends with a `run.finish` line.

## Common setup issues

| Symptom | Cause | Fix |
|---|---|---|
| `Source mw (DictionarySource): 0 entries — index not found at …, run: python main.py --build-dicts` | Dictionaries not built | Run step 2. |
| `ollama package not installed; skipping LLM steps` | Package missing | `uv sync --extra llm` |
| `Ollama unavailable (…)` or `llm_unreachable` warnings | Server not running | Start Ollama; check `ollama list`. |
| `no input: pass a path …` | No input path and no `input_file` | Pass a path or set `input_file`. |
| `ModuleNotFoundError: phonetic_validator` | Running from elsewhere without install | Run `uv run python main.py` from the project (after `uv sync`), or install the package. |
| Installed package can't find `config.json` | `PHONETIC_VALIDATOR_HOME` not set | See [deployment](../operations/deployment.md#environment-variables). |

Next: [Usage](usage.md) · [Development guide](development.md) · [Configuration](../reference/configuration.md)
