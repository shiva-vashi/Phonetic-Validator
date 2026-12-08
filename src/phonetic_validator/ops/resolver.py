"""Merge the sources' answers for a word into candidates.

The sources are in sources/ and the candidate rules (agreement, ranking, sound matching) in core/candidates.py.
The "llm" source is slow, so the pipeline asks it separately (sources/llm.py) and merges its answer with
Resolver.add_candidate().
"""
from __future__ import annotations

from phonetic_validator.core.candidates import Candidate, add_respelling_candidate, agree, best, match_spaces
from phonetic_validator.core.protocols import HeadwordSource, Source
from phonetic_validator.phonetics.ipa import iast_to_ipa
from phonetic_validator.phonetics.respell import iast_to_respelling, tables as respell_tables
from phonetic_validator.sources.base import stems
from phonetic_validator.sources.folder import FolderSource


class Resolver:
    def __init__(self, sources: list[Source], english_suffixes: tuple[str, ...]):
        self.sources = sources
        self.english_suffixes = english_suffixes
        self._endings: dict[str, str] = {}

    def drop_folder_copies_of(self, input_data: dict) -> list[str]:
        """Skip folder files that are just a copy of the input file, so the input never counts twice. Returns
        the skipped files as "<source>/<file>"."""
        words = {k.lower().strip(): str(v) for k, v in input_data.items() if not k.startswith("_")}
        dropped: list[str] = []
        for src in self.sources:
            if isinstance(src, FolderSource):
                dropped += [f"{src.name}/{f}" for f in src.drop_copies_of(words)]
        return dropped

    def resolve_all(self, key: str, original: str = "") -> list[Candidate]:
        """Candidates from every source. `original` is the word's current value in the input file."""
        candidates: list[Candidate] = []
        for src in self.sources:
            for p in src.propose(key, original):
                if p.is_iast:
                    self.add_candidate(candidates, key, p.value, p.source, p.confidence)
                else:
                    add_respelling_candidate(candidates, p.value, p.source, p.confidence)
        return candidates

    def resolve(self, key: str) -> Candidate | None:
        """The best candidate for a word, without the LLM."""
        return best(self.resolve_all(key))

    def add_candidate(self, candidates: list[Candidate], key: str, iast: str, source: str,
                      confidence: str) -> None:
        """Add a source's IAST answer, or record agreement if another source already gave the same IAST."""
        iast = match_spaces(key, iast.strip().lower())
        if not iast:
            return
        for c in candidates:
            if c.iast == iast:
                agree(c, source, confidence)
                return
        candidates.append(Candidate(iast=iast, ipa=iast_to_ipa(iast),
                                    respelling=self.voice_english_ending(key, iast, iast_to_respelling(iast)),
                                    sources=[source], confidence=confidence))

    def english_ending(self, key: str) -> str:
        """The English ending on a word ("s" in Tanmatras), or "" if the word is Sanskrit as written. Decided
        by the sources that know headwords (known list, dictionaries): the whole word is looked up first, so
        Tamas (a headword) has none, while Tanmatras (only its stem tanmātra is a headword) ends in "s"."""
        if key not in self._endings:
            self._endings[key] = self.find_english_ending(key.lower().strip())
        return self._endings[key]

    def find_english_ending(self, lower: str) -> str:
        for src in self.sources:
            if isinstance(src, HeadwordSource):
                for stem, ending in stems(lower, self.english_suffixes):
                    if src.has_headword(stem):
                        return ending
        return ""

    def voice_english_ending(self, key: str, iast: str, respelling: str) -> str:
        """Respell an English ending the way English says it: Tun-maa-trus -> Tun-maa-truz (Vedas -> Vay-duz)."""
        ending = self.english_ending(key)
        to = respell_tables().english_endings.get(ending)
        if to is None or not iast.endswith(ending) or not respelling.endswith(ending):
            return respelling
        return respelling[:len(respelling) - len(ending)] + to
