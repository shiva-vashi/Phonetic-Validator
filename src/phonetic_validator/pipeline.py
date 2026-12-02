"""Main validation pipeline: reads pronunciations.json, resolves each entry, produces IPA."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from phonetic_validator.config import get_config
from phonetic_validator.ipa import iast_to_ipa, format_kokoro
from phonetic_validator.resolver import resolve, resolve_all, Resolution, Candidate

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
class EntryResult:
    word: str
    value: str           # the final pronunciation value ("/IPA/" or manual respelling)
    status: str          # "manual", "confirmed", "generated"
    iast: str = ""
    source: str = ""     # resolver source
    lang: str = "sanskrit"
    confidence: str = ""
    candidates: list[Candidate] | None = None
    picked_by: str = ""  # "llm" if LLM chose the winner


@dataclass
class PipelineResult:
    entries: dict[str, str] = field(default_factory=dict)
    meta: dict[str, dict] = field(default_factory=dict)
    review: dict[str, dict] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "manual": 0, "confirmed": 0, "generated": 0, "review": 0,
    })


def run(input_path: Path, output_dir: Path | None = None, use_llm: bool = False) -> PipelineResult:
    """Run the full validation pipeline."""
    cfg = get_config()
    with open(input_path, encoding="utf-8") as f:
        data: dict = json.load(f)

    if output_dir is None:
        output_dir = cfg.output_path

    result = PipelineResult()
    current_section = ""
    llm_needed: list[tuple[str, list[dict]]] = []
    manual_overrides = _load_manual_overrides()
    confirmed_sections = _load_confirmed_sections()
    review_confidences = set(cfg.pipeline.review_confidences)
    overwrite_min = cfg.pipeline.overwrite_min_confidence

    for key, value in data.items():
        if key.startswith("_"):
            if key.startswith("_section_"):
                current_section = key
            result.entries[key] = value
            continue

        result.stats["total"] += 1
        entry = _process_entry(key, value, current_section, manual_overrides, confirmed_sections)

        result.entries[key] = entry.value
        meta: dict = {
            "status": entry.status,
            **({"iast": entry.iast} if entry.iast else {}),
            **({"source": entry.source} if entry.source else {}),
            **({"lang": entry.lang} if entry.lang else {}),
            **({"confidence": entry.confidence} if entry.confidence else {}),
            **({"original": value} if entry.value != value else {}),
        }
        if entry.candidates and len(entry.candidates) > 1:
            meta["all_candidates"] = [
                {"iast": c.iast, "ipa": c.ipa, "kokoro": c.kokoro, "source": c.source, "confidence": c.confidence}
                for c in entry.candidates
            ]
            if use_llm and entry.confidence in review_confidences:
                llm_needed.append((key, meta["all_candidates"]))

        result.meta[key] = meta
        result.stats[entry.status] += 1

        if entry.confidence in review_confidences:
            review_entry: dict = {
                "reason": _review_reason(entry),
                "generated": entry.value,
                "original": value,
                "iast": entry.iast,
                "confidence": entry.confidence,
            }
            if entry.candidates:
                review_entry["candidates"] = [c.iast for c in entry.candidates]
            result.review[key] = review_entry
            result.stats["review"] += 1

    if use_llm and llm_needed:
        log.info("Running LLM picker on %d ambiguous entries...", len(llm_needed))
        from phonetic_validator.llm_picker import pick_batch
        picks = pick_batch(llm_needed, output_dir)
        for word, pick in picks.items():
            candidates_meta = result.meta[word]["all_candidates"]
            chosen = candidates_meta[pick.index]
            result.entries[word] = chosen["kokoro"]
            result.meta[word]["iast"] = chosen["iast"]
            result.meta[word]["source"] = chosen["source"]
            result.meta[word]["confidence"] = "high"
            result.meta[word]["picked_by"] = "llm"
            result.meta[word]["llm_reason"] = pick.reason
            if word in result.review:
                del result.review[word]
                result.stats["review"] -= 1

    _write_outputs(result, data, output_dir, overwrite_min)
    _log_stats(result.stats)
    return result


def _process_entry(key: str, current_value: str, section: str,
                   manual_overrides: dict[str, str], confirmed_sections: frozenset[str]) -> EntryResult:
    """Process a single pronunciation entry through all resolver stages."""
    if key in manual_overrides:
        return EntryResult(key, manual_overrides[key], "manual")

    if section in confirmed_sections:
        return EntryResult(key, current_value, "confirmed")

    candidates = resolve_all(key)

    if not candidates:
        iast = key.lower()
        ipa = iast_to_ipa(iast)
        return EntryResult(key, format_kokoro(key, ipa), "generated", iast=iast, source="rule", confidence="low")

    best = candidates[0]
    for c in candidates:
        if c.confidence == "high":
            best = c
            break

    return EntryResult(
        word=key,
        value=best.kokoro,
        status="generated",
        iast=best.iast,
        source=best.source,
        lang="sanskrit",
        confidence=best.confidence,
        candidates=candidates,
    )


def _review_reason(entry: EntryResult) -> str:
    if entry.candidates and len(entry.candidates) > 1:
        return "ambiguous"
    if entry.source == "rule":
        return "rule_fallback"
    if entry.source == "mw" and entry.confidence == "medium":
        return "ambiguous"
    return "llm_guess"


def _write_outputs(result: PipelineResult, original: dict, output_dir: Path,
                   overwrite_min_confidence: str = "high") -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    validated_path = output_dir / "pronunciations.validated.json"
    validated = {
        "_note": "Generated by Phonetic-Validator. Manual entries kept as written. IPA values are between slashes.",
        **{k: v for k, v in result.entries.items() if k != "_note"},
    }
    with open(validated_path, "w", encoding="utf-8") as f:
        json.dump(validated, f, indent=2, ensure_ascii=False)
    log.info("Wrote %s", validated_path)

    meta_path = output_dir / "pronunciations.meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(result.meta, f, indent=2, ensure_ascii=False)
    log.info("Wrote %s", meta_path)

    overwrite: dict[str, str] = {}
    high_count = 0
    kept_count = 0
    for key, value in result.entries.items():
        if key.startswith("_"):
            overwrite[key] = value
            continue
        meta = result.meta.get(key, {})
        status = meta.get("status", "")
        confidence = meta.get("confidence", "")
        if status == "manual" or confidence == overwrite_min_confidence:
            overwrite[key] = value
            high_count += 1
        else:
            overwrite[key] = original.get(key, value)
            kept_count += 1

    overwrite_path = output_dir / "pronunciations.json"
    with open(overwrite_path, "w", encoding="utf-8") as f:
        json.dump(overwrite, f, indent=2, ensure_ascii=False)
    log.info("Wrote %s (%d high-confidence, %d kept original)", overwrite_path, high_count, kept_count)

    if result.review:
        review_path = output_dir / "pronunciations.review.json"
        with open(review_path, "w", encoding="utf-8") as f:
            json.dump(result.review, f, indent=2, ensure_ascii=False)
        log.info("Wrote %s (%d entries for review)", review_path, len(result.review))


def _log_stats(stats: dict[str, int]) -> None:
    log.info(
        "Done: %d entries — %d manual, %d confirmed, %d generated (%d for review)",
        stats["total"], stats["manual"], stats["confirmed"],
        stats["generated"], stats["review"],
    )
