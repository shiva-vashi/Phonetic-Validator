"""Candidates, agreement and confidence (core/candidates.py, ops/resolver.py)."""
from __future__ import annotations

import dataclasses
import json

import pytest

from conftest import needs_dictionaries
from conftest import use_config
from phonetic_validator.bootstrap import build_resolver
from phonetic_validator.core.candidates import (Candidate, add_respelling_candidate, best, one_level_up,
                                           settled_confidence, sound)
from phonetic_validator.config import get_config


def cand(respelling, iast="x", sources=("mw",), confidence="medium"):
    return Candidate(iast=iast, ipa="", respelling=respelling, sources=list(sources), confidence=confidence)


# --- Scoring --------------------------------------------------------------------------------------------

def test_best_prefers_confidence_then_agreement_then_order():
    low, med, med2 = cand("A", confidence="low"), cand("B"), cand("C", sources=("mw", "apte"))
    assert best([low, med]) is med
    assert best([med, med2]) is med2
    first, second = cand("D"), cand("E")
    assert best([first, second]) is first
    assert best([]) is None


def test_settled_confidence_tie_between_different_respellings_is_medium():
    a = cand("Poo-raa-nuh", iast="purāṇa", confidence="high")
    b = cand("Poo-ruh-nuh", iast="pūraṇa", confidence="high")
    assert settled_confidence([a, b]) == "medium"


def test_settled_confidence_same_respelling_is_not_a_tie():
    a = cand("Paar-vuh-tee", iast="pārvatī", confidence="high")
    b = cand("Paar-vuh-tee", iast="pārvati", confidence="high")
    assert settled_confidence([a, b]) == "high"
    assert settled_confidence([]) == "low"


def test_add_candidate_merges_agreement_and_two_independent_sources_make_high(resolver):
    cands: list[Candidate] = []
    resolver.add_candidate(cands, "Rudra", "rudra", "mw", "medium")
    resolver.add_candidate(cands, "Rudra", "Rudra ", "apte", "medium")
    assert len(cands) == 1 and cands[0].sources == ["mw", "apte"] and cands[0].confidence == "high"


def test_rule_and_learned_never_count_as_agreement(resolver):
    cands: list[Candidate] = []
    resolver.add_candidate(cands, "Rudra", "rudra", "rule", "low")
    resolver.add_candidate(cands, "Rudra", "rudra", "learned", "medium")
    resolver.add_candidate(cands, "Rudra", "rudra", "llm", "medium")
    assert cands[0].confidence == "medium"


def test_add_candidate_puts_back_word_breaks(resolver):
    cands: list[Candidate] = []
    resolver.add_candidate(cands, "Kala Bhairava", "kālabhairava", "llm", "medium")
    assert cands[0].iast == "kāla bhairava"


# --- Sound-alike matching (input / sources-folder values) ----------------------------------------------

@pytest.mark.parametrize("a, b, same", [
    ("Roo-druh", "roodra", True),          # short-a spellings and hyphens ignored
    ("Roo-druh", "Roo-draa", False),       # long vs short stays distinct
    ("Pruh-muh-tuh", "Pruh-maa-tuh", False),
    ("Shih-vuh", "Shi-vuh", True),         # ih == i
    ("Kaa-li", "Kaa-lee", True),           # word-final i == ee
    ("Kaa-li-tuh", "Kaa-lee-tuh", False),  # only at the end of a word
    ("Vi-haa-ruh", "Vi-aa-ruh", False),    # per syllable: ih/uh never swallow the next h
    ("Kaa-luh By-ruh-vuh", "kaa-la by-ra-va", True),
])
def test_loose(a, b, same):
    assert (sound(a) == sound(b)) is same


def test_input_joins_exact_match_before_sound_alike():
    near = cand("Roo-draa", iast="rudrā")
    exact = cand("Roo-druh", iast="rudra")
    cands = [near, exact]
    add_respelling_candidate(cands, "roo-druh", "input", "medium")
    assert "input" in exact.sources and "input" not in near.sources


def test_input_without_match_becomes_its_own_candidate():
    cands = [cand("Roo-druh", iast="rudra")]
    add_respelling_candidate(cands, "Sum-thing", "input", "medium")
    assert cands[-1].respelling == "Sum-thing" and cands[-1].iast == "" and cands[-1].sources == ["input"]
    add_respelling_candidate(cands, "  ", "input", "medium")
    assert len(cands) == 2


# --- Sources ---------------------------------------------------------------------------------------------

def test_rule_fallback_for_unknown_word(resolver):
    r = resolver.resolve("Somethingmadeup")
    assert r.source == "rule" and r.confidence == "low"


@needs_dictionaries
def test_dictionaries_agree(resolver):
    r = resolver.resolve("Rudra")
    assert r.iast == "rudra" and {"mw", "apte"} <= set(r.sources) and r.confidence == "high"


@needs_dictionaries
def test_word_breaks_and_english_plural(resolver):
    assert resolver.resolve("Kala Bhairava").iast == "kāla bhairava"
    assert resolver.resolve("Puranas").iast.endswith("s")


@needs_dictionaries
def test_english_plural_ending_is_voiced_but_sanskrit_s_is_not(resolver):
    assert resolver.english_ending("Tanmatras") == "s"
    assert best(resolver.resolve_all("Tanmatras")).respelling.endswith("truz")
    assert resolver.english_ending("Tamas") == ""
    assert best(resolver.resolve_all("Tamas")).respelling == "Tuh-mus"


def test_input_source_uses_the_original_value(resolver):
    cands = resolver.resolve_all("Somethingmadeup", "Sum-thing")
    assert any(c.sources == ["input"] and c.respelling == "Sum-thing" for c in cands)


def test_learned_source_counts_as_medium(isolated_data):
    isolated_data.write_text(json.dumps({"somethingmadeup": {"iast": "samthing"}}), encoding="utf-8")
    c = next(c for c in build_resolver(get_config()).resolve_all("Somethingmadeup") if "learned" in c.sources)
    assert c.iast == "samthing" and c.confidence == "medium"


def test_folder_source_files(tmp_path, monkeypatch):
    (tmp_path / "one.json").write_text(json.dumps({"_note": "x", "Kala": "kāla", "Foo": "Foo-vuh"}),
                                       encoding="utf-8")
    (tmp_path / "copy.json").write_text(json.dumps({"Rudra": "Roo-druh"}), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    (tmp_path / "skipped.json").write_text(json.dumps({"Kala": "kāla"}), encoding="utf-8")
    cfg = get_config()
    folder = dataclasses.replace(next(s for s in cfg.resolver.sources if s.type == "folder"),
                                 name="t", path=str(tmp_path), exclude=("skipped.json",))
    use_config(monkeypatch, resolver=dataclasses.replace(cfg.resolver, sources=(folder,)))

    resolver = build_resolver(get_config())
    resolver.drop_folder_copies_of({"Rudra": "Roo-druh"})
    (source,) = resolver.sources
    assert set(source.files) == {"one"}                           # copy, bad and excluded files skipped
    assert [(c.iast, c.sources) for c in resolver.resolve_all("Kala")] == [("kāla", ["one"])]   # IAST value
    assert [(c.respelling, c.iast) for c in resolver.resolve_all("Foo")] == [("Foo-vuh", "")]   # respelling
    assert resolver.resolve_all("Nothing") == []


@pytest.mark.parametrize("before, after", [("low", "medium"), ("medium", "high"), ("high", "high")])
def test_one_level_up(before, after):
    assert one_level_up(before) == after
