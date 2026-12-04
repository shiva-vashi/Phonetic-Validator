"""Main validation pipeline, word by word (see docs/PIPELINE.md).

Each word goes through: 2. manual overrides  3. confirmed sections  4. sources (known, dictionaries, rules)
5. LLM source  6. score  7. LLM picker  8. every output file is rewritten, so output/ always shows
every finished word. Words not reached yet keep their original value.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.ollama_client import load_cache, save_cache
from phonetic_validator.resolver import (CONFIDENCE_RANK, Candidate, add_candidate, best,
                                         drop_folder_copies_of, learned_path, resolve_all, settled_confidence)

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
    status: str = "pending"         # "manual", "confirmed", "generated", or "pending" (not reached yet)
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
        if self.status != "generated" or not self.chosen:
            return self.original
        return self.chosen.respelling


@dataclass
class PipelineResult:
    entries: dict[str, str] = field(default_factory=dict)
    meta: dict[str, dict] = field(default_factory=dict)
    review: dict[str, dict] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "manual": 0, "confirmed": 0, "generated": 0, "pending": 0, "review": 0,
        "llm_source": 0, "llm_picked": 0,
    })


def run(input_path: Path, output_dir: Path | None = None, use_llm: bool = True) -> PipelineResult:
    cfg = get_config()
    output_dir = output_dir or cfg.output_path
    with open(input_path, encoding="utf-8") as f:
        data: dict = json.load(f)

    entries: list[Entry] = []
    section = ""
    for key, value in data.items():
        if key.startswith("_"):
            if key.startswith("_section_"):
                section = key
            continue
        entries.append(Entry(key, value, section))
    log.info("Input: %s (%d words, %d sections)", Path(input_path).resolve(), len(entries),
             sum(k.startswith("_section_") for k in data))

    drop_folder_copies_of(data)
    manual = _load_manual_overrides()
    confirmed = _load_confirmed_sections()
    llm_src_cfg = next(iter(cfg.resolver.enabled("llm")), None) if use_llm else None
    llm_source = picker = None
    if llm_src_cfg:
        from phonetic_validator.llm_source import LlmSource
        llm_source = LlmSource(llm_src_cfg, output_dir)
    if use_llm and cfg.llm_picker.enabled:
        from phonetic_validator.llm_picker import LlmPicker
        picker = LlmPicker(output_dir)

    learning = cfg.learning
    learned = load_cache(learned_path()) if learning.enabled else {}

    counts = {"llm_source": 0, "llm_picked": 0}
    result = PipelineResult()
    # Files are rewritten at most every write_interval_seconds: rewriting all of them after every cached word
    # made a run without LLM calls take minutes instead of about a second. LLM answers are saved separately,
    # right after each call, so a stopped run still loses nothing.
    last_write, learned_dirty = 0.0, False
    for i, e in enumerate(entries, 1):
        _process(e, manual, confirmed, llm_source, llm_src_cfg, picker, counts)
        if learning.enabled and _should_learn(e, learning.min_confidence):
            learned[e.word.lower()] = {"iast": e.chosen.iast, "respelling": e.chosen.respelling,
                                       "sources": list(e.chosen.sources), "picked_by": e.picked_by,
                                       "learned_on": date.today().isoformat()}
            learned_dirty = True
        if i == len(entries) or time.monotonic() - last_write >= cfg.pipeline.write_interval_seconds:
            if learned_dirty:
                save_cache(learned_path(), learned, LEARNED_NOTE)
                learned_dirty = False
            result = _collect(data, entries)
            result.stats.update(counts)
            _write_outputs(result, data, output_dir, cfg.pipeline.overwrite_min_confidence)
            last_write = time.monotonic()
        detail = f"{e.value} ({e.confidence or e.status}{', llm pick' if e.picked_by else ''})"
        log.info("[%d/%d] %s -> %s", i, len(entries), e.word, detail)

    _log_stats(result.stats)
    return result


LEARNED_NOTE = ("Words earlier runs settled at high confidence; read back as the 'learned' source. "
                "Not hand-checked: delete or fix any entry; move verified ones to known_iast.json.")


def learn_from_output(output_dir: Path | None = None) -> int:
    """Add the high-confidence words in an existing pronunciations.meta.json to the learned list.
    No LLM calls; for runs that finished (or are still going) without learning."""
    cfg = get_config()
    meta_path = (output_dir or cfg.output_path) / "pronunciations.meta.json"
    with open(meta_path, encoding="utf-8") as f:
        meta: dict = json.load(f)
    learned = load_cache(learned_path())
    added = 0
    for word, m in meta.items():
        conf = m.get("confidence")
        if (m.get("status") == "generated" and m.get("iast") and conf in CONFIDENCE_RANK
                and CONFIDENCE_RANK[conf] >= CONFIDENCE_RANK[cfg.learning.min_confidence]):
            if word.lower() not in learned:
                added += 1
            learned[word.lower()] = {"iast": m["iast"], "respelling": m.get("respelling", ""),
                                     "sources": m.get("sources", []), "picked_by": m.get("picked_by", ""),
                                     "learned_on": date.today().isoformat()}
    save_cache(learned_path(), learned, LEARNED_NOTE)
    return added


def _should_learn(e: Entry, min_confidence: str) -> bool:
    return (e.status == "generated" and e.chosen is not None and bool(e.chosen.iast)  # input pick: no IAST
            and CONFIDENCE_RANK[e.confidence] >= CONFIDENCE_RANK[min_confidence])


def _process(e: Entry, manual: dict[str, str], confirmed: frozenset[str], llm_source, llm_src_cfg,
             picker, counts: dict[str, int]) -> None:
    """Run one word through steps 2-7."""
    # 2-3. Manual overrides, confirmed sections.
    if e.word in manual:
        e.status, e.manual_value = "manual", manual[e.word]
        return
    if e.section in confirmed:
        e.status = "confirmed"
        return

    # 4. Sources.
    e.status = "generated"
    e.candidates = resolve_all(e.word, e.original)

    # 5. LLM source.
    if llm_source and settled_confidence(e.candidates) in llm_src_cfg.run_on:
        answer = llm_source.suggest(e.word, e.section)
        if answer:
            add_candidate(e.candidates, e.word, answer["iast"], llm_src_cfg.name, "medium")
            counts["llm_source"] += 1

    # 6. Score.
    e.chosen = best(e.candidates)
    e.confidence = settled_confidence(e.candidates)

    # 7. LLM picker. Only when the candidates would actually be read differently, and the pick raises the
    # sources' confidence by one level at most: a pick among rule guesses is not "high".
    if (picker and e.confidence in get_config().llm_picker.run_on
            and len({c.respelling for c in e.candidates}) > 1):
        pick = picker.pick(e.word, [_candidate_dict(c, for_picker=True) for c in e.candidates])
        if pick:
            e.chosen = e.candidates[pick["pick"]]
            e.confidence = _one_level_up(e.confidence)
            e.picked_by = "llm"
            e.llm_reason = pick.get("reason", "")
            counts["llm_picked"] += 1


def _one_level_up(confidence: str) -> str:
    rank = min(CONFIDENCE_RANK[confidence] + 1, CONFIDENCE_RANK["high"])
    return next(k for k, v in CONFIDENCE_RANK.items() if v == rank)


def _candidate_dict(c: Candidate, for_picker: bool = False) -> dict:
    # The picker doesn't see "learned": it is this tool's own earlier answer, and counting it as evidence
    # lets one wrong pick vote for itself in every later run.
    sources = [s for s in c.sources if not (for_picker and s in HIDDEN_FROM_PICKER)]
    return {"respelling": c.respelling, "iast": c.iast, "ipa": c.ipa,
            "sources": sources, "confidence": c.confidence}


HIDDEN_FROM_PICKER = frozenset({"learned"})


def _collect(data: dict, entries: list[Entry]) -> PipelineResult:
    """The input up to the first unfinished word: finished words with their notes and section headers."""
    review_levels = set(get_config().pipeline.review_confidences)
    result = PipelineResult()
    by_word = {e.word: e for e in entries}
    for key, value in data.items():
        if key.startswith("_"):
            result.entries[key] = value
            continue
        e = by_word[key]
        if e.status == "pending":
            break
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
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    # Replace in one step, so a stopped run never leaves a half-written file. On Windows the replace fails
    # while another program (editor, preview, antivirus) has the file open: retry, then skip this write.
    for attempt in range(10):
        try:
            os.replace(tmp, path)
            log.debug("Wrote %s", path)
            return
        except PermissionError:
            time.sleep(0.5)
    log.warning("Could not update %s (open in another program?); will try again after the next word", path)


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
        conf = meta.get("confidence")
        keep_new = (key.startswith("_") or meta.get("status") == "manual"
                    or (conf in CONFIDENCE_RANK and CONFIDENCE_RANK[conf] >= CONFIDENCE_RANK[overwrite_min]))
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
