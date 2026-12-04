"""IAST -> English respelling (e.g. bhairava -> By-ruh-vuh) that TTS reads as written.

Mapping lives in data/respelling_mapping.json.
"""
from __future__ import annotations

import json

from phonetic_validator.config import get_config
from phonetic_validator.ipa import VOWELS, _tokenize


def _load() -> dict:
    with open(get_config().data_path / "respelling_mapping.json", encoding="utf-8") as f:
        return json.load(f)


_MAP = _load()
_VOW = _MAP["vowels"]
_CLOSED = _MAP.get("closed_vowels", {})
_INITIAL = _MAP.get("word_initial_vowels", {})
_OPEN = {k: v for k, v in _MAP.get("open_vowels", {}).items() if not k.startswith("_")}
_FINAL = {k: v for k, v in _MAP.get("final_vowels", {}).items() if not k.startswith("_")}
_CONS = {**_MAP["consonants"], **_MAP.get("clusters", {})}
_ONSET_LIQUIDS = frozenset(_MAP.get("onset_liquids", ["r"]))


def iast_to_respelling(iast: str) -> str:
    """Respell an IAST phrase: syllables joined by '-', each word capitalized."""
    return " ".join(_respell_word(w) for w in iast.lower().split())


def _syllables(tokens: list[str]) -> list[list[str]]:
    vowels = [i for i, t in enumerate(tokens) if t in VOWELS]
    if len(vowels) <= 1:
        return [tokens]
    starts = [0]
    for v1, v2 in zip(vowels, vowels[1:]):
        cluster = v2 - v1 - 1
        start = v2 - 1 if cluster >= 1 else v2
        # stop + r stays together as the next onset (ru-dra -> Roo-druh)
        if cluster >= 2 and tokens[v2 - 1] in _ONSET_LIQUIDS and cluster == 2:
            start = v2 - 2
        starts.append(start)
    return [tokens[s:e] for s, e in zip(starts, starts[1:] + [len(tokens)])]


def _respell_word(word: str) -> str:
    tokens: list[str] = []
    for t in _tokenize(word):
        if not (tokens and t == tokens[-1] and t not in VOWELS):  # sattva -> satva -> Sut-vuh
            tokens.append(t)
    syls = _syllables(tokens)
    out = [_respell_syllable(syl, word_initial=si == 0, word_final=si == len(syls) - 1)
           for si, syl in enumerate(syls)]
    text = "-".join(p for p in out if p)
    return text[:1].upper() + text[1:]


def _respell_syllable(tokens: list[str], word_initial: bool, word_final: bool = False) -> str:
    vowel_idx = next((i for i, t in enumerate(tokens) if t in VOWELS), None)
    closed = vowel_idx is not None and any(t not in VOWELS for t in tokens[vowel_idx + 1:])
    parts: list[str] = []
    for i, tok in enumerate(tokens):
        if tok in VOWELS:
            if closed and tok in _CLOSED:
                parts.append(_CLOSED[tok])
            elif word_initial and i == 0 and tok in _INITIAL:
                parts.append(_INITIAL[tok])
            elif not closed and word_final and tok in _FINAL and not (word_initial and i == 0):
                parts.append(_FINAL[tok])
            elif not closed and not word_final and tok in _OPEN:
                parts.append(_OPEN[tok])
            else:
                parts.append(_VOW.get(tok, tok))
        else:
            parts.append(_CONS.get(tok, tok))
    return "".join(parts)
