# EOS (EOSDA) Imagery Integration — Design

**Date:** 2026-06-20
**Status:** Draft for review
**Author:** Casey + Claude

## Context

The surveyor already archives slippy-map XYZ tiles from public providers
(`scripts/archive_tiles.py` → `data/tile_archive/{provider}/{z}/{x}/{y}.jpg`),
serves them locally (`scripts/serve_tiles.py`, :8765), consumes them as dashboard
basemaps (`web/`), and turns them into training chips / georeferenced rasters
(`scripts/tiles_to_training_chips.py`, `georef.py`).

We want to add **EOSDA API Connect** as a new imagery source to get a *fresh,
current-date, multispectral* view of the Hajar landscape — true-color plus
analytical band combinations — collected within the free trial quota, hosted
**locally**, and stitched into a georeferenced mosaic the surveyor can ingest.

### EOS API facts (verified 2026-06-20)

- **Search API:** `POST https://api-connect.eos.com/api/lms/search/v2/<dataset_id>`
  with body `{date:{from,to}, cloudCoverage:{from,to}, shape:<Polygon>, sort, fields, limit, page}`
  → returns scenes with `view_id`, `date`, `cloudCoverage`.
- **Render (tile) API:** `GET https://api-connect.eos.com/api/render/<view_id>/<bands>/<z>/<x>/<y>?api_key=<key>`
  → 256×256 raster tile, OSM/slippy-map XYZ convention. Drops straight into the
  existing `data/tile_archive` layout.
- **Auth:** `api_key` query param (Render) / header or param (Search).
- **Resolution reality:** free tier = Sentinel-2 (~10 m) and Landsat (~30 m).
  EOS *also* has a credit-metered High-Resolution catalog (sub-meter) — **out of
  scope** here. EOS does **not** beat the existing sub-meter Esri/Google basemaps
  on spatial sharpness; its value is **recency + spectral bands**.
- **Metering:** every rendered tile = one API request; default ~10 req/min. The
  free trial has a finite request budget, so tile collection must be budgeted.

## Goals

1. **Fresh current-date overview** — recent, cloud-free Sentinel-2 true-color of the AOI.
2. **Full spectral product catalog** — archive the raw band stack once and derive a
   broad set of index products (prospection, material/mineral, hydrology, and
   threat-monitoring — see Spectral product catalog) that surface
   soil/crop/stone/water signal the RGB basemaps can't show, prioritizing heritage
   **preservation & protection** (looting / encroachment / disturbance detection).
3. **Stitched GeoTIFF** — mosaic the collected tiles into one georeferenced raster
   the detection / chip pipeline can ingest.
4. **Spatial HD context** — because EOS S2 is only 10 m, *separately* refresh the
   existing sub-meter Esri/Google archive over the same AOI so the EOS spectral
   layers overlay a genuinely HD base. (Reuses `archive_tiles.py` as-is.)

All media is **hosted locally** (`data/tile_archive/`, `data/mosaics/`); the EOS
key is touched only during fetch and never reaches the frontend.

## Non-Goals

- No live tile proxy (every pan would burn quota; no offline copy; no stitch).
- No EOS High-Resolution / credit-metered scene download.
- No claim of sub-meter imagery from the EOS free tier.
- No change to the detection model or training in this work — only imagery supply.

## Architecture

```
            ┌─────────────────────── scripts/eos_fetch.py (new CLI) ──────────────────────┐
            │                                                                              │
  AOI bbox  │  1. search  ──POST search/v2──►  freshest low-cloud scene(s) → view_id(s)    │
  (config)  │  2. plan    ── tile math (reused from archive_tiles) → tile list per band    │
            │  3. budget  ── estimate requests, confirm, cap (--max-requests), ~10 rpm     │
            │  4. fetch   ──GET render/...──►  data/tile_archive/eos_<band>/{z}/{x}/{y}.png │
            │                                  + manifest.json (scene ids, dates, counts)   │
            │  5. stitch  ── rasterio ───────► data/mosaics/eos_<band>_<aoi>_<date>.tif     │
            └──────────────────────────────────────────────────────────────────────────────┘
                                   │                                  │
                  serve_tiles.py (unchanged, auto-discovers   surveyor: tiles_to_training_chips.py /
                  eos_<band> dirs)  →  :8765                  georef.py read the GeoTIFF directly
                                   │
                  web dashboard basemap bar  ◄── new eos_* layers (local tile URLs)
```

### Components & boundaries

1. **`eos_client.py`** (new, importable module) — *what:* thin EOS API wrapper.
   *Interface:* `search_scenes(bbox, dataset, date_from, date_to, max_cloud, limit) -> [Scene]`
   and `render_tile_url(view_id, bands, z, x, y) -> str`. *Depends on:* stdlib
   `urllib`, `json`; `EOS_API_KEY` from env. No file I/O — pure API/string logic,
   unit-testable with mocked HTTP.

