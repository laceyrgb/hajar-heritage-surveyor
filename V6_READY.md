# RF Probability Surface — v6 (cycle-003)

Generated: 2026-05-29

## What changed from v5

v6 retrains the Random Forest probability surface on the **cycle-003 expert review batch**
and **extends the survey AOI east** to cover a new cluster of analyst-added sites on the
eastern Musandam / Dibba coast (lng 56.4–56.5) that fell outside the v5 box.

- **AOI:** `rak_survey_ext` (W56.0 / S25.8 / E56.5 / N26.2) — unions the original
  `rak_survey` mountain area with the new eastern cluster. New preset in
  `scripts/rf_probability_surface.py`.
- **New training signal (cycle-003):** 41 reviewed positives (38 confirmed + 3 flagged,
  almost all analyst-added expert sites) + 5 reviewed negatives (dismissed). Source:
  `ops/cycles/cycle-003/review/reviewed_detections.json`.

## v5 vs v6

| Model | OOB accuracy | Training samples | AOI |
|-------|-------------|------------------|-----|
| v5    | 88.0% | 1075 | rak_survey |
| v6    | **88.6%** (OOB err 0.1135) | **458** | rak_survey_ext |

26-band covariate stack (EMIT: 28 scenes, 12 wavelength bands).

## v6 top feature importances

| Rank | Feature | Importance |
|------|---------|-----------|
| 1 | iron_index | 58.6 |
| 2 | slope | 52.5 |
| 3 | aspect | 49.4 |
| 4 | elevation | 49.4 |
| 5 | ndvi_winter | 44.2 |
| 6 | clay_ratio | 43.0 |
| 7 | ndvi_variance | 42.8 |
| 8 | emit_carbonate | 42.4 |

Slope/aspect rose vs v5 (v5 led with elevation) — consistent with the new coastal-terrace
terrain in the eastern cluster.

## Validation against cycle-003 reviews (v6 surface)

All 41 reviewed positives are now in-bounds (were P=−1 / out-of-AOI on v5). Threshold sweep:

| Thresh | Recall (positives kept) | FP (dismissed leaked) | Precision |
|--------|------|------|------|
| 0.2 | 87.8% (36/41) | 2/5 | 94.7% |
| 0.3 | 61.0% (25/41) | 1/5 | 96.2% |
| 0.4 | 41.5% (17/41) | 0/5 | 100% |

Candidate area (P ≥ 0.3): **24.4% of AOI** (v5 was 10.8% over the smaller box) — the
extended coastal area + the dense expert cluster raise probabilities, so mining should use
a higher P floor + spacing to keep the next review batch manageable.

## ⚠️ Accumulation caveat (read before the next cycle)

`rf_probability_surface.py build` takes a **single** `--reviewed` file, so v6 learned
cycle-003 only. **cycle-002's 45 hard negatives (that went into v5) are NOT in v6.**
Hard negatives drive precision, so the active-learning loop is not yet cumulative.

**Fix options (recommended before relying on v6 for mining):**
1. Merge all cycle reviewed files into one cumulative `--reviewed` and retrain, OR
2. Persist confirmed reviewed points into `training_sites_database.py` so positives become
   permanent DB sites (matches the tiered-dataset plan), and keep a cumulative negatives file.

## Artifacts

- `data/rf_surface/{probability_surface,candidate_mask}.tif` + `rf_model_stats.json` (v6, gitignored)
- `data/rf_surface/v5_backup/`, `data/rf_surface/v6_backup/` — preserved snapshots
- Next step: mine v6 candidates (`scripts/mine_candidates_v5.py`, point at the v6 surface)
  for the cycle-004 review batch.
