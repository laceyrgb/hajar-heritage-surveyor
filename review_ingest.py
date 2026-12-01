"""
Active-learning review ingestion.

Lives outside the digit-prefixed pipeline scripts so it can be imported by
tests (Python module names cannot start with a digit). The CLI surface is
still `python 02_annotation_workflow.py ingest-reviews ...`; this module
holds the actual logic plus a structured return value for testability.

Decision semantics (verified by tests):
  - confirmed   → write reviewed bbox to per-chip YOLO label
  - dismissed   → write empty label as hard negative, but ONLY if the chip
                  has no confirmed reviewed boxes (regardless of order)
  - survey      → record in survey queue, exclude chip from training, do
                  NOT write any label (even if a confirmed review also
                  exists for the same chip — survey wins, no orphans)
  - adjudication → same as survey (held out from training)
  - pending     → ignored
  - other       → warning, ignored
"""

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple


REVIEW_DECISION_ALIASES: Dict[str, str] = {
    "confirmed": "confirmed",
    "confirm": "confirmed",
    "dismissed": "dismissed",
    "dismiss": "dismissed",
    "false_positive": "dismissed",
    "flagged": "survey",
    "survey": "survey",
    "needs_survey": "survey",
    "needs-adjudication": "adjudication",
    "needs_adjudication": "adjudication",
    "adjudication": "adjudication",
    "pending": "pending",
}