2. **`scripts/eos_fetch.py`** (new CLI) — *what:* orchestrates search → plan →
   budget → fetch → stitch. *Interface:* `python scripts/eos_fetch.py <aoi> [--bands ...] [--zoom 11-14] [--max-requests N] [--max-cloud 10] [--since-days 90] [--no-stitch] [status]`.
   *Depends on:* `eos_client`, tile math (factored out of/ shared with `archive_tiles.py`),
   rasterio (stitch), `config.yaml`. Resume-safe: skips tiles already on disk.

3. **Tile math** — reuse `deg2tile` / `get_tiles_for_bounds` from `archive_tiles.py`.
   Factor the shared functions into a small `scripts/tile_math.py` imported by both
   (targeted refactor; `archive_tiles.py` keeps its CLI behavior unchanged).

4. **Stitcher** — `stitch_tiles(provider_dir, zoom, out_tif)`: assemble the z-level
   tile grid into a mosaic, compute the Web-Mercator (EPSG:3857) affine from tile
   bounds, write a GeoTIFF with rasterio. Optional `--warp-utm` (EPSG:32640) for
   metric work. Lives in `eos_fetch.py` (or `scripts/stitch_tiles.py` if reused).

5. **`serve_tiles.py`** — *no change.* It already iterates `data/tile_archive/*`
   and serves any provider dir, so `eos_truecolor/`, `eos_ndvi/`, `eos_swir_geo/`
   appear automatically at `http://localhost:8765/eos_<band>/{z}/{x}/{y}.png`.

6. **Dashboard basemap layers** — add three local EOS layers to the basemap bar.
   Since hosting is local, the tile URL is the local server (no key in frontend).
   Implemented via the existing layer-config mechanism the other archive providers
   use (confirm exact wiring at implementation time in `web/src`).

### Spectral product catalog

Sentinel-2 is **multispectral** (12 usable bands, 10–60 m), not hyperspectral —
true hyperspectral mineral work stays in the separate EMIT pipeline. From these 12
bands EOS can synthesize a broad set of *spectral index products*. The catalog below
**mirrors the existing repo convention** (`01b_enhanced_imagery.py`: NDVI, BSI,
Clay=B11/B12, Iron=B04/B02) so both imagery paths agree, and extends it with
red-edge, hydrology, and **threat-monitoring** products that serve the heritage
**preservation & protection** priority.

Each product is either a 3-band composite (renders an RGB tile) or a single-band
index (renders a palette tile). All are derivable from the raw band stack.

**Context / visual composites**

| Provider | Bands | Use |
|---|---|---|
| `eos_truecolor` | `B04,B03,B02` | Natural-color "current landscape" baseline |
| `eos_cir` | `B08,B04,B03` | Color-infrared; vegetation vigor & crop marks |
| `eos_swir_soil` | `B12,B8A,B04` | Soil/moisture & bare-ground / stone contrast |
| `eos_geology` | `B12,B11,B02` | Lithology / ophiolite context |

**Prospection indices (find features)**

| Provider | Expression | Use |
|---|---|---|
| `eos_ndvi` | `(B08−B04)/(B08+B04)` | Vegetation; crop/soil marks over buried features |
| `eos_ndre` | `(B08−B05)/(B08+B05)` | Red-edge; subtle crop-mark stress over buried walls/ditches |
| `eos_bsi` | `((B11+B04)−(B08+B02))/((B11+B04)+(B08+B02))` | Bare-soil; exposed ruins / earthworks |

**Material / mineral (stone, mudbrick, metallurgy)**

| Provider | Expression | Use |
|---|---|---|
| `eos_clay` | `B11/B12` | Clay/OH minerals; mudbrick & construction materials |
| `eos_iron` | `B04/B02` | Iron oxide; fired/ancient structures, slag (Iron-Age metallurgy) |
| `eos_ferrous` | `B12/B08` | Ferrous minerals (geology, optional) |

**Hydrology / paleo-landscape (aflaj, paleochannels — central to Hajar settlement)**

| Provider | Expression | Use |
|---|---|---|
| `eos_ndwi` | `(B03−B08)/(B03+B08)` | Surface water |
| `eos_mndwi` | `(B03−B11)/(B03+B11)` | Water/moisture; aflaj/qanat & paleochannel tracing |
| `eos_ndmi` | `(B08−B11)/(B08+B11)` | Soil/veg moisture; differential drying over buried features |

**Threat / preservation monitoring (priority)**

