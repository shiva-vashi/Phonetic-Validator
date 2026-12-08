"""The LLM source and LLM picker, with a scripted fake model instead of Ollama."""
from __future__ import annotations

import sys

import pytest

from phonetic_validator.config import get_config
from phonetic_validator.core.exceptions import LlmError
from phonetic_validator.ops.picker import LlmPicker
from phonetic_validator.services.ollama_client import parse_json_reply, strip_thinking
from phonetic_validator.sources.llm import LlmSource, clean_iast, cleanup
from phonetic_validator.utilities.files import save_cache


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
    return LlmSource(get_config().resolver.enabled("llm")[0], tmp_path, lambda: model), model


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
    src, model = source_with(monkeypatch, tmp_path, {"origin": "sanskrit", "iast": "Śiva", "reason": "r"})
    assert src.suggest("Shiva", "_section_gods")["iast"] == "śiva"
    assert "Topic: gods" in model.prompts[0]
    assert src.suggest("Shiva", "")["iast"] == "śiva" and len(model.prompts) == 1


def test_source_skips_english_words(monkeypatch, tmp_path):
    src, model = source_with(monkeypatch, tmp_path, {"origin": "english", "iast": None, "reason": "brand name"})
    result = src.suggest("Spotify", "")
    assert result["origin"] == "english" and not result["iast"]
    assert src.suggest("Spotify", "")["origin"] == "english" and len(model.prompts) == 1  # cached


def test_source_null_iast_is_not_the_word_none(monkeypatch, tmp_path):
    src, model = source_with(monkeypatch, tmp_path, {"origin": "sanskrit", "iast": None}, {"iast": "śiva"})
    assert src.suggest("Shiva", "")["iast"] == "śiva" and len(model.prompts) == 2


@pytest.mark.parametrize("origin", ["hindi", "pali", "Sanskrit (Vedic)", ""])
def test_source_only_english_or_other_skips(monkeypatch, tmp_path, origin):
    src, _ = source_with(monkeypatch, tmp_path, {"origin": origin, "iast": "śiva"})
    assert src.suggest("Shiva", "")["iast"] == "śiva"


def test_source_reasks_answers_from_before_origin(monkeypatch, tmp_path):
    save_cache(tmp_path / "llm_sources.json", {"Spotify": {"iast": "spotify", "reason": "r"}}, "n")
    src, model = source_with(monkeypatch, tmp_path, {"origin": "english", "iast": None})
    assert src.suggest("Spotify", "")["origin"] == "english" and len(model.prompts) == 1


def test_source_reasks_english_verdicts_from_an_older_prompt(monkeypatch, tmp_path):
    save_cache(tmp_path / "llm_sources.json",
               {"Shivaratri": {"iast": "", "origin": "english", "prompt": "old", "reason": "r"}}, "n")
    src, model = source_with(monkeypatch, tmp_path, {"origin": "sanskrit", "iast": "śivarātri"})
    assert src.suggest("Shivaratri", "")["iast"] == "śivarātri" and len(model.prompts) == 1


def test_prompt_counts_familiar_sanskrit_names_as_sanskrit():
    prompt = (get_config().data_path / "prompts" / "llm_source.txt").read_text(encoding="utf-8")
    assert "Shivaratri" in prompt and "however familiar" in prompt


def test_source_missing_prompt_file_fails_at_startup(tmp_path):
    with pytest.raises(FileNotFoundError):
        LlmSource(get_config().resolver.enabled("llm")[0], tmp_path, lambda: None, data_path=tmp_path)
    with pytest.raises(FileNotFoundError):
        LlmPicker(tmp_path, lambda: None, data_path=tmp_path)


def test_source_retries_once_with_a_hint_then_caches_the_rejection(monkeypatch, tmp_path):
    src, model = source_with(monkeypatch, tmp_path, {"iast": "चन्द्र"}, {"iast": "चन्द्र"})
    assert src.suggest("Chandra", "") is None
    assert "Devanagari" in model.prompts[1]
    assert src.cache["Chandra"] == {"iast": "", "rejected": "चन्द्र", "version": cleanup().version}
    assert src.suggest("Chandra", "") is None and len(model.prompts) == 2


def test_source_retry_can_succeed(monkeypatch, tmp_path):
    src, _ = source_with(monkeypatch, tmp_path, {"iast": "चन्द्र"}, {"iast": "candra"})
    assert src.suggest("Chandra", "")["iast"] == "candra"


