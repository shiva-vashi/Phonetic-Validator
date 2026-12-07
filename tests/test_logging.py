"""Run logging, the task history, library lookup logging, and the ECS events shipped through Metrics-Nest."""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
from pathlib import Path

from phonetic_validator.cli import main
from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, LogContext, LogEvent
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.ops.run_log import BUSY, EVENTS_LOG, run_command
from phonetic_validator.ops.task_tracker import TaskTracker
from test_llm import source_with

# A copy of Metrics-Nest's elasticsearch/index-template.json: copy it again when that one changes.
REF_TEMPLATE = Path(__file__).resolve().parent / "data" / "index-template.json"


def read_events(log_dir: Path, name: str = EVENTS_LOG) -> list[dict]:
    return [json.loads(line) for line in (log_dir / name).read_text(encoding="utf-8").splitlines()]


def by_action(events: list[dict], action: str) -> list[dict]:
    return [e for e in events if e["event"]["action"] == action]


def run_input(tmp_path: Path) -> list[dict]:
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"_section_deities": "", "Somethingmadeup": "Sum-thing"}), encoding="utf-8")
    main([str(path), "-o", str(tmp_path / "out"), "--no-llm"])
    return read_events(get_config().log_path)


def test_a_run_writes_ecs_events_with_run_batch_and_word_ids(tmp_path):
    events = run_input(tmp_path)

    assert {e["service"]["name"] for e in events} == {"Phonetic-Validator"}
    assert len({e["app"]["run_id"] for e in events}) == 1
    assert [e["event"]["action"] for e in events if e["event"]["dataset"] in ("run", "batch", "item")] == [
        "run.start", "task.start", "batch.start", "item.result", "batch.validate", "run.finish"]

    item = by_action(events, "item.result")[0]
    assert item["trace"]["id"].startswith("trk-")
    assert item["app"]["channel"] == "in.json"
    assert item["app"]["playlist"] == "_section_deities"
    assert item["app"]["topic"] == "Somethingmadeup"
    assert item["app"]["item_status"] == "generated"
    assert item["app"]["metadataKey1Name"] == "status" and item["app"]["metadataKey2Name"] == "confidence"
    assert item["app"]["batch_id"].startswith("bat-validate-")

    finish = by_action(events, "run.finish")[0]
    assert finish["event"]["outcome"] == "success" and "duration" in finish["event"]


def test_a_word_keeps_its_trace_id_across_runs(tmp_path):
    first = by_action(run_input(tmp_path), "item.result")[0]["trace"]["id"]
    events = run_input(tmp_path)
    assert {e["trace"]["id"] for e in by_action(events, "item.result")} == {first}
    assert len({e["app"]["run_id"] for e in events}) == 2


def test_logged_errors_exit_1_and_crashes_exit_2(tmp_path):
    log_dir = tmp_path / "logs"
    assert run_command(log_dir, "ok", lambda ctx: None, keep_days=1, version="v") == 0
    def fail(ctx):
        ctx.error("boom", "x.y")
    assert run_command(log_dir, "err", fail, keep_days=1, version="v") == 1

    def crash(ctx):
        raise RuntimeError("kaput")
    assert run_command(log_dir, "crash", crash, keep_days=1, version="v") == 2

    crashed = by_action(read_events(log_dir), "run.command")[0]
    assert crashed["error"]["type"] == "RuntimeError" and "kaput" in crashed["error"]["stack_trace"]
    assert [e["app"]["metadataKey2Value"] for e in by_action(read_events(log_dir), "run.finish")] == ["0", "1", "2"]


