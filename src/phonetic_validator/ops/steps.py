"""Steps 2-7 for one word: manual override, confirmed section, sources, LLM source, score, LLM picker."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from phonetic_validator.config import SourceConfig
from phonetic_validator.core.candidates import Candidate, as_dict, best, settled_confidence
from phonetic_validator.core.events import LogContext
from phonetic_validator.ops.picker import LlmPicker
from phonetic_validator.ops.resolver import Resolver
from phonetic_validator.sources.llm import LlmSource

# The picker doesn't see "learned": it is this tool's own earlier answer, and counting it as evidence lets
# one wrong pick vote for itself in every later run.
HIDDEN_FROM_PICKER = frozenset({"learned"})

_POSSESSIVE = re.compile(r"['’]s$", re.IGNORECASE)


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
        # "Shiva's" is looked up as "Shiva" and respelled "Shih-vuh's".
        m = _POSSESSIVE.search(e.word)
        e.possessive = m.group().lower() if m else ""
        word = e.word[:m.start()] if m else e.word

        # 2-3. Manual overrides, confirmed sections.
        if e.word in self.manual:
            e.status, e.manual_value = "manual", self.manual[e.word]
            return
        if e.section in self.confirmed:
            e.status = "confirmed"
            return

        # 4. Sources.
        e.status = "generated"
        e.candidates = self.resolver.resolve_all(word, e.original)

        # 5. LLM source (also classifies the word's origin; English/other words get no suggestion).
        llm = self.llm_source
        if llm and settled_confidence(e.candidates) in llm.config.run_on:
            answer = llm.source.suggest(word, e.section, logctx)
            if answer and answer.get("iast"):
                self.resolver.add_candidate(e.candidates, word, answer["iast"], llm.config.name, "medium")
                self.counts["llm_source"] += 1
            elif answer and answer.get("origin"):
                # English/other: leave it alone. A dictionary match alone doesn't make it Sanskrit (Samantha,
                # data, Sahara are all Monier-Williams headwords); loanwords are kept by the prompt instead.
                e.status, e.origin, e.llm_reason = "skipped", answer["origin"], answer.get("reason", "")
                e.candidates = []
                return

        # 6. Score.
        e.chosen = best(e.candidates)
        e.confidence = settled_confidence(e.candidates)

        # 7. LLM picker. Only when the candidates would actually be read differently. The pick takes the chosen
        # candidate's own confidence: the picker chooses, but adds no evidence, so a picked rule guess stays low.
        choices = picker_choices(e.candidates)
        if (self.picker and e.confidence in self.picker.run_on
                and len({c.respelling for c in choices}) > 1):
            pick = self.picker.picker.pick(word, [as_dict(c, HIDDEN_FROM_PICKER) for c in choices], logctx)
            if pick:
                e.chosen = choices[pick["pick"]]
                e.confidence = e.chosen.confidence
                e.picked_by = "llm"
                e.llm_reason = pick.get("reason", "")
                self.counts["llm_picked"] += 1
