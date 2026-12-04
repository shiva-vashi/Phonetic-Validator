"""The library entry point other apps call: phonetic_validator.lookup."""
from __future__ import annotations

from phonetic_validator import api
from phonetic_validator.api import PhoneticLookup
from phonetic_validator.config import get_config
from phonetic_validator.ops.steps import WordSteps


def test_lookup_without_llm_matches_word_steps(tmp_path):
    out = tmp_path / "out"
    result = PhoneticLookup(use_llm=False, output_dir=out).lookup("shiva")
    assert result["status"] == "generated"
    assert result["word"] == "shiva"
    assert result["respelling"] and result["iast"] and result["ipa"]
    assert result["confidence"] in {"low", "medium", "high"}
    assert result["sources"]
    assert result["picked_by"] == ""
    assert not out.exists()  # nothing written


def test_manual_override_wins(tmp_path):
    finder = PhoneticLookup(use_llm=False, output_dir=tmp_path)
    finder.steps.manual = {"shiva": "SHEE-vuh"}
    result = finder.lookup("shiva")
    assert result == {"word": "shiva", "respelling": "SHEE-vuh", "iast": "", "ipa": "", "confidence": "manual",
                      "status": "manual", "sources": [], "picked_by": "", "origin": ""}


def test_confirmed_section_keeps_original(tmp_path):
    finder = PhoneticLookup(use_llm=False, output_dir=tmp_path)
    finder.steps.confirmed = frozenset({"names"})
    result = finder.lookup("shiva", section="names", original="Shee-vuh")
    assert (result["status"], result["respelling"]) == ("confirmed", "Shee-vuh")


def test_package_lookup_builds_one_shared_instance(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "default_lookup", None)
    built = []

    class Fake(PhoneticLookup):
        def __init__(self):
            built.append(1)
            super().__init__(use_llm=False, cfg=get_config(), output_dir=tmp_path)

    monkeypatch.setattr(api, "PhoneticLookup", Fake)
    from phonetic_validator import lookup
    assert lookup("shiva")["status"] == "generated"
    lookup("rama")
    assert built == [1]
    assert isinstance(api.default_lookup.steps, WordSteps)
