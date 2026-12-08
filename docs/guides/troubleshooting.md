---
title: Troubleshooting
type: how-to
version: 1.0.2
last_updated: 2026-12-08
---

[Docs](../INDEX.md) › Guides › Troubleshooting

# Troubleshooting

## Common errors

| Message / symptom | Cause | Fix |
|---|---|---|
| `Source <name> (DictionarySource): 0 entries — index not found at …, run: python main.py --build-dicts` | Dictionary not indexed | `python main.py --build-dicts` |
| `ollama package not installed (pip install ollama); skipping LLM steps` | Package missing | `python -m pip install ollama` |
| `Ollama unavailable (…); skipping LLM steps` | Server down | Start Ollama |
| `LLM source failed for <word>: …` / `error.code: timeout` | Slow call | Raise `llm.timeout_seconds`, or set `think: false` |
| `LLM source: rejected answer for <word>` | Model gave non-IAST twice | Add a repair to `data/iast_cleanup.json` and bump its `version`, or add the word to `known_iast.json` |
| `LLM picker: invalid pick for <word>` | Model returned a bad index | Usually harmless; the scored best stays |
| `Unknown source type: <type> (source <name>)` | Typo in `config.json` | Use a registered type |
| `Input file not found: <file>` (exit 1, `input.missing` event) | Wrong input path | Check the path |
| Exit code `1` | An ERROR was logged | Search the log for `ERROR` |
| Exit code `2` | Crash | See the `run.command` event's stack trace |
| Exit code `130` | Stopped with Ctrl+C | Run it again: cached answers are reused |

## Wrong pronunciation for a word

1. Inspect the candidates: `python main.py --word <word>`.
2. Read its entry in `output/pronunciations.meta.json` (sources, `picked_by`, `llm_reason`, `origin`).
3. Fix in the right place:

| Problem | Fix |
|---|---|
| Wrong IAST everywhere | Add the correct IAST to `data/known_iast.json` |
| Right IAST, wrong respelling style | Tune `data/respelling_mapping.json` |
| Must sound exactly as written | Add to `data/manual_overrides.json` |
| Wrong LLM answer | Delete the word from `output/llm_sources.json` or `llm_picks.json`, or fix the prompt |
| Wrong learned entry | Delete or fix it in `data/learned_iast.json` |
| Word wrongly skipped as English | Add it to `known_iast.json`; consider a prompt change and a stress-test word |

## A word isn't updated in `pronunciations.json`

The destination file takes new values only at `high` confidence. Check `.review.json` or
`.validated.json`, or lower `pipeline.overwrite_min_confidence`.

## Debugging techniques

- `-v` shows DEBUG lines, including each LLM answer.
- `--no-llm` isolates the deterministic part.
- Use the API in a REPL: `PhoneticLookup(use_llm=False).lookup("rudra")`.
- Point `-o` at a scratch folder for a run with empty caches.

## Log analysis

```powershell
Select-String -Path "D:\Work\App Logs\Phonetic-Validator\Logs\phonetic-validator.log" -Pattern "WARNING|ERROR"
```

```powershell
Get-Content "D:\Work\App Logs\Phonetic-Validator\Logs\phonetic-validator-events.jsonl" | ConvertFrom-Json | Where-Object { $_.event.action -eq "run.finish" } | Select-Object -Last 1
```

What ran, and whether it finished: `python main.py --status`. A run that exits with code 3 was skipped
because another validate run was going.

KQL examples: [monitoring](../operations/monitoring.md#useful-kql).

## Escalation

Single-maintainer project: open an issue in the repository with the command, exit code, the word, and the
relevant `.meta.json` entry and log lines.
