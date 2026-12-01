# Split Strategy — Hajar Heritage Surveyor

## Why this matters
Random chip-level splitting causes spatial leakage. Nearby overlapping chips from the same tile should not end up across train/val/test.

## Rules
1. Split by **source tile or tile-group**, not by individual chip.
2. Keep all overlapping chips from the same source tile in the same split.
3. Prefer holding out entire microregions/AOIs for test.
4. Preserve class balance second; prevent leakage first.
5. Active-learning additions must not silently enter the held-out test set.

## Recommended split policy
- **Train:** most Oman + non-core UAE regions
- **Val:** held-out UAE subregions
- **Test:** full held-out UAE microregions or entire unseen tiles

## Minimum metadata required for splitting
- `chip_id`
- `source_tile`
- `region`
- `aoi_name`
- `site_id` or linked site cluster when applicable

## Anti-leakage checks
Before export:
- no source tile appears in more than one split
- no site cluster appears in more than one split
- no overlapping chip family crosses split boundaries
- reviewed hard negatives do not contaminate test unless intentionally curated there

## Implementation target
`02_annotation_workflow.py` should move from random split assignment to tile-aware split assignment and emit:
- `split_assignments.csv`
- `class_stats.json`
- `dataset_manifest.jsonl`