| Provider | Expression | Use |
|---|---|---|
| `eos_ndbi` | `(B11−B08)/(B11+B08)` | Built-up / construction encroachment near sites |
| `eos_bare_brightness` | `(B04+B03+B02)/3` (stretched) | Fresh looting pits, spoil heaps, new access tracks |
| `eos_change_*` | multi-date Δ of NDVI/BSI/NDBI | New disturbance since a prior pass (derived locally, §Change) |

### Raw band stack + local derivation (collection strategy)

Two ways to collect these — they trade quota against radiometric fidelity:

- **Server-side render** — ask EOS to compute each index and return a colorized tile.
  Pretty and dashboard-ready, but costs one metered request *per index per tile*
  (~16× the AOI), and the tile is an 8-bit contrast-stretched PNG, not reflectance.
- **Raw-band archive + derive locally (recommended)** — render each *raw band* once as
  a grayscale tile, archive it, then compute every index above locally with numpy/rasterio.
  ~8 band-pulls instead of 16 index-pulls, and **any future index is free**.

> **Radiometric caveat:** EOS render tiles are 8-bit, contrast-stretched — not
> calibrated surface reflectance. Locally-derived indices are therefore **qualitative**
> (excellent for visual prospection, dashboard layers, and change spotting) but not a
> quantitative reflectance product. The quantitative path stays the Earth-Engine L2A
> stack in `01b_enhanced_imagery.py` (true reflectance) and EMIT for hyperspectral.
> At implementation we'll check whether the render API exposes a linear/raw output
> (`min`/`max` stretch params) to improve fidelity; otherwise treat as qualitative.

**Raw bands to archive:** `B02,B03,B04,B05,B08,B8A,B11,B12` (blue→SWIR2; includes
red-edge B05). Optional `B06,B07` for deeper red-edge work.

**Two collection tiers (the default-vs-everything decision):**

