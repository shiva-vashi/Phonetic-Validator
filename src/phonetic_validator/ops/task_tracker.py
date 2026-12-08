"""Which tasks ran and which one is running now: <logs>/tasks.json (history) and <logs>/tasks.lock (run lock).

Every command is recorded here, and so is each process that uses the library (lookup()). Only one exclusive
task (a validate run) runs at a time. A second one gets TaskBusy instead of competing for Ollama and the
output files.
A task killed before it finished leaves its lock behind; the next start finds the process gone, marks the
record ABANDONED, and takes the lock.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from pathlib import Path

from phonetic_validator.utilities.files import file_lock, update_json, write_json

HISTORY_FILE = "tasks.json"
LOCK_FILE = "tasks.lock"
TAKEOVER_FILE = "tasks.takeover"    # file_lock() guards it as tasks.takeover.lock
FRESH_LOCK_SECONDS = 5.0            # a lock with no owner yet is being written, not stale


class TaskStatus:
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CRASHED = "crashed"
    BUSY = "busy"            # not started: another exclusive task held the lock
    ABANDONED = "abandoned"  # still marked running, but its process is gone (killed, power loss)
    INTERRUPTED = "interrupted"  # stopped with Ctrl+C

    BY_EXIT_CODE = {0: DONE, 1: FAILED, 2: CRASHED, 3: BUSY, 130: INTERRUPTED}


BUSY_EXIT_CODE = 3  # the exit code of a task skipped because another exclusive task held the lock


@dataclass
class TaskRecord:
    task_id: str             # the run_id: the same ID as app.run_id on every log event of the run
    task: str
    command: str = ""
    inputs: list[str] = field(default_factory=list)  # the input files the task read
    pid: int = 0
    pid_started: int | None = None  # the process's start time, so a reused PID isn't mistaken for it
    host: str = ""
    exclusive: bool = True
    status: str = TaskStatus.RUNNING
    started_at: str = ""
    finished_at: str = ""
    exit_code: int | None = None
    counts: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> TaskRecord:
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})

    def describe(self) -> str:
        """One line for --status and the 'busy' warning."""
        where = f" [{', '.join(self.inputs)}]" if self.inputs else ""
        ended = f" → {self.finished_at}" if self.finished_at else ""
        code = f" exit {self.exit_code}" if self.exit_code is not None else ""
        done = ", ".join(f"{n} {s.replace('_', ' ')}" for s, n in self.counts.items() if n)
        return (f"{self.status.upper():<9} {self.task}{where} {self.started_at}{ended}{code}"
                f"{' — ' + done if done else ''} (run {self.task_id}, pid {self.pid})")


class TaskBusy(Exception):
    def __init__(self, running: TaskRecord):
        super().__init__(f"Another task is running: {running.describe()}")
        self.running = running


class TaskTracker:
    def __init__(self, logs_dir: Path, keep: int):
        self.logs_dir = Path(logs_dir)
        self.history_path = self.logs_dir / HISTORY_FILE
        self.lock_path = self.logs_dir / LOCK_FILE
        self.keep = keep

    def start(self, task: str, command: str, inputs: list[str], run_id: str,
              exclusive: bool = True) -> TaskRecord:
        """Record the task as running. An exclusive task takes the run lock first; if another live task
        holds it, a BUSY record is written and TaskBusy is raised."""
        record = TaskRecord(task_id=run_id, task=task, command=command, inputs=list(inputs),
                            pid=os.getpid(), pid_started=process_started(os.getpid()), host=socket.gethostname(), exclusive=exclusive, started_at=now())
        if exclusive:
            holder = self.acquire_lock(record)
            if holder is not None:
                record.status, record.finished_at = TaskStatus.BUSY, record.started_at
                record.exit_code = BUSY_EXIT_CODE
                self.save(record)
                raise TaskBusy(holder)
        self.save(record)
        return record

    def finish(self, record: TaskRecord, exit_code: int, counts: dict[str, int] | None = None) -> None:
        record.status = TaskStatus.BY_EXIT_CODE.get(exit_code, TaskStatus.FAILED)
        record.exit_code, record.finished_at = exit_code, now()
        record.counts = {k: v for k, v in (counts or {}).items() if v}
        self.save(record)
        if record.exclusive and self.lock_owner() == record.task_id:
            self.lock_path.unlink(missing_ok=True)

    def running(self) -> list[TaskRecord]:
        """Tasks still running: marked running, and (on this host) their process is alive. Changes nothing, so
        a dead task is left for the next run's reap(), which logs it."""
        return [r for r in self.history() if r.status == TaskStatus.RUNNING and not self.dead(r)]

    def dead(self, record: TaskRecord) -> bool:
        """A task of this host marked running whose process has exited."""
        return (record.status == TaskStatus.RUNNING and record.host == socket.gethostname()
                and not running(record.pid, record.pid_started))

    def history(self, limit: int | None = None) -> list[TaskRecord]:
        """Recorded tasks, newest first."""
        records = [TaskRecord.from_dict(d) for d in self.load()]
        records.reverse()
        return records[:limit] if limit else records

    def status_lines(self, limit: int = 10) -> list[str]:
        """What --status prints: the running tasks, then the last `limit` finished ones."""
        running = self.running()
        lines = ["Running now:" if running else "Nothing is running."]
        lines += [f"  {record.describe()}" for record in running]
        finished = [replace(r, status=TaskStatus.ABANDONED) if self.dead(r) else r for r in self.history(limit)
                    if r.status != TaskStatus.RUNNING or self.dead(r)]
        if finished:
            lines.append("Last runs:")
            lines += [f"  {record.describe()}" for record in finished]
        return lines

    def reap(self) -> list[TaskRecord]:
        """Mark RUNNING records of this host whose process has exited as ABANDONED, and drop a stale lock.
        Returns the records it marked, so the run that found them can log a task.abandoned event for each."""
        host = socket.gethostname()
        abandoned = []
        for record in self.history():
            if self.dead(record):
                record.status, record.finished_at = TaskStatus.ABANDONED, now()
                self.save(record)
                abandoned.append(record)
        owner = self.read_lock()
        if owner is not None and owner.get("host") == host and not running(owner.get("pid", 0), owner.get("pid_started")):
            self.lock_path.unlink(missing_ok=True)
        return abandoned

    # Lock

    def acquire_lock(self, record: TaskRecord) -> TaskRecord | None:
        """Take the lock for `record`. Returns the live holder's record if another task has it.

        A stale lock (its process is gone) is removed only under a short takeover guard, after reading it again:
        two processes that both find the same stale lock can't delete each other's fresh one, and only one of
        them then wins the O_EXCL create."""
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        for _ in range(3):
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                owner = self.read_lock()
                holder = self.live_holder(owner, record.host)
                if holder is not None:
                    return holder
                self.reap()
                with file_lock(self.lock_path.with_name(TAKEOVER_FILE)):
                    if self.read_lock() == owner:
                        self.lock_path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"task_id": record.task_id, "task": record.task, "pid": record.pid,
                           "pid_started": record.pid_started,
                           "host": record.host, "started_at": record.started_at}, f)
            return None
        raise OSError(f"Couldn't take the run lock {self.lock_path}")

    def live_holder(self, owner: dict | None, host: str) -> TaskRecord | None:
        """The task holding the lock if it's still alive, else None (stale). A lock with no readable owner is
        held while it's younger than FRESH_LOCK_SECONDS: its creator may still be writing it."""
        if not owner:
            try:
                age = time.time() - self.lock_path.stat().st_mtime
            except OSError:
                return None
            return TaskRecord(task_id="", task="(starting)") if age < FRESH_LOCK_SECONDS else None
        alive = owner.get("host") != host or running(owner.get("pid", 0), owner.get("pid_started"))
        return (self.find(owner.get("task_id", "")) or TaskRecord.from_dict(owner)) if alive else None

    def read_lock(self) -> dict | None:
        try:
            return json.loads(self.lock_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def lock_owner(self) -> str:
        return (self.read_lock() or {}).get("task_id", "")

    # History

    def find(self, task_id: str) -> TaskRecord | None:
        return next((r for r in self.history() if r.task_id == task_id), None)

    def load(self) -> list[dict]:
        try:
            data = json.loads(self.history_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return data.get("tasks", []) if isinstance(data, dict) else []

    def save(self, record: TaskRecord) -> None:
        """Insert or update `record` and keep the newest `keep`: an atomic write under a file lock, so two
        tasks finishing at once don't drop each other's record."""
        def apply(data):
            records = data.get("tasks", []) if isinstance(data, dict) else []
            records = [d for d in records if d.get("task_id") != record.task_id] + [asdict(record)]
            return {"tasks": records[-self.keep:]}

        self.logs_dir.mkdir(parents=True, exist_ok=True)
        try:
            update_json(self.history_path, apply)
        except ValueError:  # an unreadable tasks.json: start a new history rather than stop every run
            write_json(self.history_path, apply({}))


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def running(pid: int, started: int | None = None) -> bool:
    """Whether the process that took the lock is still running: `pid` is alive and, when its start time was
    recorded, it's the same process (Windows reuses PIDs, so a new program could have the old number)."""
    if not pid_alive(pid):
        return False
    if started is None:
        return True
    now_started = process_started(pid)
    return now_started is None or now_started == started


def process_started(pid: int) -> int | None:
    """An opaque start-time value for `pid` (Windows FILETIME, or Linux clock ticks since boot), else None."""
    if pid <= 0:
        return None
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            times = [wintypes.FILETIME() for _ in range(4)]  # creation, exit, kernel, user
            if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
                return None
            return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        finally:
            kernel32.CloseHandle(handle)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return int(stat.rsplit(")", 1)[1].split()[19])  # field 22, starttime


def pid_alive(pid: int) -> bool:
    """Whether process `pid` is running. On Windows os.kill(pid, 0) would terminate it, so ask the API."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return kernel32.GetLastError() == 5  # access denied: it exists, owned by someone else
        try:
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
