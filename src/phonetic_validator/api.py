"""Library entry point for other apps: one word in, its pronunciation out.

    from phonetic_validator import lookup
    lookup("bhairava")["respelling"]   # "By-ruh-vuh"

Runs the same steps as the pipeline (manual overrides, confirmed sections, sources, LLM source, scoring,
LLM picker) on one word. Nothing is learned and no output file is written; LLM answers are read from and
saved to the usual caches in the output folder. Keep a `PhoneticLookup` (or use `lookup`, which keeps one)
so the dictionaries load only once.
"""
from __future__ import annotations

from pathlib import Path

from phonetic_validator.bootstrap import build_word_steps
from phonetic_validator.config import Config, get_config
from phonetic_validator.ops.steps import Entry, WordSteps


class PhoneticLookup:
    def __init__(self, use_llm: bool = True, cfg: Config | None = None, output_dir: Path | None = None):
        self.steps: WordSteps = build_word_steps(cfg or get_config(), output_dir, use_llm)

    def lookup(self, word: str, section: str = "", original: str = "") -> dict:
        """The pronunciation of `word`. `section` only matters for confirmed sections, `original` (a current
        respelling) is one more source. Returns respelling, iast, ipa, confidence, status, sources, picked_by."""
        e = Entry(word,original, section)
        self.steps.process(e)
        c = e.chosen
        return {
            "word": e.word,
            "respelling": e.value,
            "iast": c.iast if c and e.status == "generated" else "",
            "ipa": c.ipa if c and e.status == "generated" else "",
            "confidence": e.confidence if e.status == "generated" else e.status,
            "status": e.status,
            "sources": list(c.sources) if c and e.status == "generated" else [],
            "picked_by": e.picked_by,
            "origin": e.origin,
        }


default_lookup: PhoneticLookup | None = None


def lookup(word: str, section: str = "", original: str = "") -> dict:
    """`PhoneticLookup().lookup(...)` with one shared instance (LLM on, config.json settings)."""
    global default_lookup
    if default_lookup is None:
        default_lookup = PhoneticLookup()
    return default_lookup.lookup(word, section, original)
