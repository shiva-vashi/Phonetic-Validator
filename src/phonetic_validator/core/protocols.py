"""The interfaces the pipeline depends on. Concrete classes are chosen in bootstrap.py."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, runtime_checkable


@dataclass(frozen=True)
class Proposal:
    """One source's answer for a word: an IAST form, or (is_iast False) a respelling."""
    value: str
    source: str
    confidence: str
    is_iast: bool = True


@runtime_checkable
class Source(Protocol):
    """A candidate source (sources/). It only answers; ops/resolver.py merges the answers."""
    name: str

    def propose(self, key: str, original: str) -> list[Proposal]:
        """Answers for the word `key`; `original` is its current value in the input file."""
        ...


@runtime_checkable
class HeadwordSource(Protocol):
    """A source that can say whether a word is a Sanskrit headword (used to find English endings)."""

    def has_headword(self, word: str) -> bool: ...


@runtime_checkable
class LanguageModel(Protocol):
    def ask_json(self, system: str, user: str) -> dict | None:
        """One chat turn; the JSON object in the reply, or None. Raises exceptions.LlmError if the call fails."""
        ...


# Called once, on the first question, so a run answered entirely from the caches never connects.
# Returns None when no model is available.
ModelFactory = Callable[[], "LanguageModel | None"]
