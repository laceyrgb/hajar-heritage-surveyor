"""
Tests for the active-learning review ingestion path.

Covers the decision matrix (confirmed / dismissed / survey / pending /
unknown), edge cases (out-of-bounds bbox, missing chip, mixed decisions
on one chip), and the file-writing contract.
"""

import json
from pathlib import Path

import pytest

from review_ingest import (
    REVIEW_DECISION_ALIASES,
    bbox_pixels_to_yolo_line,
    ingest_reviewed_results,
    ingest_reviews,
    normalize_decision,
    normalize_review_payload,
    write_ingest_outputs,
    IngestResult,
)


CATEGORY_IDS = {
    "stone_settlement": 0,
    "terraced_field": 1,
    "falaj_channel": 2,
    "burial_cairn": 3,
    "watchtower": 4,
    "rock_art_site": 5,
}

CHIP_SIZES = {
    "chip_000001": 512,
    "chip_000002": 512,
    "chip_000003": 512,
}


def _confirm(chip_id, det_id="DET", category="stone_settlement", bbox=(100, 100, 200, 200)):
    return {
        "detection_id": det_id, "chip_id": chip_id, "status": "confirmed",
        "category": category, "bbox_pixels": list(bbox),
    }


def _dismiss(chip_id, det_id="DET"):
    return {"detection_id": det_id, "chip_id": chip_id, "status": "dismissed"}


def _survey(chip_id, det_id="DET"):
    return {"detection_id": det_id, "chip_id": chip_id, "status": "flagged"}


# ---------------------------------------------------------------------------
# Payload normalization
# ---------------------------------------------------------------------------

class TestNormalizePayload:
    def test_accepts_bare_list(self):
        assert normalize_review_payload([{"a": 1}]) == [{"a": 1}]

    def test_accepts_detections_wrapper(self):
        # Dashboard exports this shape.
        payload = {"exported_at": "x", "detections": [{"a": 1}]}
        assert normalize_review_payload(payload) == [{"a": 1}]

    def test_accepts_reviews_wrapper(self):
        assert normalize_review_payload({"reviews": [{"b": 2}]}) == [{"b": 2}]

    def test_rejects_garbage(self):
        with pytest.raises(ValueError):
            normalize_review_payload({"unrelated": "data"})


# ---------------------------------------------------------------------------
# Decision normalization
# ---------------------------------------------------------------------------

class TestNormalizeDecision:
    @pytest.mark.parametrize("raw,expected", [
        ("confirmed", "confirmed"),
        ("CONFIRMED", "confirmed"),
        ("  confirm ", "confirmed"),
        ("dismissed", "dismissed"),
        ("dismiss", "dismissed"),
        ("false_positive", "dismissed"),
        ("flagged", "survey"),
        ("survey", "survey"),
        ("needs_survey", "survey"),
        ("needs_adjudication", "adjudication"),
        ("adjudication", "adjudication"),
        ("pending", "pending"),
    ])
    def test_known_aliases(self, raw, expected):
        assert normalize_decision(raw) == expected

    def test_none_yields_none(self):
        assert normalize_decision(None) is None

    def test_unknown_passes_through_lowercased(self):
        assert normalize_decision("WeIrD") == "weird"


# ---------------------------------------------------------------------------
# YOLO line formatting
# ---------------------------------------------------------------------------

class TestBboxToYoloLine:
    def test_centered_bbox(self):
        line, warnings = bbox_pixels_to_yolo_line(0, [100, 100, 200, 200], 400)
        # center = (150,150)/400 = (0.375, 0.375); w=h=100/400=0.25
        assert line == "0 0.375000 0.375000 0.250000 0.250000"
        assert warnings == []

    def test_swapped_coords_warns_and_recovers(self):
        line, warnings = bbox_pixels_to_yolo_line(0, [200, 200, 100, 100], 400)
        assert any("degenerate" in w for w in warnings)
        # After sorting, same as the centered case.
        assert line == "0 0.375000 0.375000 0.250000 0.250000"

    def test_out_of_bounds_warns_and_clamps(self):
        line, warnings = bbox_pixels_to_yolo_line(0, [-50, -50, 600, 600], 512)
        assert any("outside chip" in w for w in warnings)
        # Clamped values.
        for token in line.split()[1:]:
            v = float(token)
            assert 0.0 <= v <= 1.0


# ---------------------------------------------------------------------------
# ingest_reviews — decision matrix
# ---------------------------------------------------------------------------

