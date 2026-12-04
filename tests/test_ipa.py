"""IAST -> IPA conversion."""
from __future__ import annotations

from phonetic_validator.ipa import _syllabify, iast_to_ipa


def test_basic_conversions():
    cases = {
        "śiva": "ˈʃɪvə",
        "rudra": "ˈɹʊdɹə",
        "gaṇeśa": "ɡəˈneːʃə",
    }
    for iast, expected in cases.items():
        assert iast_to_ipa(iast) == expected, iast


def test_syllabification():
    assert _syllabify("rudra") == ["rud", "ra"]
    assert _syllabify("śiva") == ["śi", "va"]
    assert _syllabify("abhinavagupta") == ["a", "bhi", "na", "va", "gup", "ta"]


def test_no_triple_consonants():
    """The syllabifier doesn't repeat consonants at syllable boundaries."""
    for iast in ["rudra", "abhinavagupta", "kurukṣetra", "lalitā"]:
        ipa = iast_to_ipa(iast)
        for i in range(len(ipa) - 2):
            assert not (ipa[i] == ipa[i + 1] == ipa[i + 2] and ipa[i].isalpha()), f"{iast} -> {ipa}"


def test_stress_monosyllable():
    assert iast_to_ipa("oṃ").startswith("ˈ")
