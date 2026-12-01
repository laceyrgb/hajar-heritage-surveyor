"""
============================================================================
HAJAR HERITAGE SURVEYOR — Stage 1B: Enhanced Imagery Acquisition
============================================================================
UPGRADED based on:
  - Birkenfeld/Khabarova 2026 PLOS ONE (Rujm el-Hiri multi-temporal method)
  - Saruq Al-Hadid SAR detection study (Francis et al. 2023)
  - EAMENA ML Change Detection pipeline (Oxford, GEE-based)
  - Berganzo-Besga 2021 (10k tumuli detection with Sentinel-2 temporal)

NEW FEATURES:
  1. Multi-temporal seasonal compositing (Israeli method)
  2. Sentinel-1 SAR integration (subsurface penetration)
  3. Multi-year temporal stacking (reveals persistent features)
  4. Enhanced spectral indices for archaeology
  5. Texture/morphological feature extraction

PREREQUISITES:
  pip install earthengine-api geemap rasterio numpy --break-system-packages
  earthengine authenticate

USAGE:
  # Standard multi-temporal composite (recommended)
  python 01b_enhanced_imagery.py --output ./tiles --mode multitemporal

  # With SAR integration
  python 01b_enhanced_imagery.py --output ./tiles --mode multitemporal --sar

  # Full archaeological stack (all channels)
  python 01b_enhanced_imagery.py --output ./tiles --mode full-stack --sar
============================================================================
"""

import ee
import os
import json
import argparse
import requests
from datetime import datetime


# ============================================================================
# AOI (same as before, but now supports any region)
# ============================================================================
AOI_PRESETS = {
    "uae_hajar": {"west": 55.9, "east": 56.4, "south": 24.9, "north": 25.6,
                  "name": "UAE Al Hajar Mountains"},
    "oman_hajar": {"west": 56.5, "east": 59.5, "south": 22.5, "north": 24.5,
                   "name": "Oman Al Hajar Range"},
    "golan": {"west": 35.6, "east": 35.9, "south": 32.7, "north": 33.1,
              "name": "Golan Heights (Rujm el-Hiri region)"},
    "alula": {"west": 37.8, "east": 38.1, "south": 26.5, "north": 26.9,
              "name": "AlUla/Hegra (Saudi Arabia)"},
    "bahrain": {"west": 50.4, "east": 50.7, "south": 25.9, "north": 26.3,
                "name": "Bahrain (Dilmun Burial Mounds)"},
    "jebel_akhdar": {"west": 57.2, "east": 57.8, "south": 22.9, "north": 23.2,
                     "name": "Jebel Akhdar (Oman terraces)"},
    "rak_survey": {"west": 56.0, "east": 56.3, "south": 25.9, "north": 26.2,
                   "name": "RAK Foothills Survey (laceyrgb 2026)"},
}


def get_aoi(preset_name=None, bounds=None):
    """Get AOI geometry from preset or custom bounds."""
    if bounds:
        b = bounds
    elif preset_name and preset_name in AOI_PRESETS:
        b = AOI_PRESETS[preset_name]
    else:
        b = AOI_PRESETS["uae_hajar"]
    return ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]]), b


# ============================================================================
# MULTI-TEMPORAL SENTINEL-2 COMPOSITING
# (Birkenfeld/Khabarova 2026 method — seasonal stacking)
# ============================================================================

