"""
============================================================================
HAJAR HERITAGE SURVEYOR — Stage 1: Imagery Acquisition
============================================================================
Google Earth Engine (GEE) script for downloading high-res satellite tiles
covering the UAE Al Hajar Mountains archaeological survey area.

PREREQUISITES:
  1. Sign up: https://earthengine.google.com/signup/
  2. pip install earthengine-api --break-system-packages
  3. earthengine authenticate
  4. pip install geemap geopandas rasterio --break-system-packages

USAGE:
  python 01_imagery_acquisition.py --output ./tiles --resolution 10
  python 01_imagery_acquisition.py --output ./tiles --resolution 10 --source maxar
  python 01_imagery_acquisition.py --output ./tiles --grid-size 0.05 --dry-run

DATA SOURCES (in order of preference):
  - Sentinel-2 L2A (10m, free, global) — good for terracing, large settlements
  - NICFI Planet Basemaps (4.77m, free for non-commercial) — better detail
  - Maxar Open Data (30cm where available) — best for stone foundations
  - ESRI World Imagery (varies) — fallback composite

OUTPUT:
  ./tiles/
    ├── metadata.json          # Grid definitions, timestamps, sources
    ├── tile_0000_25.1_56.05.tif   # GeoTIFF per grid cell
    ├── tile_0001_25.1_56.10.tif
    └── ...
============================================================================
"""

import ee
import os
import json
import argparse
from datetime import datetime, timedelta


# ============================================================================
# UAE HAJAR MOUNTAINS — AREA OF INTEREST
# ============================================================================
# Bounding box covering UAE side of Al Hajar range:
#   - West: ~55.9°E (Hatta approaches)
#   - East: ~56.4°E (Dibba / Fujairah coast)
#   - South: ~24.9°N (Hatta)
#   - North: ~25.6°N (Ras Al Khaimah highlands / Musandam approaches)

AOI_BOUNDS = {
    "west": 55.9,
    "east": 56.4,
    "south": 24.9,
    "north": 25.6,
    "name": "UAE Al Hajar Mountains",
    "description": "Archaeological survey area — Hatta to Dibba/RAK",
}

# Key sub-regions for prioritized scanning
PRIORITY_ZONES = [
    {
        "name": "Wadi Shaam",
        "bounds": [56.0, 25.1, 56.2, 25.2],
        "priority": 1,
        "notes": "Dense known settlement area, accessible wadis",
    },
    {
        "name": "Wadi Al Helo",
        "bounds": [56.1, 25.0, 56.2, 25.1],
        "priority": 1,
        "notes": "Rock art sites, known archaeological area",
    },
    {
        "name": "Masafi Corridor",
        "bounds": [56.1, 25.2, 56.3, 25.4],
        "priority": 2,
        "notes": "Trade route corridor, falaj systems likely",
    },
    {
        "name": "RAK Highlands",
        "bounds": [56.0, 25.4, 56.3, 25.5],
        "priority": 2,
        "notes": "High elevation villages, Shimal archaeological zone nearby",
    },
    {
        "name": "Hatta Approaches",
        "bounds": [55.9, 24.9, 56.1, 25.1],
        "priority": 3,
        "notes": "Hatta heritage area, terraced agriculture",
    },
    {
        "name": "Dibba Foothills",
        "bounds": [56.2, 25.4, 56.4, 25.6],
        "priority": 3,
        "notes": "Coastal-mountain transition, burial cairns reported",
    },
]


def initialize_gee():
    """Initialize Google Earth Engine."""
    try:
        ee.Initialize(project="hajar-heritage-detector")
    except Exception:
        try:
            ee.Initialize()
        except Exception:
            print("ERROR: GEE not authenticated.")
            print("Run: earthengine authenticate")
            raise


def get_aoi_geometry():
    """Create EE geometry for the full AOI."""
    return ee.Geometry.Rectangle(
        [AOI_BOUNDS["west"], AOI_BOUNDS["south"],
         AOI_BOUNDS["east"], AOI_BOUNDS["north"]]
    )


def generate_grid(bounds, grid_size_deg=0.05):
    """
    Split AOI into grid cells for tile-based download.
    Default 0.05° ≈ 5.5km cells — good balance of download size and coverage.
    """
    tiles = []
    lat = bounds["south"]
    idx = 0
    while lat < bounds["north"]:
        lng = bounds["west"]
        while lng < bounds["east"]:
            tile = {
                "id": f"tile_{idx:04d}",
                "bounds": [lng, lat, lng + grid_size_deg, lat + grid_size_deg],
                "center_lat": round(lat + grid_size_deg / 2, 4),
                "center_lng": round(lng + grid_size_deg / 2, 4),
                "index": idx,
            }
            tiles.append(tile)
            lng += grid_size_deg
            idx += 1
        lat += grid_size_deg

    print(f"Generated {len(tiles)} grid tiles ({grid_size_deg}° grid)")
    return tiles


def assign_priority(tile, priority_zones):
    """Assign priority to tile based on overlap with known zones."""
    tc = (tile["center_lng"], tile["center_lat"])
    for zone in priority_zones:
        b = zone["bounds"]
        if b[0] <= tc[0] <= b[2] and b[1] <= tc[1] <= b[3]:
            tile["priority"] = zone["priority"]
            tile["zone"] = zone["name"]
            return tile
    tile["priority"] = 4  # Low priority — outside known zones
    tile["zone"] = "General Survey"
    return tile


# ============================================================================
# IMAGERY SOURCES
# ============================================================================

def get_sentinel2_composite(aoi_geom, date_start, date_end, cloud_max=15):
    """
    Sentinel-2 L2A composite — 10m resolution RGB + NIR.
    Best for: terracing detection, large settlement footprints, vegetation anomalies.
    """
    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(aoi_geom)
        .filterDate(date_start, date_end)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max))
        .select(["B2", "B3", "B4", "B8", "B11", "B12"])  # Blue, Green, Red, NIR, SWIR1, SWIR2
        .median()
    )

    # Add useful indices for archaeological detection
    ndvi = s2.normalizedDifference(["B8", "B4"]).rename("NDVI")
    # Bare Soil Index — highlights exposed stone/ruins
    bsi = (
        s2.expression(
            "((SWIR1 + RED) - (NIR + BLUE)) / ((SWIR1 + RED) + (NIR + BLUE))",
            {
                "SWIR1": s2.select("B11"),
                "RED": s2.select("B4"),
                "NIR": s2.select("B8"),
                "BLUE": s2.select("B2"),
            },
        )
        .rename("BSI")
    )

    return s2.addBands(ndvi).addBands(bsi)


def get_nicfi_basemap(aoi_geom, year=2024, month=6):
    """
    NICFI/Planet monthly basemap — 4.77m resolution.
    Requires signup: https://www.planet.com/nicfi/
    Better detail than Sentinel-2 for smaller structures.
    """
    date_str = f"{year}-{month:02d}"
    nicfi = (
        ee.ImageCollection("projects/planet-nicfi/assets/basemaps/africa")
        .filterBounds(aoi_geom)
        .filter(ee.Filter.eq("cadence", "monthly"))
        .filter(ee.Filter.gte("system:time_start", ee.Date(f"{year}-{month:02d}-01").millis()))
        .first()
    )
    return nicfi


def get_esri_worldimagery(aoi_geom):
    """
    ESRI World Imagery — varies resolution (sub-meter in urban, lower in rural).
    Useful as a fallback / reference layer.
    """
    return ee.ImageCollection(
        "projects/sat-io/open-datasets/ESRI-World-Imagery"
    ).filterBounds(aoi_geom).mosaic()


# ============================================================================
# ELEVATION & TERRAIN (Critical for archaeological site filtering)
# ============================================================================

def get_terrain_layers(aoi_geom):
    """
    SRTM 30m DEM + derived slope/aspect.
    Archaeological sites cluster at specific elevations and slope angles.
    """
    dem = ee.Image("USGS/SRTMGL1_003").clip(aoi_geom)
    terrain = ee.Terrain.products(dem)
    return terrain.select(["elevation", "slope", "aspect"])


