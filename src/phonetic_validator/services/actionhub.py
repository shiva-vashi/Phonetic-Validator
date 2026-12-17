"""ActionHub, the shared task portal (task contract v1, a copy in contract/actionhub/): the task manifest it reads,
and the progress events a run writes for it.

task_manifest() builds task-manifest.json from tasks.TASKS; `python main.py --write-task-manifest` rewrites it.

ActionHub starts main.py with two environment variables: ACTIONHUB_RUN_ID, which becomes the run's ID (so the logs,
tasks.json and ActionHub name the run alike), and ACTIONHUB_EVENTS_FILE, the file to append progress events to, one
JSON object per line. When the events file isn't set, or the task only prints an answer (word, status), nothing
here runs: a run started by hand behaves as it always did. The events are mapped from the run's own log events
(core/events.py) by the log handler ActionHubEvents, which run_log.start_run adds:

    run.start                       -> run.started
    batch.start (its `words`)       -> sets progress.total
    the first event of a new word   -> item.started (the word's trace.id and the word)
    item.result                     -> item.finished (failed only for a failed item), then run.progress
    any other WARNING or ERROR      -> log
    run.finish                      -> run.finished, its outcome from `exit_code` (OUTCOMES); nothing after it is sent

Events are best effort: a failed write is reported on stderr by logging and doesn't stop the run. The exit code
still decides how ActionHub sees the run (the manifest's invoke.exit_codes, also OUTCOMES).
"""
from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from phonetic_validator.core.events import Category, ItemStatus, LogEvent
from phonetic_validator.ops.run_log import BUSY, CRASHED, FAILURES, INTERRUPTED, OK
from phonetic_validator.tasks import TASKS, TaskInput, TaskSpec, task

EVENTS_FILE_VAR = "ACTIONHUB_EVENTS_FILE"
RUN_ID_VAR = "ACTIONHUB_RUN_ID"
SCHEMA_VERSION = "1"
APP_NAME = "Phonetic-Validator"
APP_DESCRIPTION = "Validates and regenerates Sanskrit pronunciation lists as respellings for Kokoro TTS."
COMMAND = ["uv", "run", "--extra", "llm", "python", "main.py"]  # --extra llm: else uv leaves out ollama
MANIFEST_FILE = Path(__file__).resolve().parents[3] / "task-manifest.json"

# How ActionHub reads each exit code of main.py (ops/run_log.py).
OUTCOMES: dict[int, str] = {OK: "succeeded", FAILURES: "failed", CRASHED: "crashed", BUSY: "busy",
                            INTERRUPTED: "cancelled"}

MAX_MESSAGE = 2000


# --- The task manifest ------------------------------------------------------------------------------------

def task_manifest() -> dict[str, Any]:
    """task-manifest.json, as the contract's schema lays it out."""
    return {
        "schema_version": SCHEMA_VERSION,
        "app": {"name": APP_NAME, "description": APP_DESCRIPTION},
        "invoke": {"command": COMMAND, "exit_codes": {str(code): outcome for code, outcome in OUTCOMES.items()}},
        "tasks": [_task(t) for t in TASKS],
    }


def _task(spec: TaskSpec) -> dict[str, Any]:
    placed = {arg.strip("{}?") for arg in spec.argv if arg.startswith("{")}
    inputs: dict[str, Any] = {"type": "object",
                              "properties": {i.name: _input(i, i.name in placed) for i in spec.inputs}}
    if spec.required:
        inputs["required"] = list(spec.required)
    entry: dict[str, Any] = {"name": spec.name, "description": spec.description, "category": spec.category,
                             "argv": list(spec.argv), "inputs": inputs}
    if spec.exclusive:
        entry["exclusive"] = True
    if spec.prints_only:
        entry["prints_only"] = True
    return entry


def _input(spec: TaskInput, placed: bool) -> dict[str, Any]:
    entry: dict[str, Any] = {"type": spec.type, "description": spec.description}
    if spec.type == "array":
        entry["items"] = {"type": "string"}
    if spec.choices:
        entry["enum"] = list(spec.choices)
    if spec.default is not None:
        entry["default"] = spec.default
    if not placed:
        kind = {"boolean": "switch", "array": "list"}.get(spec.type)
        entry["x-cli"] = {"flag": spec.flag, "kind": kind} if kind else {"flag": spec.flag}
    return entry


