"""The "known" source: hand-checked IAST forms in data/known_iast.json."""
from __future__ import annotations

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Proposal
from phonetic_validator.sources.base import stems, without_notes
from phonetic_validator.utilities.files import read_json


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
