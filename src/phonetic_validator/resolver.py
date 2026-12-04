"""Merge every enabled source's answers for a word into candidates, and score them.

The sources themselves are in sources.py. The "llm" source is slow, so the pipeline asks it separately
(llm_source.py) and merges its answer with add_candidate(). A candidate proposed by several sources records
all of them; agreement raises confidence.
"""
from __future__ import annotations

import functools
import json
import logging
import re
from dataclasses import dataclass, field

from phonetic_validator.config import Config, get_config
from phonetic_validator.ipa import iast_to_ipa
from phonetic_validator.respell import iast_to_respelling
from phonetic_validator.slp1 import strip_diacritics
from phonetic_validator.sources import FolderSource, HeadwordSource, Source, build_sources, stems
from phonetic_validator.sources import learned_path  # noqa: F401  (used by the pipeline and the command line)

log = logging.getLogger(__name__)

CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}

# Sources that only repeat other sources' answers, so they never count as independent agreement.
NOT_INDEPENDENT = frozenset({"rule", "learned"})

# The sources built for the current config, made once per run (each reads its data once).
_built: tuple[Config, list[Source]] | None = None


def active_sources() -> list[Source]:
    global _built
    cfg = get_config()
    if _built is None or _built[0] is not cfg:
        _built = (cfg, build_sources(cfg.resolver.enabled()))
    return _built[1]


def reset_sources() -> None:
    """Build the sources again on next use (after their data files changed)."""
    global _built
    _built = None
    english_ending.cache_clear()


def drop_folder_copies_of(input_data: dict) -> None:
    """Skip folder files that are just a copy of the input file, so the input never counts twice."""
    words = {k.lower().strip(): str(v) for k, v in input_data.items() if not k.startswith("_")}
    for src in active_sources():
        if isinstance(src, FolderSource):
            src.drop_copies_of(words)


@dataclass
class Candidate:
    iast: str
    ipa: str
    respelling: str
    sources: list[str] = field(default_factory=list)
    confidence: str = "low"

    @property
    def source(self) -> str:
        return self.sources[0] if self.sources else ""


def resolve_all(key: str, original: str = "") -> list[Candidate]:
    """Candidates from every enabled source except "llm". `original` is the word's current value in the
    input file, used by the "input" source."""
    candidates: list[Candidate] = []
    for src in active_sources():
        for p in src.propose(key, original):
            if p.is_iast:
                add_candidate(candidates, key, p.value, p.source, p.confidence)
            else:
                add_input_candidate(candidates, p.value, p.source, p.confidence)
    return candidates


def resolve(key: str) -> Candidate | None:
    """The best candidate for a word, without the LLM."""
    return best(resolve_all(key))


def _strength(c: Candidate) -> tuple[int, int]:
    return CONFIDENCE_RANK[c.confidence], len(c.sources)


def best(candidates: list[Candidate]) -> Candidate | None:
    """Highest confidence wins; ties go to the candidate more sources agree on, then source order."""
    if not candidates:
        return None
    return max(enumerate(candidates), key=lambda ic: (*_strength(ic[1]), -ic[0]))[1]


def settled_confidence(candidates: list[Candidate]) -> str:
    """The best candidate's confidence, or "medium" if another candidate is just as strong (a real tie)."""
    top = best(candidates)
    if top is None:
        return "low"
    # Another candidate that reads the same (pārvatī / pārvati -> Paar-vuh-tee) is not a real tie.
    if top.confidence == "high" and any(c is not top and _strength(c) == _strength(top)
                                        and c.respelling != top.respelling for c in candidates):
        return "medium"
    return top.confidence


def add_candidate(candidates: list[Candidate], key: str, iast: str, source: str, confidence: str) -> None:
    """Add a source's answer, or record agreement if another source already gave the same IAST."""
    iast = _match_spaces(key, iast.strip().lower())
    if not iast:
        return
    for c in candidates:
        if c.iast == iast:
            if source not in c.sources:
                c.sources.append(source)
            c.confidence = _agreed_confidence(c, confidence)
            return
    candidates.append(Candidate(iast=iast, ipa=iast_to_ipa(iast),
                                respelling=_voice_english_ending(key, iast, iast_to_respelling(iast)),
                                sources=[source], confidence=confidence))


@functools.lru_cache(maxsize=None)
def english_ending(key: str) -> str:
    """The English ending on a word ("s" in Tanmatras), or "" if the word is Sanskrit as written. Decided by the
    known list and dictionaries: the whole word is looked up first, so Tamas (a headword) has none, while
    Tanmatras (only its stem tanmātra is a headword) ends in an English "s"."""
    lower = key.lower().strip()
    for src in active_sources():
        if isinstance(src, HeadwordSource):
            for stem, ending in stems(lower):
                if src.has_headword(stem):
                    return ending
    return ""


