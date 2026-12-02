"""CLI entry point for the phonetic validator."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from phonetic_validator.pipeline import run


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Validate and regenerate Sanskrit pronunciations as IPA for Kokoro TTS",
    )
    parser.add_argument(
        "input", nargs="?", type=Path, default=None,
        help="Path to pronunciations.json",
    )
    parser.add_argument(
        "-o", "--output-dir", type=Path, default=None,
        help="Output directory (default: output/)",
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true",
        help="Verbose logging",
    )
    parser.add_argument(
        "--word", type=str, default=None,
        help="Process a single word and print its IPA (for testing)",
    )
    parser.add_argument(
        "--build-mw", action="store_true",
        help="Download and build the Monier-Williams dictionary index, then exit",
    )
    parser.add_argument(
        "--stats", action="store_true",
        help="Show resolution stats (source breakdown) without writing output files",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    if args.build_mw:
        from phonetic_validator.mw_build import main as mw_main
        mw_main()
        return

    if args.word:
        from phonetic_validator.resolver import resolve
        from phonetic_validator.ipa import iast_to_ipa, format_kokoro
        res = resolve(args.word)
        ipa = iast_to_ipa(res.iast)
        print(f"  Key:        {args.word}")
        print(f"  IAST:       {res.iast}")
        print(f"  Source:     {res.source} ({res.confidence})")
        print(f"  IPA:        {ipa}")
        print(f"  Kokoro:     {format_kokoro(args.word, ipa)}")
        if res.candidates and len(res.candidates) > 1:
            print(f"  Candidates: {', '.join(res.candidates)}")
        return

    if args.input is None:
        parser.error("the following argument is required: input (path to pronunciations.json)")

    if not args.input.is_file():
        print(f"Error: {args.input} not found", file=sys.stderr)
        sys.exit(1)

    result = run(args.input, args.output_dir)

    print(f"\n{result.stats['total']} entries processed:")
    print(f"  {result.stats['manual']} manual overrides")
    print(f"  {result.stats['confirmed']} confirmed as-is")
    print(f"  {result.stats['generated']} generated IPA")
    print(f"  {result.stats['review']} flagged for review")

    if args.stats:
        _print_stats(result)


def _print_stats(result) -> None:
    """Print detailed resolution source breakdown."""
    from collections import Counter
    sources = Counter()
    confidences = Counter()
    for key, meta in result.meta.items():
        sources[meta.get("source", "unknown")] += 1
        confidences[meta.get("confidence", "unknown")] += 1

    print("\nBy source:")
    for source, count in sources.most_common():
        print(f"  {source:<10} {count}")

    print("\nBy confidence:")
    for conf, count in confidences.most_common():
        print(f"  {conf:<10} {count}")


if __name__ == "__main__":
    main()
