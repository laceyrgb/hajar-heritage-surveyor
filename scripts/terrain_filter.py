#!/usr/bin/env python3
"""
Terrain Habitability Filter
============================
Downloads SRTM DEM via Earth Engine, computes slope / TRI / flow accumulation,
and builds a binary habitability mask for the survey area.

Uninhabitable terrain (masked out):
  - Slope > MAX_SLOPE_DEG  (too steep for building or farming)
  - TRI   > MAX_TRI        (extremely rugged rock faces)
  - Flow accumulation > MAX_FLOW  (wadi channels / floodways)
  - Elevation outside [MIN_ELEV, MAX_ELEV]

Usage:
  python scripts/terrain_filter.py download --aoi rak_survey
  python scripts/terrain_filter.py check --candidates classifier_review.json
  python scripts/terrain_filter.py mask --output habitable_mask.tif
"""

import argparse, json, math, os, sys
import numpy as np

# ---------------------------------------------------------------------------
# Thresholds — tuned for Al Hajar foothills archaeology
# ---------------------------------------------------------------------------
MAX_SLOPE_DEG = 40       # Only filter sheer cliff faces; houses/terraces exist up to ~35°
MAX_TRI = 12             # Terrain Ruggedness Index — jagged rock walls
MAX_FLOW = 500           # Flow accumulation — wadi drainage channels
MIN_ELEV = 50            # Below 50m is coastal plain (outside AOI anyway)
MAX_ELEV = 1800          # Above 1800m is extreme summit
SCALE_M = 30             # SRTM resolution

AOI_PRESETS = {
    "rak_survey": {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2},
    "uae_hajar":  {"west": 55.9, "east": 56.4, "south": 24.9, "north": 25.6},
}

# ---------------------------------------------------------------------------
# Earth Engine — download DEM derivatives
# ---------------------------------------------------------------------------

def download_terrain_layers(aoi_key="rak_survey", output_dir="data/terrain"):
    import ee
    import rasterio
    from rasterio.transform import from_bounds

    ee.Initialize()
    bounds = AOI_PRESETS[aoi_key]
    region = ee.Geometry.Rectangle([bounds["west"], bounds["south"],
                                    bounds["east"], bounds["north"]])

    srtm = ee.Image("USGS/SRTMGL1_003")
    elevation = srtm.select("elevation").clip(region)

    slope = ee.Terrain.slope(srtm).clip(region)
    aspect = ee.Terrain.aspect(srtm).clip(region)

    # Terrain Ruggedness Index: mean absolute difference from neighbours
    # Approximated via focal stdev of elevation
    tri = elevation.focal_mean(radius=90, units="meters") \
        .subtract(elevation).abs() \
        .focal_mean(radius=90, units="meters") \
        .rename("tri")

    # Flow accumulation from the MERIT Hydro dataset (pre-computed, 90m)
    merit_flow = ee.Image("MERIT/Hydro/v1_0_1") \
        .select("upg") \
        .clip(region) \
        .rename("flow_acc")

    os.makedirs(output_dir, exist_ok=True)

    layers = {
        "elevation": elevation,
        "slope": slope.select("slope"),
        "tri": tri,
        "flow_acc": merit_flow,
    }

    # Compute pixel dimensions
    w_deg = bounds["east"] - bounds["west"]
    h_deg = bounds["north"] - bounds["south"]
    px_w = int(w_deg * 111320 / SCALE_M)
    px_h = int(h_deg * 111320 / SCALE_M)

    paths = {}
    for name, image in layers.items():
        filepath = os.path.join(output_dir, f"{name}.tif")
        if os.path.exists(filepath) and os.path.getsize(filepath) > 1000:
            print(f"  {name}: cached ({os.path.getsize(filepath)//1024}KB)")
            paths[name] = filepath
            continue

        request = {
            "expression": image,
            "fileFormat": "GEO_TIFF",
            "grid": {
                "dimensions": {"width": px_w, "height": px_h},
                "affineTransform": {
                    "scaleX": w_deg / px_w, "shearX": 0,
                    "translateX": bounds["west"],
                    "shearY": 0, "scaleY": -h_deg / px_h,
                    "translateY": bounds["north"],
                },
                "crsCode": "EPSG:4326",
            },
        }
        data = ee.data.computePixels(request)
        with open(filepath, "wb") as f:
            f.write(data)
        print(f"  {name}: downloaded ({len(data)//1024}KB, {px_w}x{px_h})")
        paths[name] = filepath

    return paths


# ---------------------------------------------------------------------------
# Build habitability mask from downloaded layers
# ---------------------------------------------------------------------------

