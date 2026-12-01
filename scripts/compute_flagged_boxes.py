#!/usr/bin/env python3
"""
compute_flagged_boxes.py — Box each candidate to the cells the model flagged
============================================================================

Replaces the post-hoc traced `polygon` with a `flagged_bbox` that wraps ONLY
the 60m RF-probability cells the model actually flagged (P >= P_MIN) for that
candidate. No smoothing, no synthetic outline — the box edges are snapped to
the RF grid, so it contains exactly the flagged tiles and nothing else.

Per candidate:
  1. Find the seed cell (row,col) from its lat/lng on the probability surface
  2. Flood-fill 8-connected cells with P >= P_MIN from the seed, entering a
     cell only if THIS candidate is its nearest seed (partitions shared blobs
     so adjacent candidates don't merge into one oversized box)
  3. Snap the cell set's extent to the 60m grid -> geographic bbox
  4. Write `flagged_bbox` and DELETE the old `polygon` field

Usage:
  python scripts/compute_flagged_boxes.py
  python scripts/compute_flagged_boxes.py --candidates web/public/candidates_mountain.json
"""

import argparse
import json
from collections import deque

import numpy as np
import rasterio

PROB_SRC = "data/rf_surface/probability_surface.tif"
P_MIN = 0.40
# Box must HUG the seed (the pin), not sprawl across the whole high-prob blob.
# Only flagged cells within SEED_RADIUS cells of the seed are included, so the
# seed always stays central and the box stays tight to the flagged feature.
SEED_RADIUS = 1  # cells; 1 -> box <= 3x3 cells (~180m), centered on the pin
MAX_CELLS = 64   # secondary safety cap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default="web/public/candidates_mountain.json")
    ap.add_argument("--prob", default=PROB_SRC)
    args = ap.parse_args()

    with rasterio.open(args.prob) as ds:
        prob = np.nan_to_num(ds.read(1).astype(np.float32), nan=0.0)
        T = ds.transform
        H, W = prob.shape

    cands = json.load(open(args.candidates))
    mask = prob >= P_MIN

    # Seed cell (row,col) for every candidate.
    seeds = []
    for c in cands:
        row, col = ds_index(T, c["lng"], c["lat"])
        seeds.append((max(0, min(H - 1, row)), max(0, min(W - 1, col))))

    # Nearest-seed label for each flagged cell (so flood-fill stays in its lane).
    ys, xs = np.where(mask)
    seed_rows = np.array([s[0] for s in seeds])
    seed_cols = np.array([s[1] for s in seeds])
    nearest = np.full((H, W), -1, dtype=np.int32)
    if len(ys):
        # brute-force nearest seed per flagged cell (cells x seeds, manageable)
        d2 = (ys[:, None] - seed_rows[None, :]) ** 2 + (xs[:, None] - seed_cols[None, :]) ** 2
        nearest[ys, xs] = np.argmin(d2, axis=1)

    def cell_bounds(rmin, rmax, cmin, cmax):
        # top-left of (rmin,cmin) and bottom-right of (rmax+1,cmax+1) in geo coords
        west, north = rasterio.transform.xy(T, rmin, cmin, offset="ul")
        east, south = rasterio.transform.xy(T, rmax, cmax, offset="lr")
        return north, south, east, west

    boxed = single = 0
    sizes = []
    for i, (c, (sr, sc)) in enumerate(zip(cands, seeds)):
        c.pop("polygon", None)  # remove the old traced outline

        if not mask[sr, sc]:
            # seed didn't land on a flagged cell (rounding) -> single-cell box
            cells = [(sr, sc)]
            single += 1
        else:
            cells = flood(mask, nearest, i, sr, sc, MAX_CELLS, SEED_RADIUS)
            boxed += 1

        rs = [r for r, _ in cells]
        cs = [cc for _, cc in cells]
        north, south, east, west = cell_bounds(min(rs), max(rs), min(cs), max(cs))
        pvals = [float(prob[r, cc]) for r, cc in cells]
        # ground extent in meters (lat ~111320 m/deg; lng scaled by cos lat)
        import math
        h_m = (north - south) * 111320
        w_m = (east - west) * 111320 * math.cos(math.radians(c["lat"]))
        sizes.append(max(w_m, h_m))
        c["flagged_bbox"] = {
            "north": round(north, 6), "south": round(south, 6),
            "east": round(east, 6), "west": round(west, 6),
            "width_m": round(w_m, 1), "height_m": round(h_m, 1),
            "n_cells": len(cells),
            "cell_size_m": 60,
            "area_m2": round(len(cells) * 60 * 60, 0),
            "max_probability": round(max(pvals), 4),
        }

    json.dump(cands, open(args.candidates, "w"), indent=2)
    sizes.sort()
    med = sizes[len(sizes) // 2] if sizes else 0
    print(f"Boxed {len(cands)} candidates ({boxed} flood-filled, {single} single-cell)")
    print(f"Box size (max dim): min {min(sizes):.0f}m  median {med:.0f}m  max {max(sizes):.0f}m")
    print(f"Removed `polygon`, wrote `flagged_bbox` -> {args.candidates}")


def ds_index(transform, lng, lat):
    """(row, col) of the cell containing (lng,lat)."""
    inv = ~transform
    col, row = inv * (lng, lat)
    return int(row), int(col)


def flood(mask, nearest, label, sr, sc, max_cells, radius):
    """8-connected flood of flagged cells from (sr,sc), staying in this label's
    lane AND within `radius` cells of the seed so the box hugs the pin."""
    H, W = mask.shape
    seen = {(sr, sc)}
    out = [(sr, sc)]
    q = deque([(sr, sc)])
    while q and len(out) < max_cells:
        r, cc = q.popleft()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, cc + dc
                if 0 <= nr < H and 0 <= nc < W and (nr, nc) not in seen:
                    # Chebyshev distance from seed must stay within radius
                    if max(abs(nr - sr), abs(nc - sc)) > radius:
                        continue
                    if mask[nr, nc] and nearest[nr, nc] == label:
                        seen.add((nr, nc))
                        out.append((nr, nc))
                        q.append((nr, nc))
    return out


if __name__ == "__main__":
    main()
