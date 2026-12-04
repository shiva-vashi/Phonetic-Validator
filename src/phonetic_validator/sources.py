"""The candidate sources, one class per source type in config.json, created through SOURCE_TYPES.

A source only answers; it never merges. For a word it returns Proposals (an IAST form, or a respelling it
can't turn back into IAST), and resolver.resolve_all merges every source's proposals into candidates.
To add a source type: write a class with `name` and `propose()`, and register a builder for its type.
The "llm" type is not here: it is slow, so the pipeline asks it separately (llm_source.py).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Callable, Protocol, runtime_checkable

from phonetic_validator import dictionary
from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.files import read_json

log = logging.getLogger(__name__)

IAST_LETTERS = re.compile("[āīūṛṝḷḹṃṁḥśṣṭḍṇñṅ]")
# Types handled outside resolve_all.
PIPELINE_TYPES = frozenset({"llm"})


@dataclass(frozen=True)
class Proposal:
    """One source's answer for a word: an IAST form, or (is_iast False) a respelling."""
    value: str
    source: str
    confidence: str
    is_iast: bool = True


@runtime_checkable
class Source(Protocol):
    name: str

    def propose(self, key: str, original: str) -> list[Proposal]:
        """Answers for the word `key`; `original` is its current value in the input file."""
        ...


@runtime_checkable
class HeadwordSource(Protocol):
    """A source that can say whether a word is a Sanskrit headword (used to find English endings)."""

    def has_headword(self, word: str) -> bool: ...


def stems(word: str) -> list[tuple[str, str]]:
    """(stem, english ending) pairs to try: the word itself, then with each English suffix removed."""
    pairs = [(word, "")]
    for suffix in get_config().resolver.english_stem_suffixes:
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            pairs.append((word[:-len(suffix)], suffix))
    return pairs


def without_notes(data) -> dict:
    return {k: v for k, v in data.items() if not k.startswith("_")} if isinstance(data, dict) else {}


# --- Source types -----------------------------------------------------------------------------------------

class InputSource:
    """The word's current value in the input file, as a respelling."""

    def __init__(self, cfg: SourceConfig):
        self.name, self.confidence = cfg.name, cfg.confidence

    def propose(self, key: str, original: str) -> list[Proposal]:
        return [Proposal(original, self.name, self.confidence, is_iast=False)] if original else []


class KnownSource:
    """Hand-checked IAST forms in data/known_iast.json."""

    def __init__(self, cfg: SourceConfig):
        self.name = cfg.name
        self.words: dict[str, str] = without_notes(read_json(get_config().data_path / "known_iast.json", {}))

    def has_headword(self, word: str) -> bool:
        return word in self.words

    def propose(self, key: str, original: str) -> list[Proposal]:
        for stem, ending in stems(key.lower().strip()):
            if stem in self.words:
                return [Proposal(self.words[stem] + ending, self.name, "high")]
        return []


def learned_path():
    cfg = get_config()
    return cfg.data_path / cfg.learning.file


class LearnedSource:
    """Words earlier runs settled at high confidence (data/learned_iast.json), as it was when the run started."""

    def __init__(self, cfg: SourceConfig):
        self.name, self.confidence = cfg.name, cfg.confidence
        self.words = {k: v["iast"] for k, v in without_notes(read_json(learned_path(), {})).items()
                      if isinstance(v, dict) and v.get("iast")}

    def propose(self, key: str, original: str) -> list[Proposal]:
        iast = self.words.get(key.lower().strip())
        return [Proposal(iast, self.name, self.confidence)] if iast else []


class DictionarySource:
    """A Cologne dictionary index: one match is high confidence, several are medium."""

    def __init__(self, cfg: SourceConfig):
        self.name = cfg.name

    def has_headword(self, word: str) -> bool:
        return bool(dictionary.lookup(self.name, word))

    def propose(self, key: str, original: str) -> list[Proposal]:
        matches = self.lookup(key.lower().strip())
        confidence = "high" if len(matches) == 1 else "medium"
        return [Proposal(iast, self.name, confidence) for iast in matches]

    def lookup(self, lower: str) -> list[str]:
        for stem, ending in stems(lower):
            found = dictionary.lookup(self.name, stem)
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

    def __init__(self, cfg: SourceConfig):
        self.name, self.confidence = cfg.name, cfg.confidence
        self.files: dict[str, dict[str, str]] = {}
        path = get_config().root / cfg.path
        for f in sorted(path.glob("*.json")) if path.is_dir() else []:
            if f.name in cfg.exclude:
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
            for stem, ending in stems(lower):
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

    def __init__(self, cfg: SourceConfig):
        self.name = cfg.name
        with open(get_config().data_path / "romanization_rules.json", encoding="utf-8") as f:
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

class SourceRegistry:
    def __init__(self):
        self._builders: dict[str, Callable[[SourceConfig], Source]] = {}

    def register(self, type_: str, builder: Callable[[SourceConfig], Source]) -> None:
        self._builders[type_] = builder

    def create(self, cfg: SourceConfig) -> Source:
        builder = self._builders.get(cfg.type)
        if builder is None:
            raise ValueError(f"Unknown source type: {cfg.type} (source {cfg.name})")
        return builder(cfg)

    def types(self) -> list[str]:
        return sorted(self._builders)


SOURCE_TYPES = SourceRegistry()
SOURCE_TYPES.register("input", InputSource)
SOURCE_TYPES.register("known", KnownSource)
SOURCE_TYPES.register("learned", LearnedSource)
SOURCE_TYPES.register("dictionary", DictionarySource)
SOURCE_TYPES.register("folder", FolderSource)
SOURCE_TYPES.register("rule", RuleSource)


def build_sources(configs: list[SourceConfig], registry: SourceRegistry = SOURCE_TYPES) -> list[Source]:
    """A source for every config, in order, skipping the types the pipeline runs itself (llm)."""
    return [registry.create(c) for c in configs if c.type not in PIPELINE_TYPES]