- **Core tier (default):** raw 8-band stack (analytical zooms z11–z13, since 10–20 m
  index features don't benefit from z14) **+** 4 colorized "hero" renders for the
  dashboard (`eos_truecolor`, `eos_ndvi`, `eos_bsi`, `eos_iron`) at z11–z14. All 16
  catalog products are still derivable locally from the stack. ≈3–3.5k requests on
  `proving_ground`.
- **Extended tier (`--all-products`):** server-side colorized render of *every* catalog
  product in addition to the raw stack. Best-looking, but ≈8–9k requests on
  `proving_ground` — only worth it once the trial budget is confirmed comfortable.

Band set, tier, and the `dataset_id` slug (`sentinel2l2a` vs `S2L2A`) and exact band
aliases are confirmed against the live key at implementation time and pinned in
`config.yaml`. SAR (Sentinel-1 VV/VH from `01b_enhanced_imagery.py`) is **not** part of
the EOS render path (radar isn't an optical render product) and stays out of scope here.

### Local index derivation & change products

`scripts/eos_indices.py` (new): reads the raw-band tile stack (or the stitched
raw-band GeoTIFF) and writes derived index rasters/tiles for any catalog entry on
demand — no extra API spend. Change products (`eos_change_*`) diff two dated runs
(dates recorded in each `manifest.json`) to flag new disturbance for the
preservation workflow. Pure local compute; unit-testable on synthetic stacks.

### Scene selection

- Query Search API for the AOI polygon, `cloudCoverage ≤ max_cloud` (default 10%),
  `date` in the last `since_days` (default 90), sorted newest-first.
- Prefer a **single** freshest scene that covers the AOI. If no single low-cloud
  scene covers it, take the minimal set of recent scenes and let later scenes fill
  only the tiles earlier ones left as nodata (cloud/edge) — newest-first priority.
- Record chosen `view_id`(s), dates, and cloud% in the per-run `manifest.json`.

### Quota / budget guard (the crux of "use our free limits")

- **Pre-flight estimate:** compute exact tile count per (AOI, zoom range, bands),
  print requests + est. wall-time at the rate cap, and **require confirmation**
  (or `--yes`) before spending quota.
- **`--max-requests N`** hard cap (default 2000): stop cleanly when hit; resume-safe
  so a later run continues where it stopped (next quota window).
- **Rate limit** ~10 req/min (`--rpm`, configurable) with backoff on HTTP 429.
- **Zoom ceiling z14** by default — z15+ only upscales 10 m data and wastes quota.
- Recommended starting scope (real numbers, ~570 tiles/band at z11–z14):

  | AOI | Core tier (8 raw @z11–13 + 4 hero @z11–14) | Extended (`--all-products`) |
  |---|---|---|
  | `proving_ground` | **≈3.4k requests (default first run)** | ≈8–9k requests |
  | `concerned_area` | ≈15k requests (later run) | ≈35k+ requests |

  Core tier still yields the **entire catalog** locally (derived from the raw stack);
  extended only adds server-side colorized renders. Start core on `proving_ground`.

### Config additions (`config.yaml`)

```yaml
imagery:
  eos:
    dataset_id: "sentinel2l2a"      # confirm exact slug against live key
    max_cloud_pct: 10
    since_days: 90
    zoom_min: 11
    zoom_max: 14
    rpm: 10
    max_requests: 3500              # core tier on proving_ground
    tier: "core"                    # core | extended
    raw_bands: ["B02","B03","B04","B05","B08","B8A","B11","B12"]
    raw_zoom_max: 13                # analytical bands stop at z13 (10-20 m)
    hero_renders:                   # colorized dashboard layers (core tier)
      eos_truecolor: "B04,B03,B02"
      eos_ndvi:      "(B08-B04)/(B08+B04)"
      eos_bsi:       "((B11+B04)-(B08+B02))/((B11+B04)+(B08+B02))"
      eos_iron:      "B04/B02"
    # Full catalog (extended tier / local derivation) — see Spectral product catalog.
    catalog:
      eos_cir:        "B08,B04,B03"
      eos_swir_soil:  "B12,B8A,B04"
      eos_geology:    "B12,B11,B02"
      eos_ndre:       "(B08-B05)/(B08+B05)"
      eos_clay:       "B11/B12"
      eos_ferrous:    "B12/B08"
      eos_ndwi:       "(B03-B08)/(B03+B08)"
      eos_mndwi:      "(B03-B11)/(B03+B11)"
      eos_ndmi:       "(B08-B11)/(B08+B11)"
      eos_ndbi:       "(B11-B08)/(B11+B08)"
```
`EOS_API_KEY` is read from the environment only (documented in
`web/.env.local.example` and `RUN_LOCAL_DASHBOARD.md`); never committed, never
sent to the frontend.

## Error handling

- **401/403** → clear "check `EOS_API_KEY` / trial active" message, exit non-zero.
- **429 / rate** → exponential backoff, honor `Retry-After`, keep within `--rpm`.
- **No scene meets criteria** → report best available cloud% and widen-window hint;
  do not silently download a cloudy scene.
- **Partial tiles** (nodata/HTTP errors) → leave gap, log, resume re-attempts;
  never write a truncated tile (write to temp then atomic rename).
- **Stitch with missing tiles** → fill nodata, still produce a valid georef TIF,
  and report coverage %.
- **Budget hit** → stop, print resume command, exit 0 (not an error).

## Security

- Key only in env / fetch process. Manifests store `view_id`/dates, **never the key**.
- New cache dirs and mosaics covered by existing `data/` gitignore patterns; verify
  `data/tile_archive/eos_*` and `data/mosaics/` are ignored (looting-sensitive +
  large binaries) before any commit.

## Testing

- **Unit (no network):** tile math vs known fixtures; `render_tile_url` + band-expression
  formatting; search request-body builder; manifest resume (skip-existing); budget cap
  stops at N; rate-limiter timing; stitch affine from a synthetic 2×2 tile grid →
  expected bounds; **index derivation** (NDVI/BSI/Clay/Iron/NDWI/NDBI) on a synthetic
  raw-band stack → known values; `eos_change_*` diff of two synthetic dated stacks.
- **Mocked HTTP:** search response parsing → `Scene` list; 429 backoff path; 403 path.
- **Live smoke (behind key, tiny bbox):** pull a ~z12 2×2 patch of `proving_ground`
  true-color, assert tiles on disk + valid PNG; stitch → GeoTIFF opens in rasterio
  with sane EPSG:3857 transform over the AOI.
- Run via the repo's existing pytest setup under `tests/`.

## New / changed files

- `eos_client.py` *(new)* — API wrapper.
- `scripts/eos_fetch.py` *(new)* — CLI orchestrator (search → budget → fetch raw
  stack + hero renders) + stitcher.
- `scripts/eos_indices.py` *(new)* — local index derivation from the raw-band stack
  (full catalog + `eos_change_*` products); no extra API spend.
- `scripts/tile_math.py` *(new)* — shared tile math, imported by `eos_fetch.py`
  and (refactor) `archive_tiles.py`.
- `config.yaml` *(edit)* — `imagery.eos` block.
- `web/.env.local.example`, `RUN_LOCAL_DASHBOARD.md` *(edit)* — `EOS_API_KEY` + usage.
- `web/src/...` *(edit)* — three `eos_*` local basemap layers.
- `tests/test_eos_*.py` *(new)* — unit + mocked tests.

## Defaults to confirm

- AOI first run: **`proving_ground`** — expand to `concerned_area` later.
- Tier: **core** (raw 8-band stack @z11–13 + 4 hero renders @z11–14; full catalog
  derived locally). `--all-products` for the extended server-side render set.
- Cloud **≤10%**; window **90 d**; budget **3500 requests**; rate **10 rpm**.
