"""The word-by-word pipeline (bootstrap, pipeline, steps, outputs, learning) and a golden end-to-end check.

Golden check: tests/fixtures/input.json is run without the LLM and every output file is compared with
tests/fixtures/golden/. After an intended change to the output (a new mapping rule, say), regenerate it:

    $env:UPDATE_GOLDEN = "1"; python -m pytest tests/test_pipeline.py; Remove-Item Env:UPDATE_GOLDEN
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from conftest import needs_dictionaries
from phonetic_validator import bootstrap
from phonetic_validator.bootstrap import learn_from_output, run
from phonetic_validator.core.candidates import Candidate, as_dict
from phonetic_validator.ops.learning import LearnedList
from phonetic_validator.ops.outputs import OutputWriter, PipelineResult
from phonetic_validator.ops.steps import HIDDEN_FROM_PICKER, Entry

FIXTURES = Path(__file__).parent / "fixtures"
OUTPUT_FILES = ["pronunciations.json", "pronunciations.validated.json", "pronunciations.meta.json",
                "pronunciations.review.json"]


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# --- Golden end-to-end ------------------------------------------------------------------------------------

@needs_dictionaries
def test_golden_output_without_llm(tmp_path):
    out = tmp_path / "out"
    run(FIXTURES / "input.json", out, use_llm=False)
    golden = FIXTURES / "golden"
    if os.environ.get("UPDATE_GOLDEN"):
        shutil.rmtree(golden, ignore_errors=True)
        shutil.copytree(out, golden)
    for name in OUTPUT_FILES:
        assert read(out / name) == read(golden / name), f"{name} differs from tests/fixtures/golden"


@needs_dictionaries
def test_output_keeps_input_order_notes_and_sections(tmp_path):
    out = tmp_path / "out"
    run(FIXTURES / "input.json", out, use_llm=False)
    source = read(FIXTURES / "input.json")
    dest = read(out / "pronunciations.json")
    assert list(dest) == list(source)
    assert all(dest[k] == v for k, v in source.items() if k.startswith("_"))


# --- With a fake LLM --------------------------------------------------------------------------------------

class FakeLlm:
    """LLM source answers come from `iast`; the picker picks the candidate from the input file."""

    def __init__(self, iast: dict[str, str]):
        self.iast = iast
        self.calls = 0

    def ask_json(self, system, user):
        self.calls += 1
        if "Candidates:" in user:
            lines = [ln for ln in user.splitlines() if ln.startswith("  ") and ":" in ln]
            pick = next(i for i, ln in enumerate(lines) if "sources=input" in ln)
            return {"pick": pick, "reason": "the channel's own value"}
        word = user.splitlines()[0].removeprefix("Word: ")
        return {"iast": self.iast.get(word, "zzz")}


def test_run_with_llm_steps(tmp_path, monkeypatch, isolated_data):
    data = {"_note": "n", "_section_test": "", "Somethingmadeup": "Sum-thing"}
    (tmp_path / "in.json").write_text(json.dumps(data), encoding="utf-8")
    fake = FakeLlm({"Somethingmadeup": "samthing"})
    monkeypatch.setattr(bootstrap, "connect", lambda *a, **k: fake)

    result = run(tmp_path / "in.json", tmp_path / "out")
    meta = result.meta["Somethingmadeup"]
    assert meta["picked_by"] == "llm" and result.stats["llm_source"] == 1 and result.stats["llm_picked"] == 1
    # The fake picks the input candidate: medium one level up -> high, but it has no IAST to learn.
    assert meta["confidence"] == "high" and meta["respelling"] == "Sum-thing"
    assert not isolated_data.exists() or "somethingmadeup" not in read(isolated_data)
    assert (tmp_path / "out" / "llm_sources.json").exists() and (tmp_path / "out" / "llm_picks.json").exists()

    calls = fake.calls
    run(tmp_path / "in.json", tmp_path / "out")
    assert fake.calls == calls      # second run answers everything from the caches


# --- Steps ------------------------------------------------------------------------------------------------

def test_manual_override_and_confirmed_section(tmp_path, monkeypatch):
    data = {"_section_ok": "", "Keep": "Keep-me", "_section_other": "", "Fixed": "x"}
    (tmp_path / "in.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(bootstrap, "load_manual_overrides", lambda cfg: {"Fixed": "Fix-t"})
    monkeypatch.setattr(bootstrap, "load_confirmed_sections", lambda cfg: frozenset({"_section_ok"}))
    result = run(tmp_path / "in.json", tmp_path / "out", use_llm=False)
    assert result.entries["Keep"] == "Keep-me" and result.meta["Keep"]["status"] == "confirmed"
    assert result.entries["Fixed"] == "Fix-t" and result.meta["Fixed"]["status"] == "manual"


def test_picker_never_sees_learned_as_a_source():
    c = Candidate(iast="a", ipa="", respelling="A", sources=["learned", "mw"], confidence="high")
    assert as_dict(c, HIDDEN_FROM_PICKER)["sources"] == ["mw"]
    assert as_dict(c)["sources"] == ["learned", "mw"]


def test_should_learn_only_high_with_iast(tmp_path):
    learned = LearnedList(tmp_path / "learned.json", "high")
    with_iast = Candidate(iast="a", ipa="", respelling="A", sources=["mw"], confidence="high")
    no_iast = Candidate(iast="", ipa="", respelling="A", sources=["input"], confidence="high")
    assert learned.should_learn(Entry("w", "v", "", status="generated", chosen=with_iast, confidence="high"))
    assert not learned.should_learn(Entry("w", "v", "", status="generated", chosen=no_iast, confidence="high"))
    assert not learned.should_learn(Entry("w", "v", "", status="generated", chosen=with_iast, confidence="medium"))


def test_destination_file_keeps_original_below_the_overwrite_level(tmp_path):
    result = PipelineResult(
        entries={"_note": "n", "A": "New-a", "B": "New-b", "C": "Man"},
        meta={"A": {"status": "generated", "confidence": "high"}, "B": {"status": "generated", "confidence": "medium"},
              "C": {"status": "manual"}})
    original = {"_note": "n", "A": "old-a", "B": "old-b", "C": "old-c"}
    OutputWriter(tmp_path, "medium").write(result, original)
    assert read(tmp_path / "pronunciations.json") == {"_note": "n", "A": "New-a", "B": "New-b", "C": "Man"}
    OutputWriter(tmp_path, "high").write(result, original)
    assert read(tmp_path / "pronunciations.json")["B"] == "old-b"
    assert not (tmp_path / "pronunciations.review.json").exists()


def test_learn_from_output_adds_only_high_words_with_iast(tmp_path, isolated_data):
    (tmp_path / "pronunciations.meta.json").write_text(json.dumps({
        "A": {"status": "generated", "iast": "a", "confidence": "high", "sources": ["mw"]},
        "B": {"status": "generated", "iast": "b", "confidence": "medium"},
        "C": {"status": "generated", "iast": "", "confidence": "high"},
    }), encoding="utf-8")
    assert learn_from_output(tmp_path) == 1
    assert set(read(isolated_data)) == {"_note", "a"}
    assert learn_from_output(tmp_path) == 0