class TestIngestReviewsDecisionMatrix:

    def test_pure_confirmed_writes_label(self):
        result = ingest_reviews([_confirm("chip_000001")], CHIP_SIZES, CATEGORY_IDS)
        assert "chip_000001" in result.confirmed_label_chips
        assert len(result.confirmed_label_chips["chip_000001"]) == 1
        assert result.hard_negative_chips == []
        assert result.survey_items == []
        assert result.excluded_chip_ids == []

    def test_pure_dismissed_writes_hard_negative(self):
        result = ingest_reviews([_dismiss("chip_000001")], CHIP_SIZES, CATEGORY_IDS)
        assert result.confirmed_label_chips == {}
        assert result.hard_negative_chips == ["chip_000001"]

    def test_pure_survey_excludes_chip(self):
        result = ingest_reviews([_survey("chip_000001")], CHIP_SIZES, CATEGORY_IDS)
        assert result.confirmed_label_chips == {}
        assert result.hard_negative_chips == []
        assert len(result.survey_items) == 1
        assert result.excluded_chip_ids == ["chip_000001"]

    def test_pending_is_ignored(self):
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001", "status": "pending"}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert result.confirmed_label_chips == {}
        assert result.hard_negative_chips == []
        assert result.excluded_chip_ids == []
        assert any("pending" in s for s in result.skipped)

    def test_unknown_decision_warns(self):
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001", "status": "thumbs_up_emoji"}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert result.confirmed_label_chips == {}
        assert any("unknown decision" in w for w in result.warnings)

    def test_decision_field_preferred_over_status(self):
        # Reviewers may set both; explicit `decision` wins.
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001",
              "decision": "confirmed", "status": "pending",
              "category": "stone_settlement", "bbox_pixels": [10, 10, 20, 20]}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert "chip_000001" in result.confirmed_label_chips


# ---------------------------------------------------------------------------
# ingest_reviews — multi-decision per chip
# ---------------------------------------------------------------------------

