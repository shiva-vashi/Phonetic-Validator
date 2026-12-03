"""Main validation pipeline. Steps (see docs/PIPELINE.md):

1. read input  2. manual overrides  3. confirmed sections  4. sources (known, dictionaries, rules)
5. LLM source  6. score  7. LLM picker  8. write outputs
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.resolver import Candidate, add_candidate, best, resolve_all, settled_confidence

log = logging.getLogger(__name__)


def _load_manual_overrides() -> dict[str, str]:
    path = get_config().data_path / "manual_overrides.json"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def _load_confirmed_sections() -> frozenset[str]:
    path = get_config().data_path / "confirmed_sections.json"
    if not path.is_file():
        return frozenset()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return frozenset(data.get("sections", []))


@dataclass
class Entry:
    word: str
    original: str
    section: str
    status: str = "generated"       # "manual", "confirmed", "generated"
    candidates: list[Candidate] = field(default_factory=list)
    chosen: Candidate | None = None
    confidence: str = ""
    picked_by: str = ""             # "llm" when the LLM picker chose
    llm_reason: str = ""
    manual_value: str = ""

    @property
    def value(self) -> str:
        if self.status == "manual":
            return self.manual_value
        if self.status == "confirmed" or not self.chosen:
            return self.original
        return self.chosen.respelling


@dataclass
class PipelineResult:
    entries: dict[str, str] = field(default_factory=dict)
    meta: dict[str, dict] = field(default_factory=dict)
    review: dict[str, dict] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "manual": 0, "confirmed": 0, "generated": 0, "review": 0,
        "llm_source": 0, "llm_picked": 0,
    })


def run(input_path: Path, output_dir: Path | None = None, use_llm: bool = True) -> PipelineResult:
    cfg = get_config()
    output_dir = output_dir or cfg.output_path
    with open(input_path, encoding="utf-8") as f:
        data: dict = json.load(f)

    # Steps 1-4: read, overrides, confirmed sections, sources.
    manual = _load_manual_overrides()
    confirmed = _load_confirmed_sections()
    entries: list[Entry] = []
    section = ""
    for key, value in data.items():
        if key.startswith("_"):
            if key.startswith("_section_"):
                section = key
            continue
        e = Entry(key, value, section)
        if key in manual:
            e.status, e.manual_value = "manual", manual[key]
        elif section in confirmed:
            e.status = "confirmed"
        else:
            e.candidates = resolve_all(key)
        entries.append(e)
    generated = [e for e in entries if e.status == "generated"]

    # Step 5: LLM source.
    llm_src = next(iter(cfg.resolver.enabled("llm")), None)
    llm_source_count = 0
    if use_llm and llm_src:
        ask = [e for e in generated if settled_confidence(e.candidates) in llm_src.run_on]
        if ask:
            from phonetic_validator.llm_source import suggest_batch
            answers = suggest_batch([(e.word, e.section) for e in ask], llm_src, output_dir)
            for e in ask:
                if e.word in answers:
                    add_candidate(e.candidates, e.word, answers[e.word]["iast"], llm_src.name, "medium")
                    llm_source_count += 1

    # Step 6: score.
    for e in generated:
        e.chosen = best(e.candidates)
        e.confidence = settled_confidence(e.candidates)

    # Step 7: LLM picker.
    picked_count = 0
    if use_llm and cfg.llm_picker.enabled:
        ask = [e for e in generated if e.confidence in cfg.llm_picker.run_on and len(e.candidates) > 1]
        if ask:
            from phonetic_validator.llm_picker import pick_batch
            picks = pick_batch([(e.word, [_candidate_dict(c) for c in e.candidates]) for e in ask], output_dir)
            for e in ask:
                if e.word in picks:
                    e.chosen = e.candidates[picks[e.word]["pick"]]
                    e.confidence, e.picked_by = "high", "llm"
                    e.llm_reason = picks[e.word].get("reason", "")
                    picked_count += 1

    # Step 8: outputs.
    result = _collect(data, entries)
    result.stats["llm_source"] = llm_source_count
    result.stats["llm_picked"] = picked_count
    _write_outputs(result, data, output_dir, cfg.pipeline.overwrite_min_confidence)
    _log_stats(result.stats)
    return result


def _candidate_dict(c: Candidate) -> dict:
    return {"respelling": c.respelling, "iast": c.iast, "ipa": c.ipa,
            "sources": list(c.sources), "confidence": c.confidence}


def _collect(data: dict, entries: list[Entry]) -> PipelineResult:
    review_levels = set(get_config().pipeline.review_confidences)
    result = PipelineResult()
    by_word = {e.word: e for e in entries}
    for key, value in data.items():
        if key.startswith("_"):
            result.entries[key] = value
            continue
        e = by_word[key]
        result.stats["total"] += 1
        result.stats[e.status] += 1
        result.entries[key] = e.value

        meta: dict = {"status": e.status}
        if e.chosen:
            meta.update({"respelling": e.chosen.respelling, "iast": e.chosen.iast, "ipa": e.chosen.ipa,
                         "sources": list(e.chosen.sources), "confidence": e.confidence})
        if e.picked_by:
            meta.update({"picked_by": e.picked_by, "llm_reason": e.llm_reason})
        if e.value != value:
            meta["original"] = value
        if len(e.candidates) > 1:
            meta["all_candidates"] = [_candidate_dict(c) for c in e.candidates]
        result.meta[key] = meta

        if e.status == "generated" and e.confidence in review_levels:
            result.review[key] = {
                "reason": "ambiguous" if len(e.candidates) > 1 else "single_guess",
                "generated": e.value,
                "original": value,
                "iast": e.chosen.iast if e.chosen else "",
                "confidence": e.confidence,
                "candidates": [f"{c.respelling} ({','.join(c.sources)})" for c in e.candidates],
            }
            result.stats["review"] += 1
    return result


def _write_json(path: Path, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    log.info("Wrote %s", path)


def _write_outputs(result: PipelineResult, original: dict, output_dir: Path, overwrite_min: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / "pronunciations.validated.json", {
        "_note": "Generated by Phonetic-Validator. Values are respellings the TTS reads as written.",
        **{k: v for k, v in result.entries.items() if k != "_note"},
    })
    _write_json(output_dir / "pronunciations.meta.json", result.meta)

    overwrite: dict[str, str] = {}
    for key, value in result.entries.items():
        meta = result.meta.get(key, {})
        keep_new = key.startswith("_") or meta.get("status") == "manual" or meta.get("confidence") == overwrite_min
        overwrite[key] = value if keep_new else original.get(key, value)
    _write_json(output_dir / "pronunciations.json", overwrite)

    review_path = output_dir / "pronunciations.review.json"
    if result.review:
        _write_json(review_path, result.review)
    elif review_path.exists():
        review_path.unlink()


def _log_stats(stats: dict[str, int]) -> None:
    log.info("Done: %d entries — %d manual, %d confirmed, %d generated, %d LLM-source answers, "
             "%d LLM picks, %d for review", stats["total"], stats["manual"], stats["confirmed"],
             stats["generated"], stats["llm_source"], stats["llm_picked"], stats["review"])
