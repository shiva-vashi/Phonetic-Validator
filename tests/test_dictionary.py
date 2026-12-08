"""Cologne dictionary indexes, SLP1 transliteration and the IPA edge cases."""
from __future__ import annotations

from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.phonetics.ipa import iast_to_ipa
from phonetic_validator.phonetics.slp1 import iast_to_slp1, slp1_to_iast, strip_diacritics
from phonetic_validator.sources import dictionary
from phonetic_validator.sources.dictionary import DictionaryIndex, index_path

SAMPLE = """<L>1<pc>0001-a<k1>Siva<k2>Siva
<L>2<pc>0001-b<k1>SivA<k2>SivA
<L>3<pc>0001-c<k1>kfzRa<k2>kfzRa
not an entry line
"""


def test_build_downloads_once_and_indexes_headwords(tmp_path, monkeypatch):
    downloads = []

    def fake_download(url, dest):
        downloads.append(url)
        dest.write_text(SAMPLE, encoding="utf-8")

    monkeypatch.setattr(dictionary.urllib.request, "urlretrieve", fake_download)
    source = SourceConfig("tiny", "dictionary", url="https://example.invalid/tiny.txt")
    dictionary.build(source, tmp_path)
    dictionary.build(source, tmp_path)                   # the raw file is already there: no second download
    assert downloads == ["https://example.invalid/tiny.txt"]

    index = DictionaryIndex("tiny", index_path("tiny", tmp_path))
    assert sorted(index.lookup("Siva")) == ["śiva", "śivā"]
    assert index.lookup("krsna") == ["kṛṣṇa"]
    assert index.lookup("nothing") == []


def test_build_all_builds_enabled_dictionaries(monkeypatch):
    built = []
    monkeypatch.setattr(dictionary, "build", lambda source, stats=None: built.append(source.name) or 0)
    dictionary.build_all()
    assert built == [s.name for s in get_config().resolver.enabled("dictionary")]


def test_a_dictionary_download_is_logged_with_its_url_and_sizes(monkeypatch, caplog):
    import logging

    def fake_build(source, stats=None):
        stats.update(downloaded=True, raw_bytes=5000, keys=40, index_bytes=900)
        return 50
    monkeypatch.setattr(dictionary, "build", fake_build)
    caplog.set_level(logging.INFO)

    dictionary.build_all()

    event = next(r.event for r in caplog.records if getattr(r, "event", None))
    source = get_config().resolver.enabled("dictionary")[0]
    assert (event.operation, event.provider, event.http.url) == ("dictionary.build", source.name, source.url)
    assert (event.http.status_code, event.http.response_bytes) == (200, 5000)
    assert event.metadata == {"headwords": 50, "downloaded": True, "raw_bytes": 5000, "keys": 40,
                              "index_bytes": 900, "label": source.label}


def test_lookup_without_an_index_returns_nothing(tmp_path):
    assert DictionaryIndex("missing", tmp_path / "missing_index.json").lookup("siva") == []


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
