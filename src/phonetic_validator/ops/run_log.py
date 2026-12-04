"""Run logging: where events go, run.start / run.finish, and the exit code.

Each run writes to config.json's log_dir (default logs/):

    phonetic-validator.log              one readable line per event, with the run ID
    phonetic-validator-events.jsonl     one ECS document per event (core/events.py), for Filebeat -> Kibana

Both rotate at midnight and keep log_keep_days days. The events file name matches the YouTube Automation
Filebeat input (*events.jsonl*), so pointing log_dir at that project's log folder ships these events to the
same data stream without another Filebeat config.

Exit codes: 0 nothing failed, 1 an ERROR was logged, 2 the run crashed or was interrupted.
"""
from __future__ import annotations

import json
import logging
import platform
import subprocess
import sys
import time
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Callable

from phonetic_validator.core.events import Category, LogContext, Outcome, event_from_record, new_id, set_run_root

log = logging.getLogger(__name__)

TEXT_LOG = "phonetic-validator.log"
EVENTS_LOG = "phonetic-validator-events.jsonl"
TEXT_FORMAT = "%(asctime)s %(levelname)-7s [%(run_id)s] %(name)s: %(message)s"
CONSOLE_FORMAT = "%(levelname)s: %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
NOISY_LOGGERS = ("urllib3", "httpx", "httpcore")

OK, FAILURES, CRASHED = 0, 1, 2


class RunReport(logging.Handler):
    """What one run did. As a log handler it counts ERROR lines."""

    def __init__(self, command: str = "", run_id: str = ""):
        super().__init__(level=logging.ERROR)
        self.run_id = run_id or new_run_id()
        self.command = command
        self.started = time.monotonic()
        self.errors = 0
        self.crashed = False
        self.root = LogContext(run_id=self.run_id)

    def emit(self, record: logging.LogRecord) -> None:
        self.errors += 1

    @property
    def seconds(self) -> float:
        return time.monotonic() - self.started

    @property
    def exit_code(self) -> int:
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
              keep_days: int) -> RunReport:
    """Set up the console and both log files for one run, and send run.start."""
    stop_logging()
    report = RunReport(command)
    run_filter = RunIdFilter(report.run_id)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))
    handlers: list[logging.Handler] = [console, report]
    file_error = None
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        text_file = rotating(log_dir / TEXT_LOG, keep_days)
        text_file.setFormatter(logging.Formatter(TEXT_FORMAT, DATE_FORMAT))
        events_file = rotating(log_dir / EVENTS_LOG, keep_days)
        events_file.setFormatter(EcsFormatter(version))
        handlers += [text_file, events_file]
    except OSError as e:
        file_error = e

    root = logging.getLogger()
    for handler in handlers:
        handler.addFilter(run_filter)
        handler.run_log = True  # marks the handlers stop_logging() removes
        root.addHandler(handler)
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    logging.captureWarnings(True)

    set_run_root(report.root)
    if file_error:
        log.warning("Logging to the console only — can't write to %s: %s", log_dir, file_error)
    report.root.info(f"Run {report.run_id} started: {command or '(no arguments)'}", "run.start", Category.RUN,
                     metadata={"command": command, "python": platform.python_version(),
                               "platform": platform.platform(), "log_dir": str(log_dir)})
    return report


def finish_run(report: RunReport, counts: dict[str, int] | None = None) -> int:
    """Send run.finish, close the log files, and return the exit code."""
    exit_code = report.exit_code
    event = report.root.new_event(
        Category.RUN, "run.finish", outcome=Outcome.SUCCESS if exit_code == OK else Outcome.FAILURE,
        message=f"Run {report.run_id} finished with exit code {exit_code}",
        response_time_ms=round(report.seconds * 1000, 1),
        metadata={**(counts or {}), "errors": report.errors, "exit_code": exit_code},
    )
    report.root.send(event, logging.INFO if exit_code == OK else logging.WARNING)
    stop_logging()
    set_run_root(None)
    return exit_code


def run_command(log_dir: Path, command: str, work: Callable[[LogContext], dict[str, int] | None], *,
                keep_days: int, verbose: bool = False, version: str | None = None) -> int:
    """Run `work` inside a logged run and return its exit code. `work` gets the run's root log context and
    may return counts for run.finish. A crash or Ctrl+C is logged with its stack trace instead of escaping."""
    report = start_run(log_dir, command, verbose, code_version() if version is None else version,
                       keep_days=keep_days)
    counts = None
    try:
        counts = work(report.root)
    except BaseException as e:  # the run's last stop: logged once with its stack trace, then exit 2
        report.root.error(f"Run crashed: {type(e).__name__}: {e}", "run.command", exc=e)
        report.crashed = True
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


def console_only(verbose: bool) -> None:
    """Plain console logging, for commands that don't start a run (--word)."""
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format=CONSOLE_FORMAT,
                        stream=sys.stderr)
