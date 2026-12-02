"""Build the Monier-Williams headword index from the Cologne raw data.

Usage:
    python -m phonetic_validator.mw_build [--mw-file path/to/mw.txt] [--output path/to/mw_index.json]

Downloads mw.txt from GitHub if not provided, then extracts headwords and builds
a reverse index: stripped-ASCII → list of IAST headwords.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path

from phonetic_validator.slp1 import slp1_to_iast, strip_diacritics

MW_URL = "https://raw.githubusercontent.com/sanskrit-lexicon/csl-orig/master/v02/mw/mw.txt"
DEFAULT_OUTPUT = Path(__file__).resolve().parent.parent.parent / "data" / "mw_index.json"
ENTRY_RE = re.compile(r"<L>[^<]*<pc>[^<]*<k1>([^<]+)")


def extract_headwords(mw_path: Path) -> set[str]:
    """Extract unique SLP1 headwords from mw.txt."""
    headwords: set[str] = set()
    with open(mw_path, encoding="utf-8") as f:
        for line in f:
            m = ENTRY_RE.match(line)
            if m:
                headwords.add(m.group(1))
    return headwords


def build_index(headwords: set[str]) -> dict[str, list[str]]:
    """Build stripped-ASCII → list of IAST headwords index.

    Multiple IAST forms can map to the same stripped key (e.g. 'kala' → ['kalā', 'kala']).
    """
    index: dict[str, list[str]] = defaultdict(list)
    for slp1 in sorted(headwords):
        iast = slp1_to_iast(slp1)
        key = strip_diacritics(iast)
        if iast not in index[key]:
            index[key].append(iast)
    return dict(index)


def download_mw(dest: Path) -> None:
    """Download mw.txt from the Cologne GitHub repo."""
    print(f"Downloading MW dictionary from {MW_URL}...")
    print("(This is ~50 MB and takes a minute.)")
    dest.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(MW_URL, dest)
    print(f"Saved to {dest}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build the MW headword index")
    parser.add_argument("--mw-file", type=Path, default=None, help="Path to mw.txt (downloads if not given)")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output index path")
    args = parser.parse_args(argv)

    mw_path = args.mw_file
    if mw_path is None:
        mw_path = args.output.parent / "mw.txt"
        if not mw_path.is_file():
            download_mw(mw_path)

    print(f"Reading headwords from {mw_path}...")
    headwords = extract_headwords(mw_path)
    print(f"  {len(headwords)} unique headwords")

    print("Building index...")
    index = build_index(headwords)
    print(f"  {len(index)} lookup keys")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False)
    print(f"Wrote {args.output} ({args.output.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
