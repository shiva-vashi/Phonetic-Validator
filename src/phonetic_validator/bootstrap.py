"""The composition root: builds the pipeline and its parts from config.json. The only place that chooses
concrete classes (Ollama, the source types, the output writer)."""
from __future__ import annotations

import json
from pathlib import Path

from phonetic_validator.config import Config, get_config
from phonetic_validator.files import read_json
from phonetic_validator.learning import LearnedList
from phonetic_validator.llm_picker import LlmPicker
from phonetic_validator.llm_source import LlmSource
from phonetic_validator.ollama_client import connect
from phonetic_validator.outputs import OutputWriter, PipelineResult
from phonetic_validator.pipeline import Pipeline
from phonetic_validator.protocols import ModelFactory
from phonetic_validator.resolver import Resolver
from phonetic_validator.sources import build_sources, learned_path
from phonetic_validator.steps import LlmSourceStep, PickerStep, WordSteps


def load_manual_overrides(cfg: Config) -> dict[str, str]:
    data = read_json(cfg.data_path / "manual_overrides.json", {})
    return {k: v for k, v in data.items() if not k.startswith("_")}


def load_confirmed_sections(cfg: Config) -> frozenset[str]:
    return frozenset(read_json(cfg.data_path / "confirmed_sections.json", {}).get("sections", []))


def build_resolver(cfg: Config) -> Resolver:
    return Resolver(build_sources(cfg), cfg.resolver.english_stem_suffixes)


def ollama_factory(model: str, think: bool | None) -> ModelFactory:
    return lambda: connect(model, think)


def build_pipeline(cfg: Config, output_dir: Path | None = None, use_llm: bool = True) -> Pipeline:
    output_dir = output_dir or cfg.output_path
    llm_source = picker = None
    llm_cfg = next(iter(cfg.resolver.enabled("llm")), None) if use_llm else None
    if llm_cfg:
        llm_source = LlmSourceStep(LlmSource(llm_cfg, output_dir, ollama_factory(llm_cfg.model, llm_cfg.think)),
                                   llm_cfg)
    if use_llm and cfg.llm_picker.enabled:
        picker = PickerStep(LlmPicker(output_dir, ollama_factory("", cfg.llm_picker.think)), cfg.llm_picker.run_on)
    steps = WordSteps(build_resolver(cfg), load_manual_overrides(cfg), load_confirmed_sections(cfg),
                      llm_source, picker)
    learned = LearnedList(learned_path(cfg), cfg.learning.min_confidence, cfg.learning.enabled)
    return Pipeline(steps, learned, OutputWriter(output_dir, cfg.pipeline.overwrite_min_confidence),
                    frozenset(cfg.pipeline.review_confidences), cfg.pipeline.write_interval_seconds)


def run(input_path: Path, output_dir: Path | None = None, use_llm: bool = True,
        cfg: Config | None = None) -> PipelineResult:
    return build_pipeline(cfg or get_config(), output_dir, use_llm).run(input_path)


def learn_from_output(output_dir: Path | None = None, cfg: Config | None = None) -> int:
    """Add the high-confidence words in an existing pronunciations.meta.json to the learned list.
    No LLM calls; for runs that finished (or are still going) without learning."""
    cfg = cfg or get_config()
    with open((output_dir or cfg.output_path) / "pronunciations.meta.json", encoding="utf-8") as f:
        meta: dict = json.load(f)
    learned = LearnedList(learned_path(cfg), cfg.learning.min_confidence)
    added = learned.learn_from_meta(meta)
    learned.dirty = True  # the file is always written, as before
    learned.save()
    return added
