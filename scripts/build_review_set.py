#!/usr/bin/env python3
"""Turn raw interior-sweep detections into a reviewable candidate set.

Fixes the two ground-truthing failures:
  1. COVERAGE — uses the full-interior sweep, not one block.
  2. RANKING  — orders candidates by proximity to KNOWN sites (new settlements
     cluster near known ones; this is the prior that actually uses ground truth),
     then by fusion confidence. Known sites are SEEDED as tier-S anchors so the
     expert is not hunting for them.

Writes web/public/candidates_musandam.json (dashboard shape) +
data/known_neighborhoods/all_detections.geojson (full record).

Usage: python scripts/build_review_set.py [--top 1500] [--sep 60] [--near 500]
"""
import argparse, json, math, os, sys
import numpy as np
import rasterio

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import water_prior as wp
import training_sites_database as tdb

DET_JSONL = "data/known_neighborhoods/detections.jsonl"
OUT_JSON = "web/public/candidates_musandam.json"
OUT_GEOJSON = "data/known_neighborhoods/all_detections.geojson"
M_LAT = 111320.0


def _known_sites(b):
    sites = [s for s in tdb.get_all_sites()
             if (s.get("category_name") == "stone_settlement" or s.get("category") == 0)
             and b.left <= s["lng"] <= b.right and b.bottom <= s["lat"] <= b.top]
    return sites


