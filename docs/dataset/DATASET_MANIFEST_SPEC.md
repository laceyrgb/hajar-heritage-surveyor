# Dataset Manifest Spec — Hajar Heritage Surveyor

## Goal
Every dataset version should be reproducible from a machine-readable manifest, not just a folder tree.

## Levels
Maintain linked records at three levels:

### 1) Site-level manifest
Fields:
- `site_id`
- `site_name`
- `country`
- `admin1`
- `source_dataset`
- `source_record_id`
- `source_url`
- `source_type`
- `geometry_type`
- `geometry_wgs84`
- `centroid_lat`
- `centroid_lng`
- `spatial_accuracy_m`
- `site_class`
- `site_subclass`
- `period`
- `visibility_expected_at_10m`
- `recommended_sensor`
- `review_status`
- `notes`

### 2) Chip-level manifest
Fields:
- `chip_id`
- `source_tile`
- `sensor`
- `acquisition_date_start`
- `acquisition_date_end`
- `composite_method`
- `bands`
- `gsd_m`
- `crs`
- `transform`
- `bounds_wgs84`
- `center_lat`
- `center_lng`
- `region`
- `aoi_name`
- `split`
- `negative_type`
- `quality_flags`
- `valid_pct`

### 3) Annotation/object-level manifest
Fields:
- `annotation_id`
- `chip_id`
- `site_id` (nullable)
- `class_id`
- `class_name`
- `geometry_type`
- `bbox_yolo`
- `bbox_pixels`
- `bbox_wgs84`
- `annotator`
- `reviewer`
- `source_label_type`
- `certainty`
- `review_decision`
- `hard_negative_reason`
- `created_at`
- `updated_at`

## Versioned dataset outputs
Each dataset version should emit:
- `dataset_manifest.jsonl`
- `split_assignments.csv`
- `class_stats.json`
- `review_log.csv`
- `dataset_card.md`

## Source of truth rule
Dataset versions should be reconstructable from manifests plus imagery/label generation code. Manual ad hoc label folders are not enough.
