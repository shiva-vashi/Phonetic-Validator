"""JSON file reading and writing shared by every module: UTF-8, indent=2, ensure_ascii=False, atomic writes."""
from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

REPLACE_ATTEMPTS = 10
REPLACE_DELAY_SECONDS = 0.5


def load_json(path: Path) -> Any:
    """The parsed file, for files the run can't do without (mapping tables, the input file).
    Raises OSError or ValueError if it is missing or not valid JSON."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_json(path: Path, default: Any = None) -> Any:
    """The parsed file, or `default` if it is missing or not valid JSON (with a warning). For optional files."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        log.warning("Could not read %s: %s", path, e)
        return default


def write_json(path: Path, data: Any) -> bool:
    """Write `data` atomically: to a temp file, then replace in one step, so a stopped run never leaves a
    half-written file. On Windows the replace fails while another program (editor, preview, antivirus) has the
    file open: retry for a few seconds, then give up with a warning. Returns whether the file was written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(tmp, path)
            log.debug("Wrote %s", path)
            return True
        except PermissionError:
            if attempt < REPLACE_ATTEMPTS - 1:
                time.sleep(REPLACE_DELAY_SECONDS)
    log.warning("Could not update %s (open in another program?); the next write will try again", path)
    return False


def load_prompt(path: Path) -> str:
    """A prompt text file, stripped of leading/trailing whitespace."""
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def load_cache(path: Path) -> dict[str, dict]:
    """A cache file's entries, without its `_note`; {} if it is missing or unreadable."""
    data = read_json(path, default={})
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def save_cache(path: Path, entries: dict[str, dict], note: str) -> None:
    """Write a cache file sorted by word, with `note` first. If the file is locked by another program the
    entries stay in memory and the next save writes them all."""
    write_json(path, {"_note": note, **dict(sorted(entries.items()))})


@contextmanager
def file_lock(path: str | Path, timeout: float = 15.0, stale_after: float = 120.0) -> Iterator[None]:
    """Hold `<path>.lock` while reading and rewriting `path`, so two processes (a run and an app calling
    lookup()) can't overwrite each other's changes. A lock older than `stale_after` seconds was left by a killed
    process."""
    lock = Path(f"{path}.lock")
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except (FileExistsError, PermissionError):  # PermissionError: Windows, while the lock is being deleted
            try:
                if time.time() - lock.stat().st_mtime > stale_after:
                    lock.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
        if time.monotonic() > deadline:
            raise TimeoutError(f"{path} is locked by another process (delete {lock} if nothing is running)")
        time.sleep(0.05)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def update_json(path: str | Path, change: Callable[[Any], Any], default: Any = None) -> Any:
    """Read `path` (or `default`), let `change` return the new data, and write it, all under file_lock().
    Use this instead of read_json + write_json whenever another process may change the file meanwhile."""
    with file_lock(path):
        data = change(read_json(Path(path), default=default))
        write_json(Path(path), data)
        return data
