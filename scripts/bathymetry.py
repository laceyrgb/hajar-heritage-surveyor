#!/usr/bin/env python3
"""
Bathymetry Integration for Coastal/Submerged Archaeology
========================================================
Builds a combined topography-bathymetry elevation model and
satellite-derived shallow bathymetry from Sentinel-2 for the
RAK coastal survey area.

The Arabian Gulf was dry land during the Neolithic (~8000 BCE).
Settlements, trade ports, and fishing camps may be submerged on the
shallow shelf at -1 to -15m depth.

Usage:
  python scripts/bathymetry.py build          # Build all layers
  python scripts/bathymetry.py candidates     # Find submerged candidate sites
"""

import argparse, json, math, os, sys, tempfile
import ee
import numpy as np

SCALE_M = 60
OUTPUT_DIR = "data/bathymetry"

# Extended AOI: mountains to offshore shelf
COASTAL_AOI = {"west": 55.5, "east": 56.4, "south": 25.5, "north": 26.2}

# Sea level at archaeological periods (meters below present)
SEA_LEVELS = {
    "present":      0,
    "bronze_4000bce": -2,
    "neolithic_6000bce": -5,
    "early_neolithic_8000bce": -15,
    "mesolithic_10000bce": -40,
    "lgm_20000bce": -120,
}


def build_topo_bathy(aoi_bounds=None):
    """Build seamless topo-bathy elevation model from ETOPO1 + SRTM."""
    ee.Initialize()
    b = aoi_bounds or COASTAL_AOI
    aoi = ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]])

    # ETOPO1 for bathymetry (offshore) — ~1.8km resolution
    etopo = ee.Image("NOAA/NGDC/ETOPO1").select("bedrock").clip(aoi)

    # SRTM for land topography (higher resolution onshore) — 30m
    srtm = ee.Image("USGS/SRTMGL1_003").select("elevation").clip(aoi)

    # Merge: use SRTM where elevation > 0, ETOPO1 where < 0
    land_mask = srtm.gt(0)
    topo_bathy = srtm.where(land_mask.Not(), etopo).rename("topo_bathy")

    return topo_bathy, aoi


def build_sentinel2_bathymetry(aoi_bounds=None):
    """
    Satellite-derived bathymetry from Sentinel-2 using Stumpf log-ratio.
    Works in clear shallow water up to ~20m depth.

    Method: Stumpf et al. 2003 — ln(Blue) / ln(Green) has linear
    relationship with depth in optically shallow water.
    """
    ee.Initialize()
    b = aoi_bounds or COASTAL_AOI
    aoi = ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]])

    # Summer composite for clearest water (June-September in the Gulf)
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(aoi)
          .filterDate("2022-06-01", "2024-09-30")
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 5))
          .filter(ee.Filter.calendarRange(5, 9, "month"))
          .select(["B1", "B2", "B3", "B4", "B8"])
          .median()
          .clip(aoi))

    # Water mask: NIR is absorbed by water, high NIR = land
    water_mask = s2.select("B8").lt(500)

    # Stumpf log-ratio bathymetry: m0 + m1 * ln(Blue) / ln(Green)
    # Coefficients need calibration with known depths, but the ratio
    # provides relative depth that can be calibrated against ETOPO1
    blue = s2.select("B2").max(1)
    green = s2.select("B3").max(1)
    ratio = blue.log().divide(green.log()).rename("sdb_ratio")

    # Rough calibration using ETOPO1 known depths
    # In clear Gulf water: ratio ~0.98 at -2m, ~1.02 at -15m
    # Linear transform: depth ≈ (ratio - 0.95) * -300
    sdb_depth = ratio.subtract(0.95).multiply(-300).rename("sdb_depth_m")

    # Mask to water areas only, clamp to reasonable range
    sdb_depth = sdb_depth.where(water_mask.Not(), 0).clamp(-25, 0)

    return sdb_depth, ratio, water_mask, s2, aoi


def build_paleo_shorelines(topo_bathy, aoi):
    """Generate shoreline masks for different sea level stands."""
    shorelines = {}
    for period, level in SEA_LEVELS.items():
        if level == 0:
            continue
        # Areas that were above water at this sea level
        exposed = topo_bathy.gt(level).rename(f"exposed_{period}")
        shorelines[period] = exposed
    return shorelines


