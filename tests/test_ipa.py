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


def test_folder_source_files(tmp_path):
    import dataclasses
    import json as _json
    import phonetic_validator.resolver as r
    from phonetic_validator.config import get_config

    (tmp_path / "one.json").write_text(_json.dumps({"_note": "x", "Kala": "kāla", "Foo": "Foo-vuh"}),
                                       encoding="utf-8")
    (tmp_path / "copy.json").write_text(_json.dumps({"Rudra": "Roo-druh"}), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{", encoding="utf-8")
    cfg = get_config()
    old = cfg.resolver.sources
    folder = dataclasses.replace(next(s for s in old if s.type == "folder"), name="t", path=str(tmp_path))
    object.__setattr__(cfg.resolver, "sources", (folder,))
    try:
        r.drop_folder_copies_of({"Rudra": "Roo-druh"})
        assert set(r._load_folder(folder)) == {"one"}
        assert [(c.iast, c.sources) for c in r.resolve_all("Kala")] == [("kāla", ["one"])]
        assert [(c.respelling, c.iast) for c in r.resolve_all("Foo")] == [("Foo-vuh", "")]
        assert r.resolve_all("Nothing") == []
    finally:
        object.__setattr__(cfg.resolver, "sources", old)
        r._folders.pop("t", None)
