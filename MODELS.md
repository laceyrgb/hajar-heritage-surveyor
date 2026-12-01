# Model Registry

> Generated from `models.json` — do not edit by hand; run `python model_registry.py render`.
> One section per model **family** (a distinct lineage). Forks note their `forked_from` origin.

## rf-surface
*Role:* landscape prospection prior (30-60m); default dashboard heatmap

| Version | Type | Key metrics | Status |
|---|---|---|---|
| 5 | Random Forest (per-pixel P(site)) | oob_accuracy=0.88, oob_error=0.12 | superseded |
| 6 | Random Forest (per-pixel P(site)) | oob_accuracy=0.886, oob_error=0.1135 | superseded |
| 7 | Gradient Boosting + isotonic calibration | roc_auc=0.835, pr_auc=0.741, brier=0.162 | active |

### rf-surface v5 — RF probability surface v5
- **Training data:** rak_survey, 1075 points
- **Features:** Sentinel-2 bands, NDVI, BSI, SRTM elevation/slope/aspect
- **Strengths:** large training set (1075 pts); first stable surface
- **Weaknesses:** uncalibrated; no spatial-CV; EMIT bands hurt spatial-CV
- **Tradeoffs:** more data than v6 but noisier labels; superseded by v6/v7
- **Artifacts:** data/rf_surface/v5_backup/
- **Recorded:** 2026-05

### rf-surface v6 — RF probability surface v6
- **Training data:** rak_survey_ext, 458 points (cleaned)
- **Features:** Sentinel-2 bands, NDVI, BSI, SRTM elevation/slope/aspect
- **Strengths:** cleaner labels than v5; slightly higher OOB
- **Weaknesses:** fewer points; still uncalibrated
- **Tradeoffs:** quality-over-quantity labels vs v5; superseded by v7 calibration
- **Artifacts:** data/rf_surface/v6_backup/
- **Recorded:** 2026-05

### rf-surface v7 — RF surface v7 (calibrated GB, no new data)
- **Training data:** cycle-003 table, 458 points (same as v6)
- **Features:** Sentinel-2 bands, NDVI, BSI, SRTM terrain, EMIT bands DROPPED
- **Strengths:** best ROC/PR of the line (+0.064 ROC vs original); calibrated (Brier halved); spatial declustering; expert up-weight x1.5; no new data needed
- **Weaknesses:** landscape-scale only — blind to individual buildings; 458-point ceiling
- **Tradeoffs:** calibration + feature hygiene over raw accuracy; current best RF
- **Artifacts:** data/rf_surface/probability_surface_v7.tif, data/rf_surface/candidate_mask_v7.tif, V7_READY.md
- **Recorded:** 2026-05

## yolo-detect
*Role:* supervised structure detection from chips

| Version | Type | Key metrics | Status |
|---|---|---|---|
| 1-3 | YOLOv8 object detector on S2/basemap chips | best_mAP50=0.125, best_run=v1_balanced, most_runs_mAP50=~0.00 | abandoned |

