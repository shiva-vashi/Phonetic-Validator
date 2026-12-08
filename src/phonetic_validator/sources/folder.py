"""The "folder" source: every *.json in a folder, each file its own source."""
from __future__ import annotations

import logging

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Proposal
from phonetic_validator.sources.base import IAST_LETTERS, stems
from phonetic_validator.utilities.files import load_json

log = logging.getLogger(__name__)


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
                data = load_json(f)
            except (OSError, ValueError) as e:
                log.warning("Skipping source file %s: %s", f, e)
                continue
            if isinstance(data, dict):
                self.files[f.stem] = {k.lower().strip(): str(v) for k, v in data.items()
                                      if not k.startswith("_") and isinstance(v, str) and v.strip()}

    def drop_copies_of(self, words: dict[str, str]) -> list[str]:
        """Skip files that are just a copy of the input file, so the input never counts twice. Returns the
        skipped file names (the pipeline logs them as a sources.drop_copies event)."""
        dropped = [s for s, entries in self.files.items() if entries == words]
        for stem in dropped:
            del self.files[stem]
        return [f"{stem}.json" for stem in dropped]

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