def normalize_review_payload(payload):
    """Accept a list, `{detections: [...]}`, or `{reviews: [...]}`."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        if isinstance(payload.get("detections"), list):
            return payload["detections"]
        if isinstance(payload.get("reviews"), list):
            return payload["reviews"]
    raise ValueError(
        "Reviewed results file must contain a JSON array or an object "
        "with a `detections` or `reviews` array"
    )


def normalize_decision(raw) -> Optional[str]:
    """Map a raw review decision/status string into a canonical decision."""
    if raw is None:
        return None
    key = str(raw).strip().lower()
    return REVIEW_DECISION_ALIASES.get(key, key)


def bbox_pixels_to_yolo_line(
    category_id: int,
    bbox_pixels: List[float],
    chip_size_px: int,
) -> Tuple[str, List[str]]:
    """Format a YOLO label line. Returns (line, warnings)."""
    warnings: List[str] = []
    x1, y1, x2, y2 = bbox_pixels

    if x2 <= x1 or y2 <= y1:
        warnings.append(
            f"degenerate bbox {bbox_pixels} (x2<=x1 or y2<=y1) — coordinates likely swapped"
        )
        x1, x2 = sorted([x1, x2])
        y1, y2 = sorted([y1, y2])

    if min(x1, y1) < 0 or max(x2, y2) > chip_size_px:
        warnings.append(
            f"bbox {bbox_pixels} extends outside chip [0,{chip_size_px}] — clamped"
        )

    cx = ((x1 + x2) / 2) / chip_size_px
    cy = ((y1 + y2) / 2) / chip_size_px
    w = (x2 - x1) / chip_size_px
    h = (y2 - y1) / chip_size_px

    cx = min(max(cx, 0.0), 1.0)
    cy = min(max(cy, 0.0), 1.0)
    w = min(max(w, 0.0), 1.0)
    h = min(max(h, 0.0), 1.0)

    line = f"{category_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"
    return line, warnings


@dataclass
class IngestResult:
    """Structured outcome of an ingest run — mirrors files written to disk."""
    confirmed_label_chips: Dict[str, List[str]] = field(default_factory=dict)  # chip_id → YOLO lines
    hard_negative_chips: List[str] = field(default_factory=list)               # chips with empty label
    survey_items: List[Dict] = field(default_factory=list)
    excluded_chip_ids: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)


def ingest_reviews(
    reviews: List[Dict],
    chip_sizes: Dict[str, int],
    category_name_to_id: Dict[str, int],
    default_chip_size: int = 512,
) -> IngestResult:
    """Pure function: turn parsed review records into an IngestResult.

    No filesystem side effects. Tests can call this directly.

    Args:
      reviews:                normalized review records (list of dicts)
      chip_sizes:             chip_id → chip pixel size from chips_metadata.json
      category_name_to_id:    category-name → YOLO class id
      default_chip_size:      fallback chip size if chip_id missing from chip_sizes

    Survey/adjudication wins over confirmed for the same chip. A chip that
    has any survey-class review is added to excluded_chip_ids and gets NO
    confirmed label written (preventing orphaned labels later excluded from
    training).
    """
    result = IngestResult()

    confirmed_by_chip: Dict[str, List[str]] = defaultdict(list)
    dismissed_only: set = set()
    excluded: set = set()

    # First pass: identify chips that should be excluded entirely.
    for item in reviews:
        decision = normalize_decision(
            item.get("decision") or item.get("reviewer_decision") or item.get("status")
        )
        chip_id = item.get("chip_id")
        if not chip_id:
            continue
        if decision in {"survey", "adjudication"}:
            excluded.add(chip_id)

    for item in reviews:
        raw_decision = item.get("decision") or item.get("reviewer_decision") or item.get("status")
        decision = normalize_decision(raw_decision)
        chip_id = item.get("chip_id")
        det_id = item.get("detection_id") or item.get("id") or "<no-id>"

        if not chip_id:
            result.skipped.append(f"{det_id}: missing chip_id")
            continue

        if decision in {None, "pending"}:
            result.skipped.append(f"{det_id}: decision={raw_decision!r} (no action)")
            continue

        if decision in {"survey", "adjudication"}:
            survey_record = dict(item)
            survey_record["decision"] = decision
            result.survey_items.append(survey_record)
            continue

        if decision == "confirmed":
            if chip_id in excluded:
                result.warnings.append(
                    f"{det_id} on {chip_id}: confirmed review ignored — chip is in survey/adjudication queue"
                )
                continue

            category_name = item.get("final_category") or item.get("category")
            bbox_pixels = item.get("bbox_pixels")
            if not category_name:
                result.skipped.append(f"{det_id} on {chip_id}: confirmed but missing category")
                continue
            if not bbox_pixels or len(bbox_pixels) != 4:
                result.skipped.append(f"{det_id} on {chip_id}: confirmed but missing/malformed bbox_pixels")
                continue
            if category_name not in category_name_to_id:
                result.warnings.append(
                    f"{det_id} on {chip_id}: unknown category {category_name!r} — review skipped"
                )
                continue

            if chip_id not in chip_sizes:
                result.warnings.append(
                    f"{chip_id}: review references chip not in chips_metadata.json — using default size {default_chip_size}"
                )

            chip_size = chip_sizes.get(chip_id, default_chip_size)
            line, line_warnings = bbox_pixels_to_yolo_line(
                category_name_to_id[category_name], bbox_pixels, chip_size
            )
            for w in line_warnings:
                result.warnings.append(f"{det_id} on {chip_id}: {w}")
            confirmed_by_chip[chip_id].append(line)
            dismissed_only.discard(chip_id)
            continue

        if decision == "dismissed":
            if chip_id in excluded:
                # Survey wins — don't write a hard negative for an excluded chip.
                continue
            if chip_id not in confirmed_by_chip:
                dismissed_only.add(chip_id)
            continue

        result.warnings.append(
            f"{det_id} on {chip_id}: unknown decision {raw_decision!r} — review skipped"
        )

    result.confirmed_label_chips = dict(confirmed_by_chip)
    result.hard_negative_chips = sorted(dismissed_only)
    result.excluded_chip_ids = sorted(excluded)
    return result


def write_ingest_outputs(
    result: IngestResult,
    output_labels_dir: Path,
    survey_path: Path,
    excluded_path: Path,
) -> None:
    """Persist an IngestResult to disk in the expected layout."""
    output_labels_dir.mkdir(parents=True, exist_ok=True)

    for label_file in output_labels_dir.glob("*.txt"):
        label_file.unlink()

    for chip_id, lines in result.confirmed_label_chips.items():
        with open(output_labels_dir / f"{chip_id}.txt", "w") as f:
            f.write("\n".join(lines) + "\n")

    for chip_id in result.hard_negative_chips:
        (output_labels_dir / f"{chip_id}.txt").touch()

    survey_path.parent.mkdir(parents=True, exist_ok=True)
    with open(survey_path, "w") as f:
        json.dump(result.survey_items, f, indent=2)

    excluded_path.parent.mkdir(parents=True, exist_ok=True)
    with open(excluded_path, "w") as f:
        json.dump(result.excluded_chip_ids, f, indent=2)


def ingest_reviewed_results(
    chips_dir: str,
    reviews_path: str,
    output_labels_dir: Optional[str] = None,
    survey_output: Optional[str] = None,
    excluded_chips_output: Optional[str] = None,
    category_name_to_id: Optional[Dict[str, int]] = None,
    log: Callable[[str], None] = print,
) -> IngestResult:
    """File-aware wrapper. The CLI calls this; tests prefer `ingest_reviews`."""
    chips_path = Path(chips_dir)
    reviews_file = Path(reviews_path)
    output_dir = Path(output_labels_dir) if output_labels_dir else (chips_path / "review_labels")

    chips_meta_path = chips_path / "chips_metadata.json"
    if not chips_meta_path.exists():
        raise FileNotFoundError(
            f"chips_metadata.json not found at {chips_meta_path}. "
            f"Run `02_annotation_workflow.py slice` first."
        )

    with open(chips_meta_path) as f:
        chip_meta = json.load(f)

    chip_sizes = {
        chip["id"]: chip.get("chip_size_px", chip_meta.get("chip_size", 512))
        for chip in chip_meta.get("chips", [])
    }
    default_size = chip_meta.get("chip_size", 512)

    with open(reviews_file) as f:
        reviews = normalize_review_payload(json.load(f))

    if category_name_to_id is None:
        raise ValueError("category_name_to_id is required (pass from CATEGORIES in caller)")

    result = ingest_reviews(reviews, chip_sizes, category_name_to_id, default_size)

    survey_path = Path(survey_output) if survey_output else reviews_file.with_name("review_survey_queue.json")
    excluded_path = Path(excluded_chips_output) if excluded_chips_output else reviews_file.with_name("excluded_chip_ids.json")
    write_ingest_outputs(result, output_dir, survey_path, excluded_path)

    log(
        f"Reviewed labels → {output_dir} "
        f"({len(result.confirmed_label_chips)} confirmed chips, "
        f"{len(result.hard_negative_chips)} hard negatives)"
    )
    log(f"Survey queue → {survey_path} ({len(result.survey_items)} items)")
    log(f"Excluded chips → {excluded_path} ({len(result.excluded_chip_ids)} chips)")
    if result.warnings:
        log(f"WARNINGS: {len(result.warnings)}")
        for w in result.warnings[:10]:
            log(f"  - {w}")
        if len(result.warnings) > 10:
            log(f"  ... ({len(result.warnings) - 10} more)")
    if result.skipped:
        log(f"Skipped: {len(result.skipped)} reviews (no decision / pending / incomplete)")

    return result
