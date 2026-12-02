"""Main validation pipeline: reads pronunciations.json, resolves each entry, produces IPA."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from phonetic_validator.ipa import iast_to_ipa, format_kokoro
from phonetic_validator.resolver import resolve, Resolution

log = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


def _load_manual_overrides() -> dict[str, str]:
    path = _DATA_DIR / "manual_overrides.json"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def _load_confirmed_sections() -> frozenset[str]:
    path = _DATA_DIR / "confirmed_sections.json"
    if not path.is_file():
        return frozenset()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return frozenset(data.get("sections", []))


MANUAL_OVERRIDES: dict[str, str] = _load_manual_overrides()
CONFIRMED_SECTIONS: frozenset[str] = _load_confirmed_sections()


@dataclass
class EntryResult:
    word: str
    value: str           # the final pronunciation value ("/IPA/" or manual respelling)
    status: str          # "manual", "confirmed", "generated"
    iast: str = ""
    source: str = ""     # resolver source
    lang: str = "sanskrit"
    confidence: str = ""
    candidates: list[str] | None = None


@dataclass
class PipelineResult:
    entries: dict[str, str] = field(default_factory=dict)
    meta: dict[str, dict] = field(default_factory=dict)
    review: dict[str, dict] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=lambda: {
        "total": 0, "manual": 0, "confirmed": 0, "generated": 0, "review": 0,
    })


def run(input_path: Path, output_dir: Path | None = None) -> PipelineResult:
    """Run the full validation pipeline."""
    with open(input_path, encoding="utf-8") as f:
        data: dict = json.load(f)

    if output_dir is None:
        output_dir = Path(__file__).resolve().parent.parent.parent / "output"

    result = PipelineResult()
    current_section = ""

    for key, value in data.items():
        if key.startswith("_"):
            if key.startswith("_section_"):
                current_section = key
            # Preserve notes and section markers.
            result.entries[key] = value
            continue

        result.stats["total"] += 1
        entry = _process_entry(key, value, current_section)

        result.entries[key] = entry.value
        result.meta[key] = {
            "status": entry.status,
            **({"iast": entry.iast} if entry.iast else {}),
            **({"source": entry.source} if entry.source else {}),
            **({"lang": entry.lang} if entry.lang else {}),
            **({"confidence": entry.confidence} if entry.confidence else {}),
            **({"original": value} if entry.value != value else {}),
        }
        result.stats[entry.status] += 1

        if entry.confidence in ("low", "medium"):
            review_entry: dict = {
                "reason": _review_reason(entry),
                "generated": entry.value,
                "original": value,
                "iast": entry.iast,
                "confidence": entry.confidence,
            }
            if entry.candidates:
                review_entry["candidates"] = entry.candidates
            result.review[key] = review_entry
            result.stats["review"] += 1

    _write_outputs(result, data, output_dir)
    _log_stats(result.stats)
    return result


def _process_entry(key: str, current_value: str, section: str) -> EntryResult:
    """Process a single pronunciation entry."""
    # 1. Manual overrides always win.
    if key in MANUAL_OVERRIDES:
        return EntryResult(key, MANUAL_OVERRIDES[key], "manual")

    # 2. Confirmed sections keep their respellings.
    if section in CONFIRMED_SECTIONS:
        return EntryResult(key, current_value, "confirmed")

    # 3. Resolve to IAST and generate IPA.
    resolution = resolve(key)
    ipa = iast_to_ipa(resolution.iast)
    kokoro_value = format_kokoro(key, ipa)

    return EntryResult(
        word=key,
        value=kokoro_value,
        status="generated",
        iast=resolution.iast,
        source=resolution.source,
        lang=resolution.lang,
        confidence=resolution.confidence,
        candidates=resolution.candidates,
    )


def _review_reason(entry: EntryResult) -> str:
    if entry.candidates and len(entry.candidates) > 1:
        return "ambiguous"
    if entry.source == "rule":
        return "rule_fallback"
    if entry.source == "mw" and entry.confidence == "medium":
        return "ambiguous"
    return "llm_guess"


def _write_outputs(result: PipelineResult, original: dict, output_dir: Path) -> None:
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
        if status == "manual" or confidence == "high":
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
