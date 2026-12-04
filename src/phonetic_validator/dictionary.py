"""Cologne Sanskrit dictionary sources (Monier-Williams, Apte, ...).

Each "dictionary" source in config.json has a `url` to its raw Cologne file. `build()` downloads it to
data/<name>.txt and writes data/<name>_index.json: stripped-ASCII key -> list of IAST headwords.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.request
from collections import defaultdict
from pathlib import Path

from phonetic_validator.config import SourceConfig, get_config
from phonetic_validator.files import read_json
from phonetic_validator.slp1 import slp1_to_iast, strip_diacritics

log = logging.getLogger(__name__)

ENTRY_RE = re.compile(r"<L>[^<]*<pc>[^<]*<k1>([^<]+)")


def index_path(name: str, data_path: Path | None = None) -> Path:
    return (data_path or get_config().data_path) / f"{name}_index.json"


def lookup_key(word: str) -> str:
    """How a word is looked up: lowercase plain letters, no hyphens or spaces."""
    return strip_diacritics(word.lower().strip().replace("-", "").replace(" ", ""))


class DictionaryIndex:
    """One dictionary's index (data/<name>_index.json), read on the first lookup."""

    def __init__(self, name: str, path: Path):
        self.name, self.path = name, path
        self._entries: dict[str, list[str]] | None = None

    def lookup(self, word: str) -> list[str]:
        """IAST headwords matching a loosely romanized word, or []."""
        if self._entries is None:
            self._entries = read_json(self.path, None)
            if not isinstance(self._entries, dict):
                log.warning("%s index not found at %s — run: python main.py --build-dicts", self.name, self.path)
                self._entries = {}
        return self._entries.get(lookup_key(word), [])


def build(source: SourceConfig, data_path: Path | None = None) -> None:
    """Download (if missing) and index one dictionary source, in data_path (default: the config's data/)."""
    data_path = data_path or get_config().data_path
    raw = data_path / f"{source.name}.txt"
    if not raw.is_file():
        log.info("[%s] Downloading %s ...", source.name, source.label or source.name)
        raw.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(source.url, raw)

    headwords: set[str] = set()
    with open(raw, encoding="utf-8") as f:
        for line in f:
            m = ENTRY_RE.match(line)
            if m:
                headwords.add(m.group(1))

    index: dict[str, list[str]] = defaultdict(list)
    for slp1 in sorted(headwords):
        iast = slp1_to_iast(slp1)
        key = strip_diacritics(iast)
        if iast not in index[key]:
            index[key].append(iast)

    out = index_path(source.name, data_path)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    log.info("[%s] %d headwords, %d keys -> %s", source.name, len(headwords), len(index), out.name)


def build_all() -> None:
    for source in get_config().resolver.enabled("dictionary"):
        build(source)
