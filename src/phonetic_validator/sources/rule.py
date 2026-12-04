"""The "rule" source: best-effort transliteration by data/romanization_rules.json."""
from __future__ import annotations

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Proposal
from phonetic_validator.utilities.files import load_json


class RuleSource:
    """Best-effort transliteration of loose English romanization to IAST (data/romanization_rules.json)."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name = src.name
        self.rules = [(r[0], r[1]) for r in load_json(cfg.data_path / "romanization_rules.json")["rules"]]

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
