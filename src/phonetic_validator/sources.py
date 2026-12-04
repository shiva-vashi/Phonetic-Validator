"""The candidate sources, one class per source type in config.json, created through SOURCE_TYPES.

A source only answers; it never merges. For a word it returns Proposals (an IAST form, or a respelling it
can't turn back into IAST), and resolver.Resolver merges every source's proposals into candidates.
To add a source type: write a class with `name` and `propose()` (protocols.Source), and register a builder
for its type. The "llm" type is not here: it is slow, so the pipeline asks it separately (llm_source.py).
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Callable

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.dictionary import DictionaryIndex, index_path
from phonetic_validator.files import read_json
from phonetic_validator.protocols import Proposal, Source

log = logging.getLogger(__name__)

IAST_LETTERS = re.compile("[āīūṛṝḷḹṃṁḥśṣṭḍṇñṅ]")
# Types handled outside the resolver.
PIPELINE_TYPES = frozenset({"llm"})


def stems(word: str, suffixes: tuple[str, ...]) -> list[tuple[str, str]]:
    """(stem, english ending) pairs to try: the word itself, then with each English suffix removed."""
    pairs = [(word, "")]
    for suffix in suffixes:
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            pairs.append((word[:-len(suffix)], suffix))
    return pairs


def without_notes(data) -> dict:
    return {k: v for k, v in data.items() if not k.startswith("_")} if isinstance(data, dict) else {}


def learned_path(cfg: Config) -> Path:
    return cfg.data_path / cfg.learning.file


# --- Source types -----------------------------------------------------------------------------------------

class InputSource:
    """The word's current value in the input file, as a respelling."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name, self.confidence = src.name, src.confidence

    def propose(self, key: str, original: str) -> list[Proposal]:
        return [Proposal(original, self.name, self.confidence, is_iast=False)] if original else []


class KnownSource:
    """Hand-checked IAST forms in data/known_iast.json."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name = src.name
        self.suffixes = cfg.resolver.english_stem_suffixes
        self.words: dict[str, str] = without_notes(read_json(cfg.data_path / "known_iast.json", {}))

    def has_headword(self, word: str) -> bool:
        return word in self.words

    def propose(self, key: str, original: str) -> list[Proposal]:
        for stem, ending in stems(key.lower().strip(), self.suffixes):
            if stem in self.words:
                return [Proposal(self.words[stem] + ending, self.name, "high")]
        return []


class LearnedSource:
    """Words earlier runs settled at high confidence (data/learned_iast.json), as it was when the run started."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name, self.confidence = src.name, src.confidence
        self.words = {k: v["iast"] for k, v in without_notes(read_json(learned_path(cfg), {})).items()
                      if isinstance(v, dict) and v.get("iast")}

    def propose(self, key: str, original: str) -> list[Proposal]:
        iast = self.words.get(key.lower().strip())
        return [Proposal(iast, self.name, self.confidence)] if iast else []


class DictionarySource:
    """A Cologne dictionary index: one match is high confidence, several are medium."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name = src.name
        self.suffixes = cfg.resolver.english_stem_suffixes
        self.index = DictionaryIndex(src.name, index_path(src.name, cfg.data_path))

    def has_headword(self, word: str) -> bool:
        return bool(self.index.lookup(word))

    def propose(self, key: str, original: str) -> list[Proposal]:
        matches = self.lookup(key.lower().strip())
        confidence = "high" if len(matches) == 1 else "medium"
        return [Proposal(iast, self.name, confidence) for iast in matches]

    def lookup(self, lower: str) -> list[str]:
        for stem, ending in stems(lower, self.suffixes):
            found = self.index.lookup(stem)
            if found:
                return [iast + ending for iast in found]
        words = lower.split()
        if len(words) > 1:
            per_word = [self.lookup(w) for w in words]
            if all(per_word):
                return [" ".join(pw[0] for pw in per_word)]
        return []


class FolderSource:
    """Every *.json in a folder (except `exclude`), each file its own source named by its stem. A value with
    IAST letters is an IAST form; any other value is a respelling."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name, self.confidence = src.name, src.confidence
        self.suffixes = cfg.resolver.english_stem_suffixes
        self.files: dict[str, dict[str, str]] = {}
        path = cfg.root / src.path
        for f in sorted(path.glob("*.json")) if path.is_dir() else []:
            if f.name in src.exclude:
                continue
            try:
                with open(f, encoding="utf-8") as fh:
                    data = json.load(fh)
            except (OSError, ValueError) as e:
                log.warning("Skipping source file %s: %s", f, e)
                continue
            if isinstance(data, dict):
                self.files[f.stem] = {k.lower().strip(): str(v) for k, v in data.items()
                                      if not k.startswith("_") and isinstance(v, str) and v.strip()}

    def drop_copies_of(self, words: dict[str, str]) -> None:
        """Skip files that are just a copy of the input file, so the input never counts twice."""
        for stem in [s for s, entries in self.files.items() if entries == words]:
            log.warning("Source file %s.json is identical to the input file; skipped", stem)
            del self.files[stem]

    def propose(self, key: str, original: str) -> list[Proposal]:
        lower = key.lower().strip()
        found = []
        for file_name, entries in self.files.items():
            for stem, ending in stems(lower, self.suffixes):
                if stem in entries:
                    value = entries[stem]
                    if IAST_LETTERS.search(value):
                        found.append(Proposal(value + ending, file_name, self.confidence))
                    else:
                        found.append(Proposal(value, file_name, self.confidence, is_iast=False))
                    break
        return found


class RuleSource:
    """Best-effort transliteration of loose English romanization to IAST (data/romanization_rules.json)."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name = src.name
        with open(cfg.data_path / "romanization_rules.json", encoding="utf-8") as f:
            self.rules = [(r[0], r[1]) for r in json.load(f)["rules"]]

    def propose(self, key: str, original: str) -> list[Proposal]:
        return [Proposal(self.to_iast(key.lower()), self.name, "low")]

    def to_iast(self, text: str) -> str:
        result: list[str] = []
        pos = 0
        while pos < len(text):
            for rom, iast in self.rules:
                if text.startswith(rom, pos):
                    result.append(iast)
                    pos += len(rom)
                    break
            else:
                result.append(text[pos])
                pos += 1
        return "".join(result)


# --- Registry ---------------------------------------------------------------------------------------------

SourceBuilder = Callable[[SourceConfig, Config], Source]


class SourceRegistry:
    def __init__(self):
        self._builders: dict[str, SourceBuilder] = {}

    def register(self, type_: str, builder: SourceBuilder) -> None:
        self._builders[type_] = builder

    def create(self, src: SourceConfig, cfg: Config) -> Source:
        builder = self._builders.get(src.type)
        if builder is None:
            raise ValueError(f"Unknown source type: {src.type} (source {src.name})")
        return builder(src, cfg)

    def types(self) -> list[str]:
        return sorted(self._builders)


SOURCE_TYPES = SourceRegistry()
SOURCE_TYPES.register("input", InputSource)
SOURCE_TYPES.register("known", KnownSource)
SOURCE_TYPES.register("learned", LearnedSource)
SOURCE_TYPES.register("dictionary", DictionarySource)
SOURCE_TYPES.register("folder", FolderSource)
SOURCE_TYPES.register("rule", RuleSource)


def build_sources(cfg: Config, registry: SourceRegistry = SOURCE_TYPES) -> list[Source]:
    """A source for every enabled source in the config, in order, except the types the pipeline runs itself."""
    return [registry.create(s, cfg) for s in cfg.resolver.enabled() if s.type not in PIPELINE_TYPES]