def get_multitemporal_composite(aoi_geom, year_start=2020, year_end=2025,
                                 cloud_max=15):
    """
    Multi-temporal Sentinel-2 composite using the Israeli archaeological method.

    Key insight from Birkenfeld et al.: stacking images from different seasons
    and years reveals features invisible in any single pass. Stone structures
    appear differently in:
      - Summer (dry): maximum contrast, stone vs. bare soil
      - Winter (wet): vegetation marks around old irrigation
      - Spring: crop marks reveal buried features
      - Multi-year: persistent features stand out from transient noise

    Returns: ee.Image with bands for each seasonal composite + temporal indices
    """
    # Define seasonal windows (adjusted for Arabian Peninsula)
    seasons = {
        "summer": {"start_month": 5, "end_month": 9},   # Hot dry — max stone contrast
        "winter": {"start_month": 11, "end_month": 3},   # Cool wet — vegetation marks
        "spring": {"start_month": 3, "end_month": 5},    # Green-up — crop marks
        "autumn": {"start_month": 9, "end_month": 11},   # Transition
    }

    base_bands = ["B2", "B3", "B4", "B8", "B11", "B12"]
    all_seasonal = []

    for season_name, months in seasons.items():
        # Collect across multiple years for each season
        images = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED") \
            .filterBounds(aoi_geom) \
            .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max)) \
            .select(base_bands)

        # Handle cross-year winter (Nov-Mar)
        if months["start_month"] > months["end_month"]:
            season_images = ee.ImageCollection([])
            for year in range(year_start, year_end + 1):
                part1 = images.filterDate(f"{year}-{months['start_month']:02d}-01",
                                          f"{year}-12-31")
                part2 = images.filterDate(f"{year+1}-01-01",
                                          f"{year+1}-{months['end_month']:02d}-28")
                season_images = season_images.merge(part1).merge(part2)
        else:
            season_images = ee.ImageCollection([])
            for year in range(year_start, year_end + 1):
                filtered = images.filterDate(
                    f"{year}-{months['start_month']:02d}-01",
                    f"{year}-{months['end_month']:02d}-28"
                )
                season_images = season_images.merge(filtered)

        # Create median composite for this season
        seasonal_median = season_images.median()

        # Rename bands with season prefix
        renamed = seasonal_median.select(base_bands).rename(
            [f"{season_name}_{b}" for b in base_bands]
        )
        all_seasonal.append(renamed)

    # Stack all seasons into single multi-band image
    stacked = all_seasonal[0]
    for img in all_seasonal[1:]:
        stacked = stacked.addBands(img)

    # ---- ARCHAEOLOGICAL ENHANCEMENT INDICES ----

    # Overall median (all seasons combined)
    all_time = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
                .filterBounds(aoi_geom)
                .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
                .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max))
                .select(base_bands)
                .median())

    # NDVI
    ndvi = all_time.normalizedDifference(["B8", "B4"]).rename("NDVI_alltime")

    # Bare Soil Index (highlights exposed stone/ruins)
    bsi = all_time.expression(
        "((SWIR1 + RED) - (NIR + BLUE)) / ((SWIR1 + RED) + (NIR + BLUE))",
        {"SWIR1": all_time.select("B11"), "RED": all_time.select("B4"),
         "NIR": all_time.select("B8"), "BLUE": all_time.select("B2")}
    ).rename("BSI")

    # Clay Minerals Ratio (SWIR1/SWIR2 — sensitive to construction materials)
    clay = all_time.select("B11").divide(all_time.select("B12").add(0.001)).rename("CLAY")

    # Iron Oxide Index (Red/Blue — ancient structures accumulate iron)
    iron = all_time.select("B4").divide(all_time.select("B2").add(0.001)).rename("IRON")

    # Temporal NDVI variance (high variance = seasonal vegetation = possible old irrigation)
    summer_ndvi = stacked.normalizedDifference(
        ["summer_B8", "summer_B4"]).rename("summer_NDVI")
    winter_ndvi = stacked.normalizedDifference(
        ["winter_B8", "winter_B4"]).rename("winter_NDVI")
    ndvi_diff = winter_ndvi.subtract(summer_ndvi).rename("NDVI_seasonal_diff")

    stacked = (stacked
               .addBands(ndvi).addBands(bsi).addBands(clay)
               .addBands(iron).addBands(ndvi_diff)
               .addBands(summer_ndvi).addBands(winter_ndvi))

    return stacked


# ============================================================================
# SENTINEL-1 SAR INTEGRATION
# (Saruq Al-Hadid method — subsurface penetration in arid environments)
# ============================================================================

