# CORONA Historical-Imagery Foundation (Sub-project 0)

**Date:** 2026-05-28
**Status:** Design review
**References:** Casana & Cothren 2013 (CORONA Atlas / orthorectification); Galiatsatos et al. 2008 (CORONA stereo/ortho, Near East); MDPI Remote Sensing 2022 14(21):5395 (georeferencing/mosaicking CORONA in semi-arid environments); MDPI Remote Sensing 2023 15(21):5116 (2OC automated KH-4B orientation); "AI-ming backwards: Vanishing archaeological landscapes in Mesopotamia" (CORONA + CNN, 2024-25)

## Context

This is the first of four sub-projects that bring historical satellite imagery into the Hajar Heritage Surveyor pipeline, inspired by the Palmyra GIS approach of layering historical aerial imagery against modern imagery. The full effort was scoped as **discovery + monitoring**, then decomposed:

- **Sub-project 0 (this doc):** Historical-imagery foundation — acquire + georeference CORONA into the existing chip format. *Prerequisite for everything below.*
- **Sub-project 1 (later):** Discovery pass — run inference on historical chips to find sites since destroyed/obscured.
- **Sub-project 2 (later, deferred):** Change-detection / monitoring — requires tighter (~5m) co-registration, out of scope here.
- **Sub-project 3 (later):** Historical↔modern time-slider in the review dashboard.

Decisions locked during brainstorming:
- **Accuracy bar:** loose, **p95 ≤ 25m**, discovery-first. Monitoring is deferred precisely because pixel-diffing needs tighter co-registration than this foundation delivers.
- **AOI:** a **RAK/Musandam proving ground** (bbox below), not the full Hajar AOI. Ground truth = the **26 RAK-emirate sites** in `uae_archaeological_sites_v2.json` (lat 25.1-25.7, lng 56.0-56.2). *Note:* RESEARCH_NOTES references a separate ~63-pin laceyrgb Google Earth survey of the RAK/Musandam foothills; if that KML is available it supplements the 26 in-repo sites as additional validation truth. Expansion follows once validated.

## Problem

The pipeline only sees modern imagery (Sentinel-2 2020-2025 + Sentinel-1 SAR). The UAE urbanized faster than almost anywhere on earth between 1960 and now, so an unknown number of archaeological sites visible in pre-development imagery are gone or buried on modern tiles. CORONA (1960-1972, ~2m panchromatic, declassified) captures that pre-development landscape, but it is **not** available through Google Earth Engine like Sentinel — it ships as downloaded NITF frames with severe cross-path **panoramic distortion** (oval warping, scale change across the film, oblique edges). Getting it into a form the existing pipeline can use is the entire challenge.

## Key enabling fact

`georef.py` is already **source-agnostic**. `load_chip_georef()` resolves a per-chip affine transform + CRS from chip metadata (or an accompanying GeoTIFF), and `pixel_bbox_to_geo()` maps pixel bboxes to geographic coordinates for **any** affine transform in **any** CRS (projected or geographic). Therefore:

> If CORONA chips are produced in the existing 512px format with a **real affine transform + CRS** in `chips_metadata.json`, the existing inference (`04_inference_pipeline.py`) and the review dashboard consume them with **zero code changes**.

The foundation's whole job reduces to: *turn CORONA NITF frames into transform-carrying 512px chips that look like Sentinel chips to the rest of the pipeline.*

**Hard requirement:** CORONA chips MUST carry a real transform. The `georef.py` fallback path hardcodes `resolution = 10` (Sentinel-2 GSD); at CORONA's ~2m GSD that fallback would be wrong by ~5x. Chips without a transform must be rejected, not silently fall back.

## Solution

A new `historical/` package, parallel to the GEE Stage 1, not a modification of it. Importable logic in modules with thin CLI wrappers, following the established `georef.py` / `review_ingest.py` pattern (digit-prefixed root scripts are not importable; `historical/` modules are).

### Step 1 — Acquire

`historical/corona_acquire.py`

- Query the USGS EarthExplorer **M2M API** for CORONA declassified scenes (dataset `corona2` / "Declassified Data - 1") intersecting the proving-ground bbox, optional mission/date filter.
- Download NITF frames to `data/historical/corona/raw/`.
- Write a `source_registry` row per frame: mission, entity/frame id, acquisition date, download date, license note.
- **Fallback:** documented manual EarthExplorer-UI download path, because CORONA ordering can require scan-on-demand for some older frames.
- Requires a USGS ERS account + M2M token (env var, documented in runbook).

### Step 2 — Georeference

`historical/corona_georef.py`

