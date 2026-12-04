"""Candidates and how they are compared: agreement, confidence, ranking, and sound-alike matching."""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field

from phonetic_validator.config import get_config
from phonetic_validator.phonetics.slp1 import strip_diacritics
from phonetic_validator.utilities.files import load_json

CONFIDENCE_RANK = {"low": 0, "medium": 1, "high": 2}

# Sources that only repeat other sources' answers, so they never count as independent agreement.
NOT_INDEPENDENT = frozenset({"rule", "learned"})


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


def level_name(rank: int) -> str:
    return next(k for k, v in CONFIDENCE_RANK.items() if v == rank)


def at_least(confidence: str | None, minimum: str) -> bool:
    return confidence in CONFIDENCE_RANK and CONFIDENCE_RANK[confidence] >= CONFIDENCE_RANK[minimum]


def one_level_up(confidence: str) -> str:
    return level_name(min(CONFIDENCE_RANK[confidence] + 1, CONFIDENCE_RANK["high"]))


def strength(c: Candidate) -> tuple[int, int]:
    return CONFIDENCE_RANK[c.confidence], len(c.sources)


def best(candidates: list[Candidate]) -> Candidate | None:
    """Highest confidence wins; ties go to the candidate more sources agree on, then source order."""
    if not candidates:
        return None
    return max(enumerate(candidates), key=lambda ic: (*strength(ic[1]), -ic[0]))[1]


def settled_confidence(candidates: list[Candidate]) -> str:
    """The best candidate's confidence, or "medium" if another candidate is just as strong (a real tie)."""
    top = best(candidates)
    if top is None:
        return "low"
    # Another candidate that reads the same (pārvatī / pārvati -> Paar-vuh-tee) is not a real tie.
    if top.confidence == "high" and any(c is not top and strength(c) == strength(top)
                                        and c.respelling != top.respelling for c in candidates):
        return "medium"
    return top.confidence


def agree(c: Candidate, source: str, confidence: str) -> None:
    """Record that `source` gave the same answer as `c`; two independent sources make it high."""
    if source not in c.sources:
        c.sources.append(source)
    level = max(CONFIDENCE_RANK[c.confidence], CONFIDENCE_RANK[confidence])
    if len([s for s in c.sources if s not in NOT_INDEPENDENT]) >= 2:
        level = CONFIDENCE_RANK["high"]
    c.confidence = level_name(level)


# --- Respellings compared by sound ------------------------------------------------------------------------

@dataclass(frozen=True)
class SoundRules:
    """respelling_mapping.json's sound_alike rules: one regex over every spelling, and the token each
    becomes (a keep_distinct spelling its own token, a same_sound spelling its group's token). Tokens are
    private-use characters, so they never collide with real letters and never leave this module."""
    pattern: re.Pattern
    token: dict[str, str]


@functools.cache
def sound_rules() -> SoundRules:
    rules = load_json(get_config().data_path / "respelling_mapping.json").get("sound_alike", {})
    token: dict[str, str] = {}
    for i, spelling in enumerate(rules.get("keep_distinct", [])):
        token[spelling] = chr(0xE000 + i)
    groups = [g for name, g in rules.get("same_sound", {}).items() if not name.startswith("_")]
    for i, group in enumerate(groups):
        for spelling in group:
            token.setdefault(spelling, chr(0xE100 + i))
    # Longest spelling first, so "uh" is taken whole before "u", and "aa" before "a".
    pattern = re.compile("|".join(re.escape(s) for s in sorted(token, key=len, reverse=True)) or "(?!)")
    return SoundRules(pattern, token)


def letters(respelling: str) -> str:
    """A respelling's letters only, lowercase: Roo-druh -> roodruh."""
    return re.sub(r"[^a-z]", "", respelling.lower())


def sound(respelling: str) -> str:
    """A respelling reduced to its sound for comparing, by the sound_alike rules in
    data/respelling_mapping.json (e.g. Roo-druh == roodra, but != Roo-draa)."""
    rules = sound_rules()
    # A word-final short i is respelled "ee" (phonetics/respell.py final_vowels), so a word-final "i" sounds the same.
    s = re.sub(r"(?<=[a-z])i(?=\s|$)", "ee", respelling.lower().strip())
    # Per syllable, so "ih"/"uh" never swallow the next syllable's h (Vi-haa-ruh != Vi-aa-ruh).
    return "".join(rules.pattern.sub(lambda m: rules.token[m.group(0)], letters(syl))
                   for syl in re.split(r"[-\s]+", s))


def add_respelling_candidate(candidates: list[Candidate], value: str, source: str, confidence: str) -> None:
    """A respelling (the input file's value, or a folder file's) as a candidate. If another candidate sounds
    the same, the source joins it instead. The candidate has no IAST: a respelling can't be turned back."""
    value = value.strip()
    if not value:
        return
    # An exact match (ignoring case and hyphens) wins over a sound-alike one.
    match = (next((c for c in candidates if c.respelling and letters(c.respelling) == letters(value)), None)
             or next((c for c in candidates if c.respelling and sound(c.respelling) == sound(value)), None))
    if match:
        agree(match, source, confidence)
        return
    candidates.append(Candidate(iast="", ipa="", respelling=value, sources=[source], confidence=confidence))


def match_spaces(key: str, iast: str) -> str:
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


def as_dict(c: Candidate, hide_sources: frozenset[str] = frozenset()) -> dict:
    """A candidate as written to the meta file and shown to the LLM picker."""
    return {"respelling": c.respelling, "iast": c.iast, "ipa": c.ipa,
            "sources": [s for s in c.sources if s not in hide_sources], "confidence": c.confidence}
