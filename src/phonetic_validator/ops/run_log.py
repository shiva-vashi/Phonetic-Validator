"""Run logging: where events go, run.start / run.finish, the task record, and the exit code.

Each command writes to config.json's log_dir (on this machine "D:/Work/Meta data/Phonetic-Validator/Logs",
set in config.local.json):

    phonetic-validator.log              one readable line per event, with the run ID
    phonetic-validator-events.jsonl     one ECS document per event (core/events.py), for Filebeat -> Kibana
    tasks.json                          every command and library session, with its status (ops/task_tracker.py)

An app that calls lookup() writes its own pair per process (start_library_logging):

    phonetic-validator-lookup-<pid>.log
    phonetic-validator-lookup-<pid>-events.jsonl

The files rotate at midnight and keep log_keep_days days. They always get DEBUG events (each word's steps);
the console shows INFO and up, or DEBUG with -v. Metrics-Nest's Filebeat reads *events.jsonl* from every
app's Logs folder, so nothing else is needed to ship them.

Exit codes: 0 nothing failed, 1 an ERROR was logged, 2 the run crashed, 3 skipped because another validate run
was running, 130 stopped with Ctrl+C. WARNINGs don't change the exit code; they're counted in run.finish,
session.finish and tasks.json.
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Callable

from phonetic_validator.core.events import Category, LogContext, Outcome, event_from_record, new_id, set_run_root
from phonetic_validator.ops.task_tracker import TaskBusy, TaskRecord, TaskTracker

log = logging.getLogger(__name__)

TEXT_LOG = "phonetic-validator.log"
EVENTS_LOG = "phonetic-validator-events.jsonl"
TEXT_FORMAT = "%(asctime)s %(levelname)-7s [%(run_id)s] %(name)s: %(message)s"
CONSOLE_FORMAT = "%(levelname)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
LIBRARY_TEXT_LOG = "phonetic-validator-lookup-{pid}.log"
LIBRARY_EVENTS_LOG = "phonetic-validator-lookup-{pid}-events.jsonl"
LIBRARY_LOGGER = "phonetic_validator"
NOISY_LOGGERS = ("urllib3", "httpx", "httpcore")

OK, FAILURES, CRASHED, BUSY, INTERRUPTED = 0, 1, 2, 3, 130


class RunReport(logging.Handler):
    """What one run did. As a log handler it counts WARNING and ERROR lines."""

    def __init__(self, command: str = "", run_id: str = ""):
        super().__init__(level=logging.WARNING)
        self.run_id = run_id or new_run_id()
        self.command = command
        self.started = time.monotonic()
        self.errors = 0
        self.warnings = 0
        self.crashed = False
        self.interrupted = False
        self.busy = False
        self.root = LogContext(run_id=self.run_id)

    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            self.errors += 1
        else:
            self.warnings += 1

    @property
    def seconds(self) -> float:
        return time.monotonic() - self.started

    @property
    def exit_code(self) -> int:
        if self.busy:
            return BUSY
        if self.interrupted:
            return INTERRUPTED
        if self.crashed:
            return CRASHED
        return FAILURES if self.errors else OK


class RunIdFilter(logging.Filter):
    def __init__(self, run_id: str):
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.run_id = self.run_id
        return True


class EcsFormatter(logging.Formatter):
    """Formats every record, event or plain line, as one ECS JSON document."""

    def __init__(self, version: str = ""):
        super().__init__()
        self.version = version

    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(event_from_record(record).to_ecs(service_version=self.version), ensure_ascii=False)


def new_run_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{new_id(2)}"


def start_run(log_dir: Path, command: str = "", verbose: bool = False, version: str = "", *,
              keep_days: int, task: str = "") -> RunReport:
    """Set up the console and both log files for one run, and send run.start. Started by ActionHub, the run takes
    its ID from ACTIONHUB_RUN_ID and also writes progress events to ACTIONHUB_EVENTS_FILE (services/actionhub.py)."""
    global _command
    from phonetic_validator.services import actionhub
    stop_library_logging()
    stop_logging()
    report = RunReport(command, actionhub.environment_run_id())
    _command = report
    run_filter = RunIdFilter(report.run_id)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    console.setLevel(logging.DEBUG if verbose else logging.INFO)
    handlers: list[logging.Handler] = [console, report]
    events = actionhub.from_environment(report.run_id, task)
    if events is not None:
        handlers.append(events)
    file_error = None
    try:
        handlers += log_files(log_dir, TEXT_LOG, EVENTS_LOG, keep_days, version)
    except OSError as e:
        file_error = e

    root = logging.getLogger()
    for handler in handlers:
        handler.addFilter(run_filter)
        handler.run_log = True  # marks the handlers stop_logging() removes
        root.addHandler(handler)
    root.setLevel(logging.DEBUG)  # the files keep each word's DEBUG step events; the console filters its own
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.captureWarnings(True)

    set_run_root(report.root)
    if file_error:
        log.warning("Logging to the console only — can't write to %s: %s", log_dir, file_error)
    report.root.info(f"Run {report.run_id} started: {command or '(no arguments)'}", "run.start", Category.RUN,
                     metadata={"command": command, "python": platform.python_version(),
                               "platform": platform.platform(), "log_dir": str(log_dir), "task": task,
                               "pid": os.getpid(), "cwd": str(Path.cwd()), "package_version": package_version(),
                               "verbose": verbose})
    return report


def finish_run(report: RunReport, counts: dict[str, int] | None = None) -> int:
    """Send run.finish, close the log files, and return the exit code."""
    global _command
    exit_code = report.exit_code
    event = report.root.new_event(
        Category.RUN, "run.finish", outcome=Outcome.SUCCESS if exit_code == OK else Outcome.FAILURE,
        message=f"Run {report.run_id} finished with exit code {exit_code} ({report.errors} errors, "
                f"{report.warnings} warnings)",
        response_time_ms=round(report.seconds * 1000, 1),
        metadata=finish_metadata(counts, report),
    )
    report.root.send(event, logging.INFO if exit_code == OK else logging.WARNING)
    stop_logging()
    set_run_root(None)
    _command = None
    return exit_code


def finish_metadata(counts: dict[str, int] | None, report: RunReport) -> dict:
    """run.finish's metadata: the work's counts, then errors and exit_code; warnings too while a slot is free
    (a validate run's 8 counts fill them: its warnings are in the message and tasks.json)."""
    metadata = {**(counts or {}), "errors": report.errors, "exit_code": report.exit_code}
    if len(metadata) < 10:
        metadata["warnings"] = report.warnings
    return metadata


def log_settings(logctx: LogContext, settings: dict | None) -> None:
    """A config.load event: the settings the run uses (config.config_summary)."""
    if settings:
        logctx.info(f"Settings from {settings.get('files', '')} in {settings.get('root', '')}", "config.load",
                    Category.RUN, metadata=settings)


def log_abandoned(logctx: LogContext, tracker: TaskTracker) -> None:
    """A task.abandoned WARNING for each task found still marked running whose process is gone (killed, power
    loss). It carries that task's run_id, so filtering on the dead run shows how it ended."""
    try:
        abandoned = tracker.reap()
    except OSError as e:
        logctx.warning(f"Couldn't check for abandoned tasks: {e}", "task.track")
        return
    for record in abandoned:
        logctx.child(run_id=record.task_id).warning(
            f"Task {record.task} (run {record.task_id}, pid {record.pid}) was still marked running but its "
            f"process is gone: abandoned", "task.abandoned", Category.RUN,
            metadata={"task": record.task, "command": record.command, "inputs": ",".join(record.inputs),
                      "pid": record.pid, "host": record.host, "started_at": record.started_at,
                      "found_by": logctx.run_id})


def run_command(log_dir: Path, command: str, work: Callable[[LogContext], dict[str, int] | None], *,
                keep_days: int, verbose: bool = False, version: str | None = None,
                tracker: TaskTracker | None = None, task: str = "", inputs: list[str] | None = None,
                exclusive: bool = False, settings: dict | None = None) -> int:
    """Run `work` inside a logged run and return its exit code. `work` gets the run's root log context and
    may return counts for run.finish (at most 8, so they and errors and exit_code fit the 10 metadata slots).
    A crash is logged with its stack trace instead of escaping (exit 2); Ctrl+C as run.interrupted (exit 130).
    `settings` (config.config_summary) is logged as config.load.

    With a `tracker`, the run is recorded in tasks.json as task `task`; an `exclusive` task takes the run lock
    first and, if another exclusive task holds it, is skipped with exit code 3."""
    report = start_run(log_dir, command, verbose, code_version() if version is None else version,
                       keep_days=keep_days, task=task)
    logctx = report.root
    log_settings(logctx, settings)
    record = None
    if tracker is not None:
        log_abandoned(logctx, tracker)
        try:
            record = tracker.start(task, command, inputs or [], report.run_id, exclusive=exclusive)
            logctx.debug(f"Task {task} recorded in {tracker.history_path}", "task.start", Category.RUN,
                         metadata={"task": task, "exclusive": exclusive, "inputs": ",".join(inputs or []),
                                   "pid": record.pid, "host": record.host,
                                   "history": str(tracker.history_path)})
        except TaskBusy as busy:
            logctx.warning(f"Skipped: {busy}", "task.busy", Category.RUN,
                           metadata={"running_task": busy.running.task, "running_run_id": busy.running.task_id})
            report.busy = True
        except OSError as e:
            logctx.warning(f"Task tracking unavailable, running without the run lock: {e}", "task.track")
    counts = None
    if not report.busy:
        try:
            counts = work(logctx)
        except KeyboardInterrupt:
            logctx.warning("Run interrupted (Ctrl+C)", operation="run.interrupted", category=Category.RUN)
            report.interrupted = True
        except BaseException as e:  # the run's last stop: logged once with its stack trace, then exit 2
            logctx.error(f"Run crashed: {type(e).__name__}: {e}", "run.command", exc=e)
            report.crashed = True
    if record is not None and tracker is not None:
        try:
            tracker.finish(record, report.exit_code, {**(counts or {}), "errors": report.errors,
                                                      "warnings": report.warnings})
        except OSError as e:
            logctx.warning(f"Couldn't record the task's result: {e}", "task.track")
    return finish_run(report, counts)


def code_version() -> str:
    """The git commit being run, so a log line can be traced back to the code that wrote it."""
    try:
        out = subprocess.run(["git", "describe", "--always", "--dirty"],
                             cwd=Path(__file__).resolve().parent.parent.parent.parent,
                             capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip() or "unknown"


def stop_logging() -> None:
    """Remove and close the handlers start_run() added, so log files aren't held open."""
    root = logging.getLogger()
    for handler in [h for h in root.handlers if getattr(h, "run_log", False)]:
        root.removeHandler(handler)
        handler.close()
    logging.captureWarnings(False)


def rotating(path: Path, keep_days: int) -> TimedRotatingFileHandler:
    return TimedRotatingFileHandler(path, when="midnight", backupCount=keep_days, encoding="utf-8")


def log_files(log_dir: Path, text_name: str, events_name: str, keep_days: int,
              version: str) -> list[logging.Handler]:
    """The readable log and the ECS events file in `log_dir`, both at DEBUG. Raises OSError if they can't be
    opened."""
    log_dir.mkdir(parents=True, exist_ok=True)
    text_file = rotating(log_dir / text_name, keep_days)
    text_file.setFormatter(logging.Formatter(TEXT_FORMAT, DATE_FORMAT))
    events_file = rotating(log_dir / events_name, keep_days)
    events_file.setFormatter(EcsFormatter(version))
    return [text_file, events_file]


def console_only(verbose: bool) -> None:
    """Plain console logging, for commands that don't start a run (--status)."""
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format=CONSOLE_FORMAT,
                        stream=sys.stderr)


# --- Library sessions: an app calling lookup() ----------------------------------------------------------

class LibrarySession:
    """One process's use of the library: its own log files, a run ID and batch ID, and a task record in
    tasks.json that stays "running" until the process exits (then "done", or "failed" if an ERROR was logged).
    `client` names the calling app (app.channel of its events, the task's input)."""

    def __init__(self, log_dir: Path, keep_days: int, history_keep: int, version: str, client: str = "",
                 settings: dict | None = None):
        self.log_dir = log_dir
        self.client = client or client_name()
        self.version = version
        self.run_id = new_run_id()
        self.root = LogContext(run_id=self.run_id).batch("lookup", channel=self.client)
        self.counts: Counter = Counter()
        self.report = RunReport("lookup", self.run_id)
        self.handlers: list[logging.Handler] = [self.report]
        self.tracker: TaskTracker | None = None
        self.record: TaskRecord | None = None
        self.logger = logging.getLogger(LIBRARY_LOGGER)
        file_error = None
        try:
            pid = os.getpid()
            self.handlers += log_files(log_dir, LIBRARY_TEXT_LOG.format(pid=pid),
                                       LIBRARY_EVENTS_LOG.format(pid=pid), keep_days, version)
        except OSError as e:
            file_error = e
        run_filter = RunIdFilter(self.run_id)
        for handler in self.handlers:
            handler.addFilter(run_filter)
            self.logger.addHandler(handler)
        # Everything goes to this package's own files only: nothing reaches the calling app's handlers or log
        # folder. The app logs its own side of each call.
        self.saved = (self.logger.level, self.logger.propagate)
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False
        set_run_root(self.root)  # plain log lines outside a lookup carry the session's run and batch IDs

        if file_error:
            self.root.warning(f"Phonetic Validator: lookups aren't logged, can't write to {log_dir}: {file_error}",
                              "session.start", Category.RUN)
            return
        remove_old_library_logs(log_dir, keep_days)
        try:
            self.tracker = TaskTracker(log_dir, history_keep)
            log_abandoned(self.root, self.tracker)
            self.record = self.tracker.start("lookup", f"lookup() from {self.client}: {' '.join(sys.argv)}",
                                             [self.client], self.run_id, exclusive=False)
        except OSError as e:
            self.root.warning(f"Task tracking unavailable: {e}", "task.track")
        self.root.info(f"Library session {self.run_id} started for {self.client} in process {os.getpid()}",
                       "session.start", Category.RUN,
                       metadata={"client": self.client, "host_program": " ".join(sys.argv), "pid": os.getpid(),
                                 "cwd": str(Path.cwd()), "package_version": version,
                                 "python": platform.python_version(), "platform": platform.platform(),
                                 "log_dir": str(log_dir), "task": "lookup"})
        log_settings(self.root, settings)

    def count(self, status: str) -> None:
        self.counts["lookups"] += 1
        self.counts[status] += 1

    def stop(self) -> None:
        exit_code = self.report.exit_code
        self.root.send(self.root.new_event(
            Category.RUN, "session.finish", outcome=Outcome.SUCCESS if exit_code == OK else Outcome.FAILURE,
            message=f"Library session {self.run_id} finished: {self.counts['lookups']} lookups",
            response_time_ms=round(self.report.seconds * 1000, 1),
            metadata={**dict(self.counts.most_common(7)), "warnings": self.report.warnings,
                      "errors": self.report.errors, "exit_code": exit_code}))
        if self.tracker is not None and self.record is not None:
            try:
                self.tracker.finish(self.record, exit_code, {**self.counts, "errors": self.report.errors,
                                                             "warnings": self.report.warnings})
            except OSError:
                pass
        for handler in self.handlers:
            self.logger.removeHandler(handler)
            handler.close()
        self.logger.setLevel(self.saved[0])
        self.logger.propagate = self.saved[1]
        set_run_root(None)


_library: LibrarySession | None = None
_command: RunReport | None = None   # the command running in this process (start_run .. finish_run), if any


def command_running() -> bool:
    """Whether this process is running one of this package's own commands (then lookups log to its run)."""
    return _command is not None


def start_library_logging(log_dir: Path, *, keep_days: int, history_keep: int, client: str = "",
                          settings: dict | None = None) -> LibrarySession:
    """The process's library session, started on first use (or again if log_dir changed)."""
    global _library
    if _library is not None and _library.log_dir == log_dir:
        return _library
    stop_library_logging()
    _library = LibrarySession(log_dir, keep_days, history_keep, library_version(), client, settings)
    atexit.register(stop_library_logging)
    return _library


def stop_library_logging() -> None:
    """Finish the library session, if one is open: session.finish, the task record, and the files closed."""
    global _library
    session, _library = _library, None
    if session is not None:
        atexit.unregister(stop_library_logging)
        session.stop()


def client_name() -> str:
    """The calling app's name: the folder of the script it runs (Project-Rudra for its main.py), else the
    working folder's name (an app started through uvicorn or `python -m`)."""
    script = Path(sys.argv[0]) if sys.argv and sys.argv[0] else None
    if script is not None and script.suffix == ".py":
        return script.resolve().parent.name
    return Path.cwd().name or "python"


def package_version() -> str:
    """The package version from pyproject.toml as installed, or "0+unknown" in a never-installed checkout."""
    from phonetic_validator import __version__
    return __version__


def library_version() -> str:
    """The installed package's version: an app runs the package from site-packages, not this git checkout."""
    version = package_version()
    return version if version != "0+unknown" else code_version()


def remove_old_library_logs(log_dir: Path, keep_days: int) -> None:
    """Delete other processes' lookup logs older than keep_days: each process writes its own files, so their
    midnight rotation never removes the files of processes that have exited."""
    cutoff = time.time() - keep_days * 86400
    for path in log_dir.glob("phonetic-validator-lookup-*"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass
