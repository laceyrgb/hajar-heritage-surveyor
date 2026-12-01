# Rectangular-House Detector (high-res morphometric) — Design

**Date:** 2026-05-30
**Status:** Pivot implemented — segment-assembly detector added (`detect_rectangles_segments`),
closed-contour kept as a fast path for crisp foundations. See Pivot Implementation (2026-05-31).
**Author:** laceyrgb (ORCID 0009-0008-8018-5645)

## Prototype Findings (2026-05-30)

`house_detect.py` (edge → morph-close → contour → `minAreaRect` → metric filter)
was built and unit-tested (7 synthetic tests pass — it cleanly recovers/measures
crisp rectangles). **But a live z20 Google smoke test over a confirmed cluster
(USER-0001, 26.2/56.4 — the settlement is visibly present in the raw
tile) found 0 houses**, and a close-kernel sweep (3–11 px) still yielded 0.
Gate diagnosis on 130 contours: 88 are sub-resolution fragments (~1 m² broken
wall bits), only 8 reach house-area, and those fail rectangularity. So faint,
broken foundation walls fragment under Canny and never close into a
high-rectangularity ~40 px contour — **closed-contour is the wrong primitive.**

**Plan pivot:** detect from **wall line-segments**, not closed contours — LSD/Hough
segment detection → group parallel/perpendicular segments at the known ~5–6 m
spacing → assemble gap-tolerant rectangles. Template matching at the known
footprint is a fallback; a trained CNN stays premature (no labels) but a segment
detector could bootstrap them. Also: **Esri serves "Map data not yet available"
here, so Google is the only usable z20 source** for this AOI. The
`house_detect.py` core (dataclasses, `dedupe`, pixel→geo) is reusable regardless
of the detection primitive.

## Pivot Implementation (2026-05-31)

The line-segment pivot is built as `house_detect.detect_rectangles_segments`
(alongside, not replacing, the closed-contour `detect_rectangles`). Pipeline:

1. **CLAHE → Otsu-threshold Canny.** The median-based `_auto_canny` thresholds
   off the bright desert background and drops faint wall edges; Otsu picks the
   foreground/background split and recovers the broken-wall dashes (1 → 125
   segments on the synthetic broken-rect smoke).
2. **`cv2.HoughLinesP`** (gap-tolerant) → raw wall fragments.
3. **`_merge_collinear`** fuses fragments that share an infinite line *and are
   proximate along it* (`_MERGE_GAP_PX`). The along-line proximity guard is
   load-bearing: without it, scattered noise on a common line collapses into
   image-spanning phantom walls that fake closure.
4. **Rectangle assembly:** pair near-parallel merged walls at house spacing with
   sufficient axis overlap, then require **perpendicular cross-walls closing
   BOTH ends** (`_has_closure`). Both-ends closure is what rejects terraces /
   falaj (two long parallels, no cross-walls) and a lone noise bridge.
5. **Circle veto** (`_detect_circles`, HoughCircles): a circle *inscribes*
   rectangles, so geometric closure alone cannot reject a tomb/enclosure — any
   candidate whose centre falls inside a detected circle is dropped.
6. Same `Detection` contract → flows through `dedupe` + `pixel_box_to_lnglat`
   unchanged.

**Tests** (`tests/test_house_detect.py`, all offline/synthetic): closed-contour
*misses* the broken rect (the motivating regression), segments *recover* it
(axis-aligned + rotated) with L×W in envelope, reject parallel-lines-without-
closure, reject circle, reject out-of-envelope, empty-safe, and round-trip
through dedupe + geo. 15/15 green; full repo suite 89/89.

**Recall trade-off (honest):** requiring both short walls means a foundation
showing only 3 walls (one short side fully eroded) is missed. This is a
deliberate precision choice — the pivot exists because false positives waste
human review time — and is tunable via `_CLOSURE_SPAN_RATIO` / the both-ends
rule if real-imagery recall proves too low.

**Real-imagery smoke (offline, cached z20 `data/tile_archive/google_sat/20`,
2026-05-31).** Ran the detector over 150 high-P RF candidate windows + random
desert windows. Findings:
- **~0.4 s/window** after a wall-length floor (a wall must be ≥ half the minimum
  house side) + a top-300-longest cap. Before the cap, real textured imagery
  yielded 1,000–2,000 merged walls/window → 3–11 s (O(n²) blowup).
- **Recall:** fires on 19/150 high-P candidate windows (30 detections,
  house-scale). **Precision:** 0 detections on random desert windows.
- **CIRCLE-VETO TRAP (important):** the first cut vetoed any box inside *any*
  detected circle. HoughCircles on CLAHE-amplified rocky terrain hallucinates
  **~427 circles/window** → the veto erased ALL recall (0/150) while passing the
  synthetic 1-circle test. Fixed by matching: veto only when a circle
  *coincides* with the candidate (centre + radius ≈ the box's circumscribed
  circle — the actual inscribed-rectangle case). This is the same
  "passes-synthetic, dies-on-real" failure mode that killed closed-contour; the
  offline real-tile smoke is what caught it.
