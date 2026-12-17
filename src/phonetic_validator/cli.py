"""CLI entry point for the phonetic validator."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Callable
from functools import partial
from pathlib import Path

from phonetic_validator.config import config_summary, get_config
from phonetic_validator.core.events import Category, LogContext
from phonetic_validator.ops.run_log import OK, run_command
from phonetic_validator.ops.task_tracker import TaskTracker
from phonetic_validator.tasks import add_arguments


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    args = build_parser().parse_args(argv)
    if args.write_task_manifest:
        from phonetic_validator.services.actionhub import write_task_manifest
        print(f"Wrote {write_task_manifest()}")
        return

    cfg = get_config()
    tracker = TaskTracker(cfg.log_path, cfg.task_history_keep)
    if args.status:
        print("\n".join(tracker.status_lines()))
        return

    # Only one validate or stress run at a time: two would fight over Ollama (and validate's output files).
    # --learn stays safe to run during one (it only adds to the learned list).
    inputs: list[str] = []
    exclusive = False
    work: Callable[[LogContext], dict[str, int] | None]
    if args.word:
        task, work = "word", partial(show_word, args.word)
    elif args.build_dicts:
        task, work = "build-dicts", build_dicts
    elif args.learn:
        task, work = "learn", partial(learn, args.output_dir)
    elif args.stress:
        task, work, exclusive = "stress", partial(stress, stress_argv(args)), True
    else:
        if args.input is None:
            args.input = get_config().input_path
        if args.input is None:
            task, work = "validate", partial(missing_input, "No input: pass a path to pronunciations.json or "
                                                            "set input_file in config.json")
        elif not args.input.is_file():
            task, inputs = "validate", [args.input.name]
            work = partial(missing_input, f"Input file not found: {args.input}")
        else:
            task, work, inputs, exclusive = "validate", partial(validate, args), [args.input.name], True

    command = " ".join(sys.argv[1:] if argv is None else argv)
    code = run_command(cfg.log_path, command, work, keep_days=cfg.log_keep_days, verbose=args.verbose,
                       tracker=tracker, task=task, inputs=inputs, exclusive=exclusive,
                       settings=config_summary(cfg))
    if code != OK:
        sys.exit(code)


def build_parser() -> argparse.ArgumentParser:
    """The command line: every task's options from tasks.py, plus --write-task-manifest."""
    parser = argparse.ArgumentParser(
        description="Validate and regenerate Sanskrit pronunciations as respellings for Kokoro TTS",
    )
    add_arguments(parser)
    parser.add_argument("--write-task-manifest", action="store_true",
                        help="Write task-manifest.json (the tasks ActionHub can run) from tasks.py, then exit")
    return parser


def show_word(word: str, logctx: LogContext) -> None:
    """--word: every source's candidates for one word (no LLM)."""
    from phonetic_validator.bootstrap import build_resolver
    from phonetic_validator.core.candidates import best, settled_confidence
    with logctx.item(word, channel="word").span(Category.METHOD, "word.candidates", topic=word) as span:
        candidates = build_resolver(get_config(), span).resolve_all(word)
        top = best(candidates)
        span.span_event.metadata.update(candidates=len(candidates), confidence=settled_confidence(candidates),
                                   respelling=top.respelling if top else "")
    print(f"  Word: {word}")
    print(f"  Candidates ({len(candidates)}):")
    for i, c in enumerate(candidates):
        marker = " <-- best" if c is top else ""
        print(f"    [{i}] {c.respelling:24s} IAST={c.iast}  IPA={c.ipa}  "
              f"sources={','.join(c.sources)} ({c.confidence}){marker}")
    print(f"  Confidence: {settled_confidence(candidates)}")


def build_dicts(logctx: LogContext) -> None:
    from phonetic_validator.sources.dictionary import build_all
    build_all(logctx)


def learn(output_dir: Path | None, logctx: LogContext) -> dict[str, int]:
    from phonetic_validator.bootstrap import learn_from_output
    added = learn_from_output(output_dir, logctx=logctx)
    print(f"Added {added} words to {get_config().learned_path}")
    return {"learned": added}


STRESS_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stress_lookup.py"


def stress_argv(args: argparse.Namespace) -> list[str]:
    """The stress script's own command line, from the stress inputs that were given."""
    argv: list[str] = []
    if args.passes is not None:
        argv += ["--passes", str(args.passes)]
    if args.min_confidence is not None:
        argv += ["--min-confidence", args.min_confidence]
    if args.words:
        argv += ["--words", *args.words]
    if args.words_file is not None:
        argv += ["--words-file", str(args.words_file)]
    if args.results_dir is not None:
        argv += ["--out", str(args.results_dir)]
    return argv


def stress(argv: list[str], logctx: LogContext) -> None:
    """--stress: scripts/stress_lookup.py with `argv`. The script isn't in the wheel, so this needs a checkout."""
    if not STRESS_SCRIPT.is_file():
        logctx.error(f"The stress test needs a checkout of the repository: {STRESS_SCRIPT} not found",
                     "stress.missing", code="stress_missing")
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("stress_lookup", STRESS_SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(f"Can't load {STRESS_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its @dataclass looks the module up there
    spec.loader.exec_module(module)
    module.main(argv)


def missing_input(message: str, logctx: LogContext) -> None:
    """A validate run with no input file: an input.missing ERROR, so the run and its task record end with exit 1."""
    logctx.error(message, "input.missing", code="input_missing")


def validate(args: argparse.Namespace, logctx: LogContext) -> dict[str, int]:
    from phonetic_validator.bootstrap import run
    result = run(args.input, args.output_dir, use_llm=not args.no_llm, logctx=logctx)
    print_summary(result, args.stats)
    # run.finish adds errors and exit_code: 10 metadata slots. "pending" is left out; a finished run has none.
    return {k: v for k, v in result.stats.items() if k != "pending"}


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