def write_task_manifest(path: Path | None = None) -> Path:
    """Write the manifest to `path` (default: task-manifest.json at the repository root): 2-space indent, UTF-8, a
    final newline."""
    path = path or MANIFEST_FILE
    path.write_text(json.dumps(task_manifest(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


# --- Progress events --------------------------------------------------------------------------------------

def environment_run_id() -> str:
    """The run ID ActionHub gave this run, or "" when ActionHub didn't start it."""
    return os.environ.get(RUN_ID_VAR, "").strip()


def from_environment(run_id: str, task_name: str) -> ActionHubEvents | None:
    """The handler that writes this run's progress events, or None when ACTIONHUB_EVENTS_FILE isn't set or the task
    only prints an answer."""
    path = os.environ.get(EVENTS_FILE_VAR, "").strip()
    spec = task(task_name)
    if not path or (spec is not None and spec.prints_only):
        return None
    return ActionHubEvents(Path(path), run_id)


class ActionHubEvents(logging.Handler):
    """A log handler that appends the contract's progress events for the run's own events to `path`."""

    def __init__(self, path: Path, run_id: str) -> None:
        super().__init__(level=logging.DEBUG)
        self.path = path
        self.run_id = run_id
        self._run_started = False
        self._finished = False            # run.finished is the last event
        self._started: set[str] = set()   # the words that already have their item.started
        self._done = 0
        self._total: int | None = None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            lines = [json.dumps(e, ensure_ascii=False) + "\n" for e in self._events(record)]
            if lines:
                with self.path.open("a", encoding="utf-8") as f:
                    f.writelines(lines)
        except Exception:
            self.handleError(record)

    def _events(self, record: logging.LogRecord) -> Iterator[dict[str, Any]]:
        if self._finished:
            return
        event = getattr(record, "event", None)
        if not isinstance(event, LogEvent):
            if record.levelno >= logging.WARNING:
                yield self._log(record.levelno, record.getMessage())
            return
        operation = event.operation
        if operation == "run.start":
            if not self._run_started:
                self._run_started = True
                yield self._event("run.started")
            return
        if operation == "run.finish":
            self._finished = True
            code = event.metadata.get("exit_code")
            outcome = OUTCOMES.get(code, "failed") if isinstance(code, int) else "failed"
            yield self._event("run.finished", outcome=outcome, progress=self._progress())
            return
        if operation == "batch.start" and isinstance(event.metadata.get("words"), int):
            self._total = event.metadata["words"]
        if event.tracking_id and event.topic and event.category != Category.RUN:
            yield from self._item_started(event)
        if operation == "item.result":
            yield from self._item_finished(event)
        elif record.levelno >= logging.WARNING:
            yield self._log(record.levelno, event.message or record.getMessage())

    def _item_started(self, event: LogEvent) -> Iterator[dict[str, Any]]:
        if event.tracking_id not in self._started:
            self._started.add(event.tracking_id)
            yield self._event("item.started", item=_item(event))

    def _item_finished(self, event: LogEvent) -> Iterator[dict[str, Any]]:
        self._done += 1
        progress = self._progress()
        failed = event.item_status == ItemStatus.FAILED
        finished = self._event("item.finished", item={**_item(event), "status": "failed" if failed else "succeeded"},
                               progress=progress)
        if failed:
            finished["error"] = {"message": _message(event.error.message if event.error else event.message)}
        yield finished
        yield self._event("run.progress", progress=progress)

    def _log(self, levelno: int, message: str) -> dict[str, Any]:
        return self._event("log", level="error" if levelno >= logging.ERROR else "warning", message=_message(message))

    def _progress(self) -> dict[str, Any]:
        return {"done": self._done, "total": self._total}

    def _event(self, name: str, **fields: Any) -> dict[str, Any]:
        return {"schema_version": SCHEMA_VERSION, "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                "run_id": self.run_id, "event": name, **fields}


def _item(event: LogEvent) -> dict[str, str]:
    """The contract's item for one word: its trace.id, the same on every run, and the word."""
    return {"id": event.tracking_id, "name": event.topic}


def _message(text: str) -> str:
    return (text.splitlines()[0] if text else "")[:MAX_MESSAGE]