- **Tuning note:** detections skew to the envelope ceiling (L≈10–11 m, area→60 m²,
  aspect→2.2) — larger multi-room/compound footprints, not single 5–6 m rooms.
  Tighten `DetectParams` once real Measure-tool L×W pairs land.

**Still TODO (next chunk):** the `scripts/sweep_houses.py` streaming CLI and the
dashboard overlay wiring described below are not yet built; the detector core is.

## Context

The RF probability surface (v7) operates at 30–60 m and is, by design, a
landscape *prospection prior* — it narrows **where** to look. It is physically
blind to individual buildings: a Hajar mountain house is ~**5–6 m** on a side,
which is sub-pixel at Sentinel resolution. But on high-res basemaps (Esri z19
~0.3 m/px, Google z20 ~0.15 m/px) these rectangular stone foundations are
directly visible and measurable — the user has observed a recurring footprint,
often clustered, sometimes multi-room, co-occurring with circular tombs/towers,
enclosures, terraces and falaj.

This sub-project builds a **high-res rectangle detector**: a classical computer-
vision pass (no training labels) that finds rectangular foundations matching the
known size envelope, measures each one, and feeds them into the existing review
workflow. It is the **first** of a ranked sequence the user chose:

1. **Auto-detect rectangles** (this spec)
2. Measurement & morphometric typology (later) — cluster footprints into types
3. Assemblage-based cultural attribution (later) — house geometry + nearby
   tomb/tower/enclosure types + falaj/terrace association → expert-owned,
   confidence-tiered period/culture hypothesis

**Honest scope boundaries (load-bearing):**
- This sub-project is **detection only**. It reports geometry as *measured fact*.
  It makes **no cultural/period claim** — that is a later sub-project and, even
  then, an expert-owned hypothesis with stated confidence, never a model
  assertion (building footprint alone is suggestive, not diagnostic, of culture
  in SE Arabia).
- **Recall is expected to be partial.** At 5–6 m a footprint is ~17–20 px/side at
  z19 and ~33–40 px at z20; walls are 1–2 px at z19. The detector will reliably
  find clearer/agglomerated structures and miss faint single rooms. That is the
  imaging physics, not a fixable code limit. The detector therefore **prefers
  z20** where tiles exist, falling back to z19.
