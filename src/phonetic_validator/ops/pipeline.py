"""Main validation pipeline, word by word (see docs/reference/pipeline.md). Built by bootstrap.py.

Each word goes through: 2. manual overrides  3. confirmed sections  4. sources (known, dictionaries, rules)
5. LLM source  6. score  7. LLM picker (ops/steps.py)  8. every output file is rewritten (ops/outputs.py), so output/
always shows every finished word. Words not reached yet keep their original value.
"""
from __future__ import annotations

import time
from pathlib import Path

from phonetic_validator.core.events import Category, ItemStatus, LogContext, ensure
from phonetic_validator.ops.learning import LearnedList
from phonetic_validator.ops.outputs import OutputWriter, PipelineResult, collect
from phonetic_validator.ops.steps import Entry, WordSteps
from phonetic_validator.utilities.files import load_json


def read_input(input_path: Path, logctx: LogContext | None = None) -> tuple[dict, list[Entry]]:
    """The input file, and its words in order with the section each is in (an input.read event)."""
    with ensure(logctx).span(Category.METHOD, "input.read") as span:
        data: dict = load_json(input_path)
        entries: list[Entry] = []
        section = ""
        for key, value in data.items():
            if key.startswith("_"):
                if key.startswith("_section_"):
                    section = key
                continue
            entries.append(Entry(key, value, section))
        sections = sum(k.startswith("_section_") for k in data)
        span.span_event.message = f"Input: {Path(input_path).resolve()} ({len(entries)} words, {sections} sections)"
        span.span_event.metadata.update(words=len(entries), sections=sections, path=str(Path(input_path).resolve()),
                                        bytes=Path(input_path).stat().st_size, keys=len(data))
    return data, entries


class Pipeline:
    def __init__(self, steps: WordSteps, learned: LearnedList, writer: OutputWriter,
                 review_levels: frozenset[str], write_interval_seconds: float):
        self.steps = steps
        self.learned = learned
        self.writer = writer
        self.review_levels = review_levels
        self.write_interval_seconds = write_interval_seconds

    def run(self, input_path: Path, logctx: LogContext | None = None) -> PipelineResult:
        """Validate the input file. `logctx` is the validate batch (bootstrap.run makes it before building the
        steps, so loading the sources is in the batch too); given a context without a batch, one is made here."""
        ctx = ensure(logctx)
        batch = ctx if ctx.batch_id else validate_batch(ctx, input_path)
        data, entries = read_input(input_path, batch)
        dropped = self.steps.resolver.drop_folder_copies_of(data)
        if dropped:
            batch.warning(f"Skipped source files identical to the input file: {', '.join(dropped)}",
                        "sources.drop_copies", Category.METHOD, metadata={"dropped": len(dropped),
                                                                          "files": ", ".join(dropped)})
        else:
            batch.debug("No source file is a copy of the input file", "sources.drop_copies", Category.METHOD,
                      metadata={"dropped": 0})
        batch.info(f"Validating {len(entries)} words from {Path(input_path).resolve()}", "batch.start",
                   Category.BATCH, metadata={"words": len(entries), "use_llm": self.steps.llm_source is not None})
        started = time.monotonic()

        result = PipelineResult()
        # Files are rewritten at most every write_interval_seconds: rewriting all of them after every cached
        # word made a run without LLM calls take minutes instead of about a second. LLM answers are saved
        # separately, right after each call, so a stopped run still loses nothing.
        last_write = 0.0
        for i, e in enumerate(entries, 1):
            item = batch.item(e.word, playlist=e.section)
            self.steps.process(e, item)
            learned = self.learned.learn(e)
            item.debug(f"{e.word}: learn {learned}", "step.learn", Category.METHOD,
                       metadata={"ran": learned in ("added", "updated"), "result": learned,
                                 "confidence": e.confidence, "min_confidence": self.learned.min_confidence})
            if i == len(entries) or time.monotonic() - last_write >= self.write_interval_seconds:
                result = self.save(data, entries, batch, final=i == len(entries))
                last_write = time.monotonic()
            detail = f"{e.value} ({e.confidence or e.status}{', llm pick' if e.picked_by else ''})"
            item.item_result(ItemStatus.GENERATED if e.status == "generated" else ItemStatus.SKIPPED,
                             f"[{i}/{len(entries)}] {e.word} -> {detail}", metadata=word_metadata(e))

        batch.send(batch.new_event(Category.BATCH, "batch.validate", message="Validation finished",
                                   response_time_ms=round((time.monotonic() - started) * 1000, 1),
                                   metadata=dict(result.stats)))
        log_stats(result.stats, batch)
        return result

    def save(self, data: dict, entries: list[Entry], logctx: LogContext, final: bool) -> PipelineResult:
        """Step 8: the learned list and every output file, as an outputs.write event (DEBUG while the run goes
        on, INFO for the last write)."""
        with logctx.span(Category.METHOD, "outputs.write") as span:
            span.span_event.level = "INFO" if final else "DEBUG"
            learned = self.learned.save()
            result = collect(data, entries, self.review_levels)
            result.stats.update(self.steps.counts)
            written = self.writer.write(result, data)
            span.span_event.message = f"Wrote {self.writer.output_dir} ({result.stats['total']} words finished)"
            span.span_event.metadata.update(words=result.stats["total"], of=len(entries),
                                            review=result.stats["review"], learned_saved=learned, final=final,
                                            output_dir=str(self.writer.output_dir),
                                            files=", ".join(written.files), review_removed=written.review_removed)
        return result


def word_metadata(e: Entry) -> dict:
    """The metadata slots of a word's item.result event, in slot order."""
    c = e.chosen
    return {"status": e.status, "confidence": e.confidence, "respelling": e.value,
            "iast": c.iast if c else "", "sources": "+".join(c.sources) if c else "",
            "candidates": len(e.candidates), "picked_by": e.picked_by, "changed": e.value != e.original,
            "origin": e.origin, "llm_reason": e.llm_reason}


def validate_batch(logctx: LogContext, input_path: Path) -> LogContext:
    """The context of one validate run's batch: its own batch_id, and the input file's name as the channel."""
    return logctx.batch("validate", channel=Path(input_path).name)


def log_stats(stats: dict[str, int], logctx: LogContext | None = None) -> None:
    ensure(logctx).info(f"Done: {stats['total']} entries — {stats['manual']} manual, {stats['confirmed']} confirmed, "
                        f"{stats['generated']} generated, {stats['llm_source']} LLM-source answers, "
                        f"{stats['llm_picked']} LLM picks, {stats['review']} for review", "pipeline.log_stats")
