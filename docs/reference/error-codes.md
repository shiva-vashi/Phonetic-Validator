---
title: Error Codes
type: reference
version: 1.0.4
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Reference › Error Codes

# Error Codes

## Process exit codes

| Code | Name (`ops/run_log.py`) | Meaning |
|---|---|---|
| `0` | `OK` | Nothing failed |
| `1` | `FAILURES` | An ERROR was logged, or there's no input / the input file was not found (`input.missing` event) |
| `2` | `CRASHED` | Uncaught exception; stack trace in the `run.command` event |
| `3` | `BUSY` | Not run: another validate run holds the run lock (`task.busy` event; task status `busy` in `tasks.json`) |
| `130` | `INTERRUPTED` | Stopped with Ctrl+C (`run.interrupted` event; task status `interrupted`) |
| `2` | argparse | Invalid arguments |

## Exceptions (`core/exceptions.py`)

| Exception | Base | Raised when | Handled by |
|---|---|---|---|
| `ValidatorError` | `Exception` | Base type | — |
| `LlmUnavailable` | `ValidatorError` | `ollama` missing or client can't be created | `connect()` → `None`, LLM steps skipped |
| `LlmError` | `ValidatorError` | One chat call fails | LLM source / picker log a warning and skip |
| `ValueError` | built-in | Unknown source `type` | Run stops before processing |

## Event error codes

Failed LLM calls are WARNING events with `error.code`, for example `llm_unreachable` and `timeout`. The run
continues without that answer. A validate run with no input file sends an `input.missing` ERROR with
`error.code` `input_missing`. `--stress` without `scripts/stress_lookup.py` (an installed package) sends a
`stress.missing` ERROR with `error.code` `stress_missing`.

## Review reasons

| Reason | Meaning |
|---|---|
| `ambiguous` | Several candidates; confidence still low/medium |
| `single_guess` | Only one candidate, at low/medium |

## Word statuses

| Status | Meaning | Learned? | Reviewed? |
|---|---|---|---|
| `manual` | From `manual_overrides.json` | No | No |
| `confirmed` | In a confirmed section | No | No |
| `generated` | Produced by the pipeline | If ≥ `learning.min_confidence` and has IAST | If in `review_confidences` |
| `skipped` | LLM said English/other | No | No |
| `pending` | Not reached yet (run stopped) | No | No |
