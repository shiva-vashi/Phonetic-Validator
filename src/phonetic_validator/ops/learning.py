"""The learned list (data/learned_iast.json): finished words at learning.min_confidence, read back by the
"learned" source on the next run."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from phonetic_validator.core.candidates import at_least
from phonetic_validator.ops.steps import Entry
from phonetic_validator.utilities.files import load_cache, save_cache

LEARNED_NOTE = ("Words earlier runs settled at high confidence; read back as the 'learned' source. "
                "Not hand-checked: delete or fix any entry; move verified ones to known_iast.json.")


class LearnedList:
    def __init__(self, path: Path, min_confidence: str, enabled: bool = True):
        self.path = path
        self.min_confidence = min_confidence
        self.enabled = enabled
        self.words: dict[str, dict] = load_cache(path) if enabled else {}
        self.dirty = False

    def should_learn(self, e: Entry) -> bool:
        return (e.status == "generated" and e.chosen is not None and bool(e.chosen.iast)  # input pick: no IAST
                and at_least(e.confidence, self.min_confidence))

    def learn(self, e: Entry) -> str:
        """Remember a finished word if it qualifies; saved by the next save(). Returns what happened, for the
        step.learn event: "added", "updated", or why not ("learning off", "status manual", "no IAST",
        "confidence low")."""
        if not self.enabled:
            return "learning off"
        if not self.should_learn(e):
            if e.status != "generated" or e.chosen is None:
                return f"status {e.status}"
            return "no IAST" if not e.chosen.iast else f"confidence {e.confidence or 'none'}"
        new = self.add(e.word, e.chosen.iast, e.chosen.respelling, list(e.chosen.sources), e.picked_by)
        return "added" if new else "updated"

    def add(self, word: str, iast: str, respelling: str, sources: list[str], picked_by: str) -> bool:
        """Add or replace a word; True if it is new."""
        new = word.lower() not in self.words
        self.words[word.lower()] = {"iast": iast, "respelling": respelling, "sources": sources,
                                    "picked_by": picked_by, "learned_on": date.today().isoformat()}
        self.dirty = True
        return new

    def learn_from_meta(self, meta: dict) -> int:
        """Add the high-confidence words of a pronunciations.meta.json; the number of new words."""
        added = 0
        for word, m in meta.items():
            if m.get("status") == "generated" and m.get("iast") and at_least(m.get("confidence"),
                                                                             self.min_confidence):
                added += self.add(word, m["iast"], m.get("respelling", ""), m.get("sources", []),
                                  m.get("picked_by", ""))
        return added

    def save(self) -> int:
        """Write the list if it changed; the number of words written (0 if nothing changed)."""
        if not self.dirty:
            return 0
        save_cache(self.path, self.words, LEARNED_NOTE)
        self.dirty = False
        return len(self.words)
