"""Project configuration loaded from config.json at the project root."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from phonetic_validator.utilities.files import read_json


# The project folder (config.json, data/, output/, logs/). An installed package lives in site-packages, away
# from that folder, so PHONETIC_VALIDATOR_HOME points at it; a source checkout finds it on its own.
HOME_ENV = "PHONETIC_VALIDATOR_HOME"
ROOT = Path(os.environ.get(HOME_ENV) or Path(__file__).resolve().parent.parent.parent)
CONFIG_FILE = "config.json"
LOCAL_CONFIG_FILE = "config.local.json"


@dataclass(frozen=True)
class LlmConfig:
    """The Ollama connection shared by the LLM source and the LLM picker."""
    provider: str = "ollama"
    model: str = "qwen3:14b"
    timeout_seconds: float = 600
    think: bool = True  # reasoning models (qwen3): False skips the thinking step, ~10x faster per call
    temperature: float = 0  # 0 and a fixed seed: the same word gets the same answer on every run
    seed: int = 42


@dataclass(frozen=True)
class LlmPickerConfig:
    enabled: bool = True
    run_on: tuple[str, ...] = ("low", "medium")
    think: bool | None = None  # None: use llm.think


@dataclass(frozen=True)
class PipelineConfig:
    overwrite_min_confidence: str = "high"
    review_confidences: tuple[str, ...] = ("low", "medium")
    write_interval_seconds: float = 2  # output files are rewritten at most this often (and after the last word)


@dataclass(frozen=True)
class LearningConfig:
    """Finished words at min_confidence are saved to data/<file>, read back by the "learned" source."""
    enabled: bool = True
    file: str = "learned_iast.json"
    min_confidence: str = "high"


@dataclass(frozen=True)
class SourceConfig:
    name: str
    type: str                  # "known", "learned", "dictionary", "llm", "rule", "input", "folder"
    enabled: bool = True
    label: str = ""
    confidence: str = "medium"  # learned: confidence its answers count as
    url: str = ""              # dictionary: raw Cologne file
    run_on: tuple[str, ...] = ("low", "medium")  # llm: ask only when the other sources' best is at these levels
    model: str = ""            # llm: overrides llm.model for this step
    think: bool | None = None  # llm: overrides llm.think for this step (None: use llm.think)
    path: str = ""             # folder: directory of word -> value JSON files (relative to the project root)
    exclude: tuple[str, ...] = ()  # folder: file names to skip


DEFAULT_SOURCES = (
    SourceConfig("known", "known"),
    SourceConfig("rule", "rule"),
)


@dataclass(frozen=True)
class ResolverConfig:
    sources: tuple[SourceConfig, ...] = DEFAULT_SOURCES
    english_stem_suffixes: tuple[str, ...] = ("s", "es", "ic")

    def enabled(self, type_: str | None = None) -> list[SourceConfig]:
        return [s for s in self.sources if s.enabled and (type_ is None or s.type == type_)]


@dataclass(frozen=True)
class Config:
    input_file: str = ""      # default input when none is given on the command line
    output_dir: str = "output"
    data_dir: str = "data"
    log_dir: str = "logs"
    log_keep_days: int = 90
    task_history_keep: int = 200  # tasks kept in <log_dir>/tasks.json
    llm: LlmConfig = field(default_factory=LlmConfig)
    llm_picker: LlmPickerConfig = field(default_factory=LlmPickerConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    learning: LearningConfig = field(default_factory=LearningConfig)
    resolver: ResolverConfig = field(default_factory=ResolverConfig)
    root: Path = ROOT

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else self.root / p

    @property
    def learned_path(self) -> Path:
        return self.data_path / self.learning.file

    @property
    def input_path(self) -> Path | None:
        if not self.input_file:
            return None
        p = Path(self.input_file)
        return p if p.is_absolute() else self.root / p

    @property
    def log_path(self) -> Path:
        p = Path(self.log_dir)
        return p if p.is_absolute() else self.root / p

    @property
    def output_path(self) -> Path:
        p = Path(self.output_dir)
        return p if p.is_absolute() else self.root / p

    @classmethod
    def load(cls, root: Path | None = None) -> Config:
        if root is None:
            root = ROOT
        data = read_config_file(root / CONFIG_FILE)
        local = read_config_file(root / LOCAL_CONFIG_FILE)
        merged = merge(data, local)
        return cls(
            input_file=merged.get("input_file", ""),
            output_dir=merged.get("output_dir", "output"),
            data_dir=merged.get("data_dir", "data"),
            log_dir=merged.get("log_dir", "logs"),
            log_keep_days=int(merged.get("log_keep_days", 90)),
            task_history_keep=int(merged.get("task_history_keep", 200)),
            llm=LlmConfig(**{k: v for k, v in merged.get("llm", {}).items()
                             if k in ("provider", "model", "timeout_seconds", "think", "temperature", "seed")}),
            llm_picker=make_picker(merged.get("llm_picker", {})),
            pipeline=make_pipeline(merged.get("pipeline", {})),
            learning=LearningConfig(**{k: v for k, v in merged.get("learning", {}).items()
                                       if k in ("enabled", "file", "min_confidence")}),
            resolver=make_resolver(merged.get("resolver", {})),
            root=root,
        )


def config_summary(cfg: Config) -> dict:
    """The settings a run uses, for its config.load event (10 metadata slots)."""
    files = [name for name in (CONFIG_FILE, LOCAL_CONFIG_FILE) if (cfg.root / name).is_file()]
    picker = cfg.llm_picker
    return {
        "root": f"{cfg.root}{' (' + HOME_ENV + ')' if os.environ.get(HOME_ENV) else ''}",
        "files": ", ".join(files) or "(none: defaults)",
        "default_output": str(cfg.output_path),  # -o overrides it; outputs.write has the one used
        "model": cfg.llm.model,
        "think": cfg.llm.think,
        "picker": f"on ({', '.join(picker.run_on)})" if picker.enabled else "off",
        "sources": ", ".join(s.name for s in cfg.resolver.enabled()),
        "overwrite_min": cfg.pipeline.overwrite_min_confidence,
        "review": ", ".join(cfg.pipeline.review_confidences),
        "learning": f"on (min {cfg.learning.min_confidence})" if cfg.learning.enabled else "off",
    }


def read_config_file(path: Path) -> dict:
    data = read_json(path, {})
    return data if isinstance(data, dict) else {}


def merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def make_pipeline(data: dict) -> PipelineConfig:
    kwargs = {}
    if "overwrite_min_confidence" in data:
        kwargs["overwrite_min_confidence"] = data["overwrite_min_confidence"]
    if "review_confidences" in data:
        kwargs["review_confidences"] = tuple(data["review_confidences"])
    if "write_interval_seconds" in data:
        kwargs["write_interval_seconds"] = float(data["write_interval_seconds"])
    return PipelineConfig(**kwargs)


def make_picker(data: dict) -> LlmPickerConfig:
    kwargs = {}
    if "enabled" in data:
        kwargs["enabled"] = bool(data["enabled"])
    if "run_on" in data:
        kwargs["run_on"] = tuple(data["run_on"])
    if data.get("think") is not None:
        kwargs["think"] = bool(data["think"])
    return LlmPickerConfig(**kwargs)


_SOURCE_FIELDS = set(SourceConfig.__dataclass_fields__)


def make_source(data: dict) -> SourceConfig:
    kwargs = {k: v for k, v in data.items() if k in _SOURCE_FIELDS}
    if "run_on" in kwargs:
        kwargs["run_on"] = tuple(kwargs["run_on"])
    if "exclude" in kwargs:
        kwargs["exclude"] = tuple(kwargs["exclude"])
    return SourceConfig(**kwargs)


def make_resolver(data: dict) -> ResolverConfig:
    kwargs = {}
    if "sources" in data:
        kwargs["sources"] = tuple(make_source(s) for s in data["sources"])
    if "english_stem_suffixes" in data:
        kwargs["english_stem_suffixes"] = tuple(data["english_stem_suffixes"])
    return ResolverConfig(**kwargs)


_config: Config | None = None


def get_config() -> Config:
    """Return the cached config, loading it on first call."""
    global _config
    if _config is None:
        _config = Config.load()
    return _config
