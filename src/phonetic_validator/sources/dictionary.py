"""The "dictionary" source: Cologne Sanskrit dictionaries (Monier-Williams, Apte, ...).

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

from phonetic_validator.config import Config, SourceConfig, get_config
from phonetic_validator.core.events import Category, HttpInfo, LogContext, ensure
from phonetic_validator.core.protocols import Proposal
from phonetic_validator.phonetics.slp1 import slp1_to_iast, strip_diacritics
from phonetic_validator.sources.base import stems
from phonetic_validator.utilities.files import read_json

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

    @property
    def found(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, list[str]]:
        """The index, read once; {} if it hasn't been built (bootstrap.build_resolver logs that as a
        source.load warning)."""
        if self._entries is None:
            entries = read_json(self.path, None)
            self._entries = entries if isinstance(entries, dict) else {}
        return self._entries

    def lookup(self, word: str) -> list[str]:
        """IAST headwords matching a loosely romanized word, or []."""
        return self.load().get(lookup_key(word), [])


class DictionarySource:
    """A Cologne dictionary index: one match is high confidence, several are medium."""

    def __init__(self, src: SourceConfig, cfg: Config):
        self.name = src.name
        self.suffixes = cfg.resolver.english_stem_suffixes
        self.index = DictionaryIndex(src.name, index_path(src.name, cfg.data_path))

    def has_headword(self, word: str) -> bool:
        return bool(self.index.lookup(word))

    def propose(self, key: str, original: str) -> list[Proposal]:
        matches = self.lookup(key.lower().strip())
        confidence = "high" if len(matches) == 1 else "medium"
        return [Proposal(iast, self.name, confidence) for iast in matches]

    def lookup(self, lower: str) -> list[str]:
        for stem, ending in stems(lower, self.suffixes):
            found = self.index.lookup(stem)
            if found:
                return [iast + ending for iast in found]
        words = lower.split()
        if len(words) > 1:
            per_word = [self.lookup(w) for w in words]
            if all(per_word):
                return [" ".join(pw[0] for pw in per_word)]
        return []


def build(source: SourceConfig, data_path: Path | None = None, stats: dict | None = None) -> int:
    """Download (if missing) and index one dictionary source, in data_path (default: the config's data/).
    Returns the number of headwords; `stats`, if given, gets downloaded, raw_bytes, keys and index_bytes."""
    data_path = data_path or get_config().data_path
    raw = data_path / f"{source.name}.txt"
    stats = stats if stats is not None else {}
    stats["downloaded"] = not raw.is_file()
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
    stats.update(raw_bytes=raw.stat().st_size, keys=len(index), index_bytes=out.stat().st_size)
    return len(headwords)


def build_all(logctx: LogContext | None = None) -> None:
    for source in get_config().resolver.enabled("dictionary"):
        with ensure(logctx).span(Category.METHOD, "dictionary.build", provider=source.name,
                                 http=HttpInfo(method="GET", url=source.url)) as span:
            event = span.span_event
            stats: dict = {}
            event.metadata["headwords"] = build(source, stats=stats)
            event.metadata.update(stats, label=source.label)
            if stats.get("downloaded") and event.http is not None:
                event.http.status_code, event.http.response_bytes = 200, stats.get("raw_bytes")
            else:
                event.http = None  # no request was made: the raw file was already there
            event.message = f"{source.label or source.name}: {event.metadata['headwords']} headwords"