class TestMultiDecisionPerChip:

    def test_confirmed_then_dismissed_keeps_only_confirmed(self):
        # Same chip: one confirmed detection, one dismissed → no hard negative.
        result = ingest_reviews(
            [_confirm("chip_000001", "DET-1"), _dismiss("chip_000001", "DET-2")],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert "chip_000001" in result.confirmed_label_chips
        assert result.hard_negative_chips == []

    def test_dismissed_then_confirmed_keeps_only_confirmed(self):
        # Same chip in reverse order — dismissed must be retracted.
        result = ingest_reviews(
            [_dismiss("chip_000001", "DET-1"), _confirm("chip_000001", "DET-2")],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert "chip_000001" in result.confirmed_label_chips
        assert result.hard_negative_chips == []

    def test_survey_wins_over_confirmed_no_orphan_label(self):
        # Critical: survey exclusion must NOT be paired with a written label.
        # Otherwise the label is orphaned (chip excluded from training).
        result = ingest_reviews(
            [_confirm("chip_000001", "DET-1"), _survey("chip_000001", "DET-2")],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert result.confirmed_label_chips == {}
        assert "chip_000001" in result.excluded_chip_ids
        assert any("survey" in w for w in result.warnings)

    def test_survey_wins_over_dismissed_no_hard_negative(self):
        result = ingest_reviews(
            [_dismiss("chip_000001", "DET-1"), _survey("chip_000001", "DET-2")],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert result.hard_negative_chips == []
        assert "chip_000001" in result.excluded_chip_ids

    def test_two_confirmed_on_same_chip_yield_two_lines(self):
        result = ingest_reviews(
            [_confirm("chip_000001", "DET-1", bbox=(10, 10, 20, 20)),
             _confirm("chip_000001", "DET-2", bbox=(50, 50, 80, 80))],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert len(result.confirmed_label_chips["chip_000001"]) == 2


# ---------------------------------------------------------------------------
# ingest_reviews — input quality
# ---------------------------------------------------------------------------

class TestInputQuality:

    def test_missing_chip_id_skipped(self):
        result = ingest_reviews(
            [{"detection_id": "X", "status": "confirmed",
              "category": "stone_settlement", "bbox_pixels": [10, 10, 20, 20]}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert any("missing chip_id" in s for s in result.skipped)

    def test_confirmed_missing_bbox_skipped(self):
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001", "status": "confirmed",
              "category": "stone_settlement"}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert any("missing/malformed bbox_pixels" in s for s in result.skipped)

    def test_confirmed_unknown_category_warns(self):
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001", "status": "confirmed",
              "category": "alien_landing_pad", "bbox_pixels": [10, 10, 20, 20]}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert result.confirmed_label_chips == {}
        assert any("unknown category" in w for w in result.warnings)

    def test_review_for_unknown_chip_warns_but_proceeds(self):
        # Operator may have re-sliced chips; keep the review (use default size)
        # but make the warning loud so they can investigate.
        result = ingest_reviews(
            [_confirm("chip_GHOST")],
            CHIP_SIZES, CATEGORY_IDS,
        )
        assert "chip_GHOST" in result.confirmed_label_chips
        assert any("not in chips_metadata.json" in w for w in result.warnings)

    def test_final_category_overrides_category(self):
        # `final_category` is what the reviewer set after re-classifying.
        result = ingest_reviews(
            [{"detection_id": "X", "chip_id": "chip_000001", "status": "confirmed",
              "category": "stone_settlement", "final_category": "watchtower",
              "bbox_pixels": [10, 10, 20, 20]}],
            CHIP_SIZES, CATEGORY_IDS,
        )
        line = result.confirmed_label_chips["chip_000001"][0]
        # watchtower id = 4 in our test map.
        assert line.startswith("4 ")

    def test_empty_reviews_list_is_clean(self):
        result = ingest_reviews([], CHIP_SIZES, CATEGORY_IDS)
        assert result.confirmed_label_chips == {}
        assert result.hard_negative_chips == []
        assert result.survey_items == []
        assert result.excluded_chip_ids == []
        assert result.warnings == []


# ---------------------------------------------------------------------------
# File-writing contract
# ---------------------------------------------------------------------------

class TestWriteOutputs:

    def test_writes_label_files_and_excluded_json(self, tmp_path):
        result = IngestResult(
            confirmed_label_chips={"chip_000001": ["0 0.5 0.5 0.1 0.1"]},
            hard_negative_chips=["chip_000002"],
            survey_items=[{"chip_id": "chip_000003", "decision": "survey"}],
            excluded_chip_ids=["chip_000003"],
        )
        labels_dir = tmp_path / "labels"
        survey_path = tmp_path / "survey.json"
        excluded_path = tmp_path / "excluded.json"
        write_ingest_outputs(result, labels_dir, survey_path, excluded_path)

        assert (labels_dir / "chip_000001.txt").read_text().strip() == "0 0.5 0.5 0.1 0.1"
        assert (labels_dir / "chip_000002.txt").read_text() == ""  # hard negative
        assert json.loads(excluded_path.read_text()) == ["chip_000003"]
        survey = json.loads(survey_path.read_text())
        assert survey[0]["chip_id"] == "chip_000003"

    def test_clears_stale_label_files_before_write(self, tmp_path):
        labels_dir = tmp_path / "labels"
        labels_dir.mkdir()
        (labels_dir / "old_chip.txt").write_text("0 0.1 0.1 0.1 0.1\n")

        result = IngestResult(confirmed_label_chips={"chip_NEW": ["0 0.5 0.5 0.1 0.1"]})
        write_ingest_outputs(result, labels_dir, tmp_path / "s.json", tmp_path / "e.json")

        assert not (labels_dir / "old_chip.txt").exists()
        assert (labels_dir / "chip_NEW.txt").exists()


# ---------------------------------------------------------------------------
# End-to-end via the file-aware wrapper
# ---------------------------------------------------------------------------

class TestEndToEnd:

    def _setup_chips(self, tmp_path: Path):
        chips_dir = tmp_path / "chips"
        chips_dir.mkdir()
        meta = {
            "chip_size": 512,
            "chips": [
                {"id": "chip_000001", "chip_size_px": 512},
                {"id": "chip_000002", "chip_size_px": 512},
                {"id": "chip_000003", "chip_size_px": 512},
            ],
        }
        (chips_dir / "chips_metadata.json").write_text(json.dumps(meta))
        return chips_dir

    def test_dashboard_export_shape_round_trips(self, tmp_path):
        chips_dir = self._setup_chips(tmp_path)
        # Mirror the dashboard's actual export: {exported_at, summary, detections}.
        reviews = {
            "exported_at": "2026-05-03T00:00:00Z",
            "summary": {"confirmed": 1, "dismissed": 1, "flagged": 1, "pending": 1},
            "detections": [
                _confirm("chip_000001", "DET-001"),
                _dismiss("chip_000002", "DET-002"),
                _survey("chip_000003", "DET-003"),
                {"detection_id": "DET-004", "chip_id": "chip_000001", "status": "pending"},
            ],
        }
        reviews_path = tmp_path / "reviewed_detections.json"
        reviews_path.write_text(json.dumps(reviews))

        result = ingest_reviewed_results(
            chips_dir=str(chips_dir), reviews_path=str(reviews_path),
            category_name_to_id=CATEGORY_IDS, log=lambda _msg: None,
        )

        assert "chip_000001" in result.confirmed_label_chips
        assert result.hard_negative_chips == ["chip_000002"]
        assert result.excluded_chip_ids == ["chip_000003"]
        # File outputs match the result.
        labels_dir = chips_dir / "review_labels"
        assert (labels_dir / "chip_000001.txt").exists()
        assert (labels_dir / "chip_000002.txt").read_text() == ""
        survey = json.loads((reviews_path.parent / "review_survey_queue.json").read_text())
        assert len(survey) == 1
        excluded = json.loads((reviews_path.parent / "excluded_chip_ids.json").read_text())
        assert excluded == ["chip_000003"]

    def test_missing_chips_metadata_raises_friendly_error(self, tmp_path):
        chips_dir = tmp_path / "no_chips"
        chips_dir.mkdir()
        reviews_path = tmp_path / "reviews.json"
        reviews_path.write_text("[]")

        with pytest.raises(FileNotFoundError, match="chips_metadata.json"):
            ingest_reviewed_results(
                chips_dir=str(chips_dir), reviews_path=str(reviews_path),
                category_name_to_id=CATEGORY_IDS, log=lambda _msg: None,
            )
