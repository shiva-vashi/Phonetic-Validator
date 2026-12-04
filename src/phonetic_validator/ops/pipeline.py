"""Main validation pipeline, word by word (see docs/PIPELINE.md). Built by bootstrap.py.

Each word goes through: 2. manual overrides  3. confirmed sections  4. sources (known, dictionaries, rules)
5. LLM source  6. score  7. LLM picker (ops/steps.py)  8. every output file is rewritten (ops/outputs.py), so output/
always shows every finished word. Words not reached yet keep their original value.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from phonetic_validator.ops.learning import LearnedList
from phonetic_validator.ops.outputs import OutputWriter, PipelineResult, collect
from phonetic_validator.ops.steps import Entry, WordSteps
from phonetic_validator.utilities.files import load_json

log = logging.getLogger(__name__)


def read_input(input_path: Path) -> tuple[dict, list[Entry]]:
    """The input file, and its words in order with the section each is in."""
    data: dict = load_json(input_path)
    entries: list[Entry] = []
    section = ""
    for key, value in data.items():
        if key.startswith("_"):
            if key.startswith("_section_"):
                section = key
            continue
        entries.append(Entry(key, value, section))
    log.info("Input: %s (%d words, %d sections)", Path(input_path).resolve(), len(entries),
             sum(k.startswith("_section_") for k in data))
    return data, entries


class Pipeline:
    def __init__(self, steps: WordSteps, learned: LearnedList, writer: OutputWriter,
                 review_levels: frozenset[str], write_interval_seconds: float):
        self.steps = steps
        self.learned = learned
        self.writer = writer
        self.review_levels = review_levels
        self.write_interval_seconds = write_interval_seconds

    def run(self, input_path: Path) -> PipelineResult:
        data, entries = read_input(input_path)
        self.steps.resolver.drop_folder_copies_of(data)

        result = PipelineResult()
        # Files are rewritten at most every write_interval_seconds: rewriting all of them after every cached
        # word made a run without LLM calls take minutes instead of about a second. LLM answers are saved
        # separately, right after each call, so a stopped run still loses nothing.
        last_write = 0.0
        for i, e in enumerate(entries, 1):
            self.steps.process(e)
            self.learned.learn(e)
            if i == len(entries) or time.monotonic() - last_write >= self.write_interval_seconds:
                self.learned.save()
                result = collect(data, entries, self.review_levels)
                result.stats.update(self.steps.counts)
                self.writer.write(result, data)
                last_write = time.monotonic()
            detail = f"{e.value} ({e.confidence or e.status}{', llm pick' if e.picked_by else ''})"
            log.info("[%d/%d] %s -> %s", i, len(entries), e.word, detail)

        log_stats(result.stats)
        return result


def log_stats(stats: dict[str, int]) -> None:
    log.info("Done: %d entries — %d manual, %d confirmed, %d generated, %d LLM-source answers, "
             "%d LLM picks, %d for review", stats["total"], stats["manual"], stats["confirmed"],
             stats["generated"], stats["llm_source"], stats["llm_picked"], stats["review"])
