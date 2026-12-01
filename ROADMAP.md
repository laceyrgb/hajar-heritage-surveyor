# Roadmap

Single source of truth for what's done, what's next, and what's deferred. Replaces the scattered planning across the prior `PROJECT_ASSESSMENT_*`, `DASHBOARD_IMPROVEMENTS`, `GEOREF_IMPROVEMENT_SUMMARY`, and `DATA_ACQUISITION_PLAN` docs (now in `archive/docs-2026-05/`).

## Done

### Phase A — Trust + consistency (Apr 2026)
- All docs reconciled to **445 sites / 11 countries / 162 in UAE Hajar AOI**
- `training_sites_stats.json` regenerated and version-controlled
- `scripts/verify_documentation.py` enforces ongoing consistency

### Phase B — Review workflow (Apr 2026)
- Dashboard map placeholder replaced with real Leaflet + satellite layers
- Custom markers, status-coded borders, bbox visualization, popups
- localStorage autosave; JSON / GeoJSON / CSV export; reviewed-JSON re-import
- Active-learning ingestion (`02_annotation_workflow.py ingest-reviews`) verified on fixtures: confirmed → labels, dismissed → hard negatives, survey/flagged → excluded from training

### Cleanup phase 1 (May 2026)
- 25 dead dashboard variants archived → `archive/dashboards-2026-05/`
- Root README rewritten as a real entry point
- Overlapping planning docs consolidated into this file

### Cleanup phase 2 — georef DRYed + validator unblocked (May 2026)
- Discovered the precise-georef code (latitude-aware m/deg, affine-transform path, GeoTIFF fallback) was **already implemented** in `04_inference_pipeline.py:148-269` and that chip metadata flow already preserves per-chip transforms in `02_annotation_workflow.py:298`.
- Extracted shared helpers into `georef.py`: `meters_per_degree`, `pixel_size_meters`, `pixel_bbox_to_geo`, `load_chip_georef`, `deserialize_transform`, `haversine_meters`.
- `04_inference_pipeline.py` and `02_annotation_workflow.py` now both import from `georef.py` (stage 2 previously had a coarser fixed-111320-m/deg version — now consistent with stage 4).
- `validate-georeferencing.py` rewrote: previously couldn't even import the inference helpers (illegal `from 04_inference_pipeline`), now does (a) chip-metadata coverage, (b) helper sanity + synthetic affine round-trip (sub-cm error), (c) **real known-site round-trip** that projects each `training_sites_database` site → pixel → back via `pixel_bbox_to_geo` and reports p50/p95/max Haversine error.

