"""The "learned" source: words earlier runs settled at high confidence."""
from __future__ import annotations

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Proposal
from phonetic_validator.sources.base import without_notes
from phonetic_validator.utilities.files import read_json


class LearnedSource:
    """Words earlier runs settled at high confidence (data/learned_iast.json), as it was when the run started."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name, self.confidence = src.name, src.confidence
        self.words = {k: v["iast"] for k, v in without_notes(read_json(cfg.learned_path, {})).items()
                      if isinstance(v, dict) and v.get("iast")}

    def propose(self, key: str, original: str) -> list[Proposal]:
        iast = self.words.get(key.lower().strip())
        return [Proposal(iast, self.name, self.confidence)] if iast else []