def get_sar_composite(aoi_geom, year_start=2020, year_end=2025):
    """
    Sentinel-1 C-band SAR composite for subsurface feature detection.

    SAR penetrates dry sand/soil cover and reveals buried structures.
    The Dubai/Saruq Al-Hadid study proved this works for archaeological
    detection in arid Gulf environments.

    Returns: ee.Image with VV, VH polarizations and derived indices
    """
    sar = (ee.ImageCollection("COPERNICUS/S1_GRD")
           .filterBounds(aoi_geom)
           .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
           .select(["VV", "VH"]))

    # Separate ascending and descending passes (different shadow angles)
    ascending = sar.filter(ee.Filter.eq("orbitProperties_pass", "ASCENDING")).median()
    descending = sar.filter(ee.Filter.eq("orbitProperties_pass", "DESCENDING")).median()
    combined = sar.median()

    # VV/VH ratio — sensitive to surface roughness (stone vs soil)
    vv_vh_ratio = combined.select("VV").subtract(combined.select("VH")).rename("VV_VH_ratio")

    # Cross-pol ratio (useful for structure detection)
    cross_ratio = combined.select("VH").divide(combined.select("VV").add(0.001)).rename("cross_ratio")

    # Temporal SAR variance (persistent structures have low variance)
    vv_std = sar.select("VV").reduce(ee.Reducer.stdDev()).rename("VV_temporal_std")

    result = (combined.rename(["SAR_VV", "SAR_VH"])
              .addBands(vv_vh_ratio)
              .addBands(cross_ratio)
              .addBands(vv_std)
              .addBands(ascending.select("VV").rename("SAR_VV_asc"))
              .addBands(descending.select("VV").rename("SAR_VV_desc")))

    return result


# ============================================================================
# TERRAIN (Enhanced — slope, aspect, TPI, TRI)
# ============================================================================

def get_enhanced_terrain(aoi_geom):
    """
    Enhanced terrain layers for archaeological site filtering.
    Adds Topographic Position Index (TPI) and Terrain Ruggedness Index (TRI)
    which correlate strongly with settlement site selection.
    """
    dem = ee.Image("USGS/SRTMGL1_003").clip(aoi_geom)
    terrain = ee.Terrain.products(dem)

    elevation = terrain.select("elevation")
    slope = terrain.select("slope")
    aspect = terrain.select("aspect")

    # Topographic Position Index — hilltops (positive) vs valleys (negative)
    # Archaeological settlements often on positive TPI (ridgelines, hilltops)
    kernel = ee.Kernel.circle(radius=300, units="meters")
    mean_elev = elevation.reduceNeighborhood(ee.Reducer.mean(), kernel)
    tpi = elevation.subtract(mean_elev).rename("TPI")

    # Terrain Ruggedness Index — smoother areas preferred for settlement
    tri = elevation.reduceNeighborhood(ee.Reducer.stdDev(), kernel).rename("TRI")

    return (elevation.addBands(slope).addBands(aspect)
            .addBands(tpi).addBands(tri))


# ============================================================================
# FULL ARCHAEOLOGICAL STACK BUILDER
# ============================================================================

def build_full_stack(aoi_geom, include_sar=True,
                     year_start=2020, year_end=2025):
    """
    Build the complete multi-source archaeological detection stack.

    Output bands (up to 35+ channels):
      - 4 seasons × 6 bands = 24 Sentinel-2 seasonal bands
      - 7 archaeological indices (NDVI, BSI, Clay, Iron, seasonal diff, etc.)
      - 7 SAR channels (VV, VH, ratios, temporal std, asc/desc)
      - 5 terrain channels (elevation, slope, aspect, TPI, TRI)
      Total: ~43 bands
    """
    print("Building multi-temporal Sentinel-2 composite...")
    s2_stack = get_multitemporal_composite(aoi_geom, year_start, year_end)
    print(f"  S2 bands: {s2_stack.bandNames().size().getInfo()}")

    print("Building enhanced terrain layers...")
    terrain = get_enhanced_terrain(aoi_geom)
    print(f"  Terrain bands: {terrain.bandNames().size().getInfo()}")

    full_stack = s2_stack.addBands(terrain)

    if include_sar:
        print("Building Sentinel-1 SAR composite...")
        sar = get_sar_composite(aoi_geom, year_start, year_end)
        print(f"  SAR bands: {sar.bandNames().size().getInfo()}")
        full_stack = full_stack.addBands(sar)

    total_bands = full_stack.bandNames().size().getInfo()
    print(f"\nFull archaeological stack: {total_bands} bands")
    return full_stack