### yolo-detect v1-3 — YOLOv8 chip detector (v1/v2/v3, balanced, highres)
- **Training data:** bootstrapped labels from sites DB (weak)
- **Features:** 512px image chips
- **Strengths:** end-to-end if labels existed
- **Weaknesses:** never learned (mAP50 ~0 on most runs, best 0.125); no real labels — bootstrapped weak supervision; S2 resolution too coarse for 5-6m houses
- **Tradeoffs:** DEAD END at current label volume — documents that supervised detection needs real labels first
- **Artifacts:** runs/detect/, runs/detect/runs/detect/*/results.csv
- **Recorded:** 2026-05

## tile-classifier
*Role:* classify tiles as site / non-site

| Version | Type | Key metrics | Status |
|---|---|---|---|
| 2-3 | CNN tile classifier | — | unverified |

### tile-classifier v2-3 — Tile classifier (v2, v3 seasonal)
- **Training data:** not recorded in repo
- **Features:** image tiles
- **Strengths:** v3 adds seasonal channel
- **Weaknesses:** metrics not recorded — provenance gap; weights only, no eval card
- **Tradeoffs:** needs an eval pass to be trustworthy; recorded here so it is not forgotten
- **Artifacts:** runs/classifier_v2/best.pt, runs/classifier_v3_seasonal/best.pt
- **Recorded:** 2026-05

## house-detector
*Role:* high-res (z20) rectangular-foundation detection

| Version | Type | Key metrics | Status |
|---|---|---|---|
| closed-contour | classical CV (edge -> contour -> minAreaRect -> metric filter) | synthetic=7/7 pass, real_imagery=0 detections | superseded-by-segment |
| segment | classical CV (Hough segments -> merge -> rectangle assembly + circle veto) | synthetic=16/16 pass, uae_desert_FP=~0, uae_candidates_fired=19/150, musandam_mountain=19892 dets / ~3180 per km2 (catastrophic over-fire) | needs-gating |

### house-detector vclosed-contour — Geometric house detector — closed-contour
- **Training data:** none (rule-based)
- **Features:** z20 RGB tiles
- **Strengths:** interpretable; no labels; clean on crisp synthetic rectangles
- **Weaknesses:** 0 detections on real broken/eroded walls — Canny fragments never close into a contour
- **Tradeoffs:** INSUFFICIENT on real imagery; kept as fast path for crisp foundations only
- **Artifacts:** house_detect.py:detect_rectangles
- **Recorded:** 2026-05-30

### house-detector vsegment — Geometric house detector — segment assembly (LSD/Hough)
- **Training data:** none (rule-based)
- **Features:** z20 RGB tiles
- **Strengths:** recovers broken/eroded walls closed-contour misses; ~0 FP on flat desert; interpretable, no labels; ~0.4s/window
- **Weaknesses:** CATASTROPHIC over-fire on high-texture mountain terrain (rock ledges + terrace risers satisfy the geometry); geometry alone cannot separate foundation from natural linework; no precision on rugged terrain without a context prior
- **Tradeoffs:** needs the water-prior gate to be usable on mountain terrain; geometry has hit its ceiling there
- **Artifacts:** house_detect.py:detect_rectangles_segments, tests/test_house_detect.py
- **Recorded:** 2026-06-01

## fusion
*Forked from:* integrating layer over house-detector + water-prior + rf-surface (combines their outputs; not a continuation of any single line)
*Role:* combine typed detector geometry + priors into one provenance-tracked, confidence-ranked candidate set

| Version | Type | Key metrics | Status |
|---|---|---|---|
| 0.1 | rule-based fusion of typed detections + prior layers | fused_auc=0.704, best_single_member_auc=0.775, beats_best_member=False | machinery-validated; not-yet-additive-on-this-terrain |

### fusion v0.1 — Multi-model fusion (cascade + provenance)
- **Training data:** none (heuristic weights); validated vs 74 known sites + scree FPs
- **Features:** geometry_score, geom_type, terrain_suit gate, drainage agreement, rf_psite agreement
- **Strengths:** machinery sound: provenance, terrain gating, agreement bonus, ranking all work (7/7 tests); candidates record WHICH models concurred; built to accept future tomb/terrace/falaj detectors
- **Weaknesses:** does NOT yet beat its best single member (0.704 vs terrain_suit 0.775); REPRODUCED THE ENSEMBLE TRAP: including anti-productive drainage as a positive corroborator dragged AUC down; geometry dimension is constant/saturated (house-detector score has no useful gradient), so fusion has no independent 2nd signal to combine; heuristic uncalibrated weights
- **Tradeoffs:** fusion cannot add information its members lack; it earns its place only once members are individually productive AND independent. The recurring blocker remains a discriminative confirmation signal (labels). Machinery kept for when better members exist.
- **Artifacts:** fusion.py, tests/test_fusion.py, docs/superpowers/specs/2026-06-01-multimodel-fusion-design.md
- **Recorded:** 2026-06-01

## water-prior
*Forked from:* rf-surface (reuses SRTM/terrain inputs but predicts village-likelihood and GATES the house detector, rather than continuing the RF site-probability v-series)
*Role:* standalone ~20-30m prior that gates the geometric house detector (suppresses bare-scree false positives)

| Version | Type | Key metrics | Status |
|---|---|---|---|
| 0.1 | rule-based composite (DEM hydrology + terrain) | gate_scree_removed=0.7, gate_site_kept=0.89, gated_density_per_km2=3183->948, terrain_suit_auc=0.775, slope_auc=0.741, twi_auc=0.674, drainage_auc=0.417 | phase-1-done; phase-2-spectral-rejected-for-high-interior |

### water-prior v0.1 — Village-likelihood prior — DEM backbone (Phase 1)
- **Training data:** unsupervised layers; validated vs 74 known settlements + 19892 scree FPs (Musandam DEM)
- **Features:** drainage_distance, twi, terrain_suitability, slope, elevation
- **Strengths:** offline (no GEE/VPN) — runs on cached SRTM; gating today's sweep removes 70% of detections (incl. ALL of the worst scree cluster) while keeping 89% of known sites; interpretable; ablation-validated; 9/9 synthetic-DEM tests
- **Weaknesses:** coarse (~30m): village-scale zones, not individual houses; gated density still 948/km2 — survivors are gentle BARE ground terrain-shape can't reject; drainage-proximity NOT productive at 30m (AUC 0.417) — flags erosion gullies; elevation AUC 0.974 partly a sampling-geography artifact; ground truth is UAE-side (transfer to Oman unproven)
- **Tradeoffs:** DEM-only first cut. Phase 2 spectral TESTED and REJECTED here: dry-season NDVI AUC=0.559 (~random), moisture indices <0.5; known sites (dry stone RUINS) have same NDVI as scree (0.059 vs 0.058). High Jebal Harim interior is spectrally barren (no oasis cultivation at elevation). Greenness/moisture prior does NOT help in abandoned high-interior terrain; may still help for active LOWER wadi-mouth villages (untested).
- **Artifacts:** water_prior.py, tests/test_water_prior.py, docs/superpowers/specs/2026-06-01-village-likelihood-water-prior-design.md
- **Recorded:** 2026-06-01
