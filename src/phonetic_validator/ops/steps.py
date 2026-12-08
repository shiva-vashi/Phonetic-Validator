"""Steps 2-7 for one word: manual override, confirmed section, sources, LLM source, score, LLM picker.

Each step sends one DEBUG event (step.manual, step.confirmed, step.sources, step.llm_source, step.score,
step.pick) with the word's trace.id: the log files and Kibana keep them, the console shows them with -v.
A step that doesn't run says why (metadata "ran": false and a "reason"), so every word has an event for
every step, even when an earlier step settled it. step.llm_source and step.pick say where the answer came
from ("answer_from": cache, llm, repaired, llm_failed, ...).
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from phonetic_validator.config import SourceConfig
from phonetic_validator.core.candidates import (
    Candidate,
    as_dict,
    best,
    settled_confidence,
)
from phonetic_validator.core.events import Category, LogContext, ensure
from phonetic_validator.ops.picker import LlmPicker
from phonetic_validator.ops.resolver import Resolver
from phonetic_validator.sources.llm import LlmSource

# The picker doesn't see "learned": it is this tool's own earlier answer, and counting it as evidence lets
# one wrong pick vote for itself in every later run.
HIDDEN_FROM_PICKER = frozenset({"learned"})

_POSSESSIVE = re.compile(r"['’]s$", re.IGNORECASE)


@contextmanager
def step(logctx: LogContext, name: str) -> Iterator[LogContext]:
    """A timed DEBUG event for one step of one word; fill span.span_event.metadata inside the block."""
    with logctx.span(Category.METHOD, f"step.{name}") as span:
        span.span_event.level = "DEBUG"
        yield span


def skipped(logctx: LogContext, name: str, reason: str) -> None:
    """The DEBUG event of a step that didn't run, and why."""
    logctx.debug(f"{logctx.topic}: {name} skipped ({reason})", f"step.{name}", Category.METHOD,
                 metadata={"ran": False, "reason": reason})


def skip_rest(logctx: LogContext, names: tuple[str, ...], reason: str) -> None:
    """The skipped events of the steps after the one that settled the word."""
    for name in names:
        skipped(logctx, name, reason)


AFTER_MANUAL = ("sources", "llm_source", "score", "pick")


def picker_choices(candidates: list[Candidate]) -> list[Candidate]:
    """The candidates the picker may choose from: all but those only the rule guess gave, unless nothing else is
    left. The picker tends to take the first candidate shown, and a letter-by-letter guess is only a fallback."""
    sourced = [c for c in candidates if c.sources != ["rule"]]
    return sourced or candidates


@dataclass
class Entry:
    word: str
    original: str
    section: str
    status: str = "pending"         # "manual", "confirmed", "generated", "skipped", or "pending" (not reached yet)
    candidates: list[Candidate] = field(default_factory=list)
    chosen: Candidate | None = None
    confidence: str = ""
    picked_by: str = ""             # "llm" when the LLM picker chose
    llm_reason: str = ""            # the picker's reason, or the LLM source's reason for skipping
    origin: str = ""                # "english" / "other" when the LLM source skipped the word
    manual_value: str = ""
    possessive: str = ""            # the "'s" taken off the word before lookup, put back on the respelling

    @property
    def value(self) -> str:
        if self.status == "manual":
            return self.manual_value
        if self.status != "generated" or not self.chosen:
            return self.original
        return self.chosen.respelling + self.possessive


@dataclass
class LlmSourceStep:
    source: LlmSource
    config: SourceConfig


@dataclass
class PickerStep:
    picker: LlmPicker
    run_on: tuple[str, ...]


