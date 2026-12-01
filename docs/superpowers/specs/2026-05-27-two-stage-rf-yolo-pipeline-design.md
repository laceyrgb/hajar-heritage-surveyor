# Two-Stage RF-YOLO Archaeological Detection Pipeline

**Date:** 2026-05-27
**Status:** Design review
**References:** Berganzo-Besga et al. 2021, Orengo et al. 2020, Casini et al. 2023, Buławka et al. 2024

## Problem

The current pipeline runs a ResNet18 binary classifier across all 512 satellite patches and applies a post-hoc terrain filter with hardcoded thresholds. Cycle-002 results: 88% false positive rate (45/51 dismissed as natural geology). The terrain filter catches cliff faces and wadis but leaks 12 false positives on habitable-but-not-archaeological terrain. The classifier cannot distinguish archaeology from natural geology on moderate slopes because it only sees RGB pixels.

## Solution

Replace the single-stage classifier + post-hoc filter with a two-stage search-space restriction architecture, following the published method from Berganzo-Besga et al. 2021 (10,527 tumuli detected over 30,000 km²) and Orengo et al. 2020 (PNAS, mound detection in Cholistan).

### Stage 1: Random Forest probability surface (Google Earth Engine)

A per-pixel Random Forest classifier runs in GEE over 18 environmental covariates. For each 10m pixel in the AOI, it outputs P(archaeology) — a probability between 0 and 1. This replaces both the binary classifier and the terrain filter.

**Training labels:**
- Positive: 376 training sites from `training_sites_database.py`, buffered to ~50m radius
- Negative: 45 dismissed candidates from cycle-002 review + ~3700 stratified random sample across AOI
- Ratio: ~1:10 positive:negative, stratified by terrain zone

**Covariate stack (all computed in GEE):**

| # | Covariate | Source | Archaeological signal |
|---|-----------|--------|----------------------|
| 1-4 | B2, B3, B4, B8 seasonal medians | Sentinel-2 | Spectral signature of disturbed/built terrain |
| 5-6 | NDVI summer, NDVI winter | Sentinel-2 | Seasonal vegetation = agriculture indicator |
| 7 | NDVI temporal variance | Sentinel-2 | Persistent features vs seasonal noise |
| 8 | Soil brightness (B11/SWIR) | Sentinel-2 | Stone/rubble vs natural soil |
| 9 | Elevation | SRTM 30m | Settlement altitude preferences |
| 10 | Slope | SRTM derived | Habitability constraint (learned, not hardcoded) |
| 11 | Aspect | SRTM derived | South-facing preference for terraces |
| 12 | TRI | SRTM derived | Ruggedness |
| 13 | TWI (topographic wetness index) | SRTM derived | Water availability for agriculture |
| 14 | Flow accumulation | MERIT Hydro | Wadi proximity (distance learned, not thresholded) |
| 15 | Distance to nearest drainage | MERIT Hydro + proximity | Settlement pattern: near but not in wadis |
| 16-17 | VV, VH backscatter median | Sentinel-1 SAR | Subsurface/structural roughness |
| 18 | VV/VH ratio | Sentinel-1 | Material discrimination |

**RF configuration:**
- `ee.Classifier.smileRandomForest(500)` — 500 trees
- 5-fold spatial cross-validation (geographic block splits, not random, to avoid spatial autocorrelation)
- Metrics: OOB accuracy, per-class precision/recall, AUC-ROC, feature importance ranking
- Threshold tuning: sweep P from 0.1-0.9, select via precision-recall knee

**Output:** `probability_surface.tif` (continuous 0-1) + `candidate_mask.tif` (binary at chosen threshold). Expected: 5-15% of AOI survives as candidate area.

### Stage 2: YOLO detector on candidate tiles only

Candidate mask pixels are grouped into tiles. YOLOv8 runs only on these tiles for category-level detection:
- 0: stone_settlement
- 1: terraced_field
- 2: falaj_channel
- 3: burial_cairn
- 4: watchtower

