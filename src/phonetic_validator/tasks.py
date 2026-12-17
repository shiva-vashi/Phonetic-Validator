"""The command line's tasks and every input each one reads: the one place they're declared.

    validate      (no task flag)    validate and regenerate every pronunciation in the input file
    learn         --learn           add high-confidence words from an earlier run's output to the learned list
    build-dicts   --build-dicts     download and index the dictionaries
    word          --word WORD       show every source's candidates for one word
    status        --status          show the running task and the last ones
    stress        --stress          the real-LLM stress test of lookup() (scripts/stress_lookup.py, a checkout only)

cli.py builds its argparse options from these declarations (add_arguments), and task-manifest.json, which tells
ActionHub, the shared task portal, how to run each task, is generated from them too (services/actionhub.py,
`python main.py --write-task-manifest`). So the --help text and ActionHub's forms never drift apart.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TaskInput:
    """One input: an argparse option (or the positional input file) and a field on ActionHub's task form.

    `name` is the argparse dest and the manifest's input name. `type` is the contract's JSON type: "string",
    "integer", "boolean" (a switch: its flag alone means true) or "array" (of strings: the flag, then every item).
    `flags` empty means the positional argument. `path` makes argparse read the value as a Path. `choices` limits a
    string to those values. `default` None means config.json (or the task) decides; the description says which.
    Any other default is only shown on ActionHub's form: argparse leaves the option None when it isn't given."""

    name: str
    type: str
    description: str
    flags: tuple[str, ...] = ()
    path: bool = False
    default: bool | int | str | None = None
    choices: tuple[str, ...] = ()

    @property
    def flag(self) -> str:
        """The long flag, as ActionHub puts it on the command line."""
        return self.flags[-1]


@dataclass(frozen=True)
class TaskSpec:
    """One task: the arguments that select it, with {name} / {name?} placeholders for the inputs they place, and
    every input it reads."""

    name: str
    description: str
    category: str
    argv: tuple[str, ...]
    inputs: tuple[TaskInput, ...] = ()
    required: tuple[str, ...] = ()
    exclusive: bool = False      # takes the run lock: a second one exits with code 3
    prints_only: bool = False    # prints an answer and exits: no ActionHub progress events


INPUT = TaskInput("input", "string", "Path to pronunciations.json (default: input_file in config.json)", path=True)
OUTPUT_DIR = TaskInput("output_dir", "string",
                       "Output directory: validate writes to it, --learn reads pronunciations.meta.json from it "
                       "(default: output_dir in config.json, output/)", ("-o", "--output-dir"), path=True)
VERBOSE = TaskInput("verbose", "boolean", "Verbose logging", ("-v", "--verbose"), default=False)
WORD = TaskInput("word", "string", "Show every source's candidates for this word (no LLM)", ("--word",))
STATS = TaskInput("stats", "boolean", "Show source and confidence breakdown", ("--stats",), default=False)
NO_LLM = TaskInput("no_llm", "boolean", "Skip both LLM steps (LLM source and LLM picker) for this run",
                   ("--no-llm",), default=False)
PASSES = TaskInput("passes", "integer", "Stress test: fresh passes, each with an empty LLM cache", ("--passes",),
                   default=2)
MIN_CONFIDENCE = TaskInput("min_confidence", "string", "Stress test: the confidence a caller would take",
                           ("--min-confidence",), default="medium", choices=("low", "medium", "high"))
WORDS = TaskInput("words", "array", "Stress test: only these words (a short table instead of the full report)",
                  ("--words",))
WORDS_FILE = TaskInput("words_file", "string",
                       "Stress test: word lists (default: tests/fixtures/stress_words.json)", ("--words-file",),
                       path=True)
RESULTS_DIR = TaskInput("results_dir", "string",
                        "Stress test: folder for its LLM caches, stress_results.json and stress_report.txt "
                        "(default: a new temp folder)", ("--results-dir",), path=True)

TASKS: tuple[TaskSpec, ...] = (
    TaskSpec("validate", "Validate and regenerate every pronunciation in the input file as respellings for Kokoro "
             "TTS, into the output directory", "validation", ("{input?}",),
             (INPUT, OUTPUT_DIR, NO_LLM, STATS, VERBOSE), exclusive=True),
    TaskSpec("learn", "Add high-confidence words from output/pronunciations.meta.json to data/learned_iast.json "
             "(no LLM calls), then exit", "maintenance", ("--learn",), (OUTPUT_DIR, VERBOSE)),
    TaskSpec("build-dicts", "Download and index every enabled dictionary source in config.json, then exit",
             "maintenance", ("--build-dicts",), (VERBOSE,)),
    TaskSpec("word", "Show every source's candidates for one word (no LLM)", "lookup", ("--word", "{word}"), (WORD, VERBOSE), required=("word",),
             prints_only=True),
    TaskSpec("status", "Show the running task and the last ones (from <log_dir>/tasks.json), then exit",
             "maintenance", ("--status",), prints_only=True),
    TaskSpec("stress", "Stress-test lookup() with the LLM on over many kinds of words (needs Ollama and a checkout "
             "of the repository; takes a while), then print the report", "validation", ("--stress",),
             (PASSES, MIN_CONFIDENCE, WORDS, WORDS_FILE, RESULTS_DIR, VERBOSE), exclusive=True),
)


def task(name: str) -> TaskSpec | None:
    return next((t for t in TASKS if t.name == name), None)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Every task's inputs (each once), then the flag that selects each task that has one of its own."""
    seen: set[str] = set()
    for spec in (i for t in TASKS for i in t.inputs):
        if spec.name in seen:
            continue
        seen.add(spec.name)
        kind = Path if spec.path else int if spec.type == "integer" else str
        if not spec.flags:
            parser.add_argument(spec.name, nargs="?", type=kind, default=None, help=spec.description)
        elif spec.type == "boolean":
            parser.add_argument(*spec.flags, dest=spec.name, action="store_true", help=spec.description)
        else:
            extra: dict[str, Any] = {"nargs": "+"} if spec.type == "array" else {}
            if spec.choices:
                extra["choices"] = spec.choices
            parser.add_argument(*spec.flags, dest=spec.name, type=kind, default=None, help=spec.description,
                                **extra)
    for t in TASKS:
        if len(t.argv) == 1 and t.argv[0].startswith("--"):
            parser.add_argument(t.argv[0], action="store_true", help=t.description)
