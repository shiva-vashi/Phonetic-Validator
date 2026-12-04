"""The "input" source: the word's current value in the input file."""
from __future__ import annotations

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Proposal


class InputSource:
    """The word's current value in the input file, as a respelling."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name, self.confidence = src.name, src.confidence

    def propose(self, key: str, original: str) -> list[Proposal]:
        return [Proposal(original, self.name, self.confidence, is_iast=False)] if original else []
