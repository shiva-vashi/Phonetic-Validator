"""Tests for the IAST → IPA conversion."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from phonetic_validator.ipa import iast_to_ipa, _syllabify
from phonetic_validator.resolver import resolve


def test_basic_conversions():
    cases = {
        "śiva": "ˈʃɪvə",
        "rudra": "ˈɹʊdɹə",
        "gaṇeśa": "ɡəˈneːʃə",
    }
    for iast, expected in cases.items():
        result = iast_to_ipa(iast)
        assert result == expected, f"{iast}: expected {expected!r}, got {result!r}"


def test_syllabification():
    assert _syllabify("rudra") == ["rud", "ra"]
    assert _syllabify("śiva") == ["śi", "va"]
    assert _syllabify("abhinavagupta") == ["a", "bhi", "na", "va", "gup", "ta"]


def test_no_double_consonants():
    """Ensure the syllabifier doesn't duplicate consonants at boundaries."""
    for iast in ["rudra", "abhinavagupta", "kurukṣetra", "lalitā"]:
        ipa = iast_to_ipa(iast)
        # No triple-same-consonant should appear.
        for i in range(len(ipa) - 2):
            if ipa[i] == ipa[i + 1] == ipa[i + 2] and ipa[i].isalpha():
                assert False, f"{iast} → {ipa}: triple consonant at pos {i}"


def test_resolver_dictionaries_agree():
    r = resolve("Rudra")
    assert r.iast == "rudra"
    assert "mw" in r.sources and "apte" in r.sources
    assert r.confidence == "high"


def test_resolver_rule_fallback():
    r = resolve("Somethingmadeup")
    assert r.source == "rule"
    assert r.confidence == "low"


def test_resolver_keeps_word_breaks_and_plural():
    assert resolve("Kala Bhairava").iast == "kāla bhairava"
    assert resolve("Puranas").iast.endswith("s")


def test_respelling():
    from phonetic_validator.respell import iast_to_respelling
    assert iast_to_respelling("bhairava") == "By-ruh-vuh"
    assert iast_to_respelling("kāla bhairava") == "Kaa-luh By-ruh-vuh"
    assert iast_to_respelling("sattva") == "Sut-vuh"


def test_stress_monosyllable():
    ipa = iast_to_ipa("oṃ")
    assert ipa.startswith("ˈ")


if __name__ == "__main__":
    test_basic_conversions()
    test_syllabification()
    test_no_double_consonants()
    test_resolver_dictionaries_agree()
    test_resolver_rule_fallback()
    test_resolver_keeps_word_breaks_and_plural()
    test_respelling()
    test_stress_monosyllable()
    print("All tests passed.")
