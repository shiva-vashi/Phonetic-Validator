"""Phonetic-Validator keeps ActionHub's task contract: task-manifest.json and the progress events of a run.

The contract's own checks are the copies in contract/actionhub/ (updated only by the actionhub-sync skill), so these
tests run without ActionHub's folder. They need the dev group's jsonschema and rfc3339-validator.
"""
from __future__ import annotations

import importlib.util
import json
import logging
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from conftest import needs_dictionaries
from phonetic_validator import cli, tasks
from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, ItemStatus, LogContext
from phonetic_validator.ops.run_log import BUSY, CRASHED, FAILURES, INTERRUPTED, OK, TEXT_LOG
from phonetic_validator.services import actionhub

REPO = Path(__file__).resolve().parent.parent
REGENERATE = "uv run python main.py --write-task-manifest"
RUN_ID = "ah-20261217-0600-3f2a"


def load_validate() -> ModuleType:
    """contract/actionhub/validate.py, imported by its path."""
    spec = importlib.util.spec_from_file_location("actionhub_validate", REPO / "contract" / "actionhub" / "validate.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validate = load_validate()
MANIFEST = json.loads((REPO / "task-manifest.json").read_text(encoding="utf-8"))
TASK_NAMES = [t["name"] for t in MANIFEST["tasks"]]


def manifest_task(name: str) -> dict[str, Any]:
    return next(t for t in MANIFEST["tasks"] if t["name"] == name)


def sample_inputs(task: dict[str, Any]) -> dict[str, Any]:
    """Every input of `task` set once: each required one, and each optional one, with a value of its type."""
    return {name: sample_value(spec) for name, spec in task["inputs"]["properties"].items()}


def sample_value(spec: dict[str, Any]) -> Any:
    if "enum" in spec:
        return spec["enum"][-1]
    return {"boolean": True, "integer": 3, "array": ["Sample", "words"]}.get(spec["type"], "Sample value")


def read_events(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture
def events_file(tmp_path, monkeypatch):
    """ACTIONHUB_EVENTS_FILE and ACTIONHUB_RUN_ID set as ActionHub sets them; returns the events file's path."""
    path = tmp_path / "events.jsonl"
    monkeypatch.setenv(actionhub.EVENTS_FILE_VAR, str(path))
    monkeypatch.setenv(actionhub.RUN_ID_VAR, RUN_ID)
    return path


@pytest.fixture
def no_actionhub(monkeypatch):
    monkeypatch.delenv(actionhub.EVENTS_FILE_VAR, raising=False)
    monkeypatch.delenv(actionhub.RUN_ID_VAR, raising=False)


# --- The manifest -----------------------------------------------------------------------------------------

def test_the_committed_manifest_follows_the_contract():
    assert validate.manifest_problems(MANIFEST) == []


def test_the_committed_manifest_is_what_the_task_declarations_write_now():
    assert MANIFEST == actionhub.task_manifest(), (
        f"task-manifest.json is out of date: run `{REGENERATE}` and keep the result")


def test_write_task_manifest_writes_two_space_json_with_a_final_newline(tmp_path):
    path = actionhub.write_task_manifest(tmp_path / "task-manifest.json")

    text = path.read_text(encoding="utf-8")
    assert text.endswith("}\n") and '\n  "app": {' in text
    assert json.loads(text) == actionhub.task_manifest()


def test_the_manifest_lists_every_task_once_in_order():
    assert TASK_NAMES == [t.name for t in tasks.TASKS]


def test_exit_codes_are_the_ones_a_run_returns():
    assert MANIFEST["invoke"]["exit_codes"] == {
        str(OK): "succeeded", str(FAILURES): "failed", str(CRASHED): "crashed", str(BUSY): "busy",
        str(INTERRUPTED): "cancelled"}


def test_only_validate_and_stress_take_the_run_lock_and_word_and_status_only_print():
    assert [t["name"] for t in MANIFEST["tasks"] if t.get("exclusive")] == ["validate", "stress"]
    assert [t["name"] for t in MANIFEST["tasks"] if t.get("prints_only")] == ["word", "status"]


# --- Every task's command line ----------------------------------------------------------------------------

@pytest.mark.parametrize("name", TASK_NAMES)
def test_every_input_of_a_task_reaches_the_parser(name):
    # Arrange
    inputs = sample_inputs(manifest_task(name))
    argv = validate.build_argv(MANIFEST, name, inputs)[len(MANIFEST["invoke"]["command"]):]

    # Act
    args = cli.build_parser().parse_args(argv)

    # Assert
    declared = {i.name: i for i in tasks.task(name).inputs}
    for input_name, value in inputs.items():
        expected = Path(value) if declared[input_name].path else value
        assert getattr(args, input_name) == expected, input_name


@pytest.mark.parametrize("name", [n for n in TASK_NAMES if n != "status"])
def test_a_task_s_command_line_runs_that_task(name, monkeypatch):
    # Arrange: status prints and returns before any run, so it's checked on its own below
    argv = validate.build_argv(MANIFEST, name, sample_inputs(manifest_task(name)))[len(MANIFEST["invoke"]["command"]):]
    started = []
    monkeypatch.setattr(cli, "run_command", lambda *a, **kw: started.append(kw["task"]) or OK)

    # Act
    cli.main(argv)

    # Assert
    assert started == [name]


def test_the_status_task_prints_without_starting_a_run(monkeypatch, capsys):
    argv = validate.build_argv(MANIFEST, "status", {})[len(MANIFEST["invoke"]["command"]):]
    started = []
    monkeypatch.setattr(cli, "run_command", lambda *a, **kw: started.append(kw["task"]) or OK)

    cli.main(argv)

    assert started == [] and capsys.readouterr().out


def test_the_parser_s_options_are_the_declared_ones():
    flags = {s for action in cli.build_parser()._actions for s in action.option_strings}
    declared = {f for t in tasks.TASKS for i in t.inputs for f in i.flags}
    selectors = {t.argv[0] for t in tasks.TASKS if t.argv and t.argv[0].startswith("--")}
    assert flags == declared | selectors | {"-h", "--help", "--write-task-manifest"}


# --- Progress events --------------------------------------------------------------------------------------

def fake_validate_run(handler: logging.Handler) -> None:
    """The log events a two-word validate run sends, with `handler` on the root logger as start_run puts it."""
    logger = logging.getLogger()
    saved = logger.level
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    try:
        root = LogContext(run_id=RUN_ID)
        root.info("Run started", "run.start", Category.RUN)
        batch = root.batch("validate", channel="input.json")
        batch.info("Validating 2 words", "batch.start", Category.BATCH, metadata={"words": 2})
        shiva = batch.item("Shiva", playlist="_section_gods")
        shiva.debug("Shiva: manual", "step.manual", Category.METHOD)
        shiva.item_result(ItemStatus.GENERATED, "[1/2] Shiva -> Shih-vuh")
        bad = batch.item("Rudra", playlist="_section_gods")
        bad.warning("Rudra: LLM failed", "llm_source.failed")
        bad.item_result(ItemStatus.FAILED, "[2/2] Rudra failed")
        root.info("Run finished", "run.finish", Category.RUN, metadata={"exit_code": FAILURES})
        root.info("Too late", "run.start", Category.RUN)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(saved)


def test_a_validate_run_s_events_follow_the_contract(tmp_path):
    path = tmp_path / "events.jsonl"

    fake_validate_run(actionhub.ActionHubEvents(path, RUN_ID))

    lines = path.read_text(encoding="utf-8").splitlines()
    assert validate.event_problems(lines) == []
    assert [e["event"] for e in read_events(path)] == [
        "run.started", "item.started", "item.finished", "run.progress", "item.started", "log", "item.finished",
        "run.progress", "run.finished"]


def test_words_become_items_with_a_stable_id_and_their_status(tmp_path):
    path = tmp_path / "events.jsonl"

    fake_validate_run(actionhub.ActionHubEvents(path, RUN_ID))

    finished = [e for e in read_events(path) if e["event"] == "item.finished"]
    assert [(e["item"]["name"], e["item"]["status"]) for e in finished] == [("Shiva", "succeeded"), ("Rudra", "failed")]
    assert finished[0]["item"]["id"].startswith("trk-") and finished[1]["error"]["message"] == "[2/2] Rudra failed"
    assert [e["progress"] for e in finished] == [{"done": 1, "total": 2}, {"done": 2, "total": 2}]


def test_run_finished_takes_its_outcome_from_the_exit_code_and_ends_the_file(tmp_path):
    path = tmp_path / "events.jsonl"

    fake_validate_run(actionhub.ActionHubEvents(path, RUN_ID))

    last = read_events(path)[-1]
    assert last["event"] == "run.finished" and last["outcome"] == "failed"


def test_a_real_learn_run_writes_valid_events_under_actionhub_s_run_id(events_file, tmp_path):
    # Arrange
    out = tmp_path / "out"
    out.mkdir()
    (out / "pronunciations.meta.json").write_text(json.dumps(
        {"A": {"status": "generated", "iast": "a", "confidence": "high"}}), encoding="utf-8")

    # Act
    cli.main(["--learn", "-o", str(out)])

    # Assert
    events = read_events(events_file)
    assert validate.event_problems(events_file.read_text(encoding="utf-8").splitlines()) == []
    assert events[0]["event"] == "run.started" and events[-1] == {**events[-1], "event": "run.finished",
                                                                    "outcome": "succeeded"}
    assert {e["run_id"] for e in events} == {RUN_ID}
    assert f"[{RUN_ID}]" in (get_config().log_path / TEXT_LOG).read_text(encoding="utf-8")


@needs_dictionaries
def test_a_real_validate_run_reports_every_word(events_file, tmp_path):
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"_section_x": "", "Shiva": "Shih-vuh", "Rudra": "Roo-druh"}), encoding="utf-8")

    cli.main([str(path), "-o", str(tmp_path / "out"), "--no-llm"])

    events = read_events(events_file)
    assert validate.event_problems(events_file.read_text(encoding="utf-8").splitlines()) == []
    assert [e["item"]["name"] for e in events if e["event"] == "item.finished"] == ["Shiva", "Rudra"]
    assert events[-1]["event"] == "run.finished" and events[-1]["progress"] == {"done": 2, "total": 2}


def test_a_prints_only_task_writes_no_events(events_file):
    cli.main(["--word", "Somethingmadeup"])

    assert not events_file.exists()


def test_no_events_without_actionhub(no_actionhub, tmp_path, monkeypatch):
    # Arrange: run in an empty folder so a stray events file would show
    out = tmp_path / "out"
    out.mkdir()
    (out / "pronunciations.meta.json").write_text("{}", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    before = set(tmp_path.rglob("*"))

    # Act
    cli.main(["--learn", "-o", str(out)])

    # Assert
    assert actionhub.from_environment("run", "learn") is None
    assert not [p for p in set(tmp_path.rglob("*")) - before if p.suffix == ".jsonl" and "logs" not in p.parts]