def _voice_english_ending(key: str, iast: str, respelling: str) -> str:
    """Respell an English ending the way English says it: Tun-maa-trus -> Tun-maa-truz (Vedas -> Vay-duz)."""
    ending = english_ending(key)
    to = _ENGLISH_ENDINGS.get(ending)
    if to is None or not iast.endswith(ending) or not respelling.endswith(ending):
        return respelling
    return respelling[:len(respelling) - len(ending)] + to


def _load_sound_alike() -> tuple[re.Pattern, dict[str, str]]:
    """One regex over every spelling in respelling_mapping.json's sound_alike rules, and what each becomes:
    a keep_distinct spelling its own token, a same_sound spelling its group's token. Tokens are private-use
    characters, so they never collide with real letters and never leave this module."""
    path = get_config().data_path / "respelling_mapping.json"
    with open(path, encoding="utf-8") as f:
        rules = json.load(f).get("sound_alike", {})
    token: dict[str, str] = {}
    for i, spelling in enumerate(rules.get("keep_distinct", [])):
        token[spelling] = chr(0xE000 + i)
    groups = [g for name, g in rules.get("same_sound", {}).items() if not name.startswith("_")]
    for i, group in enumerate(groups):
        for spelling in group:
            token.setdefault(spelling, chr(0xE100 + i))
    # Longest spelling first, so "uh" is taken whole before "u", and "aa" before "a".
    pattern = re.compile("|".join(re.escape(s) for s in sorted(token, key=len, reverse=True)) or "(?!)")
    return pattern, token


_SOUND_PATTERN, _SOUND_TOKEN = _load_sound_alike()


def _load_english_endings() -> dict[str, str]:
    path = get_config().data_path / "respelling_mapping.json"
    with open(path, encoding="utf-8") as f:
        data = json.load(f).get("english_endings", {})
    return {k: v for k, v in data.items() if not k.startswith("_")}


_ENGLISH_ENDINGS = _load_english_endings()


def _loose(respelling: str) -> str:
    """A respelling reduced to its sound for comparing, by the sound_alike rules in
    data/respelling_mapping.json (e.g. Roo-druh == roodra, but != Roo-draa)."""
    # A word-final short i is respelled "ee" (respell.py final_vowels), so a word-final "i" sounds the same.
    s = re.sub(r"(?<=[a-z])i(?=\s|$)", "ee", respelling.lower().strip())
    # Per syllable, so "ih"/"uh" never swallow the next syllable's h (Vi-haa-ruh != Vi-aa-ruh).
    return "".join(_SOUND_PATTERN.sub(lambda m: _SOUND_TOKEN[m.group(0)], _exact(syl))
                   for syl in re.split(r"[-\s]+", s))


def _exact(respelling: str) -> str:
    return re.sub(r"[^a-z]", "", respelling.lower())


def add_input_candidate(candidates: list[Candidate], value: str, source: str, confidence: str) -> None:
    """The input file's current respelling as a candidate. If another candidate sounds the same, the input
    joins it as an agreeing source instead. The candidate has no IAST: a respelling can't be turned back."""
    value = value.strip()
    if not value:
        return
    # An exact match (ignoring case and hyphens) wins over a sound-alike one.
    match = (next((c for c in candidates if c.respelling and _exact(c.respelling) == _exact(value)), None)
             or next((c for c in candidates if c.respelling and _loose(c.respelling) == _loose(value)), None))
    if match:
        if source not in match.sources:
            match.sources.append(source)
        match.confidence = _agreed_confidence(match, confidence)
        return
    candidates.append(Candidate(iast="", ipa="", respelling=value, sources=[source], confidence=confidence))


def _agreed_confidence(c: Candidate, new: str) -> str:
    level = max(CONFIDENCE_RANK[c.confidence], CONFIDENCE_RANK[new])
    independent = [s for s in c.sources if s not in NOT_INDEPENDENT]
    if len(independent) >= 2:
        level = CONFIDENCE_RANK["high"]
    return next(k for k, v in CONFIDENCE_RANK.items() if v == level)


def _match_spaces(key: str, iast: str) -> str:
    """Put the key's word breaks into a joined IAST form: 'Kala Bhairava' + 'kālabhairava' -> 'kāla bhairava'."""
    words = key.lower().split()
    if len(words) < 2 or " " in iast:
        return iast
    plain = [strip_diacritics(ch) for ch in iast]
    if "".join(plain) != "".join(words):
        return iast
    out, pos, breaks = [], 0, set()
    for w in words[:-1]:
        pos += len(w)
        breaks.add(pos)
    count = 0
    for ch, p in zip(iast, plain):
        if count in breaks and out:
            out.append(" ")
        out.append(ch)
        count += len(p)
    return "".join(out)