Stage 2 inherits the current YOLO training pipeline but processes ~5-15% of the AOI instead of 100%.

### Dashboard review + active learning

The review dashboard remains the human-in-the-loop interface. After each review cycle:
- Confirmed detections → new RF positive labels + YOLO training positives
- Dismissed detections → new RF negative labels + hard negatives for YOLO
- Flagged detections → survey queue (not used for retraining until field-verified)

The RF is retrained with expanded labels, producing an improved probability surface for the next cycle. This is the Casini et al. 2023 human-AI collaboration loop.

## File structure

```
data/rf_surface/
  probability_surface.tif       # Full AOI, P(archaeology) per pixel
  candidate_mask.tif            # Binary mask at chosen threshold
  candidate_tiles/              # Extracted tiles for Stage 2
  rf_model_stats.json           # OOB accuracy, feature importance, confusion matrix
  covariates/                   # Cached covariate layers
```

## New scripts

| Script | Purpose |
|--------|---------|
| `scripts/rf_probability_surface.py` | Build covariate stack in GEE, train RF, export probability surface |
| `scripts/extract_candidate_tiles.py` | Cut candidate mask into tiles for YOLO |

## Modified scripts

| Script | Change |
|--------|--------|
| `classify_patches.py` | Input changes from raw tiles to candidate tiles |
| `04_inference_pipeline.py` | Remove hardcoded terrain filter, accept candidate tiles |
| `review_ingest.py` | Export confirmed/dismissed to GEE-compatible format for RF retraining |
| `hajar.py` | New verbs: `rf-surface`, `extract-candidates` |

## Archived components

| Component | Reason |
|-----------|--------|
| `scripts/terrain_filter.py` | RF covariates learn terrain suitability from data |
| `scripts/train_binary_classifier.py` | RF probability surface replaces binary classification |
| `data/terrain/*.tif` | Kept as RF covariates, no longer used as standalone filter |

## Validation plan

**Immediate (Phase 1):**
- Does the RF probability surface assign high P to the 3 confirmed sites from cycle-002?
- Does it assign low P to the 45 dismissed sites?
- What % of AOI survives at the chosen threshold?
- Feature importance: which covariates matter most? (expect slope, NDVI variance, soil brightness)

**After pipeline integration (Phase 2):**
- Run full Stage 1 → Stage 2 on cycle-002 imagery
- Compare FP rate against current pipeline (target: <40% vs current 88%)
- Compare recall (target: keep all 6 confirmed+flagged sites)

**Active learning validation (Phase 3):**
- After 2 review cycles, does RF retraining improve the probability surface?
- Does the candidate area shrink while maintaining recall?

## Implementation phases

**Phase 1 — RF probability surface (core, highest value)**
New `scripts/rf_probability_surface.py`. Build covariate stack, train RF, export and validate probability surface against cycle-002 reviewed data. This alone proves whether the approach works.

**Phase 2 — Candidate extraction + pipeline integration**
New `scripts/extract_candidate_tiles.py`. Modify existing scripts to accept candidate tiles. Update `hajar.py` operator interface.

**Phase 3 — Active learning feedback loop**
Extend `review_ingest.py` to export GEE-compatible labels. RF retrain script. Dashboard heatmap layer showing RF probability.

**Phase 4 — Foundation model backbone (optional)**
Swap ImageNet ResNet18 for Prithvi-EO-2.0 geospatial foundation model in Stage 2. Requires `terratorch` library. Lower priority — get two-stage architecture right first.

## Expected outcomes

| Metric | Current | Expected |
|--------|---------|----------|
| FP rate (pre-review) | 88% | 20-40% |
| Candidate area | 100% of AOI | 5-15% of AOI |
| Review burden | 51 candidates | ~10-20 candidates |
| Recall (confirmed+flagged) | 100% (post-terrain-filter) | >90% (RF learned) |
| Environmental covariates | 4 (hardcoded thresholds) | 18 (learned weights) |
| Compute for Stage 2 | Full AOI scan | 5-15% of AOI |