class WordSteps:
    def __init__(self, resolver: Resolver, manual: dict[str, str], confirmed: frozenset[str],
                 llm_source: LlmSourceStep | None = None, picker: PickerStep | None = None):
        self.resolver = resolver
        self.manual = manual
        self.confirmed = confirmed
        self.llm_source = llm_source
        self.picker = picker
        self.counts = {"llm_source": 0, "llm_picked": 0}

    def process(self, e: Entry, logctx: LogContext | None = None) -> None:
        """Run one word through steps 2-7. `logctx` is the word's log context, passed to the LLM calls."""
        ctx = ensure(logctx)
        # "Shiva's" is looked up as "Shiva" and respelled "Shih-vuh's".
        m = _POSSESSIVE.search(e.word)
        e.possessive = m.group().lower() if m else ""
        word = e.word[:m.start()] if m else e.word

        # 2-3. Manual overrides, confirmed sections.
        if e.word in self.manual:
            e.status, e.manual_value = "manual", self.manual[e.word]
            ctx.debug(f"{e.word}: manual override -> {e.manual_value}", "step.manual", Category.METHOD,
                      metadata={"ran": True, "respelling": e.manual_value})
            skip_rest(ctx, AFTER_MANUAL, "manual override")
            return
        if e.section in self.confirmed:
            e.status = "confirmed"
            ctx.debug(f"{e.word}: section {e.section} is confirmed, kept as {e.original}", "step.confirmed",
                      Category.METHOD, metadata={"ran": True, "respelling": e.original})
            skip_rest(ctx, AFTER_MANUAL, "section confirmed")
            return

        # 4. Sources.
        e.status = "generated"
        with step(ctx, "sources") as span:
            e.candidates = self.resolver.resolve_all(word, e.original)
            top = best(e.candidates)
            span.span_event.metadata.update(
                ran=True, candidates=len(e.candidates),
                sources="+".join(sorted({s for c in e.candidates for s in c.sources})),
                confidence=settled_confidence(e.candidates),
                respellings=" | ".join(f"{c.respelling} ({'+'.join(c.sources)}, {c.confidence})"
                                       for c in e.candidates),
                best=top.respelling if top else "", iast=top.iast if top else "",
                lookup_key=word, original=e.original)

        # 5. LLM source (also classifies the word's origin; English/other words get no suggestion).
        llm = self.llm_source
        settled = settled_confidence(e.candidates)
        if not llm:
            skipped(ctx, "llm_source", "LLM source off")
        elif settled not in llm.config.run_on:
            skipped(ctx, "llm_source", f"sources already {settled}")
        else:
            with step(ctx, "llm_source") as span:
                answer = llm.source.suggest(word, e.section, span)
                if answer and answer.get("iast"):
                    self.resolver.add_candidate(e.candidates, word, answer["iast"], llm.config.name, "medium")
                    self.counts["llm_source"] += 1
                    span.span_event.metadata.update(ran=True, result="answered", iast=answer["iast"],
                                                    origin=answer.get("origin", ""), reason=answer.get("reason", ""),
                                                    sources_confidence=settled, answer_from=llm.source.last_from)
                elif answer and answer.get("origin"):
                    # English/other: leave it alone. A dictionary match alone doesn't make it Sanskrit (Samantha,
                    # data, Sahara are all Monier-Williams headwords); loanwords are kept by the prompt instead.
                    e.status, e.origin, e.llm_reason = "skipped", answer["origin"], answer.get("reason", "")
                    e.candidates = []
                    span.span_event.metadata.update(ran=True, result="not_sanskrit", origin=e.origin,
                                                    reason=e.llm_reason, sources_confidence=settled,
                                                    answer_from=llm.source.last_from)
                else:
                    span.span_event.metadata.update(ran=True, result="no_answer", sources_confidence=settled,
                                                    answer_from=llm.source.last_from)
            if e.status == "skipped":
                skip_rest(ctx, ("score", "pick"), f"not Sanskrit ({e.origin})")
                return

        # 6. Score.
        e.chosen = best(e.candidates)
        e.confidence = settled_confidence(e.candidates)
        c = e.chosen
        ctx.debug(f"{e.word}: best {c.respelling if c else '-'} ({e.confidence})", "step.score",
                  Category.METHOD, metadata={"ran": True, "confidence": e.confidence,
                                             "respelling": c.respelling if c else "", "candidates": len(e.candidates),
                                             "iast": c.iast if c else "", "ipa": c.ipa if c else "",
                                             "sources": "+".join(c.sources) if c else "",
                                             "candidate_confidence": c.confidence if c else ""})

        # 7. LLM picker. Only when the candidates would actually be read differently. The pick takes the chosen
        # candidate's own confidence: the picker chooses, but adds no evidence, so a picked rule guess stays low.
        choices = picker_choices(e.candidates)
        if not self.picker:
            skipped(ctx, "pick", "LLM picker off")
        elif e.confidence not in self.picker.run_on:
            skipped(ctx, "pick", f"confidence {e.confidence} not in run_on")
        elif len({c.respelling for c in choices}) <= 1:
            skipped(ctx, "pick", "candidates agree")
        else:
            with step(ctx, "pick") as span:
                pick = self.picker.picker.pick(word, [as_dict(c, HIDDEN_FROM_PICKER) for c in choices], span)
                span.span_event.metadata.update(ran=True, choices=len(choices), picked=bool(pick),
                                                confidence_before=e.confidence,
                                                options=" | ".join(c.respelling for c in choices),
                                                answer_from=self.picker.picker.last_from)
                if pick:
                    e.chosen = choices[pick["pick"]]
                    e.confidence = e.chosen.confidence
                    e.picked_by = "llm"
                    e.llm_reason = pick.get("reason", "")
                    self.counts["llm_picked"] += 1
                    span.span_event.metadata.update(respelling=e.chosen.respelling, confidence=e.confidence,
                                                    pick=pick["pick"], reason=e.llm_reason)
