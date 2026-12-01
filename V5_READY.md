# RF Probability Surface — v5 Ready

Generated: 2026-05-28

## v4 vs v5 OOB Accuracy

| Model | OOB accuracy | Training samples |
|-------|-------------|------------------|
| v4    | not recoverable* | — |
| v5    | **88.0%** (OOB error 0.120) | **1075** |

\*The v4 OOB accuracy was not separately archived — `data/rf_surface/rf_model_stats.json`
was overwritten in place by the v5 build (no per-version stats snapshot, file not under
git). Only the v4 render overlay (`rf_probability_overlay_v4.*`, render metadata only)
survives, which does not carry model metrics. For reference, the prior reviewed candidate
notes reference a "v3 RF (662-sample)" model; v5 trains on 1075 samples.

## v5 Top 10 Feature Importances

| Rank | Feature          | Importance |
|------|------------------|-----------|
| 1    | elevation        | 136.8 |
| 2    | iron_index       | 132.3 |
| 3    | ndvi_winter      | 104.1 |
| 4    | emit_carbonate   | 103.9 |
| 5    | bare_soil_index  | 103.4 |
| 6    | sar_vv           | 103.2 |
| 7    | soil_brightness  | 101.6 |
| 8    | ndvi_variance    |  99.7 |
| 9    | emit_iron_oxide  |  98.8 |
| 10   | ndvi_summer      |  98.3 |

## Fresh Candidates

- **150** candidates mined from the v5 surface → `web/public/candidates_mountain_v5.json`
- IDs `RF5-0001` … `RF5-0150`
- Filters: P >= 0.40, slope < 40 degrees, > 300 m from all 423 reviewed coordinates
- Probability range of mined seeds: 0.707 .. 0.905
- Each candidate carries its nearest training site (name, category, distance)

## What Changed (3 lines)

1. v5 retrains the Random Forest on 1075 samples (up from the 662-sample v3 lineage),
   incorporating the cycle-002 reviewed detections, reaching 88.0% OOB accuracy.
2. Surface mean probability is 0.125 with 4.6% of pixels at P >= 0.4; elevation and
   iron_index dominate feature importance, with NDVI/spectral indices close behind.
3. 150 net-new mountain candidates were generated, all excluded by >300 m from prior
   reviews and slope-filtered, ready for the next review round.
