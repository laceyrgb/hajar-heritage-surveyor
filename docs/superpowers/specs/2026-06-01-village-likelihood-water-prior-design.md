# Village-Likelihood Water Prior — Design

**Date:** 2026-06-01
**Status:** Approved — building Phase 1 (offline DEM backbone)
**Author:** laceyrgb (ORCID 0009-0008-8018-5645)

## Motivation

The geometric house detector (`house_detect.detect_rectangles_segments`)
**over-fires catastrophically on high-texture mountain terrain**: a contiguous
z20 sweep of a 2.5 km Musandam-interior block produced **19,892 detections
(~3,180/km²)**, and visual review showed the highest-scoring boxes sitting on
**bare scree with no structures at all**. Geometry alone cannot separate a stone
foundation from natural rock ledges and agricultural terrace risers at this
scale (recorded finding, 2026-06-01).

Archaeological prior: in the hyper-arid Hajar, settlement location is governed by
water access — falaj-fed cultivation, wadi proximity, terrain that collects or
permits tapping water. **Every false positive in the sweep was on dry,
zero-vegetation scree.** A water/moisture-driven *village-likelihood prior* is
therefore the missing context layer: it narrows **where** the box detector
should run and suppresses the bare-rock noise.

## Scope & role

A **standalone** per-pixel **P(village) surface** (~20–30 m landscape scale) that
**gates** the geometric sweep — independent of, and complementary to, the
existing RF site-probability model. It does NOT go inside the z20 box detector
(high-res Google/Esri tiles are RGB-only — no NIR/SWIR — so moisture indices are
physically uncomputable there). Resolution is honest: the prior localizes
**village-scale zones (hundreds of m)**, never an individual house.

## Signals (all four; ablation decides which earn their place)

1. **NDVI greenness** — Sentinel-2 (B8,B4), as a **dry-season / multi-year
   median composite**. Load-bearing choice: ephemeral desert plants flash green
   only after rain, but irrigated date-palm cultivation stays green year-round,
   so a dry-season median isolates persistent (falaj-fed = village) green and
   rejects rain noise. Bare scree ≈ 0.
2. **Moisture** — NDWI `(G−NIR)/(G+NIR)`, MNDWI `(G−SWIR1)/(G+SWIR1)`,
   NDMI `(NIR−SWIR1)/(NIR+SWIR1)` from S2 B3/B8/B11. Catches damp wadi beds,
   cisterns, falaj channels where vegetation is sparse.
3. **Drainage proximity** — SRTM → pit-fill → D8 flow-accumulation → threshold
   wadi network → distance-to-drainage transform. Seasonless, cloud-proof,
   pure geometry. The robust backbone that holds in dry years.
4. **Terrain suitability** — existing settlement mask (elevation 200–1400 m,
   slope < 35°, off-peak) + Topographic Wetness Index
   `TWI = ln(accumulation / tan(slope))`.

## Architecture (importable core + thin CLIs — matches house_detect / surface_model)

- **`water_prior.py`** — pure numpy, offline, unit-testable. Index math
  (`ndvi`, `ndwi`, `mndwi`, `ndmi`), `fill_pits(dem)`, `flow_accumulation(dem)`,
  `drainage_distance(dem, thresh)`, `twi(dem, slope)`, `terrain_suitability(...)`,
  `sample_layers(points, stack, transform)`. numpy in / numpy out, no I/O,
  no network.
- **`scripts/build_water_layers.py`** — thin CLI: reads the cached DEM
  (`data/terrain/elevation.tif`) and/or pulls dry-season S2 via GEE, writes each
  signal raster to `data/water_prior/<layer>.tif` on a common grid.
- **`scripts/fit_village_prior.py`** — samples layers at ground-truth points,
  runs ablation, fits the model, writes the P(village) surface + ablation report.

### Data flow

```
SRTM DEM ─┐
          ├─► signal rasters (common ~20-30m grid)
S2 bands ─┘
                       │ sample at points
 known sites (+) ──────┤  +: training_sites_database settlement sites
 scree FPs (−) ────────┘  −: random background + 2026-06-01 sweep FP coords
                       │
              ablation + fit (spatial-CV)  ◄── "which signals are productive?"
                       │
              P(village) raster + dashboard overlay
                       │
 geometric sweep ──────► keep detection iff P(village) > τ at its centroid
                       │
              Musandam block re-run: FP collapse, known sites retained
```

## Ablation engine (the "which combinations are productive" answer)

- **Positives:** known settlement-category sites from `training_sites_database`,
  confidence-tiered (exact/high first), within imagery coverage.
- **Negatives:** random background points in the AOI **plus the documented
  bare-scree false-positive coordinates from the 2026-06-01 sweep** (hard
  negatives — the exact failure we are correcting).
- Sample every layer at each point → feature table.
- Fit a small interpretable model (logistic regression and/or RF) under
  **spatial cross-validation** (matches the project's existing spatial-CV norm;
  avoids spatial leakage).
- **Leave-one-signal-family-out** → ΔAUC per family = its productivity; also
  report single-signal AUCs and the full-combo AUC. The shipped model uses only
  the signals that earn their place.

## Validation / done gate

1. **Quantitative:** known settlements rank in the top decile of the surface;
   the 2026-06-01 scree FP coords land in the bottom; ablation AUC table
   reported.
2. **Integration payoff:** re-run the 2026-06-01 Musandam block gated by the
   prior; report the 19,892 → N collapse with known-site retention.
3. **Offline TDD tests:** index formulas on synthetic arrays; `drainage_distance`
   / `twi` / `flow_accumulation` on a synthetic DEM (a known ridge+valley);
   `sample_layers` round-trip; gating logic. All network-free, matching project
   test philosophy.

## Honest caveats (load-bearing)

- **Resolution:** ~20–30 m → village-scale zones, not individual houses. Correct
  altitude for gating, wrong altitude for pinpointing a structure.
- **Ground-truth transfer:** known villages are UAE-side. The prior is
  *validated* on UAE sites and *transferred* to Omani Musandam — the falsifiable
  "shared landscape" premise. Tier-S Musandam points (later) confirm or refute
  the transfer.
- **GEE dependency:** spectral layers need GEE + VPN (both available). The DEM
  backbone needs neither — the cached `elevation.tif` covers the swept block.

## Phasing

1. **DEM-only backbone (offline, NOW):** drainage proximity + terrain
   suitability + TWI from the cached SRTM. Can gate the detector as a first cut
   on its own. Immediate "try it out" on the swept block.
2. **Spectral (GEE + VPN):** dry-season NDVI + moisture indices.
3. **Ablation + fit:** the productivity test over all available signals.
4. **Surface export + gate + Musandam re-run:** the measurable payoff.

## Explicitly out of scope (later)

- Per-house attribution from the prior (wrong resolution).
- Replacing the RF site model (this is complementary, standalone).
- A learned CNN detector (separate track; this prior would feed its sampling).
