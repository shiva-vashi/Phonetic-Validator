"""Library entry point for other apps: one word in, its pronunciation out.

    from phonetic_validator import lookup
    lookup("bhairava")["respelling"]   # "By-ruh-vuh"

Runs the same steps as the pipeline (manual overrides, confirmed sections, sources, LLM source, scoring,
LLM picker) on one word. Nothing is learned and no output file is written; LLM answers are read from and
saved to the usual caches in the output folder. Keep a `PhoneticLookup` (or use `lookup`, which keeps one)
so the dictionaries load only once.

Every lookup is logged, in this package's own files in its log_dir (ops/run_log.py, start_library_logging),
not the calling app's: a lookup.result event per word, with its steps and LLM calls under the same trace.id.
The process's lookups are one "lookup" task in tasks.json. Inside a validate run they go to that run's log.
"""
from __future__ import annotations

from pathlib import Path

from phonetic_validator.bootstrap import build_word_steps
from phonetic_validator.config import Config, config_summary, get_config
from phonetic_validator.core.events import Category, ItemStatus, LogContext, ensure
from phonetic_validator.ops.pipeline import word_metadata
from phonetic_validator.ops.run_log import LibrarySession, command_running, start_library_logging
from phonetic_validator.ops.steps import Entry, WordSteps

CHANNEL = "lookup"   # app.channel of a lookup inside a validate run; a library session uses the client's name


class PhoneticLookup:
    def __init__(self, use_llm: bool = True, cfg: Config | None = None, output_dir: Path | None = None,
                 client: str = ""):
        """`client` names the calling app in the logs (default: its script's folder, e.g. Project-Rudra)."""
        cfg = cfg or get_config()
        self.session: LibrarySession | None = None
        self.logctx: LogContext = ensure(None)
        if not command_running():  # called by another app: log to this package's own files
            self.session = start_library_logging(cfg.log_path, keep_days=cfg.log_keep_days,
                                                 history_keep=cfg.task_history_keep, client=client,
                                                 settings=config_summary(cfg))
            self.logctx = self.session.root
        self.steps: WordSteps = build_word_steps(cfg, output_dir, use_llm, self.logctx)

    def lookup(self, word: str, section: str = "", original: str = "") -> dict:
        """The pronunciation of `word`. `section` only matters for confirmed sections, `original` (a current
        respelling) is one more source. Returns respelling, iast, ipa, confidence, status, sources, picked_by."""
        e = Entry(word, original, section)
        item = self.logctx.item(word, channel=self.session.client if self.session else CHANNEL, playlist=section)
        try:
            with item.span(Category.ITEM, "lookup.result", topic=word) as span:
                self.steps.process(e, span)
                span.span_event.item_status = (ItemStatus.GENERATED if e.status == "generated"
                                               else ItemStatus.SKIPPED)
                span.span_event.message = f"{word} -> {e.value} ({e.confidence or e.status})"
                # The same 10 slots as a validate run's item.result.
                span.span_event.metadata.update(word_metadata(e))
        except Exception as exc:
            # The span sent lookup.result as a failure; this ERROR counts it, so the session ends "failed".
            item.error(f"Lookup of {word!r} failed: {type(exc).__name__}: {exc}", "lookup.failed", exc=exc)
            if self.session is not None:
                self.session.count("failed")
            raise
        if self.session is not None:
            self.session.count(e.status)
        c = e.chosen
        return {
            "word": e.word,
            "respelling": e.value,
            "iast": c.iast if c and e.status == "generated" else "",
            "ipa": c.ipa if c and e.status == "generated" else "",
            "confidence": e.confidence if e.status == "generated" else e.status,
            "status": e.status,
            "sources": list(c.sources) if c and e.status == "generated" else [],
            "picked_by": e.picked_by,
            "origin": e.origin,
        }


default_lookup: PhoneticLookup | None = None


def lookup(word: str, section: str = "", original: str = "") -> dict:
    """`PhoneticLookup().lookup(...)` with one shared instance (LLM on, config.json settings)."""
    global default_lookup
    if default_lookup is None:
        default_lookup = PhoneticLookup()
    return default_lookup.lookup(word, section, original)
