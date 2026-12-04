"""Cologne dictionary indexes, SLP1 transliteration and the IPA edge cases."""
from __future__ import annotations

import dataclasses

from phonetic_validator import config as config_module
from phonetic_validator import dictionary
from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.ipa import iast_to_ipa
from phonetic_validator.slp1 import iast_to_slp1, slp1_to_iast, strip_diacritics

SAMPLE = """<L>1<pc>0001-a<k1>Siva<k2>Siva
<L>2<pc>0001-b<k1>SivA<k2>SivA
<L>3<pc>0001-c<k1>kfzRa<k2>kfzRa
not an entry line
"""


def use_data_dir(monkeypatch, path):
    cfg = get_config()
    monkeypatch.setattr(config_module, "_config", dataclasses.replace(cfg, data_dir=str(path)))


def test_build_downloads_once_and_indexes_headwords(tmp_path, monkeypatch):
    use_data_dir(monkeypatch, tmp_path)
    downloads = []

    def fake_download(url, dest):
        downloads.append(url)
        dest.write_text(SAMPLE, encoding="utf-8")

    monkeypatch.setattr(dictionary.urllib.request, "urlretrieve", fake_download)
    source = SourceConfig("tiny", "dictionary", url="https://example.invalid/tiny.txt")
    dictionary.build(source)
    dictionary.build(source)                     # the raw file is already there: no second download
    assert downloads == ["https://example.invalid/tiny.txt"]

    monkeypatch.setattr(dictionary, "_indexes", {})
    assert sorted(dictionary.lookup("tiny", "Siva")) == ["śiva", "śivā"]
    assert dictionary.lookup("tiny", "krsna") == ["kṛṣṇa"]
    assert dictionary.lookup("tiny", "nothing") == []


def test_build_all_builds_enabled_dictionaries(monkeypatch):
    built = []
    monkeypatch.setattr(dictionary, "build", lambda source: built.append(source.name))
    dictionary.build_all()
    assert built == [s.name for s in get_config().resolver.enabled("dictionary")]


def test_lookup_without_an_index_returns_nothing(tmp_path, monkeypatch):
    use_data_dir(monkeypatch, tmp_path)
    monkeypatch.setattr(dictionary, "_indexes", {})
    assert dictionary.lookup("missing", "siva") == []


def test_slp1_round_trip_and_strip():
    for slp1 in ["Siva", "kfzRa", "jYAna", "BagavAn"]:
        assert iast_to_slp1(slp1_to_iast(slp1)) == slp1
    assert slp1_to_iast("kfzRa") == "kṛṣṇa"
    assert strip_diacritics("Lalitā") == "lalita"


def test_ipa_anusvara_visarga_and_unknown_letters():
    assert iast_to_ipa("namaḥ") == iast_to_ipa("nama") + "h"   # visarga is an h
    assert "h" in iast_to_ipa("duḥkha")
    assert iast_to_ipa("saṃkalpa") and iast_to_ipa("haṃsa")    # anusvara before a stop and a sibilant
    assert "x" in iast_to_ipa("xyz")                             # unknown letters pass through