def test_source_repairs_an_old_rejection_without_asking(monkeypatch, tmp_path):
    save_cache(tmp_path / "llm_sources.json", {"Mrityu": {"iast": "", "rejected": "mr̥tyu"}}, "n")
    src, model = source_with(monkeypatch, tmp_path)
    assert src.suggest("Mrityu", "")["iast"] == "mṛtyu" and model.prompts == []
    assert src.suggest("Mrityu", "")["iast"] == "mṛtyu" and model.prompts == []   # repair kept, not re-asked


def test_source_call_failure_is_not_cached(monkeypatch, tmp_path):
    src, _ = source_with(monkeypatch, tmp_path, LlmError("timeout"))
    assert src.suggest("Shiva", "") is None and "Shiva" not in src.cache


def test_source_without_llm(tmp_path):
    assert LlmSource(get_config().resolver.enabled("llm")[0], tmp_path, lambda: None).suggest("Shiva", "") is None


# --- LLM picker -------------------------------------------------------------------------------------------

CANDIDATES = [
    {"respelling": "Roo-draa", "iast": "rudrā", "ipa": "", "sources": ["mw"], "confidence": "medium"},
    {"respelling": "Roo-druh", "iast": "rudra", "ipa": "", "sources": ["mw", "apte"], "confidence": "high"},
]


def picker_with(monkeypatch, tmp_path, *answers):
    model = FakeModel(*answers)
    return LlmPicker(tmp_path, lambda: model), model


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
    from phonetic_validator.services.ollama_client import Ollama
    fake = FakeOllamaPackage(reply='<think>x</think>{"iast": "śiva"}')
    monkeypatch.setitem(sys.modules, "ollama", fake)
    client = Ollama(think=False)
    assert client.ask_json("sys", "user") == {"iast": "śiva"}
    assert fake.calls[0]["think"] is False and fake.calls[0]["model"] == get_config().llm.model
    assert fake.calls[0]["options"] == {"temperature": 0, "seed": 42}  # repeatable answers


def test_ollama_call_failure_is_an_llm_error(monkeypatch):
    from phonetic_validator.services.ollama_client import Ollama
    monkeypatch.setitem(sys.modules, "ollama", FakeOllamaPackage(chat_error=TimeoutError("slow")))
    with pytest.raises(LlmError):
        Ollama().ask_json("sys", "user")


def test_connect_returns_none_when_ollama_is_unusable(monkeypatch):
    from phonetic_validator.services.ollama_client import connect
    monkeypatch.setitem(sys.modules, "ollama", FakeOllamaPackage(client_error=OSError("no server")))
    assert connect() is None
    monkeypatch.setitem(sys.modules, "ollama", None)          # import fails: package not installed
    assert connect() is None


def test_an_ollama_reply_fills_the_llm_events_tokens_speed_and_endpoint(monkeypatch, caplog):
    import logging

    from phonetic_validator.core.events import LogContext
    from phonetic_validator.services.ollama_client import Ollama, timed_chat
    fake = FakeOllamaPackage(reply='{"iast": "śiva"}')
    monkeypatch.setitem(sys.modules, "ollama", fake)
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    client = Ollama(think=False)
    client._client.chat = lambda **kw: {"message": {"content": '{"iast": "śiva"}', "thinking": "hmm"},
                                        "prompt_eval_count": 120, "eval_count": 30, "eval_duration": 1_500_000_000,
                                        "load_duration": 2_000_000}
    caplog.set_level(logging.INFO)

    with timed_chat(LogContext(run_id="r"), client, "iast_source", "Word: Shiva", 1, "system prompt") as span:
        client.ask_json("system prompt", "Word: Shiva")
        span.span_event.metadata["answered"] = True

    [event] = [r.event for r in caplog.records if getattr(r, "event", None)]
    assert (event.llm.prompt_tokens, event.llm.completion_tokens, event.llm.tokens_per_sec) == (120, 30, 20.0)
    assert (event.http.method, event.http.url, event.http.status_code) == ("POST", "http://127.0.0.1:11434/api/chat", 200)
    assert list(event.metadata) == ["prompt_chars", "answered", "response_chars", "reasoning_chars", "load_ms",
                                    "think", "prompt_version"]
    assert (event.metadata["reasoning_chars"], event.metadata["load_ms"], event.metadata["think"]) == (3, 2.0, False)
