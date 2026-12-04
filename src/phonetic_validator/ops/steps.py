"""Steps 2-7 for one word: manual override, confirmed section, sources, LLM source, score, LLM picker."""
from __future__ import annotations

from dataclasses import dataclass, field

from phonetic_validator.config import SourceConfig
from phonetic_validator.core.candidates import (CONFIDENCE_RANK, NOT_INDEPENDENT, Candidate, as_dict, best,
                                                one_level_up, settled_confidence)
from phonetic_validator.core.events import LogContext
from phonetic_validator.ops.picker import LlmPicker
from phonetic_validator.ops.resolver import Resolver
from phonetic_validator.sources.llm import LlmSource

# The picker doesn't see "learned": it is this tool's own earlier answer, and counting it as evidence lets
# one wrong pick vote for itself in every later run.
HIDDEN_FROM_PICKER = frozenset({"learned"})

# Sources whose answer is only a guess or this tool's own earlier answer, not evidence the word is Sanskrit.
GUESS_SOURCES = NOT_INDEPENDENT | {"input"}


def has_independent_source(candidates: list[Candidate]) -> bool:
    return any(s not in GUESS_SOURCES for c in candidates for s in c.sources)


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

    @property
    def value(self) -> str:
        if self.status == "manual":
            return self.manual_value
        if self.status != "generated" or not self.chosen:
            return self.original
        return self.chosen.respelling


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
        # 2-3. Manual overrides, confirmed sections.
        if e.word in self.manual:
            e.status, e.manual_value = "manual", self.manual[e.word]
            return
        if e.section in self.confirmed:
            e.status = "confirmed"
            return

        # 4. Sources.
        e.status = "generated"
        e.candidates = self.resolver.resolve_all(e.word, e.original)

        # 5. LLM source (also classifies the word's origin; English/other words get no suggestion).
        llm = self.llm_source
        if llm and settled_confidence(e.candidates) in llm.config.run_on:
            answer = llm.source.suggest(e.word, e.section, logctx)
            if answer and answer.get("iast"):
                self.resolver.add_candidate(e.candidates, e.word, answer["iast"], llm.config.name, "medium")
                self.counts["llm_source"] += 1
            elif answer and answer.get("origin") and not has_independent_source(e.candidates):
                # English/other, and only guesses (rule, learned, the input value) say otherwise: leave it alone.
                # A dictionary or folder match outweighs the LLM's verdict (loanwords: Mantra, Guru).
                e.status, e.origin, e.llm_reason = "skipped", answer["origin"], answer.get("reason", "")
                e.candidates = []
                return

        # 6. Score.
        e.chosen = best(e.candidates)
        e.confidence = settled_confidence(e.candidates)

        # 7. LLM picker. Only when the candidates would actually be read differently. The pick raises
        # confidence by one level, capped at medium: only independent source agreement makes "high".
        if (self.picker and e.confidence in self.picker.run_on
                and len({c.respelling for c in e.candidates}) > 1):
            pick = self.picker.picker.pick(e.word, [as_dict(c, HIDDEN_FROM_PICKER) for c in e.candidates], logctx)
            if pick:
                e.chosen = e.candidates[pick["pick"]]
                raised = min(one_level_up(e.confidence), "medium", key=CONFIDENCE_RANK.__getitem__)
                e.confidence = max(e.confidence, raised, key=CONFIDENCE_RANK.__getitem__)
                e.picked_by = "llm"
                e.llm_reason = pick.get("reason", "")
                self.counts["llm_picked"] += 1