- Georeference each NITF using its bundled **RPC sensor model** via GDAL: `gdal.Warp(dst, src, rpc=True, dstSRS="EPSG:32640", resampleAlg="bilinear")` (UTM 40N).
- **RPC-only, no manual GCP collection in v1** — this is the source of the ~15-25m accuracy and the reason this is the "loose" tier.
- Output: one georeferenced GeoTIFF per frame in `data/historical/corona/geotiff/`, tagged in metadata with `era`, `source=corona`, `mission`, `frame_id`.
- Target CRS **UTM 40N (EPSG:32640)** so chip pixel sizes are in meters (cleaner than geographic for ~2m chips); `georef.py` already handles projected CRS via `pixel_size_meters()`.

### Step 3 — Chip

**Preferred: reuse the existing chipper.** Point `02_annotation_workflow.py slice --tiles data/historical/corona/geotiff --output data/historical/corona/chips` at the CORONA GeoTIFFs. Stage 2 already persists per-chip transforms (`02_annotation_workflow.py:298`), so this yields exactly the metadata `georef.py` needs, with no new chipping code.

**First task is an explicit compatibility check, not an assumption:** confirm `slice` handles **single-band panchromatic** input (CORONA is grayscale; the Sentinel path is multi-band) and honors `min_valid_pct` on CORONA nodata borders.

**Fallback:** `historical/corona_chip.py` — a thin chipper that writes 512px chips + `chips_metadata.json` entries with per-chip affine transform + CRS + `era`/`source` tags, used **only if** the compatibility check fails.

### Config additions

`config.yaml`:

```yaml
aoi:
  proving_ground:
    name: "RAK/Musandam foothills"
    # Extent of the 26 RAK-emirate sites in uae_archaeological_sites_v2.json,
    # plus ~3km (~0.03 deg) buffer. Extends north of aoi.primary (north=25.6).
    west: 56.0
    east: 56.3
    south: 25.1
    north: 25.7

historical:
  source: "corona"
  mission_filter: null          # null = all CORONA missions over AOI
  target_crs: "EPSG:32640"      # UTM 40N
  accuracy_target_m: 25
  require_rpc: true             # frames without RPC are flagged + skipped in v1
```

## Data flow

```
EarthExplorer M2M  →  NITF frames        (data/historical/corona/raw/)
                   →  RPC georef (GDAL)   (data/historical/corona/geotiff/, UTM 40N, tagged)
                   →  slice               (data/historical/corona/chips/ + chips_metadata.json w/ transforms)
                   →  [handoff to Sub-project 1: discovery inference]
```

## Validation / "done" gate

Two checks, testing different things:

1. **Absolute accuracy (primary, load-bearing gate).** Overlay several georeferenced CORONA frames on the modern basemap and/or the 26 RAK ground-truth sites; measure positional offset at known features. **Gate: p95 ≤ 25m.** This is the real test — does a 1968 feature land where it actually is. Partly manual/visual in v1.
2. **Self-consistency (secondary).** Reuse `validate-georeferencing.py --chips data/historical/corona/chips` for transform round-trip error, transform coverage (should be ~100%), and no-crashes. *Caveat:* this validator's known-site round-trip mostly proves transform invertibility, not world-alignment, so it cannot replace check 1 — it guards against missing/broken transforms and metadata-flow regressions.

## Error handling & edge cases

- **EE auth failure / no scenes over AOI** → fail loud with a clear message + manual-download instructions. No silent empty runs.
- **NITF without RPC** (older KH-4 / KH-4A scans) → flag frame as "needs manual GCP georef" in the source registry and **skip** (the RPC-only path is v1 scope; GCP-tight georef is a later sub-project).
- **Single-band vs multi-band slice** → covered by the explicit compatibility-check task; dedicated chipper is the fallback.
- **Panoramic edge distortion** → rely on `min_valid_pct`; optionally crop frames to the near-nadir central region where distortion is lowest before chipping.
- **Frame partially covering AOI** → normal; chips below `min_valid_pct` are dropped by the chipper.

## Testing

- **Synthetic GeoTIFF fixture** (small, single-band, known transform) to test the chip → `chips_metadata.json` → `georef.py` round-trip with **no network and no GPU** — mirrors the no-external-deps philosophy of the existing 42 `review_ingest` tests.
- **Metadata-writing contract test** on the chipper output (transform present, CRS present, `era`/`source` tags present, 512px).
- **Transform-rejection test:** a chip lacking a transform is rejected, not silently passed to the `resolution=10` fallback.
- Existing CI (`py_compile` everything + `pytest tests/`) covers the new `historical/` modules at no extra config.

## Explicitly out of scope (each a later spec)

- GCP-refined tight (~5m) georeferencing.
- HEXAGON/KH-9 and RAF/NCAP aerial sources.
- The discovery inference pass (Sub-project 1) — including any model retraining/adaptation for single-band grayscale CORONA (the current YOLO is trained on multi-band Sentinel composites; whether it transfers to panchromatic is a Sub-project 1 question).
- Change-detection / monitoring (Sub-project 2).
- The historical↔modern time-slider dashboard (Sub-project 3).
- Expansion beyond the RAK/Musandam proving ground.
