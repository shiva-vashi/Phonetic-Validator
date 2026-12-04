"""The LLM source and LLM picker, with a scripted fake model instead of Ollama."""
from __future__ import annotations

import sys

import pytest

from phonetic_validator import llm_picker, llm_source
from phonetic_validator.config import get_config
from phonetic_validator.exceptions import LlmError
from phonetic_validator.llm_picker import LlmPicker
from phonetic_validator.llm_source import CLEANUP_VERSION, LlmSource, clean_iast
from phonetic_validator.ollama_client import parse_json_reply, save_cache, strip_thinking


class FakeModel:
    """Answers ask_json from a list; an Exception in the list is raised instead."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def ask_json(self, system, user):
        self.prompts.append(user)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def source_with(monkeypatch, tmp_path, *answers):
    model = FakeModel(*answers)
    monkeypatch.setattr(llm_source, "connect", lambda *a, **k: model)
    return LlmSource(get_config().resolver.enabled("llm")[0], tmp_path), model


# --- Reply parsing ----------------------------------------------------------------------------------------

def test_strip_thinking_and_parse_reply():
    assert strip_thinking("<think>hmm</think> {\"a\": 1}") == '{"a": 1}'
    assert strip_thinking("answer <think>unclosed") == "answer"
    assert parse_json_reply('<think>x</think>Sure: {"iast": "śiva"} done') == {"iast": "śiva"}
    assert parse_json_reply("no json here") is None
    assert parse_json_reply("{not json}") is None


@pytest.mark.parametrize("raw, cleaned", [
    ("br̥haspati", "bṛhaspati"),      # ISO 15919 ring-below r
    ("chāndōgya", "chāndogya"),       # ō -> o
    ("śaṅkara-ācārya", "śaṅkaraācārya"),  # hyphen removed
    ("  Kāla   Bhairava ", "kāla bhairava"),
    ("śivo’ham", "śivoham"),
])
def test_clean_iast(raw, cleaned):
    assert clean_iast(raw) == cleaned


# --- LLM source -------------------------------------------------------------------------------------------

def test_source_answer_is_cached_and_not_asked_again(monkeypatch, tmp_path):
    src, model = source_with(monkeypatch, tmp_path, {"iast": "Śiva", "reason": "r"})
    assert src.suggest("Shiva", "_section_gods")["iast"] == "śiva"
    assert "Topic: gods" in model.prompts[0]
    assert src.suggest("Shiva", "")["iast"] == "śiva" and len(model.prompts) == 1


def test_source_retries_once_with_a_hint_then_caches_the_rejection(monkeypatch, tmp_path):
    src, model = source_with(monkeypatch, tmp_path, {"iast": "चन्द्र"}, {"iast": "चन्द्र"})
    assert src.suggest("Chandra", "") is None
    assert "Devanagari" in model.prompts[1]
    assert src.cache["Chandra"] == {"iast": "", "rejected": "चन्द्र", "version": CLEANUP_VERSION}
    assert src.suggest("Chandra", "") is None and len(model.prompts) == 2


def test_source_retry_can_succeed(monkeypatch, tmp_path):
    src, _ = source_with(monkeypatch, tmp_path, {"iast": "चन्द्र"}, {"iast": "candra"})
    assert src.suggest("Chandra", "")["iast"] == "candra"


def test_source_repairs_an_old_rejection_without_asking(monkeypatch, tmp_path):
    save_cache(tmp_path / "llm_sources.json", {"Mrityu": {"iast": "", "rejected": "mr̥tyu"}}, "n")
    src, model = source_with(monkeypatch, tmp_path)
    assert src.suggest("Mrityu", "")["iast"] == "mṛtyu" and model.prompts == []


def test_source_call_failure_is_not_cached(monkeypatch, tmp_path):
    src, _ = source_with(monkeypatch, tmp_path, LlmError("timeout"))
    assert src.suggest("Shiva", "") is None and "Shiva" not in src.cache


def test_source_without_llm(monkeypatch, tmp_path):
    monkeypatch.setattr(llm_source, "connect", lambda *a, **k: None)
    assert LlmSource(get_config().resolver.enabled("llm")[0], tmp_path).suggest("Shiva", "") is None


# --- LLM picker -------------------------------------------------------------------------------------------

CANDIDATES = [
    {"respelling": "Roo-draa", "iast": "rudrā", "ipa": "", "sources": ["mw"], "confidence": "medium"},
    {"respelling": "Roo-druh", "iast": "rudra", "ipa": "", "sources": ["mw", "apte"], "confidence": "high"},
]


def picker_with(monkeypatch, tmp_path, *answers):
    model = FakeModel(*answers)
    monkeypatch.setattr(llm_picker, "connect", lambda *a, **k: model)
    return LlmPicker(tmp_path), model


def test_picker_pick_is_cached_by_iast(monkeypatch, tmp_path):
    picker, model = picker_with(monkeypatch, tmp_path, {"pick": 1, "reason": "short a"})
    assert picker.pick("Rudra", CANDIDATES)["iast"] == "rudra"
    reordered = [CANDIDATES[1], CANDIDATES[0]]
    assert picker.pick("Rudra", reordered)["pick"] == 0 and len(model.prompts) == 1


def test_picker_asks_again_when_the_picked_candidate_is_gone(monkeypatch, tmp_path):
    picker, model = picker_with(monkeypatch, tmp_path, {"pick": 1}, {"pick": 0})
    picker.pick("Rudra", CANDIDATES)
    assert picker.pick("Rudra", [CANDIDATES[0]])["pick"] == 0 and len(model.prompts) == 2


def test_picker_shows_input_candidate_without_iast(monkeypatch, tmp_path):
    picker, model = picker_with(monkeypatch, tmp_path, {"pick": 1})
    own = {"respelling": "Roo-druh", "iast": "", "ipa": "", "sources": ["input"], "confidence": "medium"}
    assert picker.pick("Rudra", [CANDIDATES[0], own])["respelling"] == "Roo-druh"
    assert "current value in the channel's file" in model.prompts[0]


@pytest.mark.parametrize("answer", [{"pick": 7}, {"pick": "one"}, None, LlmError("down")])
def test_picker_rejects_bad_answers(monkeypatch, tmp_path, answer):
    picker, _ = picker_with(monkeypatch, tmp_path, answer)
    assert picker.pick("Rudra", CANDIDATES) is None and "Rudra" not in picker.cache


# --- The Ollama client, with a fake `ollama` package ------------------------------------------------------

class FakeOllamaPackage:
    def __init__(self, reply=None, chat_error=None, client_error=None):
        self.reply, self.chat_error, self.client_error = reply, chat_error, client_error
        self.calls: list[dict] = []
        package = self

        class Client:
            def __init__(self, timeout):
                if package.client_error:
                    raise package.client_error

            def chat(self, **kwargs):
                package.calls.append(kwargs)
                if package.chat_error:
                    raise package.chat_error
                return {"message": {"content": package.reply}}

        self.Client = Client


def test_ollama_client_asks_and_parses(monkeypatch):
    from phonetic_validator.ollama_client import Ollama
    fake = FakeOllamaPackage(reply='<think>x</think>{"iast": "śiva"}')
    monkeypatch.setitem(sys.modules, "ollama", fake)
    client = Ollama(think=False)
    assert client.ask_json("sys", "user") == {"iast": "śiva"}
    assert fake.calls[0]["think"] is False and fake.calls[0]["model"] == get_config().llm.model


def test_ollama_call_failure_is_an_llm_error(monkeypatch):
    from phonetic_validator.ollama_client import Ollama
    monkeypatch.setitem(sys.modules, "ollama", FakeOllamaPackage(chat_error=TimeoutError("slow")))
    with pytest.raises(LlmError):
        Ollama().ask_json("sys", "user")


def test_connect_returns_none_when_ollama_is_unusable(monkeypatch):
    from phonetic_validator.ollama_client import connect
    monkeypatch.setitem(sys.modules, "ollama", FakeOllamaPackage(client_error=OSError("no server")))
    assert connect() is None
    monkeypatch.setitem(sys.modules, "ollama", None)          # import fails: package not installed
    assert connect() is None
