"""Run logging and the ECS events shipped to the YouTube Automation data stream."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from phonetic_validator.cli import main
from phonetic_validator.config import get_config
from phonetic_validator.core.events import Category, LogContext, LogEvent
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.ops.run_log import EVENTS_LOG, run_command
from test_llm import source_with

REF_TEMPLATE = (Path(__file__).resolve().parents[2] / "Youtube Automation" / "deploy" / "elastic" /
                "index-template.json")


def read_events(log_dir: Path) -> list[dict]:
    return [json.loads(line) for line in (log_dir / EVENTS_LOG).read_text(encoding="utf-8").splitlines()]


def by_action(events: list[dict], action: str) -> list[dict]:
    return [e for e in events if e["event"]["action"] == action]


def run_input(tmp_path: Path) -> list[dict]:
    path = tmp_path / "in.json"
    path.write_text(json.dumps({"_section_deities": "", "Somethingmadeup": "Sum-thing"}), encoding="utf-8")
    main([str(path), "-o", str(tmp_path / "out"), "--no-llm"])
    return read_events(get_config().log_path)


def test_a_run_writes_ecs_events_with_run_batch_and_word_ids(tmp_path):
    events = run_input(tmp_path)

    assert {e["service"]["name"] for e in events} == {"phonetic-validator"}
    assert len({e["app"]["run_id"] for e in events}) == 1
    assert [e["event"]["action"] for e in events if e["event"]["dataset"] in ("run", "batch", "item")] == [
        "run.start", "batch.start", "item.result", "batch.validate", "run.finish"]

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
    assert list(events[0].metadata) == ["prompt_chars", "answered"]
    assert events[0].logger == "phonetic_validator.services.ollama_client"


def test_a_failed_llm_call_is_a_warning_with_an_error_code(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.INFO)
    src, _ = source_with(monkeypatch, tmp_path, LlmError("connection refused"))
    assert src.suggest("Shiva", "") is None

    [record] = [r for r in caplog.records if getattr(r, "event", None) and r.event.operation == "ollama.chat"]
    assert record.levelno == logging.WARNING
    assert record.event.outcome == "failure" and record.event.error.code == "llm_unreachable"


@pytest.mark.skipif(not REF_TEMPLATE.is_file(), reason="YouTube Automation repo not next to this one")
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
