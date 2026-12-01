"""Village-likelihood water prior — DEM backbone (Phase 1).

Pure numpy/scipy hydrology + terrain functions over elevation arrays: slope,
priority-flood pit fill, D8 flow accumulation, drainage-distance, topographic
wetness index, and a terrain-suitability mask, plus point sampling of any
layer stack. No I/O, no network, no GEE — importable and unit-testable on
synthetic DEMs.

These layers feed a standalone P(village) prior that GATES the geometric house
detector, suppressing the bare-scree false positives it produces on rugged
terrain (see docs/.../2026-06-01-village-likelihood-water-prior-design.md). The
prior is a ~20-30 m landscape signal: it localizes village-scale zones, never an
individual house.
"""
from heapq import heappush, heappop
from typing import Dict, List, Sequence, Tuple

import numpy as np
from scipy import ndimage

# D8 neighbourhood (row, col) offsets and their step lengths (cells).
_D8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def slope_deg(dem: np.ndarray, cellsize: float = 30.0) -> np.ndarray:
    """Slope in degrees via the Horn (3x3) gradient, edge-replicated."""
    z = np.pad(dem.astype(float), 1, mode="edge")
    # Horn (3x3) gradient
    dzdx = ((z[:-2, 2:] + 2 * z[1:-1, 2:] + z[2:, 2:]) -
            (z[:-2, :-2] + 2 * z[1:-1, :-2] + z[2:, :-2])) / (8 * cellsize)
    dzdy = ((z[2:, :-2] + 2 * z[2:, 1:-1] + z[2:, 2:]) -
            (z[:-2, :-2] + 2 * z[:-2, 1:-1] + z[:-2, 2:])) / (8 * cellsize)
    return np.degrees(np.arctan(np.hypot(dzdx, dzdy)))


def fill_pits(dem: np.ndarray) -> np.ndarray:
    """Priority-flood depression filling (Barnes 2014).

    Returns a DEM with no interior sinks, so every cell has a downhill path to
    the edge — required for a well-defined D8 flow field.
    """
    z = dem.astype(float)
    h, w = z.shape
    filled = np.full_like(z, np.inf)
    closed = np.zeros(z.shape, dtype=bool)
    pq: List[Tuple[float, int, int]] = []

    for r in range(h):
        for c in (0, w - 1):
            heappush(pq, (z[r, c], r, c)); closed[r, c] = True; filled[r, c] = z[r, c]
    for c in range(w):
        for r in (0, h - 1):
            if not closed[r, c]:
                heappush(pq, (z[r, c], r, c)); closed[r, c] = True; filled[r, c] = z[r, c]

    while pq:
        zc, r, c = heappop(pq)
        for dr, dc in _D8:
            nr, nc = r + dr, c + dc
            if 0 <= nr < h and 0 <= nc < w and not closed[nr, nc]:
                nz = max(z[nr, nc], zc)
                filled[nr, nc] = nz
                closed[nr, nc] = True
                heappush(pq, (nz, nr, nc))
    return filled


def flow_accumulation(dem: np.ndarray) -> np.ndarray:
    """D8 single-flow-direction accumulation (cell counts, incl. self).

    Pits are filled first; flow goes to the steepest lower neighbour (distance-
    weighted). Accumulation is summed in descending-elevation order so every
    donor is processed before its receiver.
    """
    z = fill_pits(dem)
    h, w = z.shape
    receiver = np.full((h, w, 2), -1, dtype=int)

    for r in range(h):
        for c in range(w):
            best_slope = 0.0
            br = bc = -1
            for dr, dc in _D8:
                nr, nc = r + dr, c + dc
                if 0 <= nr < h and 0 <= nc < w:
                    drop = z[r, c] - z[nr, nc]
                    if drop > 0:
                        s = drop / np.hypot(dr, dc)
                        if s > best_slope:
                            best_slope, br, bc = s, nr, nc
            receiver[r, c] = (br, bc)

    acc = np.ones((h, w), dtype=float)
    order = np.argsort(-z, axis=None)                 # high -> low
    for idx in order:
        r, c = divmod(int(idx), w)
        rr, rc = receiver[r, c]
        if rr >= 0:
            acc[rr, rc] += acc[r, c]
    return acc


def drainage_distance(dem: np.ndarray, cellsize: float = 30.0,
                      accum_pct: float = 95.0) -> np.ndarray:
    """Euclidean distance (metres) from each cell to the nearest drainage cell.

    Drainage cells = those whose flow accumulation exceeds the `accum_pct`
    percentile (the wadi network). Distance is the EDT to that channel mask.
    """
    acc = flow_accumulation(dem)
    thresh = np.percentile(acc, accum_pct)
    channels = acc >= thresh
    if not channels.any():
        channels = acc >= acc.max()
    # EDT of the NON-channel cells -> distance to nearest channel
    dist_cells = ndimage.distance_transform_edt(~channels)
    return dist_cells * cellsize


def twi(dem: np.ndarray, cellsize: float = 30.0) -> np.ndarray:
    """Topographic Wetness Index: ln(a / tan(beta)).

    `a` is the upslope contributing area per unit contour length (accumulation x
    cell area / cellsize); `beta` is local slope. High where flow concentrates on
    gentle ground — i.e. valley floors and basins.
    """
    acc = flow_accumulation(dem)
    a = acc * cellsize                                # area per unit width
    slope_rad = np.radians(slope_deg(dem, cellsize))
    tan_beta = np.tan(slope_rad)
    tan_beta = np.maximum(tan_beta, 1e-4)             # avoid div-by-zero on flats
    return np.log(a / tan_beta)


def terrain_suitability(dem: np.ndarray, cellsize: float = 30.0,
                        elev_min: float = 50.0, elev_max: float = 1400.0,
                        slope_max: float = 35.0) -> np.ndarray:
    """Boolean mask of terrain where mountain settlement is plausible.

    Moderate elevation, gentle-enough slope, and not a local summit. Mirrors the
    existing GEE settlement-mask thresholds (elev 200-1400 / slope<35); elev_min
    is relaxed to 50 m so low wadi-mouth villages are not excluded.
    """
    s = slope_deg(dem, cellsize)
    ok = (dem >= elev_min) & (dem <= elev_max) & (s < slope_max)
    # reject PROMINENT peaks/ridgelines: a local maximum that also stands well
    # above its wider surroundings. Plain noise on flat ground is a local maximum
    # but has no prominence, so it is not rejected.
    local_max = ndimage.maximum_filter(dem, size=3, mode="nearest")
    wide_min = ndimage.minimum_filter(dem, size=5, mode="nearest")
    is_peak = (dem >= local_max) & ((dem - wide_min) > 10.0)
    return ok & ~is_peak


def sample_layers(points: Sequence[Tuple[float, float]],
                  layers: Dict[str, np.ndarray], transform) -> List[Dict[str, float]]:
    """Sample each named layer at each (lat, lng) point.

    `transform` is an affine.Affine mapping (col,row)->(lng,lat); we invert it to
    locate pixels. Out-of-bounds points yield NaN for that layer.
    """
    inv = ~transform
    out: List[Dict[str, float]] = []
    any_layer = next(iter(layers.values()))
    h, w = any_layer.shape
    for lat, lng in points:
        col, row = inv * (lng, lat)
        ci, ri = int(np.floor(col)), int(np.floor(row))
        rec: Dict[str, float] = {}
        for name, layer in layers.items():
            rec[name] = float(layer[ri, ci]) if (0 <= ri < h and 0 <= ci < w) else float("nan")
        out.append(rec)
    return out