def create_archaeological_mask(aoi_geom):
    """
    Create a mask of likely archaeological zones based on terrain.
    Most mountain settlements: 200-1400m elevation, slope < 35°, not on peaks.
    Terraced agriculture: 300-1000m, south/east facing slopes.
    """
    terrain = get_terrain_layers(aoi_geom)

    # Settlement mask: moderate elevation, moderate slope
    settlement_mask = (
        terrain.select("elevation").gte(200)
        .And(terrain.select("elevation").lte(1400))
        .And(terrain.select("slope").lt(35))
    )

    # Terrace mask: lower elevation, specific slope range, south/east facing
    terrace_mask = (
        terrain.select("elevation").gte(300)
        .And(terrain.select("elevation").lte(1000))
        .And(terrain.select("slope").gte(5))
        .And(terrain.select("slope").lte(30))
        .And(
            terrain.select("aspect").gte(90).And(terrain.select("aspect").lte(270))
        )
    )

    return settlement_mask, terrace_mask


# ============================================================================
# DOWNLOAD PIPELINE
# ============================================================================

def export_tile(image, tile, output_dir, scale=10, source_name="sentinel2"):
    """
    Export a single tile as GeoTIFF.
    For local download via getDownloadUrl (small tiles).
    For large areas, use ee.batch.Export to Google Drive instead.
    """
    import requests

    bounds = tile["bounds"]
    region = ee.Geometry.Rectangle(bounds)
    filename = f"{tile['id']}_{tile['center_lat']}_{tile['center_lng']}_{source_name}.tif"
    filepath = os.path.join(output_dir, filename)

    if os.path.exists(filepath):
        print(f"  SKIP {filename} (exists)")
        return filepath

    try:
        url = image.getDownloadUrl({
            "region": region,
            "scale": scale,
            "format": "GEO_TIFF",
            "bands": ["B4", "B3", "B2", "B8", "NDVI", "BSI"],
            "filePerBand": False,
        })
        response = requests.get(url, timeout=120)
        response.raise_for_status()

        with open(filepath, "wb") as f:
            f.write(response.content)

        tile["filepath"] = filepath
        tile["source"] = source_name
        tile["download_time"] = datetime.utcnow().isoformat()
        print(f"  OK   {filename} ({len(response.content) / 1024:.0f} KB)")
        return filepath

    except Exception as e:
        print(f"  FAIL {filename}: {e}")
        return None


def export_tile_to_drive(image, tile, scale=10, source_name="sentinel2",
                         drive_folder="hajar_tiles"):
    """
    Export tile to Google Drive (for large batches / high-res).
    Recommended for full AOI downloads.
    """
    bounds = tile["bounds"]
    region = ee.Geometry.Rectangle(bounds)
    description = f"{tile['id']}_{source_name}"

    task = ee.batch.Export.image.toDrive(
        image=image,
        description=description,
        folder=drive_folder,
        region=region,
        scale=scale,
        maxPixels=1e10,
        fileFormat="GeoTIFF",
    )
    task.start()
    print(f"  QUEUED {description} → Drive/{drive_folder}/")
    return task


# ============================================================================
# MAIN PIPELINE
# ============================================================================