# ============================================================================
# DOWNLOAD HELPERS
# ============================================================================

def generate_grid(bounds, grid_size_deg=0.05):
    """Split AOI into grid cells."""
    tiles = []
    lat = bounds["south"]
    idx = 0
    while lat < bounds["north"]:
        lng = bounds["west"]
        while lng < bounds["east"]:
            tiles.append({
                "id": f"tile_{idx:04d}",
                "bounds": [lng, lat, lng + grid_size_deg, lat + grid_size_deg],
                "center_lat": round(lat + grid_size_deg / 2, 4),
                "center_lng": round(lng + grid_size_deg / 2, 4),
                "index": idx,
            })
            lng += grid_size_deg
            idx += 1
        lat += grid_size_deg
    return tiles


def download_tile(image, tile, output_dir, scale=10, bands=None):
    """Download a single tile as GeoTIFF using computePixels API (full resolution).
    
    Falls back to getDownloadUrl for older ee versions.
    """
    bounds = tile["bounds"]
    region = ee.Geometry.Rectangle(bounds)
    filename = f"{tile['id']}.tif"
    filepath = os.path.join(output_dir, filename)

    if os.path.exists(filepath) and os.path.getsize(filepath) > 1000:
        return filepath

    # Select bands if specified
    img = image.select(bands) if bands else image
    img = img.clip(region)

    try:
        # computePixels — full-resolution download (ee >= 1.5)
        w = bounds[2] - bounds[0]  # deg width
        h = bounds[3] - bounds[1]  # deg height
        # Approx: 1 deg ≈ 111320 m at this latitude
        px_w = int(w * 111320 / scale)
        px_h = int(h * 111320 / scale)
        px_w = max(px_w, 64)
        px_h = max(px_h, 64)

        request = {
            "expression": img,
            "fileFormat": "GEO_TIFF",
            "grid": {
                "dimensions": {"width": px_w, "height": px_h},
                "affineTransform": {
                    "scaleX": w / px_w, "shearX": 0,
                    "translateX": bounds[0],
                    "shearY": 0, "scaleY": -h / px_h,
                    "translateY": bounds[3],
                },
                "crsCode": "EPSG:4326",
            },
        }
        data = ee.data.computePixels(request)
        with open(filepath, "wb") as f:
            f.write(data)

        size_kb = len(data) / 1024
        print(f"  OK {tile['id']} ({px_w}x{px_h}, {size_kb:.0f}KB)")
        return filepath

    except Exception as e1:
        # Fallback: old getDownloadUrl path
        try:
            url = image.getDownloadUrl({
                "region": region, "scale": scale,
                "format": "GEO_TIFF", "filePerBand": False,
            })
            if bands:
                url = image.getDownloadUrl({
                    "region": region, "scale": scale,
                    "format": "GEO_TIFF", "filePerBand": False,
                    "bands": bands,
                })
            response = requests.get(url, timeout=180)
            response.raise_for_status()
            with open(filepath, "wb") as f:
                f.write(response.content)
            size_kb = len(response.content) / 1024
            print(f"  OK {tile['id']} (fallback, {size_kb:.0f}KB)")
            return filepath
        except Exception as e2:
            print(f"  FAIL {tile['id']}: computePixels={str(e1)[:60]} ; fallback={str(e2)[:60]}")
            return None


# ============================================================================
# QUICK-EXPORT BAND SELECTIONS
# ============================================================================

# For training: 11-band subset that fits GEE free-tier download limits.
# 20-band requests hit "User memory limit exceeded" on 0.05° tiles at 10m.
TRAINING_BANDS = [
    # Summer RGB + NIR (best stone contrast)
    "summer_B4", "summer_B3", "summer_B2", "summer_B8",
    # Winter RGB + NIR (vegetation/seasonal marks)
    "winter_B4", "winter_B3", "winter_B2", "winter_B8",
    # Key archaeological indices
    "NDVI_alltime", "BSI",
    # Terrain (elevation only — slope/TPI computed locally if needed)
    "elevation",
]

# Extended with SAR (14 bands — may need smaller tiles or 20m scale)
TRAINING_BANDS_SAR = TRAINING_BANDS + [
    "SAR_VV", "SAR_VH", "VV_VH_ratio",
]

