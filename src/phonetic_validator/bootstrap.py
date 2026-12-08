"""The composition root: builds the pipeline and its parts from config.json. The only place that chooses
concrete classes (Ollama, the source types, the output writer)."""
from __future__ import annotations

from pathlib import Path

from phonetic_validator.config import Config, get_config
from phonetic_validator.core.events import Category, LogContext, ensure
from phonetic_validator.core.protocols import ModelFactory
from phonetic_validator.ops.learning import LearnedList
from phonetic_validator.ops.outputs import OutputWriter, PipelineResult
from phonetic_validator.ops.picker import LlmPicker
from phonetic_validator.ops.pipeline import Pipeline, validate_batch
from phonetic_validator.ops.resolver import Resolver
from phonetic_validator.ops.steps import LlmSourceStep, PickerStep, WordSteps
from phonetic_validator.services.ollama_client import connect
from phonetic_validator.sources.llm import LlmSource
from phonetic_validator.sources.registry import build_sources, describe
from phonetic_validator.utilities.files import load_json, read_json


def load_manual_overrides(cfg: Config) -> dict[str, str]:
    data = read_json(cfg.data_path / "manual_overrides.json", {})
    return {k: v for k, v in data.items() if not k.startswith("_")}


def load_confirmed_sections(cfg: Config) -> frozenset[str]:
    return frozenset(read_json(cfg.data_path / "confirmed_sections.json", {}).get("sections", []))


def build_resolver(cfg: Config, logctx: LogContext | None = None) -> Resolver:
    """The resolver with every enabled source, and a source.load event for each (DEBUG; WARNING for a
    dictionary whose index isn't built): what it loaded and from where."""
    resolver = Resolver(build_sources(cfg), cfg.resolver.english_stem_suffixes)
    ctx = ensure(logctx)
    for src in resolver.sources:
        info = describe(src)
        missing = info.get("found") is False
        message = f"Source {info['name']} ({info['type']}): {info.get('entries', 0)} entries"
        if missing:
            ctx.warning(f"{message} — index not found at {info['path']}, run: python main.py --build-dicts",
                        "source.load", Category.METHOD, metadata=info)
        else:
            ctx.debug(message, "source.load", Category.METHOD, metadata=info)
    return resolver


def ollama_factory(model: str, think: bool | None) -> ModelFactory:
    return lambda: connect(model, think)


def build_pipeline(cfg: Config, output_dir: Path | None = None, use_llm: bool = True,
                   logctx: LogContext | None = None) -> Pipeline:
    output_dir = output_dir or cfg.output_path
    steps = build_word_steps(cfg, output_dir, use_llm, logctx)
    learned = LearnedList(cfg.learned_path, cfg.learning.min_confidence, cfg.learning.enabled)
    return Pipeline(steps, learned, OutputWriter(output_dir, cfg.pipeline.overwrite_min_confidence),
                    frozenset(cfg.pipeline.review_confidences), cfg.pipeline.write_interval_seconds)


def build_word_steps(cfg: Config, output_dir: Path | None = None, use_llm: bool = True,
                     logctx: LogContext | None = None) -> WordSteps:
    """Steps 2-7 for one word, as the pipeline runs them. LLM answers are cached in `output_dir`. Sends a
    steps.build event: which sources loaded and whether the LLM steps are on."""
    output_dir = output_dir or cfg.output_path
    with ensure(logctx).span(Category.METHOD, "steps.build") as span:
        llm_source = picker = None
        llm_cfg = next(iter(cfg.resolver.enabled("llm")), None) if use_llm else None
        if llm_cfg:
            llm_source = LlmSourceStep(LlmSource(llm_cfg, output_dir, ollama_factory(llm_cfg.model, llm_cfg.think),
                                                 cfg.data_path), llm_cfg)
        if use_llm and cfg.llm_picker.enabled:
            picker = PickerStep(LlmPicker(output_dir, ollama_factory("", cfg.llm_picker.think), cfg.data_path),
                                cfg.llm_picker.run_on)
        steps = WordSteps(build_resolver(cfg, span), load_manual_overrides(cfg), load_confirmed_sections(cfg),
                          llm_source, picker)
        log_llm_caches(span, steps)
        span.span_event.metadata.update(sources=len(steps.resolver.sources), llm_source=llm_source is not None,
                                   llm_picker=picker is not None, manual=len(steps.manual),
                                   confirmed_sections=len(steps.confirmed))
    return steps


def log_llm_caches(logctx: LogContext, steps: WordSteps) -> None:
    """A source.load event for the LLM source's and picker's caches: how many answers each loaded, and from where."""
    if steps.llm_source:
        llm = steps.llm_source.source
        logctx.debug(f"Source {llm.source.name} (LlmSource): {len(llm.cache)} cached answers", "source.load",
                     Category.METHOD, metadata={"name": llm.source.name, "type": "LlmSource",
                                                "entries": len(llm.cache), "path": str(llm.path),
                                                "model": llm.source.model, "prompt": llm.prompt_id})
    if steps.picker:
        picker = steps.picker.picker
        logctx.debug(f"LLM picker: {len(picker.cache)} cached picks", "source.load", Category.METHOD,
                     metadata={"name": "llm_picker", "type": "LlmPicker", "entries": len(picker.cache),
                               "path": str(picker.path), "run_on": ", ".join(steps.picker.run_on)})


def run(input_path: Path, output_dir: Path | None = None, use_llm: bool = True,
        cfg: Config | None = None, logctx: LogContext | None = None) -> PipelineResult:
    """Validate a file. The batch is made first, so every event of the run after task.start (loading the
    sources, reading the input, each word, the writes) carries its batch_id and the input's name as channel."""
    batch = validate_batch(ensure(logctx), input_path)
    return build_pipeline(cfg or get_config(), output_dir, use_llm, batch).run(input_path, batch)


def learn_from_output(output_dir: Path | None = None, cfg: Config | None = None,
                      logctx: LogContext | None = None) -> int:
    """Add the high-confidence words in an existing pronunciations.meta.json to the learned list.
    No LLM calls; for runs that finished (or are still going) without learning. Sends a learn.from_output event."""
    cfg = cfg or get_config()
    meta_path = (output_dir or cfg.output_path) / "pronunciations.meta.json"
    with ensure(logctx).span(Category.METHOD, "learn.from_output") as span:
        meta: dict = load_json(meta_path)
        learned = LearnedList(cfg.learned_path, cfg.learning.min_confidence)
        added = learned.learn_from_meta(meta)
        learned.dirty = True  # the file is always written, as before
        total = learned.save()
        span.span_event.message = f"Added {added} words from {meta_path} to {cfg.learned_path}"
        span.span_event.metadata.update(words_read=len(meta), added=added, learned_total=total)
    return added