def run_acquisition(args):
    """Main acquisition pipeline."""

    print("=" * 70)
    print("HAJAR HERITAGE SURVEYOR — Imagery Acquisition")
    print("=" * 70)
    print(f"AOI: {AOI_BOUNDS['name']}")
    print(f"Bounds: {AOI_BOUNDS['south']}°N–{AOI_BOUNDS['north']}°N, "
          f"{AOI_BOUNDS['west']}°E–{AOI_BOUNDS['east']}°E")
    print(f"Source: {args.source}")
    print(f"Resolution: {args.resolution}m")
    print(f"Grid size: {args.grid_size}°")
    print()

    # Initialize
    if not args.dry_run:
        initialize_gee()

    # Generate grid
    tiles = generate_grid(AOI_BOUNDS, grid_size_deg=args.grid_size)
    tiles = [assign_priority(t, PRIORITY_ZONES) for t in tiles]

    # Sort by priority
    tiles.sort(key=lambda t: (t["priority"], t["index"]))

    # Summary
    priority_counts = {}
    for t in tiles:
        p = t["priority"]
        priority_counts[p] = priority_counts.get(p, 0) + 1

    print("Tile Priority Distribution:")
    for p in sorted(priority_counts):
        label = {1: "HIGH", 2: "MEDIUM", 3: "LOW", 4: "GENERAL"}.get(p, "?")
        print(f"  Priority {p} ({label}): {priority_counts[p]} tiles")
    print(f"  Total: {len(tiles)} tiles")
    print()

    if args.dry_run:
        print("DRY RUN — no downloads. Saving grid metadata only.")
        metadata = {
            "aoi": AOI_BOUNDS,
            "grid_size_deg": args.grid_size,
            "resolution_m": args.resolution,
            "source": args.source,
            "tiles": tiles,
            "priority_zones": PRIORITY_ZONES,
            "generated": datetime.utcnow().isoformat(),
        }
        os.makedirs(args.output, exist_ok=True)
        with open(os.path.join(args.output, "metadata.json"), "w") as f:
            json.dump(metadata, f, indent=2)
        print(f"Saved metadata → {args.output}/metadata.json")
        return

    # Get imagery
    aoi_geom = get_aoi_geometry()
    date_end = datetime.utcnow().strftime("%Y-%m-%d")
    date_start = (datetime.utcnow() - timedelta(days=args.lookback_days)).strftime("%Y-%m-%d")

    print(f"Date range: {date_start} → {date_end}")

    if args.source == "sentinel2":
        image = get_sentinel2_composite(aoi_geom, date_start, date_end)
    elif args.source == "nicfi":
        image = get_nicfi_basemap(aoi_geom)
    elif args.source == "esri":
        image = get_esri_worldimagery(aoi_geom)
    else:
        print(f"Unknown source: {args.source}")
        return

    # Add terrain layers
    terrain = get_terrain_layers(aoi_geom)

    # Filter by priority if requested
    if args.priority_max:
        tiles = [t for t in tiles if t["priority"] <= args.priority_max]
        print(f"Filtered to priority ≤ {args.priority_max}: {len(tiles)} tiles")

    # Create output dir
    os.makedirs(args.output, exist_ok=True)

    # Download
    print(f"\nDownloading {len(tiles)} tiles...")
    print("-" * 50)

    if args.use_drive:
        tasks = []
        for tile in tiles:
            task = export_tile_to_drive(
                image, tile, scale=args.resolution,
                source_name=args.source, drive_folder=args.drive_folder
            )
            tasks.append(task)
        print(f"\n{len(tasks)} tasks queued on Google Earth Engine.")
        print(f"Check status: https://code.earthengine.google.com/tasks")
    else:
        for i, tile in enumerate(tiles):
            print(f"[{i+1}/{len(tiles)}] {tile['id']} — {tile.get('zone', '?')}")
            export_tile(image, tile, args.output, scale=args.resolution,
                       source_name=args.source)

    # Save metadata
    metadata = {
        "aoi": AOI_BOUNDS,
        "grid_size_deg": args.grid_size,
        "resolution_m": args.resolution,
        "source": args.source,
        "date_range": [date_start, date_end],
        "tiles": tiles,
        "priority_zones": PRIORITY_ZONES,
        "generated": datetime.utcnow().isoformat(),
    }
    with open(os.path.join(args.output, "metadata.json"), "w") as f:
        json.dump(metadata, f, indent=2)

    print(f"\nDone. Metadata → {args.output}/metadata.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Hajar Heritage Surveyor — Imagery Acquisition")
    parser.add_argument("--output", default="./tiles", help="Output directory")
    parser.add_argument("--resolution", type=int, default=10, help="Resolution in meters")
    parser.add_argument("--grid-size", type=float, default=0.05, help="Grid cell size in degrees")
    parser.add_argument("--source", default="sentinel2",
                        choices=["sentinel2", "nicfi", "esri"],
                        help="Imagery source")
    parser.add_argument("--lookback-days", type=int, default=180,
                        help="Days to look back for cloud-free composites")
    parser.add_argument("--priority-max", type=int, default=None,
                        help="Only download tiles with priority ≤ N")
    parser.add_argument("--use-drive", action="store_true",
                        help="Export to Google Drive instead of local download")
    parser.add_argument("--drive-folder", default="hajar_tiles",
                        help="Google Drive folder name")
    parser.add_argument("--dry-run", action="store_true",
                        help="Generate grid and metadata without downloading")
    args = parser.parse_args()
    run_acquisition(args)
