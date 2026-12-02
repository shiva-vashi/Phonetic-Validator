"""Project configuration loaded from config.json at the project root."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_FILE = "config.json"
LOCAL_CONFIG_FILE = "config.local.json"


@dataclass(frozen=True)
class LlmConfig:
    provider: str = "ollama"
    model: str = "qwen3:14b"
    timeout_seconds: float = 600


@dataclass(frozen=True)
class PipelineConfig:
    overwrite_min_confidence: str = "high"
    review_confidences: tuple[str, ...] = ("low", "medium")


@dataclass(frozen=True)
class ResolverConfig:
    sources: tuple[str, ...] = ("known", "mw", "rule")
    english_stem_suffixes: tuple[str, ...] = ("s", "es", "ic")


@dataclass(frozen=True)
class Config:
    output_dir: str = "output"
    data_dir: str = "data"
    llm: LlmConfig = field(default_factory=LlmConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    resolver: ResolverConfig = field(default_factory=ResolverConfig)
    root: Path = ROOT

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else self.root / p

    @property
    def output_path(self) -> Path:
        p = Path(self.output_dir)
        return p if p.is_absolute() else self.root / p

    @classmethod
    def load(cls, root: Path | None = None) -> Config:
        if root is None:
            root = ROOT
        data = _read(root / CONFIG_FILE)
        local = _read(root / LOCAL_CONFIG_FILE)
        merged = _merge(data, local)
        return cls(
            output_dir=merged.get("output_dir", "output"),
            data_dir=merged.get("data_dir", "data"),
            llm=LlmConfig(**{k: v for k, v in merged.get("llm", {}).items()
                             if k in ("provider", "model", "timeout_seconds")}),
            pipeline=_make_pipeline(merged.get("pipeline", {})),
            resolver=_make_resolver(merged.get("resolver", {})),
            root=root,
        )


def _read(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError) as e:
        log.warning("Could not read %s: %s", path, e)
        return {}


def _merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _make_pipeline(data: dict) -> PipelineConfig:
    kwargs = {}
    if "overwrite_min_confidence" in data:
        kwargs["overwrite_min_confidence"] = data["overwrite_min_confidence"]
    if "review_confidences" in data:
        kwargs["review_confidences"] = tuple(data["review_confidences"])
    return PipelineConfig(**kwargs)


def _make_resolver(data: dict) -> ResolverConfig:
    kwargs = {}
    if "sources" in data:
        kwargs["sources"] = tuple(data["sources"])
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