# Visual-only (for annotation in Label Studio)
VISUAL_BANDS = ["summer_B4", "summer_B3", "summer_B2"]


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Hajar Heritage Surveyor — Enhanced Imagery Acquisition")
    parser.add_argument("--output", default="./tiles_enhanced")
    parser.add_argument("--aoi", default="uae_hajar",
                        choices=list(AOI_PRESETS.keys()),
                        help="AOI preset name")
    parser.add_argument("--mode", default="multitemporal",
                        choices=["simple", "multitemporal", "full-stack"],
                        help="Composite mode")
    parser.add_argument("--sar", action="store_true",
                        help="Include Sentinel-1 SAR bands")
    parser.add_argument("--grid-size", type=float, default=0.05)
    parser.add_argument("--scale", type=int, default=10)
    parser.add_argument("--year-start", type=int, default=2020)
    parser.add_argument("--year-end", type=int, default=2025)
    parser.add_argument("--max-tiles", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    print("=" * 70)
    print("HAJAR HERITAGE SURVEYOR — Enhanced Imagery Acquisition")
    print("=" * 70)
    print(f"Inspired by: Birkenfeld/Khabarova 2026, Saruq Al-Hadid SAR study")
    print(f"AOI: {args.aoi}")
    print(f"Mode: {args.mode}")
    print(f"SAR: {'YES' if args.sar else 'no'}")
    print(f"Years: {args.year_start}–{args.year_end}")
    print()

    if not args.dry_run:
        # Earth Engine (2024+) requires a Cloud project at init time.
        # Set EE_PROJECT in the env, e.g.:
        #   export EE_PROJECT=my-ee-enabled-project
        # Register one (free) at https://console.cloud.google.com/earth-engine
        ee_project = os.environ.get("EE_PROJECT")
        if ee_project:
            ee.Initialize(project=ee_project)
        else:
            ee.Initialize()  # will raise NO_PROJECT_EXCEPTION if no default set

    aoi_geom, bounds = get_aoi(args.aoi)
    tiles = generate_grid(bounds, args.grid_size)
    print(f"Grid: {len(tiles)} tiles at {args.grid_size}°")

    if args.dry_run:
        print("DRY RUN — no downloads")
        return

    # Build stack
    if args.mode == "full-stack":
        stack = build_full_stack(aoi_geom, include_sar=args.sar,
                                year_start=args.year_start,
                                year_end=args.year_end)
        bands = TRAINING_BANDS_SAR if args.sar else TRAINING_BANDS
    elif args.mode == "multitemporal":
        stack = get_multitemporal_composite(aoi_geom, args.year_start, args.year_end)
        terrain = get_enhanced_terrain(aoi_geom)
        stack = stack.addBands(terrain)
        if args.sar:
            sar = get_sar_composite(aoi_geom, args.year_start, args.year_end)
            stack = stack.addBands(sar)
        bands = TRAINING_BANDS_SAR if args.sar else TRAINING_BANDS
    else:
        from importlib import import_module
        # Fall back to simple single-composite
        stack = get_multitemporal_composite(aoi_geom, args.year_start, args.year_end)
        bands = VISUAL_BANDS

    # Download
    os.makedirs(args.output, exist_ok=True)
    max_tiles = args.max_tiles or len(tiles)

    print(f"\nDownloading {min(max_tiles, len(tiles))} tiles ({len(bands)} bands each)...")
    for i, tile in enumerate(tiles[:max_tiles]):
        download_tile(stack, tile, args.output, scale=args.scale, bands=bands)

    # Save metadata
    meta = {
        "mode": args.mode, "sar": args.sar, "bands": bands,
        "aoi": bounds, "year_range": [args.year_start, args.year_end],
        "tiles": tiles[:max_tiles],
        "methodology": "Multi-temporal compositing (Birkenfeld/Khabarova 2026)",
        "generated": datetime.now().isoformat(),
    }
    with open(os.path.join(args.output, "metadata.json"), "w") as f:
        json.dump(meta, f, indent=2)

    print(f"\nDone. {args.output}/metadata.json")


if __name__ == "__main__":
    main()