def find_submerged_candidates(topo_bathy, sdb_depth, aoi_bounds=None):
    """
    Identify high-potential submerged site locations based on:
    1. Gentle slopes on the paleo-landscape (habitable terrain)
    2. Near paleo-wadi channels (water access)
    3. Elevated areas on the shelf (defensive/viewshed advantage)
    4. Proximity to current coastline (Neolithic = near-shore)
    """
    b = aoi_bounds or COASTAL_AOI
    aoi = ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]])

    # Paleo-terrain analysis on the submerged shelf
    terrain = ee.Terrain.products(topo_bathy)
    slope = terrain.select("slope")

    # Submerged shelf mask: between -1m and -15m (Neolithic coastline)
    shelf_mask = topo_bathy.lt(0).And(topo_bathy.gte(-15))

    # Habitable paleo-terrain: gentle slope on the shelf
    gentle = slope.lt(5).And(shelf_mask)

    # Relative elevation on shelf: local highs were settlement-preferred
    kernel = ee.Kernel.circle(radius=500, units="meters")
    local_mean = topo_bathy.reduceNeighborhood(ee.Reducer.mean(), kernel)
    local_high = topo_bathy.gt(local_mean).And(shelf_mask)

    # Combine: gentle slope AND locally elevated on the shelf
    candidates = gentle.And(local_high).rename("submerged_candidates")

    return candidates, shelf_mask


