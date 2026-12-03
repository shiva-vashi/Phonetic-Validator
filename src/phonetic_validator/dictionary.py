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
from phonetic_validator.slp1 import slp1_to_iast, strip_diacritics

log = logging.getLogger(__name__)

ENTRY_RE = re.compile(r"<L>[^<]*<pc>[^<]*<k1>([^<]+)")
_indexes: dict[str, dict[str, list[str]]] = {}


def index_path(name: str) -> Path:
    return get_config().data_path / f"{name}_index.json"


def lookup(name: str, word: str) -> list[str]:
    """IAST headwords in dictionary `name` matching a loosely romanized word, or []."""
    if name not in _indexes:
        path = index_path(name)
        if path.is_file():
            with open(path, encoding="utf-8") as f:
                _indexes[name] = json.load(f)
        else:
            log.warning("%s index not found at %s — run: python main.py --build-dicts", name, path)
            _indexes[name] = {}
    key = strip_diacritics(word.lower().strip().replace("-", "").replace(" ", ""))
    return _indexes[name].get(key, [])


def build(source: SourceConfig) -> None:
    """Download (if missing) and index one dictionary source."""
    raw = get_config().data_path / f"{source.name}.txt"
    if not raw.is_file():
        print(f"[{source.name}] Downloading {source.label or source.name} ...")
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

    out = index_path(source.name)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    print(f"[{source.name}] {len(headwords)} headwords, {len(index)} keys -> {out.name}")


def build_all() -> None:
    for source in get_config().resolver.enabled("dictionary"):
        build(source)