def test_a_log_folder_that_cant_be_written_logs_to_the_console_only(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert run_command(blocker / "logs", "c", lambda ctx: None, keep_days=1, version="v") == 0


def llm_events(caplog) -> list[LogEvent]:
    return [r.event for r in caplog.records if getattr(r, "event", None) and r.event.operation == "ollama.chat"]


def test_each_llm_source_call_is_an_ollama_chat_event_with_its_attempt(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    src, _ = source_with(monkeypatch, tmp_path, {"iast": "शिव"}, {"iast": "śiva"})
    src.suggest("Shiva", "", LogContext(run_id="r", tracking_id="trk-1"))

    events = llm_events(caplog)
    assert [(e.category, e.llm.purpose, e.attempt, e.outcome) for e in events] == [
        (Category.LLM, "iast_source", 1, "success"), (Category.LLM, "iast_source", 2, "success")]
    assert all(e.tracking_id == "trk-1" and e.response_time_ms is not None for e in events)
    assert list(events[0].metadata) == ["prompt_chars", "answered", "prompt_version"]
    assert events[0].metadata["prompt_version"].startswith("iast_source@")
    assert events[0].logger == "phonetic_validator.services.ollama_client"


def test_a_failed_llm_call_is_a_warning_with_an_error_code(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    src, _ = source_with(monkeypatch, tmp_path, LlmError("connection refused"))
    assert src.suggest("Shiva", "") is None

    [record] = [r for r in caplog.records if getattr(r, "event", None) and r.event.operation == "ollama.chat"]
    assert record.levelno == logging.WARNING
    assert record.event.outcome == "failure" and record.event.error.code == "llm_unreachable"


def test_every_field_written_is_mapped_in_the_shared_index_template(tmp_path):
    template = json.loads(REF_TEMPLATE.read_text(encoding="utf-8"))
    mapped = set()

    def walk(props, prefix=""):
        for name, spec in props.items():
            if "properties" in spec:
                walk(spec["properties"], f"{prefix}{name}.")
            else:
                mapped.add(prefix + name)

    def leaves(doc, prefix=""):
        for key, value in doc.items():
            if isinstance(value, dict):
                yield from leaves(value, f"{prefix}{key}.")
            else:
                yield prefix + key

    walk(template["template"]["mappings"]["properties"])
    written = {leaf for e in run_input(tmp_path) for leaf in leaves(e)}
    assert written - mapped == set()


# --- run.finish, step events ----------------------------------------------------------------------------

def test_a_validate_runs_finish_event_fits_the_ten_metadata_slots(tmp_path):
    finish = by_action(run_input(tmp_path), "run.finish")[0]["app"]

    assert "metadataDropped" not in finish
    assert finish["metadataKey9Name"] == "errors"
    assert finish["metadataKey10Name"] == "exit_code" and finish["metadataKey10Value"] == "0"


def test_each_step_of_a_word_is_a_debug_event_with_its_trace_id(tmp_path):
    events = run_input(tmp_path)

    trace = by_action(events, "item.result")[0]["trace"]["id"]
    steps = [e for e in events if e["event"]["action"].startswith("step.")]
    assert [e["event"]["action"] for e in steps] == ["step.sources", "step.llm_source", "step.score", "step.pick"]
    assert {e["log"]["level"] for e in steps} == {"debug"}
    assert {e["trace"]["id"] for e in steps} == {trace}
    skipped = by_action(events, "step.llm_source")[0]["app"]
    assert (skipped["metadataKey1Value"], skipped["metadataKey2Value"]) == ("false", "LLM source off")


def test_a_run_logs_building_reading_and_writing(tmp_path):
    actions = {e["event"]["action"] for e in run_input(tmp_path)}

    assert {"steps.build", "input.read", "outputs.write"} <= actions


# --- tasks.json -----------------------------------------------------------------------------------------

def test_every_command_is_recorded_as_a_task_with_its_result(tmp_path):
    run_input(tmp_path)
    main(["--word", "shiva"])

    validate, word = TaskTracker(get_config().log_path, 10).history()[::-1]
    assert (validate.task, validate.status, validate.exit_code, validate.inputs) == ("validate", "done", 0, ["in.json"])
    assert validate.exclusive and validate.counts["generated"] == 1
    assert (word.task, word.status, word.exclusive) == ("word", "done", False)
    assert validate.task_id == by_action(read_events(get_config().log_path), "run.finish")[0]["app"]["run_id"]


def test_an_exclusive_task_is_skipped_with_exit_3_while_another_runs(tmp_path):
    log_dir = tmp_path / "logs"
    tracker = TaskTracker(log_dir, 10)
    tracker.start("validate", "first", [], "run-1")  # this process holds the run lock

    code = run_command(log_dir, "second", lambda ctx: None, keep_days=1, version="v",
                       tracker=tracker, task="validate", exclusive=True)

    assert code == BUSY
    assert tracker.find("run-1").status == "running"
    assert [(r.status, r.exit_code) for r in tracker.history() if r.task_id != "run-1"] == [("busy", BUSY)]
    assert by_action(read_events(log_dir), "task.busy")[0]["app"]["metadataKey2Value"] == "run-1"


def test_status_lists_the_last_tasks(tmp_path, capsys):
    run_input(tmp_path)
    capsys.readouterr()

    main(["--status"])

    out = capsys.readouterr().out
    assert "Nothing is running." in out and "DONE      validate [in.json]" in out


# --- Library lookups ------------------------------------------------------------------------------------

def library_events(log_dir: Path) -> list[dict]:
    from phonetic_validator.ops.run_log import LIBRARY_EVENTS_LOG
    return read_events(log_dir, LIBRARY_EVENTS_LOG.format(pid=os.getpid()))


def test_a_lookup_is_logged_in_the_packages_own_files_not_the_host_apps(tmp_path, caplog):
    from phonetic_validator.api import PhoneticLookup
    from phonetic_validator.ops.run_log import stop_library_logging
    caplog.set_level(logging.DEBUG)

    PhoneticLookup(use_llm=False, output_dir=tmp_path / "out", client="Project-Rudra").lookup("shiva", "deities")
    stop_library_logging()

    events = library_events(get_config().log_path)
    assert [e["event"]["action"] for e in events if e["event"]["dataset"] in ("run", "item")] == [
        "session.start", "lookup.result", "session.finish"]
    result = by_action(events, "lookup.result")[0]
    assert result["service"]["name"] == "Phonetic-Validator"
    assert (result["app"]["channel"], result["app"]["playlist"], result["app"]["topic"]) == (
        "Project-Rudra", "deities", "shiva")
    assert result["app"]["batch_id"].startswith("bat-lookup-")
    assert {e["app"]["batch_id"] for e in events} == {result["app"]["batch_id"]}
    assert by_action(events, "session.start")[0]["app"]["metadataKey1Value"] == "Project-Rudra"
    assert result["app"]["item_status"] == "generated" and "duration" in result["event"]
    assert {e["trace"]["id"] for e in events if e["event"]["action"].startswith("step.")} == {result["trace"]["id"]}
    assert not any(r.name.startswith("phonetic_validator") for r in caplog.records)  # nothing reached the host


def test_a_library_session_is_one_lookup_task_with_its_counts(tmp_path):
    from phonetic_validator.api import PhoneticLookup
    from phonetic_validator.ops.run_log import stop_library_logging
    finder = PhoneticLookup(use_llm=False, output_dir=tmp_path / "out")
    finder.lookup("shiva")
    finder.lookup("rama")

    assert TaskTracker(get_config().log_path, 10).history()[0].status == "running"
    stop_library_logging()

    [task] = TaskTracker(get_config().log_path, 10).history()
    assert (task.task, task.status, task.exclusive) == ("lookup", "done", False)
    assert task.counts == {"lookups": 2, "generated": 2}


def test_library_warnings_stay_out_of_the_host_apps_handlers(tmp_path):
    from phonetic_validator.ops.run_log import start_library_logging
    host = logging.handlers.BufferingHandler(10)
    logging.getLogger().addHandler(host)
    try:
        start_library_logging(tmp_path / "logs", keep_days=1, history_keep=10)
        logging.getLogger("phonetic_validator.services.ollama_client").warning("Ollama is down")
    finally:
        logging.getLogger().removeHandler(host)

    assert host.buffer == []
    assert "Ollama is down" in next((tmp_path / "logs").glob("phonetic-validator-lookup-*.log")).read_text("utf-8")


def test_a_lookup_inside_a_validate_run_logs_to_that_run(tmp_path):
    from phonetic_validator.api import PhoneticLookup
    log_dir = tmp_path / "logs"

    run_command(log_dir, "c", lambda ctx: PhoneticLookup(use_llm=False, output_dir=tmp_path).lookup("shiva"),
                keep_days=1, version="v")

    assert by_action(read_events(log_dir), "lookup.result")
    assert not list(log_dir.glob("phonetic-validator-lookup-*"))


def test_the_client_is_named_after_its_scripts_folder(monkeypatch, tmp_path):
    from phonetic_validator.ops.run_log import client_name
    monkeypatch.setattr("sys.argv", [str(tmp_path / "Project-Rudra" / "main.py")])
    assert client_name() == "Project-Rudra"
    monkeypatch.setattr("sys.argv", ["uvicorn"])
    monkeypatch.chdir(tmp_path)
    assert client_name() == tmp_path.name


def test_no_event_of_a_run_or_a_lookup_drops_metadata(tmp_path):
    from phonetic_validator.api import PhoneticLookup
    from phonetic_validator.ops.run_log import stop_library_logging
    events = run_input(tmp_path)
    PhoneticLookup(use_llm=False, output_dir=tmp_path / "out", client="c").lookup("shiva")
    stop_library_logging()

    events += library_events(get_config().log_path)
    assert [e["event"]["action"] for e in events if "metadataDropped" in e["app"]] == []