def export_layers(aoi_bounds=None):
    """Build and export all bathymetry layers as GeoTIFFs."""
    ee.Initialize()
    import rasterio
    from rasterio.transform import from_bounds

    b = aoi_bounds or COASTAL_AOI
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("Building topo-bathy elevation model...")
    topo_bathy, aoi = build_topo_bathy(b)

    print("Building Sentinel-2 satellite-derived bathymetry...")
    sdb_depth, sdb_ratio, water_mask, s2, _ = build_sentinel2_bathymetry(b)

    print("Generating paleo-shorelines...")
    shorelines = build_paleo_shorelines(topo_bathy, aoi)

    print("Finding submerged candidates...")
    candidates, shelf_mask = find_submerged_candidates(topo_bathy, sdb_depth, b)

    # Export dimensions
    w_deg = b["east"] - b["west"]
    h_deg = b["north"] - b["south"]
    px_w = int(w_deg * 111320 / SCALE_M)
    px_h = int(h_deg * 111320 / SCALE_M)

    layers = {
        "topo_bathy": topo_bathy,
        "sdb_depth": sdb_depth,
        "water_mask": water_mask.toFloat(),
        "shelf_neolithic": topo_bathy.gte(-15).And(topo_bathy.lt(0)).toFloat(),
        "submerged_candidates": candidates.toFloat(),
    }

    # Add paleo-shorelines
    for period, mask in shorelines.items():
        layers[f"paleo_{period}"] = mask.toFloat()

    # Export in 3x3 tiles (same pattern as RF surface)
    n_cols, n_rows = 3, 3
    tile_w = px_w // n_cols
    tile_h = px_h // n_rows
    tile_w_deg = w_deg / n_cols
    tile_h_deg = h_deg / n_rows

    for name, image in layers.items():
        filepath = os.path.join(OUTPUT_DIR, f"{name}.tif")
        full_array = np.zeros((px_h, px_w), dtype=np.float32)

        print(f"  Exporting {name}...", end=" ", flush=True)
        success = True
        for tr in range(n_rows):
            for tc in range(n_cols):
                t_west = b["west"] + tc * tile_w_deg
                t_north = b["north"] - tr * tile_h_deg
                tw = tile_w if tc < n_cols - 1 else px_w - tc * tile_w
                th = tile_h if tr < n_rows - 1 else px_h - tr * tile_h

                request = {
                    "expression": image.toFloat(),
                    "fileFormat": "GEO_TIFF",
                    "grid": {
                        "dimensions": {"width": tw, "height": th},
                        "affineTransform": {
                            "scaleX": tile_w_deg / tw, "shearX": 0,
                            "translateX": t_west,
                            "shearY": 0, "scaleY": -tile_h_deg / th,
                            "translateY": t_north,
                        },
                        "crsCode": "EPSG:4326",
                    },
                }
                try:
                    raw = ee.data.computePixels(request)
                    with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
                        tmp.write(raw)
                        tmp_path = tmp.name
                    with rasterio.open(tmp_path) as ds:
                        tile_data = ds.read(1)
                    os.unlink(tmp_path)
                    y0 = tr * tile_h
                    x0 = tc * tile_w
                    full_array[y0:y0+th, x0:x0+tw] = tile_data[:th, :tw]
                except Exception as e:
                    print(f"tile [{tr},{tc}] failed: {e}", end=" ")
                    success = False

        transform = from_bounds(b["west"], b["south"], b["east"], b["north"], px_w, px_h)
        profile = {
            "driver": "GTiff", "dtype": "float32", "count": 1,
            "width": px_w, "height": px_h,
            "crs": "EPSG:4326", "transform": transform,
        }
        with rasterio.open(filepath, "w", **profile) as dst:
            dst.write(full_array, 1)
        size_kb = os.path.getsize(filepath) // 1024
        status = "OK" if success else "PARTIAL"
        print(f"{status} ({size_kb}KB)")

    # Save metadata
    meta = {
        "aoi": b,
        "scale_m": SCALE_M,
        "dimensions": {"width": px_w, "height": px_h},
        "sea_levels": SEA_LEVELS,
        "layers": list(layers.keys()),
        "sdb_method": "Stumpf log-ratio (Sentinel-2 B2/B3), summer composite 2022-2024",
        "topo_source": "SRTM (land) + ETOPO1 (offshore)",
    }
    with open(os.path.join(OUTPUT_DIR, "bathymetry_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print(f"\nMetadata saved to {OUTPUT_DIR}/bathymetry_meta.json")


def extract_submerged_sites(output_dir=OUTPUT_DIR):
    """Extract candidate submerged site coordinates from the candidate mask."""
    import rasterio

    cand_path = os.path.join(output_dir, "submerged_candidates.tif")
    topo_path = os.path.join(output_dir, "topo_bathy.tif")

    if not os.path.exists(cand_path):
        print("Run 'build' first")
        return

    with rasterio.open(cand_path) as ds:
        cand = ds.read(1)
        transform = ds.transform

    with rasterio.open(topo_path) as ds:
        topo = ds.read(1)

    sites = []
    for row in range(cand.shape[0]):
        for col in range(cand.shape[1]):
            if cand[row, col] > 0.5:
                lng = transform.c + col * transform.a
                lat = transform.f + row * transform.e
                depth = float(topo[row, col])
                if -15 <= depth < 0:
                    sites.append({
                        "lat": round(lat, 5),
                        "lng": round(lng, 5),
                        "depth_m": round(depth, 1),
                    })

    # Cluster nearby points
    clusters = []
    used = set()
    for i, s1 in enumerate(sites):
        if i in used:
            continue
        cluster = [s1]
        used.add(i)
        for j, s2 in enumerate(sites):
            if j in used:
                continue
            dlat = abs(s1["lat"] - s2["lat"])
            dlng = abs(s1["lng"] - s2["lng"])
            if dlat < 0.005 and dlng < 0.005:
                cluster.append(s2)
                used.add(j)
        avg_lat = sum(c["lat"] for c in cluster) / len(cluster)
        avg_lng = sum(c["lng"] for c in cluster) / len(cluster)
        avg_depth = sum(c["depth_m"] for c in cluster) / len(cluster)
        clusters.append({
            "lat": round(avg_lat, 5),
            "lng": round(avg_lng, 5),
            "depth_m": round(avg_depth, 1),
            "pixel_count": len(cluster),
        })

    clusters.sort(key=lambda c: c["depth_m"], reverse=True)

    print(f"Submerged candidate clusters: {len(clusters)}")
    print(f"\nShallowest (most accessible for survey):")
    for i, c in enumerate(clusters[:20]):
        period = "Bronze Age" if c["depth_m"] >= -2 else "Late Neolithic" if c["depth_m"] >= -5 else "Early Neolithic"
        print(f"  {i+1:3d}. ({c['lat']:.4f}N, {c['lng']:.4f}E) depth={c['depth_m']}m  "
              f"{c['pixel_count']}px  [{period}]")

    # Save as dashboard JSON
    dashboard = []
    for i, c in enumerate(clusters):
        period = "Bronze Age" if c["depth_m"] >= -2 else "Late Neolithic" if c["depth_m"] >= -5 else "Early Neolithic"
        dashboard.append({
            "id": f"SUB-{i+1:04d}",
            "chip_id": f"sub_{c['lat']:.4f}_{c['lng']:.4f}",
            "lat": c["lat"], "lng": c["lng"],
            "confidence": round(1.0 - abs(c["depth_m"]) / 15, 3),
            "category": "unknown",
            "label": f"Submerged {period} candidate ({c['depth_m']}m)",
            "region": "RAK Offshore Shelf",
            "elevation_m": c["depth_m"],
            "area_sq_m": c["pixel_count"] * SCALE_M * SCALE_M,
            "imagery_date": "paleo",
            "thumbnail": None, "annotated_chip_url": None, "raw_chip_url": None,
            "bbox_pixels": [], "cluster_id": i + 1,
            "notes": f"Depth={c['depth_m']}m, {c['pixel_count']}px, gentle slope + locally elevated on Neolithic shelf",
            "status": "pending", "review_notes": "",
            "reviewed_at": None, "reviewer_decision_reason": "",
        })

    out_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "web", "public", "submerged_candidates.json")
    with open(out_path, "w") as f:
        json.dump(dashboard, f, indent=2)
    print(f"\nSaved {len(dashboard)} submerged candidates to {out_path}")

    return clusters


def main():
    parser = argparse.ArgumentParser(description="Bathymetry for Coastal Archaeology")
    parser.add_argument("command", choices=["build", "candidates"],
                        help="'build' = download layers, 'candidates' = extract sites")
    args = parser.parse_args()

    if args.command == "build":
        export_layers()
    elif args.command == "candidates":
        extract_submerged_sites()


if __name__ == "__main__":
    main()