def build_habitability_mask(terrain_dir="data/terrain", output_path=None):
    import rasterio

    paths = {
        "elevation": os.path.join(terrain_dir, "elevation.tif"),
        "slope": os.path.join(terrain_dir, "slope.tif"),
        "tri": os.path.join(terrain_dir, "tri.tif"),
        "flow_acc": os.path.join(terrain_dir, "flow_acc.tif"),
    }

    for name, p in paths.items():
        if not os.path.exists(p):
            raise FileNotFoundError(f"Missing {p} — run 'terrain_filter.py download' first")

    with rasterio.open(paths["slope"]) as ds:
        slope = ds.read(1).astype(float)
        profile = ds.profile.copy()
        transform = ds.transform
        bounds = ds.bounds

    with rasterio.open(paths["elevation"]) as ds:
        elev = ds.read(1).astype(float)

    with rasterio.open(paths["tri"]) as ds:
        tri = ds.read(1).astype(float)

    with rasterio.open(paths["flow_acc"]) as ds:
        flow_raw = ds.read(1).astype(float)
        # MERIT upg is upstream drainage area in km² — resample to match slope grid
        # If shapes differ, use nearest-neighbour resize
        if flow_raw.shape != slope.shape:
            from PIL import Image
            flow_img = Image.fromarray(flow_raw)
            flow_img = flow_img.resize((slope.shape[1], slope.shape[0]), Image.NEAREST)
            flow = np.array(flow_img)
        else:
            flow = flow_raw

    # Replace nodata / NaN
    slope = np.nan_to_num(slope, nan=90.0)
    elev = np.nan_to_num(elev, nan=0.0)
    tri = np.nan_to_num(tri, nan=999.0)
    flow = np.nan_to_num(flow, nan=0.0)

    # Build mask: 1 = habitable, 0 = uninhabitable
    habitable = np.ones_like(slope, dtype=np.uint8)
    habitable[slope > MAX_SLOPE_DEG] = 0
    habitable[tri > MAX_TRI] = 0
    habitable[flow > MAX_FLOW] = 0
    habitable[elev < MIN_ELEV] = 0
    habitable[elev > MAX_ELEV] = 0

    total = habitable.size
    hab_count = habitable.sum()
    print(f"\nHabitability mask: {hab_count}/{total} pixels habitable ({hab_count/total*100:.1f}%)")
    print(f"  Slope > {MAX_SLOPE_DEG}°:  {(slope > MAX_SLOPE_DEG).sum()} pixels removed")
    print(f"  TRI > {MAX_TRI}:       {(tri > MAX_TRI).sum()} pixels removed")
    print(f"  Flow > {MAX_FLOW}:    {(flow > MAX_FLOW).sum()} pixels removed")
    print(f"  Elev out of [{MIN_ELEV},{MAX_ELEV}]: {((elev < MIN_ELEV) | (elev > MAX_ELEV)).sum()} pixels removed")

    if output_path is None:
        output_path = os.path.join(terrain_dir, "habitable_mask.tif")

    profile.update(dtype="uint8", count=1, nodata=255)
    with rasterio.open(output_path, "w", **profile) as dst:
        dst.write(habitable, 1)
    print(f"Mask saved to: {output_path}")

    return habitable, transform, bounds


# ---------------------------------------------------------------------------
# Check candidates against mask
# ---------------------------------------------------------------------------

