"""IAST -> English respelling (e.g. bhairava -> By-ruh-vuh) that TTS reads as written.

Mapping lives in data/respelling_mapping.json.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

from phonetic_validator.config import get_config
from phonetic_validator.phonetics.ipa import is_vowel, tokenize
from phonetic_validator.utilities.files import load_json


def without_notes(table: dict) -> dict:
    return {k: v for k, v in table.items() if not k.startswith("_")}


@dataclass(frozen=True)
class RespellTables:
    """data/respelling_mapping.json, ready to use."""
    vowels: dict[str, str]
    closed: dict[str, str]          # vowel in a closed syllable
    initial: dict[str, str]         # vowel starting a word
    open: dict[str, str]            # vowel ending a syllable inside a word
    final: dict[str, str]           # vowel ending a word
    consonants: dict[str, str]      # consonants and clusters
    onset_liquids: frozenset[str]
    english_endings: dict[str, str]  # English ending -> how English says it (s -> z)


@functools.cache
def tables() -> RespellTables:
    """The respelling tables, read from data/respelling_mapping.json on first use."""
    m = load_json(get_config().data_path / "respelling_mapping.json")
    return RespellTables(m["vowels"], m.get("closed_vowels", {}), m.get("word_initial_vowels", {}),
                         without_notes(m.get("open_vowels", {})), without_notes(m.get("final_vowels", {})),
                         {**m["consonants"], **m.get("clusters", {})}, frozenset(m.get("onset_liquids", ["r"])),
                         without_notes(m.get("english_endings", {})))


def iast_to_respelling(iast: str) -> str:
    """Respell an IAST phrase: syllables joined by '-', each word capitalized."""
    return " ".join(respell_word(w) for w in iast.lower().split())


def syllables(tokens: list[str]) -> list[list[str]]:
    vowels = [i for i, t in enumerate(tokens) if is_vowel(t)]
    if len(vowels) <= 1:
        return [tokens]
    starts = [0]
    for v1, v2 in zip(vowels, vowels[1:]):
        cluster = v2 - v1 - 1
        start = v2 - 1 if cluster >= 1 else v2
        # stop + r stays together as the next onset (ru-dra -> Roo-druh)
        if cluster >= 2 and tokens[v2 - 1] in tables().onset_liquids and cluster == 2:
            start = v2 - 2
        starts.append(start)
    return [tokens[s:e] for s, e in zip(starts, starts[1:] + [len(tokens)])]


def respell_word(word: str) -> str:
    tokens: list[str] = []
    for t in tokenize(word):
        if not (tokens and t == tokens[-1] and not is_vowel(t)):  # sattva -> satva -> Sut-vuh
            tokens.append(t)
    syls = syllables(tokens)
    out = [respell_syllable(syl, word_initial=si == 0, word_final=si == len(syls) - 1)
           for si, syl in enumerate(syls)]
    text = "-".join(p for p in out if p)
    return text[:1].upper() + text[1:]


def respell_syllable(tokens: list[str], word_initial: bool, word_final: bool = False) -> str:
    t = tables()
    vowel_idx = next((i for i, tok in enumerate(tokens) if is_vowel(tok)), None)
    closed = vowel_idx is not None and any(not is_vowel(tok) for tok in tokens[vowel_idx + 1:])
    parts: list[str] = []
    for i, tok in enumerate(tokens):
        if is_vowel(tok):
            if closed and tok in t.closed:
                parts.append(t.closed[tok])
            elif word_initial and i == 0 and tok in t.initial:
                parts.append(t.initial[tok])
            elif not closed and word_final and tok in t.final and not (word_initial and i == 0):
                parts.append(t.final[tok])
            elif not closed and not word_final and tok in t.open:
                parts.append(t.open[tok])
            else:
                parts.append(t.vowels.get(tok, tok))
        else:
            parts.append(t.consonants.get(tok, tok))
    return "".join(parts)
