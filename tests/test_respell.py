"""IAST -> respelling (data/respelling_mapping.json)."""
from __future__ import annotations

import pytest

from phonetic_validator.phonetics.respell import iast_to_respelling


@pytest.mark.parametrize("iast, expected", [
    ("bhairava", "By-ruh-vuh"),           # aspirate dropped, ai -> y, short a -> uh
    ("kāla bhairava", "Kaa-luh By-ruh-vuh"),  # each word capitalized, space kept
    ("sattva", "Sut-vuh"),                # geminate tt collapsed; closed short a -> u
    ("rudra", "Roo-druh"),                # stop + r stays together as the next onset
    ("śiva", "Shih-vuh"),                 # open short i inside a word -> ih (not "shy")
    ("pārvatī", "Paar-vuh-tee"),          # long ī -> ee
    ("agni", "Ug-nee"),                   # word-final short i -> ee
    ("kṛṣṇa", "Krish-nuh"),               # ṛ in a closed syllable stays ri
    ("ṛṣi", "Rih-shee"),                  # open ṛ -> rih, final i -> ee
    ("jñāna", "Gyaa-nuh"),                # jñ cluster -> gy
    ("vidyā", "Vid-yaa"),                 # closed short i unchanged
])
def test_respelling(iast, expected):
    assert iast_to_respelling(iast) == expected