### Cleanup phase 2D — operator entry-script + CI (May 2026)
- New `hajar.py` wraps every numbered script with sensible defaults and cycle-aware path resolution. `python hajar.py status --cycle cycle-001` shows pipeline gate state by probing the filesystem; the rest of the verbs (`acquire`, `slice`, `bootstrap`, `annotate`, `dataset`, `train`, `infer`, `ingest`, `dataset-v2`, `serve`, `validate`, `test`) wrap the underlying scripts via subprocess so behavior is unchanged. `--dry-run` echoes what would run.
- New `.github/workflows/ci.yml`: three jobs, ~30 s total — `py_compile` everything, `pytest tests/`, and a georef-helpers sanity check that runs the validator (chip/site sections cleanly skip when there's no `data/chips/`).

### Cleanup phase 2C — active-learning ingest tested + hardened (May 2026)
- Extracted `ingest_reviewed_results` and friends from `02_annotation_workflow.py` into `review_ingest.py` so the logic is importable and testable. `02_annotation_workflow.py` is now a thin CLI shim around it. Same pattern as `georef.py`.
- Added 42 pytest tests covering the full decision matrix, decision aliases, multi-decision-per-chip ordering, dashboard-export shape round-trip, and edge cases. Run: `pytest tests/`.
- **Bug fix (orphan labels).** Previously, a chip with both a confirmed review AND a survey/adjudication review would get a YOLO label written *and* be added to the excluded list — leaving an orphaned label that the YOLO export would silently skip. New behavior: survey/adjudication wins for the chip; no confirmed label is written; a warning is logged. Test `test_survey_wins_over_confirmed_no_orphan_label` enforces this.
- **Better diagnostics.** Reviews referencing chips not in `chips_metadata.json`, unknown decision strings, unknown categories, and out-of-bounds/swapped bboxes now produce explicit warnings instead of silent fallback. Missing `chips_metadata.json` raises a friendly `FileNotFoundError` instead of a bare KeyError.
- The "fixture-tested only" claim in older docs was actually folklore — there were no tests at all before this. Now there are.

### Sub-project 0 — CORONA historical-imagery foundation (May 2026)
- `historical/` package: `corona_acquire` (M2M search/download over the RAK proving
  ground → source registry), `corona_georef` (rasterio RPC/reproject → UTM 40N,
  tagged), `chip_guard` (rejects transform-less chips before the resolution=10 fallback).
- Slicer reuse unblocked: single-band grayscale PNG, `--min-valid` CLI flag, and
  `era`/`source`/`mission`/`frame_id` GeoTIFF-tag passthrough into chip metadata.
- Full offline test suite (synthetic single-band GeoTIFF fixtures) incl. an
  end-to-end georef → slice → guard → `georef.py` round-trip.
- **Remaining empirical step (operator):** run the acquire→georef→slice→overlay gate
  on real frames and confirm p95 ≤ 25 m (OPENCLAW_RUNBOOK.md → CORONA section).

## Next (in priority order)

### 1. Run georef validation against real chips

The math is in place (see "Cleanup phase 2" above). What's missing is empirical proof:

```bash
# After stage 1 + 2:
python validate-georeferencing.py --chips ./data/chips --json
# Reports p50/p95/max Haversine error of round-tripped known sites.
# Target: p95 < 5 m, 100% transform coverage, no crashes.
```

If `p95 > 5 m`, the suspects are (in order): chip metadata not being persisted, source GeoTIFF not actually georeferenced (Earth Engine export missing CRS), or affine-inverse losing precision near tile edges. The validator's per-class breakdown will narrow it down.

### 2. Run a real active-learning cycle

The ingestion path is fixture-verified. Production reality (annotation drift, edge cases, dismissed-label bookkeeping) only surfaces in actual cycles. Target: 3 cycles, expect 5–15% mAP gain per cycle.

Logged via `cycle_manager.py init` so each cycle has its own workspace.

### 3. Dashboard polish (after georef)

- Imagery preview thumbnails in marker popups (currently null)
- Marker clustering for >1000 detections
- Optional KML/GeoJSON layer toggles for training-site overlay
- Eventually: convert to Vite for proper build/typecheck. Defer until UI churn slows.

## Data acquisition strategy

Quality > quantity. Current curation policy:

**Tier 1 seed (in-AOI, immediate use).**
- Countries: UAE, Oman, Bahrain
- Accuracy: `exact` or `high` only
- Classes that are visible at Sentinel resolution: `stone_settlement`, `terraced_field`, `burial_cairn` (cluster-rich first), `falaj_channel` (corridor context)
- Avoid for now: `watchtower`, `rock_art_site` (too small / too ambiguous at S2 resolution)

**Phase 2 — authoritative enrichment.**
- UNESCO + Tentative List
- UAE / Oman / Bahrain heritage authorities
- OSM only as candidate-mining, never as gold labels

**Phase 3 — reviewed gold.**
A small manually-verified set is worth more than a large noisy one.

**Tiering.** `gold` (imagery-verified, review-complete), `silver` (strong source + plausible imagery), `bronze` (candidate, not for primary training).

**Artifacts to create when this work picks up:**
- `data/site_ingestion_manifest_template.csv`
- `data/tier1_seed_selection.csv`
- `data/source_registry.csv`
- `data/hard_negative_sampling_plan.csv`

## Deferred / nice-to-have

- 3D / CesiumJS terrain visualization
- Multi-user collaborative review
- Mobile field-verification app
- Historical-imagery time slider for change detection
- Distance/area measurement tools on the map

## Known weak points (the honest list)

1. **Inference geolocation precision is unverified.** Math is in place (`georef.py` + chip-metadata flow); empirical p95 error is unknown until the validator runs against real chips.
2. **Active-learning loop is fixture-tested only** — addressed by item 2 above.
3. **Annotation quality is the model-quality ceiling** — no shortcut; needs real cycles + careful gold curation.
