#!/usr/bin/env python3
"""
generate_annotation_chips.py — Curated chips for manual annotation
===================================================================

Generates a focused set of chips where archaeological sites are centered
and clearly visible. Uses Google z19-z20 tiles at full resolution.

Each chip shows ONE site, roughly centered, with the site name and
category burned into the filename. Ready for dashboard polygon annotation.

USAGE:
  python scripts/generate_annotation_chips.py

OUTPUT:
  data/annotation_chips/{site_name}__{cat}__z{zoom}.png
"""

import sys, math, hashlib
from pathlib import Path
from PIL import Image
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TILE_ARCHIVE = PROJECT_ROOT / "data" / "tile_archive" / "google_sat"
OUTPUT_DIR = PROJECT_ROOT / "data" / "annotation_chips"
CHIP_SIZE = 512  # bigger chip for context

sys.path.insert(0, str(PROJECT_ROOT))
from training_sites_database import SITES, CATEGORY_NAMES

# Priority sites — larger, more visible structures first
PRIORITY_CATS = [0, 1]  # stone_settlement, terraced_field

def latlng_to_tile_xy(lat, lng, zoom):
    n = 2.0 ** zoom
    x = int((lng + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y

def latlng_to_pixel_in_tile(lat, lng, zoom):
    """Get pixel position within a tile for a lat/lng."""
    n = 2.0 ** zoom
    x_frac = (lng + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    y_frac = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    px = int((x_frac - int(x_frac)) * 256)
    py = int((y_frac - int(y_frac)) * 256)
    return px, py

def extract_chip_around_point(site_lat, site_lng, zoom):
    """
    Extract a chip centered on a point, stitching tiles if needed.
    Returns (PIL Image, success_bool)
    """
    half = CHIP_SIZE // 2
    tx, ty = latlng_to_tile_xy(site_lat, site_lng, zoom)
    px, py = latlng_to_pixel_in_tile(site_lat, site_lng, zoom)

    # We need a CHIP_SIZE×CHIP_SIZE region centered on (tx,ty,px,py)
    # This may span up to 4 tiles
    tiles_needed = set()
    for dx in [-1, 0, 1]:
        for dy in [-1, 0, 1]:
            tiles_needed.add((tx + dx, ty + dy))

    # Load tiles into a 3×3 grid (768×768)
    grid = np.zeros((768, 768, 3), dtype=np.uint8)
    all_present = True
    for gx, (dtx, dty) in enumerate(sorted(tiles_needed)):
        tile_path = TILE_ARCHIVE / str(zoom) / str(dtx) / f"{dty}.jpg"
        if tile_path.exists():
            img = np.array(Image.open(tile_path).convert("RGB"))
            # Place in grid based on offset from center tile
            row = (dty - ty) + 1  # -1,0,1 → 0,1,2
            col = (dtx - tx) + 1
            grid[row*256:(row+1)*256, col*256:(col+1)*256] = img
        else:
            all_present = False

    if not all_present and grid.max() < 5:
        return None

    # Center of the grid is the site location (px + 256, py + 256)
    cx = px + 256
    cy = py + 256

    # Extract chip centered on site
    x1 = cx - half
    y1 = cy - half
    x1 = max(0, min(x1, 768 - CHIP_SIZE))
    y1 = max(0, min(y1, 768 - CHIP_SIZE))

    chip = grid[y1:y1+CHIP_SIZE, x1:x1+CHIP_SIZE]
    if chip.shape != (CHIP_SIZE, CHIP_SIZE, 3):
        return None

    # Skip mostly blank tiles (ocean, no-data)
    if chip.max() < 10:
        return None

    return Image.fromarray(chip)


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Filter to AOI sites, priority categories, any accuracy
    sites = []
    for s in SITES:
        lat, lng, cat = s[0], s[1], s[2]
        if cat not in PRIORITY_CATS:
            continue
        if not (56.0 <= lng <= 56.4 and 25.8 <= lat <= 26.2):
            continue
        sites.append(s)

    print(f"Target sites: {len(sites)}")

    # Try z20 first (best resolution), fall back to z19
    generated = 0
    for site in sites:
        lat, lng, cat, name, bbox, country, acc = site
        cat_name = CATEGORY_NAMES.get(cat, "unknown")
        safe_name = name.replace(" ", "_").replace("/", "-")[:80]

        # Try z20 first
        for zoom in [20, 19]:
            chip = extract_chip_around_point(lat, lng, zoom)
            if chip is not None:
                fname = f"{safe_name}__{cat_name}__z{zoom}.png"
                fpath = OUTPUT_DIR / fname
                chip.save(fpath, "PNG")
                generated += 1
                break  # got it, don't need lower zoom

        if generated % 20 == 0:
            print(f"  {generated}/{len(sites)} chips generated")

    print(f"\nDone: {generated} annotation chips → {OUTPUT_DIR}")
    print(f"Open individual chips in the dashboard, draw polygons around structures,")
    print(f"then run: python review_ingest.py to convert to YOLO labels.")