def check_candidates(candidates_path, terrain_dir="data/terrain"):
    import rasterio

    mask_path = os.path.join(terrain_dir, "habitable_mask.tif")
    if not os.path.exists(mask_path):
        print("Building habitability mask...")
        build_habitability_mask(terrain_dir)

    with rasterio.open(mask_path) as ds:
        mask = ds.read(1)
        transform = ds.transform

    # Also load slope and flow for diagnostics
    slope_data = None
    flow_data = None
    slope_path = os.path.join(terrain_dir, "slope.tif")
    flow_path = os.path.join(terrain_dir, "flow_acc.tif")
    if os.path.exists(slope_path):
        with rasterio.open(slope_path) as ds:
            slope_data = ds.read(1).astype(float)
    if os.path.exists(flow_path):
        with rasterio.open(flow_path) as ds:
            flow_raw = ds.read(1).astype(float)
            if flow_raw.shape != mask.shape:
                from PIL import Image
                flow_img = Image.fromarray(flow_raw)
                flow_img = flow_img.resize((mask.shape[1], mask.shape[0]), Image.NEAREST)
                flow_data = np.array(flow_img)
            else:
                flow_data = flow_raw

    with open(candidates_path) as f:
        data = json.load(f)
    candidates = data if isinstance(data, list) else data.get("detections", data.get("results", []))

    passed = []
    filtered = []

    for c in candidates:
        lat = c.get("lat", c.get("center_lat", 0))
        lng = c.get("lng", c.get("center_lng", 0))

        col = int((lng - transform.c) / transform.a)
        row = int((lat - transform.f) / transform.e)

        if 0 <= row < mask.shape[0] and 0 <= col < mask.shape[1]:
            habitable = bool(mask[row, col])
            slope_val = float(slope_data[row, col]) if slope_data is not None else None
            flow_val = float(flow_data[row, col]) if flow_data is not None else None
        else:
            habitable = False
            slope_val = None
            flow_val = None

        cid = c.get("id", f"({lat:.4f},{lng:.4f})")
        score = c.get("confidence", c.get("score", 0))

        c["terrain_habitable"] = habitable
        c["terrain_slope_deg"] = round(slope_val, 1) if slope_val is not None else None
        c["terrain_flow_acc"] = round(flow_val, 1) if flow_val is not None else None

        if habitable:
            passed.append(c)
        else:
            reasons = []
            if slope_val is not None and slope_val > MAX_SLOPE_DEG:
                reasons.append(f"slope={slope_val:.0f}°")
            if flow_val is not None and flow_val > MAX_FLOW:
                reasons.append(f"flow={flow_val:.0f}")
            filtered.append((cid, score, lat, lng, ", ".join(reasons) or "out of bounds"))

    print(f"\n{'='*80}")
    print(f"TERRAIN FILTER RESULTS")
    print(f"{'='*80}")
    print(f"  Total candidates:  {len(candidates)}")
    print(f"  PASSED (habitable): {len(passed)}")
    print(f"  FILTERED OUT:       {len(filtered)}")

    if filtered:
        print(f"\n  Filtered candidates:")
        for cid, score, lat, lng, reason in filtered:
            print(f"    {cid:<12} score={score:.3f} ({lat:.5f}, {lng:.5f}) — {reason}")

    if passed:
        print(f"\n  Surviving candidates:")
        for c in passed:
            cid = c.get("id", "?")
            score = c.get("confidence", c.get("score", 0))
            slope_v = c.get("terrain_slope_deg", "?")
            flow_v = c.get("terrain_flow_acc", "?")
            print(f"    {cid:<12} score={score:.3f} slope={slope_v}° flow={flow_v}")

    return passed, filtered


# ---------------------------------------------------------------------------
# Filter and re-export candidates
# ---------------------------------------------------------------------------

def filter_and_export(input_path, output_path, terrain_dir="data/terrain"):
    passed, _ = check_candidates(input_path, terrain_dir)

    with open(output_path, "w") as f:
        json.dump(passed, f, indent=2)
    print(f"\n{len(passed)} habitable candidates saved to: {output_path}")
    return passed


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Terrain Habitability Filter")
    sub = parser.add_subparsers(dest="cmd")

    p_dl = sub.add_parser("download", help="Download SRTM terrain layers via Earth Engine")
    p_dl.add_argument("--aoi", default="rak_survey", choices=list(AOI_PRESETS.keys()))
    p_dl.add_argument("--output", default="data/terrain")

    p_mask = sub.add_parser("mask", help="Build habitability mask from downloaded layers")
    p_mask.add_argument("--terrain-dir", default="data/terrain")
    p_mask.add_argument("--output", default=None)
    p_mask.add_argument("--max-slope", type=float, default=MAX_SLOPE_DEG)
    p_mask.add_argument("--max-tri", type=float, default=MAX_TRI)
    p_mask.add_argument("--max-flow", type=float, default=MAX_FLOW)

    p_chk = sub.add_parser("check", help="Check candidates against habitability mask")
    p_chk.add_argument("--candidates", required=True)
    p_chk.add_argument("--terrain-dir", default="data/terrain")

    p_flt = sub.add_parser("filter", help="Filter candidates and export habitable ones")
    p_flt.add_argument("--input", required=True)
    p_flt.add_argument("--output", required=True)
    p_flt.add_argument("--terrain-dir", default="data/terrain")

    args = parser.parse_args()

    if args.cmd == "download":
        print(f"Downloading terrain layers for {args.aoi}...")
        download_terrain_layers(args.aoi, args.output)

    elif args.cmd == "mask":
        build_habitability_mask(args.terrain_dir, args.output)

    elif args.cmd == "check":
        check_candidates(args.candidates, args.terrain_dir)

    elif args.cmd == "filter":
        filter_and_export(args.input, args.output, args.terrain_dir)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
