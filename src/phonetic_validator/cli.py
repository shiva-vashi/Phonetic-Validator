"""CLI entry point for the phonetic validator."""
from __future__ import annotations

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from phonetic_validator.config import get_config


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="Validate and regenerate Sanskrit pronunciations as respellings for Kokoro TTS",
    )
    parser.add_argument("input", nargs="?", type=Path, default=None,
                        help="Path to pronunciations.json (default: input_file in config.json)")
    parser.add_argument("-o", "--output-dir", type=Path, default=None, help="Output directory (default: output/)")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    parser.add_argument("--word", type=str, default=None,
                        help="Show every source's candidates for one word (no LLM)")
    parser.add_argument("--build-dicts", action="store_true",
                        help="Download and index every enabled dictionary source in config.json, then exit")
    parser.add_argument("--stats", action="store_true", help="Show source and confidence breakdown")
    parser.add_argument("--no-llm", action="store_true",
                        help="Skip both LLM steps (LLM source and LLM picker) for this run")
    parser.add_argument("--learn", action="store_true",
                        help="Add high-confidence words from output/pronunciations.meta.json to "
                             "data/learned_iast.json (no LLM calls), then exit")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s: %(message)s")

    if args.build_dicts:
        from phonetic_validator.dictionary import build_all
        build_all()
        return

    if args.learn:
        from phonetic_validator.bootstrap import learn_from_output
        from phonetic_validator.sources import learned_path
        added = learn_from_output(args.output_dir)
        print(f"Added {added} words to {learned_path(get_config())}")
        return

    if args.word:
        from phonetic_validator.bootstrap import build_resolver
        from phonetic_validator.candidates import best, settled_confidence
        candidates = build_resolver(get_config()).resolve_all(args.word)
        top = best(candidates)
        print(f"  Word: {args.word}")
        print(f"  Candidates ({len(candidates)}):")
        for i, c in enumerate(candidates):
            marker = " <-- best" if c is top else ""
            print(f"    [{i}] {c.respelling:24s} IAST={c.iast}  IPA={c.ipa}  "
                  f"sources={','.join(c.sources)} ({c.confidence}){marker}")
        print(f"  Confidence: {settled_confidence(candidates)}")
        return

    if args.input is None:
        args.input = get_config().input_path
    if args.input is None:
        parser.error("no input: pass a path to pronunciations.json or set input_file in config.json")
    if not args.input.is_file():
        print(f"Error: {args.input} not found", file=sys.stderr)
        sys.exit(1)

    from phonetic_validator.bootstrap import run
    result = run(args.input, args.output_dir, use_llm=not args.no_llm)

    s = result.stats
    print(f"\n{s['total']} entries processed:")
    print(f"  {s['manual']} manual overrides")
    print(f"  {s['confirmed']} confirmed as-is")
    print(f"  {s['generated']} generated respellings")
    print(f"  {s['llm_source']} LLM source answers")
    print(f"  {s['llm_picked']} LLM picks")
    print(f"  {s['review']} flagged for review")

    if args.stats:
        sources: Counter = Counter()
        confidences: Counter = Counter()
        for meta in result.meta.values():
            sources["+".join(meta.get("sources", [])) or meta["status"]] += 1
            confidences[meta.get("confidence", meta["status"])] += 1
        print("\nBy source (agreeing sources joined with +):")
        for name, count in sources.most_common():
            print(f"  {name:<24} {count}")
        print("\nBy confidence:")
        for name, count in confidences.most_common():
            print(f"  {name:<10} {count}")


if __name__ == "__main__":
    main()