def _nearest_km_dist(lat, lng, sites_arr):
    if len(sites_arr) == 0:
        return 9e9
    dlat = (sites_arr[:, 0] - lat) * M_LAT
    dlng = (sites_arr[:, 1] - lng) * M_LAT * math.cos(math.radians(lat))
    return float(np.min(np.hypot(dlat, dlng)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=1500, help="max review candidates")
    ap.add_argument("--sep", type=float, default=60.0, help="spatial dedupe metres")
    ap.add_argument("--near", type=float, default=500.0,
                    help="metres: candidates within this of a known site rank first")
    ap.add_argument("--diverse", action="store_true",
                    help="select for spatial+terrain DIVERSITY (coverage/versatility) "
                         "instead of proximity to known sites")
    ap.add_argument("--grid-m", type=float, default=300.0,
                    help="diversity grid cell size (metres); 1 candidate kept per "
                         "cell x elevation-band to spread coverage")
    a = ap.parse_args()

    ds = rasterio.open("data/terrain/elevation.tif")
    dem = ds.read(1).astype(float)
    transform = ds.transform
    suit = wp.terrain_suitability(dem, 30.0).astype(float)
    priors = {"terrain_suit": suit}

    # combine all available sweep sources for maximum coverage
    sources = [p for p in ["data/known_neighborhoods/detections.jsonl",
                           "data/interior_sweep/detections.jsonl"] if os.path.exists(p)]
    seen = set()
    dets = []
    for src in sources:
        n0 = len(dets)
        for line in open(src):
            d = json.loads(line)
            key = (round(d["lat"], 5), round(d["lng"], 5))
            if key in seen:
                continue
            seen.add(key)
            dets.append(d)
        print(f"  {src}: +{len(dets)-n0} new")
    print(f"raw detections (combined, deduped): {len(dets)}")

    sites = _known_sites(ds.bounds)
    sites_arr = np.array([[s["lat"], s["lng"]] for s in sites]) if sites else np.empty((0, 2))
    print(f"known sites seeded as tier-S anchors: {len(sites)}")

    # terrain gate + per-detection elevation + nearest-known distance
    inv = ~transform
    h, w = suit.shape
    for d in dets:
        col, row = inv * (d["lng"], d["lat"])
        ci, ri = int(col), int(row)
        ok = 0 <= ri < h and 0 <= ci < w
        d["_suit"] = float(suit[ri, ci]) if ok else 0.0
        d["_elev"] = float(dem[ri, ci]) if ok else 0.0
        d["_near"] = _nearest_km_dist(d["lat"], d["lng"], sites_arr)
    dets = [d for d in dets if d["_suit"] > 0]
    print(f"after terrain gate: {len(dets)}")

    if a.diverse:
        # DIVERSITY selection: spread across the region (spatial grid) and across
        # terrain CONTEXT (200m elevation bands) so the dataset spans the varied
        # conditions — ophiolite ridges, mid-slopes, basin floors — rather than
        # clustering near known sites. One best-scoring candidate per
        # (grid-cell x elevation-band) cell.
        cos_lat = math.cos(math.radians(np.mean([d["lat"] for d in dets]) if dets else 26.0))
        gl = a.grid_m / M_LAT
        gw = a.grid_m / (M_LAT * cos_lat)
        best = {}
        for d in dets:
            cell = (int(d["lat"] / gl), int(d["lng"] / gw), int(d["_elev"] // 200))
            if cell not in best or d["score"] > best[cell]["score"]:
                best[cell] = d
        kept = sorted(best.values(), key=lambda d: (-d["score"]))
        if len(kept) > a.top:
            # keep spatial spread: stride-sample instead of truncating a corner
            idx = np.linspace(0, len(kept) - 1, a.top).astype(int)
            kept = [kept[i] for i in idx]
        bands = sorted(set(int(d["_elev"] // 200) * 200 for d in kept))
        print(f"DIVERSITY set: {len(kept)} candidates across {len(best)} grid x "
              f"elevation cells; elevation bands {bands[0]}-{bands[-1]}m")
    else:
        # proximity selection: near-known first (legacy ground-truthing mode)
        dets.sort(key=lambda d: (0 if d["_near"] <= a.near else 1, -d["score"], d["_near"]))
        kept = []
        for d in dets:
            ok = True
            for k in kept:
                dy = (d["lat"] - k["lat"]) * M_LAT
                dx = (d["lng"] - k["lng"]) * M_LAT * math.cos(math.radians(d["lat"]))
                if math.hypot(dx, dy) < a.sep:
                    ok = False
                    break
            if ok:
                kept.append(d)
            if len(kept) >= a.top:
                break
        near_n = sum(1 for d in kept if d["_near"] <= a.near)
        print(f"review candidates: {len(kept)} ({near_n} within {a.near:.0f}m of a known site)")

    # build dashboard records: known sites as tier-S anchors, then candidates
    records = []
    for i, s in enumerate(sites):
        records.append({
            "id": f"ANCHOR-{i+1:04d}", "lat": round(s["lat"], 6), "lng": round(s["lng"], 6),
            "confidence": 1.0, "category": 0, "category_name": "stone_settlement",
            "label": f"KNOWN SITE: {s.get('name','')[:48]}", "region": "Musandam (known)",
            "status": "confirmed", "tier": "S", "notes": "Expert-known anchor site",
        })
    for i, d in enumerate(kept):
        records.append({
            "id": f"GT-{i+1:04d}", "lat": d["lat"], "lng": d["lng"],
            "confidence": round(float(d["score"]), 3),
            "category": 0, "category_name": "stone_settlement",
            "label": f"Candidate ({d['length_m']}x{d['width_m']}m)",
            "region": "Musandam interior", "area_sq_m": d["area_m2"],
            "status": "pending", "polygon": d["poly"],
            "elevation_m": round(d.get("_elev", 0)),
            "notes": (f"elev {int(d.get('_elev',0))}m"
                      + (f", {int(d['_near'])}m from known" if d.get("_near", 9e9) < 9e8 else "")),
        })
    json.dump(records, open(OUT_JSON, "w"), indent=1)
    print(f"wrote {len(records)} dashboard records -> {OUT_JSON}")

    # full geojson record of every gated detection (not just the review top-N)
    feats = [{"type": "Feature",
              "geometry": {"type": "Polygon", "coordinates": [d["poly"]]},
              "properties": {"lat": d["lat"], "lng": d["lng"], "score": d["score"],
                             "area_sq_m": d["area_m2"], "near_known_m": round(d["_near"], 1)}}
             for d in dets]
    json.dump({"type": "FeatureCollection", "features": feats}, open(OUT_GEOJSON, "w"))
    print(f"wrote {len(feats)} gated detections -> {OUT_GEOJSON}")


if __name__ == "__main__":
    main()
