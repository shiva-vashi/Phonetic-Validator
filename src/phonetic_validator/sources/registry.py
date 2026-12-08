"""Which class handles each source `type` in config.json.

A source only answers; it never merges. For a word it returns Proposals (an IAST form, or a respelling it
can't turn back into IAST), and ops/resolver.py merges every source's proposals into candidates.
To add a source type: write a class with `name` and `propose()` (core/protocols.Source) in its own module
here, and register it below. The "llm" type is not registered: it is slow, so the pipeline asks it
separately (sources/llm.py).
"""
from __future__ import annotations

from typing import Callable

from phonetic_validator.config import Config, SourceConfig
from phonetic_validator.core.protocols import Source
from phonetic_validator.sources.dictionary import DictionarySource
from phonetic_validator.sources.folder import FolderSource
from phonetic_validator.sources.input import InputSource
from phonetic_validator.sources.known import KnownSource
from phonetic_validator.sources.learned import LearnedSource
from phonetic_validator.sources.rule import RuleSource

# Types handled outside the resolver.
PIPELINE_TYPES = frozenset({"llm"})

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


def describe(src: Source) -> dict:
    """What a source loaded, for its source.load event: entries, and the files or path it read them from."""
    info: dict = {"name": src.name, "type": type(src).__name__}
    if isinstance(src, DictionarySource):
        info.update(entries=len(src.index.load()), path=str(src.index.path), found=src.index.found)
    elif isinstance(src, FolderSource):
        info.update(entries=sum(len(f) for f in src.files.values()), files=len(src.files),
                    file_names=", ".join(f"{stem}.json" for stem in src.files))
    elif isinstance(src, (KnownSource, LearnedSource)):
        info.update(entries=len(src.words))
    elif isinstance(src, RuleSource):
        info.update(entries=len(src.rules))
    return info


def build_sources(cfg: Config, registry: SourceRegistry = SOURCE_TYPES) -> list[Source]:
    """A source for every enabled source in the config, in order, except the types the pipeline runs itself."""
    return [registry.create(s, cfg) for s in cfg.resolver.enabled() if s.type not in PIPELINE_TYPES]
