"""CLI entry point for the phonetic validator."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from functools import partial
from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.core.events import LogContext
from phonetic_validator.ops.run_log import OK, console_only, run_command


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

    if args.word:
        console_only(args.verbose)
        from phonetic_validator.bootstrap import build_resolver
        from phonetic_validator.core.candidates import best, settled_confidence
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

    if args.build_dicts:
        work = build_dicts
    elif args.learn:
        work = partial(learn, args.output_dir)
    else:
        if args.input is None:
            args.input = get_config().input_path
        if args.input is None:
            parser.error("no input: pass a path to pronunciations.json or set input_file in config.json")
        if not args.input.is_file():
            print(f"Error: {args.input} not found", file=sys.stderr)
            sys.exit(1)
        work = partial(validate, args)

    cfg = get_config()
    command = " ".join(sys.argv[1:] if argv is None else argv)
    code = run_command(cfg.log_path, command, work, keep_days=cfg.log_keep_days, verbose=args.verbose)
    if code != OK:
        sys.exit(code)


def build_dicts(logctx: LogContext) -> None:
    from phonetic_validator.sources.dictionary import build_all
    build_all(logctx)


def learn(output_dir: Path | None, logctx: LogContext) -> dict[str, int]:
    from phonetic_validator.bootstrap import learn_from_output
    added = learn_from_output(output_dir)
    print(f"Added {added} words to {get_config().learned_path}")
    return {"learned": added}


def validate(args: argparse.Namespace, logctx: LogContext) -> dict[str, int]:
    from phonetic_validator.bootstrap import run
    result = run(args.input, args.output_dir, use_llm=not args.no_llm, logctx=logctx)
    print_summary(result, args.stats)
    return dict(result.stats)


def print_summary(result, show_stats: bool) -> None:
    s = result.stats
    print(f"\n{s['total']} entries processed:")
    print(f"  {s['manual']} manual overrides")
    print(f"  {s['confirmed']} confirmed as-is")
    print(f"  {s['generated']} generated respellings")
    print(f"  {s['llm_source']} LLM source answers")
    print(f"  {s['llm_picked']} LLM picks")
    print(f"  {s['review']} flagged for review")

    if show_stats:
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
