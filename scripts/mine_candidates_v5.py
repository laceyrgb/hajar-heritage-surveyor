#!/usr/bin/env python3
"""
Mine fresh archaeological candidates from the v5 RF probability surface.

Filters:
  - P >= 0.40
  - slope < 40 degrees (sampled from data/terrain/slope.tif)
  - > 300 m from any already-reviewed coordinate
Clusters surviving pixels into ~150 candidates (highest-probability seeds,
greedy spatial separation), matches each to the nearest training site, and
writes web/public/candidates_mountain_v5.json with IDs RF5-0001 ...
"""

import json
import math
import sys

import numpy as np
import rasterio

PROB_SRC = "data/rf_surface/probability_surface.tif"
SLOPE_SRC = "data/terrain/slope.tif"
REVIEWED = "ops/cycles/cycle-002/review/reviewed_all_rounds.json"
OUT = "web/public/candidates_mountain_v5.json"

P_MIN = 0.40
SLOPE_MAX = 40.0
REVIEW_EXCLUDE_M = 300.0
TARGET_CANDIDATES = 150
# Minimum spatial separation between candidate seeds (cluster radius).
CLUSTER_SEP_M = 250.0

sys.path.insert(0, ".")
from training_sites_database import get_all_sites  # noqa: E402


def haversine_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in meters between two points (scalar)."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlam / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def main():
    # ---- Load probability surface ----
    with rasterio.open(PROB_SRC) as ds:
        prob = ds.read(1).astype(np.float32)
        prob = np.nan_to_num(prob, nan=0.0, posinf=0.0, neginf=0.0)
        prob_transform = ds.transform
        h, w = prob.shape
    print(f"Probability surface: {h}x{w}, max={prob.max():.3f}")

    # ---- Load slope (separate resolution; sample by geo coord) ----
    slope_ds = rasterio.open(SLOPE_SRC)
    slope_arr = slope_ds.read(1).astype(np.float32)
    slope_arr = np.nan_to_num(slope_arr, nan=90.0, posinf=90.0, neginf=90.0)

    def sample_slope(lat, lng):
        try:
            row, col = slope_ds.index(lng, lat)
        except Exception:
            return 90.0
        if 0 <= row < slope_arr.shape[0] and 0 <= col < slope_arr.shape[1]:
            return float(slope_arr[row, col])
        return 90.0

    # ---- Load reviewed coordinates ----
    with open(REVIEWED) as f:
        reviewed_doc = json.load(f)
    reviewed = reviewed_doc.get("detections", [])
    reviewed_pts = [
        (d["lat"], d["lng"])
        for d in reviewed
        if d.get("lat") is not None and d.get("lng") is not None
    ]
    print(f"Reviewed coordinates: {len(reviewed_pts)}")
    rev_lat = np.array([p[0] for p in reviewed_pts])
    rev_lng = np.array([p[1] for p in reviewed_pts])

    # Degree-box pre-filter for the 300 m exclusion (fast reject before haversine).
    # ~1 deg lat = 111320 m; lng scaled by cos(lat).
    deg_lat_pad = REVIEW_EXCLUDE_M / 111320.0

    def near_reviewed(lat, lng):
        if rev_lat.size == 0:
            return False
        cos_lat = math.cos(math.radians(lat))
        deg_lng_pad = REVIEW_EXCLUDE_M / (111320.0 * max(cos_lat, 1e-6))
        box = (np.abs(rev_lat - lat) <= deg_lat_pad) & (
            np.abs(rev_lng - lng) <= deg_lng_pad
        )
        if not box.any():
            return False
        idx = np.where(box)[0]
        for i in idx:
            if haversine_m(lat, lng, rev_lat[i], rev_lng[i]) < REVIEW_EXCLUDE_M:
                return True
        return False

    # ---- Candidate pixel pool: P >= P_MIN, sorted high->low ----
    ys, xs = np.where(prob >= P_MIN)
    pvals = prob[ys, xs]
    order = np.argsort(-pvals)
    ys, xs, pvals = ys[order], xs[order], pvals[order]
    print(f"Pixels with P >= {P_MIN}: {len(ys)}")

    # ---- Greedy clustering with spatial separation + filters ----
    seeds = []  # list of (lat, lng, P)
    sep_deg_lat = CLUSTER_SEP_M / 111320.0

    for y, x, p in zip(ys, xs, pvals):
        if len(seeds) >= TARGET_CANDIDATES:
            break
        lng, lat = rasterio.transform.xy(prob_transform, int(y), int(x))
        # slope filter
        slp = sample_slope(lat, lng)
        if slp >= SLOPE_MAX:
            continue
        # reviewed-exclusion filter
        if near_reviewed(lat, lng):
            continue
        # cluster-separation: skip if too close to an existing seed
        too_close = False
        cos_lat = math.cos(math.radians(lat))
        sep_deg_lng = CLUSTER_SEP_M / (111320.0 * max(cos_lat, 1e-6))
        for (slat, slng, _sp, _ss) in seeds:
            if abs(slat - lat) <= sep_deg_lat and abs(slng - lng) <= sep_deg_lng:
                if haversine_m(lat, lng, slat, slng) < CLUSTER_SEP_M:
                    too_close = True
                    break
        if too_close:
            continue
        seeds.append((lat, lng, float(p), slp))

    print(f"Clustered candidates: {len(seeds)}")

    # ---- Nearest training site for each ----
    sites = get_all_sites()

    def nearest_site(lat, lng):
        best, best_d = None, float("inf")
        for s in sites:
            d = haversine_m(lat, lng, s["lat"], s["lng"])
            if d < best_d:
                best_d, best = d, s
        return best, best_d

    candidates = []
    for i, (lat, lng, p, slp) in enumerate(seeds, start=1):
        site, dist = nearest_site(lat, lng)
        cid = f"RF5-{i:04d}"
        candidates.append(
            {
                "id": cid,
                "chip_id": f"rf5_{lat:.4f}_{lng:.4f}",
                "cluster_id": i,
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "confidence": round(p, 4),
                "category": "unknown",
                "elevation_m": 0,
                "area_sq_m": 0,
                "imagery_date": "2026-05",
                "label": f"RF5 candidate (P={p:.3f})",
                "notes": (
                    f"v5 RF (1075-sample) P={p:.4f}, slope={slp:.1f}deg, "
                    f"{dist:.0f}m from {site['category_name']}: {site['name']}"
                ),
                "nearest_site": {
                    "name": site["name"],
                    "category": site["category"],
                    "category_name": site["category_name"],
                    "country": site["country"],
                    "lat": site["lat"],
                    "lng": site["lng"],
                    "distance_m": round(dist, 1),
                },
                "slope_deg": round(slp, 2),
                "status": "new",
                "annotated_chip_url": None,
                "raw_chip_url": None,
                "thumbnail": None,
                "region": "RAK Foothills",
            }
        )

    with open(OUT, "w") as f:
        json.dump(candidates, f, indent=2)
    slope_ds.close()

    print(f"\nSaved {len(candidates)} candidates -> {OUT}")
    if candidates:
        print(f"  P range: {candidates[-1]['confidence']:.3f} .. {candidates[0]['confidence']:.3f}")


if __name__ == "__main__":
    main()