- **Detect-and-discard imagery.** Esri/Google ToS forbid bulk tile *caching*
  (per the project's standing guidance). The sweep streams tiles, runs detection
  in memory, and persists **only the derived vector detections** (polygons +
  measurements) — never the imagery. This keeps the searchable output legal while
  still sweeping the whole AOI.

## Problem

We need to turn "I can see repeating rectangles at z20" into a reproducible,
reviewable, measured dataset — without labeled training data (we have zero
house-scale labels), without caching licensed imagery, and without polluting the
RF candidate queue's provenance.

## Key enabling facts

1. **We know the target geometry**, so a *rule-based* detector (edge → contour →
   `cv2.minAreaRect` → geometric filter) is the right tool: interpretable, needs
   no labels, and every rejection is explainable. A trained CNN is premature
   (no labels) and a later option once this detector has bootstrapped a labeled
   set.
2. **The tile math already exists.** `scripts/generate_candidate_chips.py`
   contains `deg2tile_f`, `meters_per_pixel`, `stitch_window`, `geo_to_chip`,
   `pick_source` — reuse them; do not re-derive tiling.
3. **The candidate JSON is a flat list** of records with keys: `id`, `chip_id`,
   `lat`, `lng`, `category`, `area_sq_m`, `label`, `notes`, `status`,
   `confidence`, `cluster_id`, `region`, `annotated_chip_url`, `raw_chip_url`,
   `thumbnail`. New detections must match this shape to flow through the dashboard
   unchanged.
4. **OpenCV 4.13, scikit-image 0.26, scipy 1.17** are installed.

## Solution

A new importable core `house_detect.py` (GEE-free, network-free, unit-testable on
synthetic rasters) + a thin sweep CLI `scripts/sweep_houses.py` that streams
tiles and writes two outputs. Follows the established `georef.py` / `rf_eval.py`
pattern (logic in an importable module, digit-free name, thin script wrapper).

### Detector core — `house_detect.py`

Pure functions over numpy arrays; no I/O, no network.

**`detect_rectangles(image_bgr, mpp, params) -> list[Detection]`**
Pipeline per image patch:
1. Grayscale; optional CLAHE contrast normalization.
2. **Canny edge detection** (auto thresholds from median, scikit-image style).
3. **Morphological close** (small kernel) to bridge wall gaps.
4. **`cv2.findContours`** (external).
5. For each contour: **`cv2.minAreaRect`** → (center, (w_px, h_px), angle).
6. **Geometric filter** (`params`, all in metric units via `mpp`
   meters-per-pixel):
   - `area_m2` within `[area_min, area_max]`
   - `aspect` (long/short) within `[aspect_min, aspect_max]`
   - **rectangularity** = contour_area / minAreaRect_area ≥ `rect_min`
     (rejects blobs/curves — e.g. the circular tombs/enclosures)
   - **extent/fill** sanity and minimum side length in px (reject sub-resolution)
7. Return a `Detection` dataclass per survivor: pixel box corners, metric
   `length_m`, `width_m`, `aspect`, `area_m2`, `orientation_deg`, `score`
   (rectangularity × edge-support).

**`dedupe(dets, iou_thresh) -> list[Detection]`**
Non-max suppression by box IoU, keeping the highest `score` — removes the same
structure detected in overlapping tiles/patches.

**`pixel_box_to_geo(box_px, window) -> polygon_lnglat`**
Maps a pixel-space box to a closed [lng,lat] polygon using the tile window's
geo-reference (reuse `geo_to_chip` inverse / `meters_per_degree` from
`georef.py`).

Default `params` derived from the user's **5–6 m** observation:
`area_min=18, area_max=60, aspect_min=1.0, aspect_max=2.2, rect_min=0.62`
(deliberately a bit wider than 5×6=30 m² to catch 2-room variants; tightened once
real Measure-tool L×W pairs arrive).

### Sweep CLI — `scripts/sweep_houses.py`

1. Read AOI bounds (`config.yaml` → `aoi.concerned_area` by default; `--bbox`
   override).
2. Enumerate z20 (fallback z19) tiles covering the AOI.
3. **Stream** tiles in memory (reuse `stitch_window`/tile fetch), process each
   with `detect_rectangles`, accumulate detections; **discard imagery**.
4. `dedupe` across the full set.
5. Write **both** outputs (user chose "both"):
   - **`web/public/candidates_houses.json`** — flat list of candidate records
     (`category: "stone_settlement"`, `id: HD-XXXX`, `label: "House detection
     (LxW m)"`, `area_sq_m`, polygon, measurements in `notes`, `status:
     "pending"`) so each is reviewable in the existing queue.
   - **`web/public/detected_houses.geojson`** — every detection as a polygon
     feature with measurement properties, for a toggleable overlay layer.
6. Print a summary: tiles swept, detections, dedupe count, area histogram, and an
   explicit **coverage caveat** (zoom used, % AOI at z20 vs z19).

### Dashboard wiring — `web/src/App.tsx`

- New overlay layer **"Detected houses"** (GeoJSON) under a toggle, measurements
  on hover. Kept visually distinct from RF candidates.
- The house candidates load through the existing dataset switch (a new dataset
  option pointing at `candidates_houses.json`), so confirm/dismiss/tier just work.

## Data flow

```
config AOI ─▶ enumerate z20/z19 tiles ─▶ stream tile patch (in-memory)
          ─▶ detect_rectangles (edge→contour→minAreaRect→geo filter)
          ─▶ accumulate ─▶ dedupe (IoU NMS)
          ─▶ candidates_houses.json (review queue)
          └▶ detected_houses.geojson (overlay layer)        [imagery discarded]
```

## Validation / "done" gate

1. **Synthetic-raster unit tests (primary, offline).** Render rasters with
   rectangles of known metric size/aspect/orientation (+ a circle and a blob as
   negatives); assert the detector recovers the rectangles within tolerance,
   rejects the circle/blob, measures L×W within ~1 px, and dedupes overlaps.
   No network/GPU — mirrors the `rf_eval` / `review_ingest` test philosophy.
2. **Real-spot smoke (manual).** Run the sweep on a tiny bbox around a
   user-confirmed house cluster (e.g. the 26.1/56.5 frame); confirm it flags
   the obvious rectangles and that measurements land near the user's Measure-tool
   values. Visual/manual — this is the precision check the synthetic tests can't
   give.
3. **CI** (`py_compile` + `pytest`) covers the new module at no extra config.

## Error handling & edge cases

- **Missing tiles / fetch failure** → skip that tile, log, continue (never abort
  a multi-thousand-tile sweep on one 404).
- **z20 absent for a spot** → fall back to z19 for that tile; record which zoom
  was used so the coverage caveat is honest.
- **Circular tombs / enclosures** → rejected by the `rect_min` rectangularity
  filter (they're the explicit negative case in tests).
- **Rotated buildings** → handled natively by `minAreaRect` (orientation is an
  output, not a failure).
- **Empty result** → write valid empty outputs + a clear "0 detections — check
  zoom/AOI/params" message, not a crash.
- **Over-detection on noisy terrain** → tunable via `params`; the sweep prints an
  area histogram so the envelope can be tightened from real output.

## Explicitly out of scope (each a later spec)

- Morphometric **typology** (clustering footprints into recurring types).
- **Cultural/period attribution** (assemblage classifier; expert-owned).
- A **trained CNN** detector (premature — no labels; this detector can bootstrap
  one later).
- Internal-room/cell segmentation (multi-room compound decomposition).
- Caching/redistributing the high-res imagery (ToS — detect-and-discard only).
- Field verification.

## Testing

- `tests/test_house_detect.py` — synthetic rasters: recovers known rectangles
  (size/aspect/orientation within tolerance), rejects circle + blob, metric
  measurement accuracy, IoU dedupe, geo-polygon round-trip, empty-input safety.
- Existing CI runs it automatically.
