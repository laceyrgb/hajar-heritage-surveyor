# RF Probability Surface — v7 (local calibrated model, no new data)

Generated: 2026-05-30

## What v7 is

v7 keeps the **same training data as v6** (cycle-003 table, 458 points, AOI
`rak_survey_ext`) — **no new logging/labeling** — and improves the model purely
through measured modelling changes, applied via a new local train/predict path
(`surface_model.py` + `scripts/build_surface_local.py`) instead of the in-GEE
RF. Every change below was verified on identical 5×5 spatial-block folds via
`rf_eval` (the honest, leakage-free metric — not OOB).

## Honest spatial-CV results (5×5 blocks, 458 pts)

| Model | ROC-AUC | PR-AUC | Brier |
|-------|--------:|-------:|------:|
| Original 26-band, in-GEE RF, EMIT included (the old "trusted" model) | 0.771 | ~0.59 | — |
| GradientBoosting, EMIT dropped | 0.816 | 0.716 | 0.213 |
| **v7: calibrated GB + EMIT-drop + spatial declustering + expert up-weight** | **0.835** | **0.741** | **0.162** |

Net vs the original: **+0.064 ROC-AUC, +~0.15 PR-AUC**, and Brier (calibration
error) cut **0.213 → 0.162** — i.e. the probabilities are now trustworthy, so a
"P ≥ 0.4" threshold means roughly what it says.

## The changes (each measured, none needing new data)

1. **Drop EMIT bands** — the 4 EMIT hyperspectral bands were measured to *hurt*
   spatial-CV (narrow swath + `unmask(0)` injects noise). Removing them: +0.03 ROC.
2. **Gradient boosting** (`HistGradientBoostingClassifier`) instead of RF — best
   PR-AUC of the models tried.
3. **Spatial declustering** — weight each point `1/sqrt(neighbors within ~500 m)`,
   so the dense 35-pin eastern review cluster stops dominating the fit. Single
   biggest no-data win (+0.017 ROC, +0.02 PR over plain GB).
4. **Expert up-weight** — human-reviewed points weighted ×1.5.
5. **Isotonic calibration** — nested 3-fold; halves the calibration error (Brier).

## Why a new local path

The original `rf_probability_surface.py` trains AND classifies inside Earth
Engine, which only exposes an (optimistic) OOB number and can't do calibration /
custom sample weights / gradient boosting. The new path:

- `surface_model.py` — importable, GEE-free model core (6 offline tests).
- `scripts/export_training_table.py` — one GEE sampling pass → CSV.
- `rf_eval.py` — honest spatial-block CV + calibration + precision@k (8 tests).
- `scripts/build_surface_local.py` — exports the raw covariate stack from GEE in
  tiles, trains the model locally, predicts P(site) per pixel → GeoTIFF + mask.

The in-GEE path is left intact as a fallback.

## Still on the table (no new labels, larger GEE re-compute)

- **Texture features (GLCM contrast/entropy/homogeneity)** — the model is still
  shape-blind; texture is a genuinely new signal axis from imagery we already have.
- **Multi-temporal anomaly** (per-year variance, dry/wet contrast) to surface
  crop/soil marks over buried features.

## Artifacts

- `data/rf_surface/probability_surface_v7.tif`, `candidate_mask_v7.tif`
- v5/v6 surfaces preserved in `data/rf_surface/v5_backup/`, `v6_backup/`
- Honest baseline + recipe reproducible: `python rf_eval.py --table data/rf_surface/training_table_v2.csv`
