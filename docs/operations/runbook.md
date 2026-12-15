---
title: Runbook
type: how-to
version: 1.0.2
last_updated: 2026-12-11
---

[Docs](../INDEX.md) › Operations › Runbook

# Runbook

## Routine: full validation

1. Make sure Ollama is running (`ollama list`).
2. Run in the foreground, or in the background:

   ```powershell
   Start-Process python -ArgumentList '-u','main.py' -RedirectStandardError logs\full_run.log -WindowStyle Hidden
   ```

3. Watch progress (Ctrl+C stops watching only):

   ```powershell
   Get-Content logs\full_run.log -Tail 5 -Wait
   ```

4. Check one run is active:

   ```powershell
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' } | Select ProcessId, CreationDate
   ```

5. When finished, review `output/pronunciations.review.json`.

## Stop a run

Nothing is lost; a restart reuses cached LLM answers.

```powershell
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId }
```

## Incident playbooks

### LLM calls failing or slow

1. Check the log for `llm_unreachable` / `timeout`.
2. Is Ollama running? Is the model pulled (`ollama list`)?
3. For timeouts: set `think: false`, or raise `llm.timeout_seconds`.
4. Restart the run; finished words are cached.

### Many words wrongly skipped as English

1. Query `.meta.json` for `"origin"` entries.
2. Fix `data/prompts/llm_source.txt`. The prompt hash changes, so old skip verdicts are re-asked automatically.
3. Run `python scripts/stress_lookup.py` before a full run.

### Bad answers spreading through the learned list

1. Find entries in `data/learned_iast.json` (they include `sources` and `learned_on`).
2. Delete or correct them; promote verified ones to `known_iast.json`.
3. Rerun.

### Run exits with code 2

Find the `run.command` event in `phonetic-validator-events.jsonl` in the log folder
(`D:\Work\Meta data\Phonetic-Validator\Logs`); it holds the stack trace. `python main.py --status` shows the
task as `crashed`.

### Output file locked (Windows)

`write_json` retries on locks. If it still fails, close editors or sync tools holding `output/` files.

## Maintenance tasks

| Task | When | Command / action |
|---|---|---|
| Rebuild dictionaries | Dictionary URL change, or new dictionary | Delete `data/<name>.txt`/`_index.json`; `python main.py --build-dicts` |
| Fill learned list | After a run with learning off | `python main.py --learn` |
| Promote learned → known | Periodically | Move verified entries to `data/known_iast.json` |
| Prune caches | After prompt or model changes | Delete affected words in `output/llm_*.json` |
| Old logs | Automatic | Rotated nightly, kept `log_keep_days` |
| Old wheels | Optional | Delete from `D:\Work\.Python Custom Pkgs` |

## Monitoring and alerting

See [monitoring.md](monitoring.md). There are no automated alerts; check `run.finish` exit codes in Kibana.
