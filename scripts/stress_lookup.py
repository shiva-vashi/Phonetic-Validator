"""Stress test of the lookup API with the LLM on: how other apps see it, over many kinds of words.

    python scripts/stress_lookup.py                        # 2 passes, "used" = medium or above
    python scripts/stress_lookup.py --passes 3 --min-confidence high
    python scripts/stress_lookup.py --words Shivaratri Nataraja Spotify   # just these words, report as a table

The words and what each group must do are in tests/fixtures/stress_words.json (or --words-file).
Tests this checkout's src/, not the installed package. Each pass starts with an empty LLM cache folder, so every
answer is fresh (the learned list and dictionaries are read as usual). A word is "used" when its status is
"generated" and its confidence is at least --min-confidence: what a caller filtering on min_confidence would take.
Writes stress_results.json and stress_report.txt to --out (default: a new temp folder) and prints the report.
Needs Ollama running, and takes a while: roughly 270 words per pass.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from phonetic_validator.api import PhoneticLookup  # noqa: E402
from phonetic_validator.core.candidates import at_least  # noqa: E402
from phonetic_validator.phonetics.respell import iast_to_respelling  # noqa: E402
from phonetic_validator.utilities.files import load_json  # noqa: E402

WORDS_FILE = ROOT / "tests" / "fixtures" / "stress_words.json"
FIELDS = ("respelling", "iast", "confidence", "status", "origin", "sources", "picked_by")


@dataclass(frozen=True)
class WordLists:
    keyed: dict[str, str]          # Sanskrit word -> known IAST: must be used and match its respelling
    variants: dict[str, str]       # diacritic / odd-case spellings -> known IAST, checked the same way
    groups: dict[str, list[str]]   # words by kind
    must_use: list[str]            # groups whose words must be used
    must_not_use: list[str]        # groups whose words must not be used (gibberish is checked too)
    gibberish_sanskritish: frozenset[str]  # gibberish that looks Sanskrit: either way is fine

    def all_words(self) -> list[str]:
        return list(self.keyed) + list(self.variants) + [w for g in self.groups.values() for w in g]


def load_words(path: Path) -> WordLists:
    data = load_json(path)
    return WordLists(data["keyed"], data["variants"], data["groups"], data["must_use"], data["must_not_use"],
                     frozenset(data.get("gibberish_sanskritish", [])))


def run_pass(n: int, words: list[str], out: Path, min_confidence: str) -> dict[str, dict]:
    cache = Path(tempfile.mkdtemp(prefix=f"pass{n}-", dir=out))
    lookup = PhoneticLookup(use_llm=True, output_dir=cache)
    rows: dict[str, dict] = {}
    started = time.time()
    for i, w in enumerate(words, 1):
        t = time.time()
        row: dict = {"word": w}
        try:
            r = lookup.lookup(w)
            row.update({k: r.get(k) for k in FIELDS})
            used = r["status"] == "generated" and r["respelling"] and at_least(r["confidence"], min_confidence)
            row["used"] = r["respelling"] if used else None
        except Exception as e:  # finding crashes is the point of a stress test
            row["crash"] = f"{type(e).__name__}: {e}"
            row["trace"] = traceback.format_exc()
        row["seconds"] = round(time.time() - t, 2)
        rows[w] = row
        print(f"[pass {n} {i}/{len(words)} {time.time() - started:6.0f}s] {w[:30]:30} "
              f"{row.get('crash') or row.get('used') or '-'} ({row.get('confidence')}, {row.get('origin') or ''})",
              flush=True)
    return rows


def norm(s: str | None) -> str:
    return (s or "").casefold()


def describe(r: dict) -> str:
    return f"({r.get('confidence')}, {r.get('origin') or '-'}, {','.join(r.get('sources') or []) or '-'})"


def keyed_section(lines: list[str], label: str, table: dict[str, str], passes: list[dict]) -> None:
    lines.append(f"\n== {label}: {len(table)} words, must be used and match the expected respelling ==")
    for n, p in enumerate(passes, 1):
        used = [w for w in table if p[w].get("used")]
        exact = [w for w in used if norm(p[w]["used"]) == norm(iast_to_respelling(table[w]))]
        lines.append(f"  pass {n}: used {len(used)}/{len(table)}, exact {len(exact)}/{len(table)} "
                     f"({len(exact) / max(len(used), 1):.0%} of used)")
    lines.append("  misses (pass 1): word | got (confidence, origin, sources) | expected")
    for w, iast in table.items():
        r, expected = passes[0][w], iast_to_respelling(iast)
        if norm(r.get("used")) != norm(expected):
            got = r.get("used") or f"NOT USED: {r.get('crash') or r.get('status')} {r.get('respelling') or ''}"
            lines.append(f"    {w:22} {got:34} {describe(r)} | {expected}  [{iast}; chosen iast {r.get('iast')}]")


def report(passes: list[dict], lists: WordLists, min_confidence: str) -> str:
    first = passes[0]
    lines = [f"{len(passes)} fresh pass(es), {len(first)} words, used = generated at {min_confidence} or above"]
    crashes = sorted({w for p in passes for w, r in p.items() if "crash" in r})
    lines.append(f"\nCRASHES: {len(crashes)} {crashes}")
    for w in crashes:
        lines.append(f"  {w!r}: {next(p[w]['crash'] for p in passes if 'crash' in p[w])}")

    keyed_section(lines, "Sanskrit with known IAST", lists.keyed, passes)
    keyed_section(lines, "Diacritic / case variants", lists.variants, passes)

    for g in lists.must_use:
        words = lists.groups[g]
        lines.append(f"\n== {g}: must be used ==")
        for n, p in enumerate(passes, 1):
            lines.append(f"  pass {n}: used {sum(bool(p[w].get('used')) for w in words)}/{len(words)}")
        for w in words:
            r = first[w]
            got = r.get("used") or f"NOT USED: {r.get('crash') or r.get('status')}"
            lines.append(f"    {w:22} {got:40} {describe(r)}")

    for g in [*lists.must_not_use, "gibberish"]:
        words = lists.groups.get(g, [])
        bad = [[w for w in words if p[w].get("used") and w not in lists.gibberish_sanskritish] for p in passes]
        lines.append(f"\n== {g}: must NOT be used ({len(words)} words) ==")
        for n, b in enumerate(bad, 1):
            lines.append(f"  pass {n}: wrongly used {len(b)}")
        for w in sorted({x for b in bad for x in b}):
            lines.append(f"    {w:22} -> {first[w].get('used')!s:28} {describe(first[w])}")
        if g == "gibberish":
            for w in sorted(lists.gibberish_sanskritish & set(words)):
                lines.append(f"    (sanskrit-looking) {w}: {first[w].get('used')} ({first[w].get('confidence')})")

    lines.append("\n== loanwords (either is fine) ==")
    for w in lists.groups.get("loanwords", []):
        lines.append(f"    {w:12} {first[w].get('used') or '-':20} {describe(first[w])}")

    lines.append("\n== edge inputs (pass 1) ==")
    for w in lists.groups.get("edge", []):
        r = first[w]
        lines.append(f"    {w[:30]!r:34} {r.get('crash') or r.get('used') or '-'} "
                     f"({r.get('confidence')}, {r.get('status')}, respelling {r.get('respelling')!r})")

    if len(passes) > 1:
        diff = [w for w in first if any(norm(p[w].get("used")) != norm(first[w].get("used")) for p in passes[1:])]
        lines.append(f"\n== repeatability: {len(diff)} word(s) differ between passes ==")
        for w in diff:
            lines.append(f"    {w[:30]:30} " + " | ".join(str(p[w].get("used")) for p in passes))

    lines.append(timing(first))
    return "\n".join(lines)


def word_table(passes: list[dict], words: list[str]) -> str:
    lines = [f"{'word':22} " + " | ".join(f"pass {n}" for n in range(1, len(passes) + 1))]
    for w in words:
        lines.append(f"{w[:22]:22} " + " | ".join(
            f"{p[w].get('crash') or p[w].get('used') or '-'} {describe(p[w])}" for p in passes))
    lines.append(timing(passes[0]))
    return "\n".join(lines)


def timing(rows: dict[str, dict]) -> str:
    secs = sorted(r["seconds"] for r in rows.values())
    return (f"\n== time per word (pass 1): median {secs[len(secs) // 2]}s, p90 {secs[int(len(secs) * .9)]}s, "
            f"max {secs[-1]}s, total {sum(secs):.0f}s ==")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Stress-test the lookup API with the LLM on.")
    parser.add_argument("--passes", type=int, default=2, help="Fresh passes, each with an empty LLM cache")
    parser.add_argument("--min-confidence", default="medium", choices=["low", "medium", "high"],
                        help="Confidence a caller would take (default: medium)")
    parser.add_argument("--words", nargs="+", help="Only these words (a short table instead of the full report)")
    parser.add_argument("--words-file", type=Path, default=WORDS_FILE,
                        help="Word lists (default: tests/fixtures/stress_words.json)")
    parser.add_argument("--out", type=Path, help="Folder for caches and results (default: a new temp folder)")
    args = parser.parse_args(argv)

    out = args.out or Path(tempfile.mkdtemp(prefix="stress-"))
    out.mkdir(parents=True, exist_ok=True)
    lists = None if args.words else load_words(args.words_file)
    words = args.words or lists.all_words()
    passes = [run_pass(n, words, out, args.min_confidence) for n in range(1, args.passes + 1)]
    (out / "stress_results.json").write_text(json.dumps(passes, ensure_ascii=False, indent=1), encoding="utf-8")
    text = word_table(passes, words) if args.words else report(passes, lists, args.min_confidence)
    (out / "stress_report.txt").write_text(text, encoding="utf-8")
    print("\n" + text + f"\n\nResults in {out}")


if __name__ == "__main__":
    main()
