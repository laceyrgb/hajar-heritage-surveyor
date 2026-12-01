# Multi-Model Fusion — Design

**Date:** 2026-06-01
**Status:** Approved — building minimal 3-signal version
**Author:** laceyrgb (ORCID 0009-0008-8018-5645)

## Motivation

The registry now shows a consistent story across model families: no single
model is sufficient on this terrain. `rf-surface` is landscape-scale and blind
to buildings; the `house-detector` finds geometry but over-fires on texture;
the `water-prior` gates terrain but can't confirm built-vs-natural; `yolo-detect`
never learned; spectral was rejected for the high interior. **Their strengths
are complementary and their failure modes differ** — the right move is to
combine them, not to keep hunting for one model that does everything.

## Two axes (deliberately separate)

**1. Precision — a CASCADE (not a vote).** Each model does the one thing it is
good at, in sequence, so weak models never dilute strong ones:

```
rf-surface v7  (WHERE, landscape)  ─►  water-prior gate (terrain suitable?)
   ─►  type-specific detectors (geometry)  ─►  confirmation (built vs natural)
```

The first three links already exist and were validated (the water-prior gating
the house-detector cut the sweep 70% while keeping 89% of known sites). The
confirmation link is the open problem (needs labels).

**2. Completeness — a SUITE of type-specific detectors**, each a different
geometric primitive, feeding ONE fusion layer. The region's site taxonomy
(already in `training_sites_database`) maps to primitives, and several fall out
of work already done:
- settlement → **rectangle** (`house_detect.detect_rectangles_segments`, have it)
- tomb/cairn → **circle** (`house_detect._detect_circles`, already built as the
  veto — invert to a detector)
- terrace → **parallel lines** (currently a false-positive source — flip to a
  detector)
- falaj → **drainage-following linear channel** (the DEM flow layer half-computes)
- rock art → different signal (out of scope here)

## Fusion layer (`fusion.py`)

Pure, importable, unit-testable. Combines typed detections + prior layers into
one provenance-tracked, confidence-ranked candidate set.

**`Candidate`** dataclass: `lat, lng, geom_type` (settlement/tomb/…),
`detectors_fired` (list), `geometry_score`, `prior_scores` (dict: terrain_suit,
drainage, slope, rf_psite…), `confidence`, `provenance` (human string of what
contributed).

**`fuse(detections, prior_layers, transform) -> list[Candidate]`**
1. Tag each detection with its `geom_type` and `geometry_score`.
2. Sample every prior layer at the detection centroid.
3. **Confidence** = a monotonic combination: `geometry_score × terrain_gate ×
   (1 + agreement_bonus)`, where agreement rises when independent signals concur
   (e.g. rectangle AND terrain-suitable AND near a falaj line). Weights are
   HEURISTIC and explicitly uncalibrated until tier-S labels allow fitting —
   recorded as a weakness, not hidden.
4. Sort by confidence; return with provenance.

**Provenance is load-bearing:** a candidate that is a rectangle *and*
terrain-suitable *and* near drainage is a far stronger lead than any single
signal, and the reviewer sees exactly why. This is also what `models.json`
tracks — fusion is registered as its own family listing its member models.

## Validation / done gate

1. **Ranking test (quantitative):** on the swept Musandam block, the fused
   confidence must rank the 74 known sites above scree **better than any single
   signal** (AUC vs the best individual layer). If fusion doesn't beat its best
   member, it isn't earning its place — record that honestly.
2. **Offline TDD:** `fuse` on synthetic detections + synthetic prior rasters —
   agreement raises confidence, terrain gate suppresses, provenance lists the
   right contributors, empty-safe.
3. **Registered** in `models.json` as family `fusion` v0.1 with member list and
   the uncalibrated-weights caveat.

## Honest caveats

- **Weights are heuristic** until labels allow calibration; fusion sharpens
  *ranking*, it does not manufacture ground truth.
- **Confirmation (built vs natural) remains the ceiling** — fusion improves
  precision-by-ranking but the final call still wants tier-S labels.
- **Minimal first version = 3 signals** (rectangle + tomb + water-prior gate);
  terrace/falaj/rock-art detectors are follow-ups, each its own primitive.

## Out of scope (follow-ups)

- Terrace, falaj, and rock-art detectors (each a later spec; this layer is built
  to accept them).
- Label-calibrated confidence weights (awaits tier-S ground truth).
- A trained confirmation classifier (the real fix for built-vs-natural).
