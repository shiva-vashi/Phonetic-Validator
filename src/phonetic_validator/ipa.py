"""IAST → Kokoro IPA conversion.

Deterministic: given an IAST string, produces the IPA that Kokoro (misaki English G2P) can say.
Mapping tables are loaded from data/ipa_mapping.json so they can be tuned without editing code.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from phonetic_validator.config import get_config


def _load_mapping() -> tuple[dict[str, str], dict[str, str], dict[str, list[str]], str]:
    """Load vowel/consonant maps and anusvara groups from ipa_mapping.json."""
    path = get_config().data_path / "ipa_mapping.json"
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    vowels = data["vowels"]
    consonants = data["consonants"]
    anusvara_cfg = data["_anusvara_groups"]
    # Build trigger → ipa lookup for anusvara.
    anusvara_map: dict[str, str] = {}
    for group_key, group in anusvara_cfg.items():
        if group_key.startswith("_") or group_key == "default":
            continue
        for trigger in group["triggers"]:
            anusvara_map[trigger] = group["ipa"]
    anusvara_default = anusvara_cfg.get("default", "m")
    return vowels, consonants, anusvara_map, anusvara_default


VOWELS, CONSONANTS, _ANUSVARA_MAP, _ANUSVARA_DEFAULT = _load_mapping()

# IAST characters sorted longest-first so digraphs match before single chars.
_IAST_TOKENS = sorted(
    list(VOWELS.keys()) + list(CONSONANTS.keys()) + ["ṃ", "ḥ"],
    key=len, reverse=True,
)
_TOKEN_RE = re.compile("|".join(re.escape(t) for t in _IAST_TOKENS))

_CONSONANT_SET = set(CONSONANTS.keys())

# Long/heavy vowels for syllable weight (any vowel whose IPA contains 'ː', plus diphthongs).
_LONG_VOWELS = frozenset(
    k for k, v in VOWELS.items() if "ː" in v or len(k) == 2  # ai, au are diphthongs
)


def iast_to_ipa(iast: str) -> str:
    """Convert an IAST string to Kokoro-compatible IPA.

    Returns the IPA without enclosing slashes — the caller adds those.
    """
    iast = iast.lower().strip()
    tokens = _tokenize(iast)
    ipa_parts: list[str] = []

    i = 0
    while i < len(tokens):
        tok = tokens[i]

        if tok == "ṃ":
            next_cons = _next_consonant(tokens, i + 1)
            ipa_parts.append(_ANUSVARA_MAP.get(next_cons, _ANUSVARA_DEFAULT) if next_cons else _ANUSVARA_DEFAULT)
            i += 1
            continue

        if tok == "ḥ":
            # Visarga: h, or dropped at word end.
            if i + 1 < len(tokens):
                ipa_parts.append("h")
            i += 1
            continue

        if tok in CONSONANTS:
            ipa_parts.append(CONSONANTS[tok])
            i += 1
            continue

        if tok in VOWELS:
            ipa_parts.append(VOWELS[tok])
            i += 1
            continue

        # Unknown token — pass through.
        ipa_parts.append(tok)
        i += 1

    result = "".join(ipa_parts)
    result = _add_stress(result, iast)
    return result


def _tokenize(iast: str) -> list[str]:
    """Split IAST into tokens (longest match first), keeping unrecognised chars."""
    tokens: list[str] = []
    pos = 0
    while pos < len(iast):
        m = _TOKEN_RE.match(iast, pos)
        if m:
            tokens.append(m.group())
            pos = m.end()
        else:
            if iast[pos] != " ":
                tokens.append(iast[pos])
            pos += 1
    return tokens


def _next_consonant(tokens: list[str], start: int) -> str | None:
    for i in range(start, len(tokens)):
        if tokens[i] in _CONSONANT_SET:
            return tokens[i]
    return None


def _syllabify(iast: str) -> list[str]:
    """Rough syllable split for stress placement. Returns syllable strings.

    Rule: between two vowels, the last consonant starts the next syllable;
    all earlier consonants close the previous syllable. A single consonant
    between vowels goes entirely to the next syllable (open syllable).
    """
    iast = iast.lower().strip()
    tokens = _tokenize(iast)

    vowel_positions: list[int] = []
    for idx, tok in enumerate(tokens):
        if tok in VOWELS:
            vowel_positions.append(idx)

    if len(vowel_positions) <= 1:
        return [iast]

    # Build syllable boundaries: each boundary is the token index where a new syllable starts.
    boundaries = [0]
    for si in range(len(vowel_positions) - 1):
        v1 = vowel_positions[si]
        v2 = vowel_positions[si + 1]
        cluster_len = v2 - v1 - 1  # consonants between the two vowels
        if cluster_len <= 1:
            boundaries.append(v1 + 1)  # single or no consonant → next syllable starts there
        else:
            boundaries.append(v2 - 1)  # last consonant of cluster starts next syllable

    syllables: list[str] = []
    for i, start in enumerate(boundaries):
        end = boundaries[i + 1] if i + 1 < len(boundaries) else len(tokens)
        syllables.append("".join(tokens[start:end]))

    return syllables


def _is_heavy(syllable_tokens: list[str]) -> bool:
    """A syllable is heavy if it has a long vowel or ends in a consonant."""
    has_long_vowel = any(t in _LONG_VOWELS for t in syllable_tokens)
    if has_long_vowel:
        return True
    # Check if syllable ends with a consonant (closed syllable).
    vowel_seen = False
    for t in syllable_tokens:
        if t in VOWELS:
            vowel_seen = True
        elif vowel_seen and t in _CONSONANT_SET:
            return True
    return False


def _add_stress(ipa: str, iast: str) -> str:
    """Add primary stress mark using Sanskrit weight rule:
    heavy penultimate → stress penult, else stress antepenultimate.
    For 1-2 syllable words, stress falls on the first syllable.
    """
    syllables = _syllabify(iast)
    if len(syllables) <= 1:
        return "ˈ" + ipa if ipa else ipa

    # Determine stressed syllable index.
    if len(syllables) == 2:
        stress_idx = 0
    else:
        penult_tokens = _tokenize(syllables[-2])
        if _is_heavy(penult_tokens):
            stress_idx = len(syllables) - 2
        else:
            stress_idx = max(0, len(syllables) - 3)

    # Convert each syllable to IPA and insert stress mark.
    syl_ipas: list[str] = []
    for idx, syl in enumerate(syllables):
        syl_ipa = _syllable_to_ipa(syl)
        if idx == stress_idx:
            syl_ipa = "ˈ" + syl_ipa
        syl_ipas.append(syl_ipa)

    return "".join(syl_ipas)


def _syllable_to_ipa(syl: str) -> str:
    """Convert a single syllable's IAST to IPA (without stress)."""
    tokens = _tokenize(syl)
    parts: list[str] = []
    for tok in tokens:
        if tok == "ṃ":
            parts.append("m")
        elif tok == "ḥ":
            parts.append("h")
        elif tok in CONSONANTS:
            parts.append(CONSONANTS[tok])
        elif tok in VOWELS:
            parts.append(VOWELS[tok])
        else:
            parts.append(tok)
    return "".join(parts)


def format_kokoro(word: str, ipa: str) -> str:
    """Format as Kokoro pronunciation value: /IPA/ (bracket wrapping happens at script generation)."""
    return f"/{ipa}/"
