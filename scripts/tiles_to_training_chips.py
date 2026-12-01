#!/usr/bin/env python3
"""
tiles_to_training_chips.py — Google XYZ tiles → YOLO training chips
====================================================================

Converts Google Satellite xyz tiles (z19-z21) from the local archive into
georeferenced training chips with YOLO-format bootstrap labels from the
training_sites_database.

This bridges the gap between the tile archive (dashboard basemaps) and
the training pipeline (02_annotation_workflow.py → 03_model_training.py).

RESOLUTION COMPARISON:
  Sentinel-2: 10m/px  → YOLO sees ~3-8px settlements
  Google z19: 0.30m/px → YOLO sees ~100-270px settlements
  Google z20: 0.15m/px → YOLO sees ~200-530px settlements (33x sharper than S2)
  Google z21: 0.075m/px → YOLO sees individual wall stones (~400-1060px)

LAYOUT:
  data/training_chips/
  ├── images/          # 512x512 PNG chips (3-channel RGB)
  │   ├── train/
  │   └── val/
  ├── labels/          # YOLO-format .txt labels
  │   ├── train/
  │   └── val/
  └── metadata.json    # Per-chip georef: bounds, zoom, source tile

USAGE:
  # Full run: all Google z19-20 tiles near known sites
  python scripts/tiles_to_training_chips.py full

  # Single zoom level, custom output
  python scripts/tiles_to_training_chips.py --zoom 20 --chip-size 512 --stride 256

  # Preview: stats without generating
  python scripts/tiles_to_training_chips.py stats

  # Status of existing chips
  python scripts/tiles_to_training_chips.py status

REQUIREMENTS:
  pip install Pillow numpy --break-system-packages
  (training_sites_database.py must be importable)
"""

import argparse
import json
import os
import sys
import time
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

import numpy as np
from PIL import Image

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
TILE_ARCHIVE = PROJECT_ROOT / "data" / "tile_archive" / "google_sat"
OUTPUT_DIR = PROJECT_ROOT / "data" / "training_chips"
SITE_DB_PATH = PROJECT_ROOT / "training_sites_database.py"

# ARCGIS Bounds (from web/src/App.tsx ARCHIVE_BOUNDS)
ARCHIVE_BOUNDS = {
    "west": 56.0, "east": 56.4,
    "south": 25.8, "north": 26.2,
}

# Tile coordinate helper
def latlng_to_tile_xy(lat: float, lng: float, zoom: int) -> Tuple[int, int]:
    """Convert lat/lng to tile x,y at given zoom (EPSG:3857 web mercator)."""
    n = 2.0 ** zoom
    x = int((lng + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y

def tile_xy_to_bounds(x: int, y: int, zoom: int) -> Dict[str, float]:
    """Convert tile x,y,zoom to WGS84 bounds."""
    n = 2.0 ** zoom
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0
    north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    return {"west": west, "east": east, "south": south, "north": north}


def load_sites() -> List[Dict]:
    """Load training sites from the database module."""
    sys.path.insert(0, str(PROJECT_ROOT))
    try:
        from training_sites_database import SITES, CATEGORY_NAMES
        sites = []
        for s in SITES:
            sites.append({
                "lat": float(s[0]), "lng": float(s[1]),
                "category": int(s[2]), "name": str(s[3]),
                "bbox_m": float(s[4]), "country": str(s[5]),
                "accuracy": str(s[6]),
                "cat_name": CATEGORY_NAMES.get(int(s[2]), "unknown"),
            })
        return sites
    except ImportError as e:
        print(f"ERROR: Cannot import training_sites_database: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        sys.path.pop(0)


def sites_in_archive_bounds(sites: List[Dict]) -> List[Dict]:
    """Filter sites to those within the archive tile bounds."""
    b = ARCHIVE_BOUNDS
    result = []
    for s in sites:
        if b["west"] <= s["lng"] <= b["east"] and b["south"] <= s["lat"] <= b["north"]:
            result.append(s)
    return result


def tiles_covering_site(site: Dict, zoom: int, radius_tiles: int = 2) -> List[Tuple[int, int]]:
    """Return tile (x,y) coords within radius_tiles of a site at given zoom."""
    cx, cy = latlng_to_tile_xy(site["lat"], site["lng"], zoom)
    tiles = []
    for dx in range(-radius_tiles, radius_tiles + 1):
        for dy in range(-radius_tiles, radius_tiles + 1):
            tiles.append((cx + dx, cy + dy))
    return tiles


def chip_from_tile(tile_path: Path, chip_x: int, chip_y: int,
                    chip_size: int) -> Optional[np.ndarray]:
    """Extract a chip_size×chip_size subregion from a 256x256 tile.
    Returns None if the tile doesn't exist or is corrupted, or if the
    crop window extends beyond the 256x256 tile boundary."""
    if not tile_path.exists():
        return None
    if chip_x + chip_size > 256 or chip_y + chip_size > 256:
        return None  # Crop won't fit
    try:
        img = Image.open(tile_path).convert("RGB")
        if img.size != (256, 256):
            return None
        chip = img.crop((chip_x, chip_y, chip_x + chip_size, chip_y + chip_size))
        return np.array(chip)
    except Exception:
        return None


def site_yolo_label(site: Dict, bounds: Dict[str, float],
                     chip_w: int, chip_h: int) -> Optional[Tuple[int, float, float, float, float]]:
    """
    Convert site coordinates to YOLO label within a chip's geographic bounds.
    Returns (category_id, center_x_norm, center_y_norm, width_norm, height_norm)
    or None if site is outside chip.
    """
    lat, lng = site["lat"], site["lng"]
    w, e, s, n = bounds["west"], bounds["east"], bounds["south"], bounds["north"]

    if not (w <= lng <= e and s <= lat <= n):
        return None

    # Normalized center position within chip
    center_x = (lng - w) / (e - w)
    center_y = (n - lat) / (n - s)  # Y is south-up in pixel space

    # Bbox in meters → degrees (approximate)
    lat_deg_per_m = 1.0 / 111_320.0
    lng_deg_per_m = 1.0 / (111_320.0 * math.cos(math.radians(lat)))

    bbox_half_deg = site["bbox_m"] / 2.0
    bbox_w_deg = bbox_half_deg * lng_deg_per_m * 2
    bbox_h_deg = bbox_half_deg * lat_deg_per_m * 2

    # Normalize to chip dimensions (0-1)
    width_norm = bbox_w_deg / (e - w)
    height_norm = bbox_h_deg / (n - s)

    # Cap at reasonable size
    width_norm = min(width_norm, 0.8)
    height_norm = min(height_norm, 0.8)

    # Category mapping
    cat_id = site["category"]

    return (cat_id, center_x, center_y, width_norm, height_norm)


def process_chips(zoom: int, provider: str = "google_sat", radius_tiles: int = 3,
                   chip_size: int = 256, stride: int = 256,
                   val_split: float = 0.15, min_labeled_ratio: float = 0.01):
    """
    Main pipeline: scans tiles near known sites, generates chips
    with YOLO-format labels.
    
    NOTE: Web map tiles are 256×256px. chip_size must be ≤ 256.
    chip_size=256 = full tile (~77m at z19, ~38m at z20).
    
    Provider determines which tile archive to use (google_sat/bing/esri/esri_clarity).
    Chip filenames include the provider prefix to avoid collisions.
    """
    sites = sites_in_archive_bounds(load_sites())
    print(f"Loaded {len(sites)} sites within archive bounds")

    # Collect unique tiles to process (deduplicate across sites)
    tile_set = set()
    site_tile_map: Dict[Tuple[int, int], List[Dict]] = defaultdict(list)

    for site in sites:
        for tx, ty in tiles_covering_site(site, zoom, radius_tiles=radius_tiles):
            tile_set.add((tx, ty))
            site_tile_map[(tx, ty)].append(site)

    print(f"Unique tiles to scan (near {len(sites)} sites at z{zoom}, radius={radius_tiles}): {len(tile_set)}")

    # Set up output directories
    for split in ("train", "val"):
        (OUTPUT_DIR / "images" / split).mkdir(parents=True, exist_ok=True)
        (OUTPUT_DIR / "labels" / split).mkdir(parents=True, exist_ok=True)

    # Scan tiles and generate chips
    chips_per_tile = []
    total_chips = 0
    labeled_chips = 0
    metadata = {}

    for tx in sorted(tx for tx, ty in tile_set):
        # Group by x for progress display
        pass

    tile_list = sorted(tile_set)
    total_tiles = len(tile_list)
    n_chips_per_tile = (chip_size // stride) * (chip_size // stride)

    for i, (tx, ty) in enumerate(tile_list):
        tile_archive = PROJECT_ROOT / "data" / "tile_archive" / provider
        tile_path = tile_archive / str(zoom) / str(tx) / f"{ty}.jpg"
        bounds = tile_xy_to_bounds(tx, ty, zoom)

        # Check if tile exists
        if not tile_path.exists():
            if i % 100 == 0:
                print(f"  [{i}/{total_tiles}] missing: z{zoom}/{tx}/{ty}.jpg")
            continue

        tile_sites = site_tile_map.get((tx, ty), [])
        chip_count = 0

        for cy in range(0, 256 - chip_size + 1, stride):
            for cx in range(0, 256 - chip_size + 1, stride):
                chip_img = chip_from_tile(tile_path, cx, cy, chip_size)
                if chip_img is None:
                    continue

                # Compute geographic bounds of this chip within the tile
                chip_bounds = {
                    "west": bounds["west"] + (cx / 256.0) * (bounds["east"] - bounds["west"]),
                    "east": bounds["west"] + ((cx + chip_size) / 256.0) * (bounds["east"] - bounds["west"]),
                    "south": bounds["south"] + ((256 - cy - chip_size) / 256.0) * (bounds["north"] - bounds["south"]),
                    "north": bounds["south"] + ((256 - cy) / 256.0) * (bounds["north"] - bounds["south"]),
                }

                # Find YOLO labels for sites in this chip
                labels = []
                for site in tile_sites:
                    lbl = site_yolo_label(site, chip_bounds, chip_size, chip_size)
                    if lbl is not None:
                        labels.append(lbl)

                # Skip chips that are completely blank (ocean / no data)
                if chip_img.max() < 5:
                    continue

                # Determine train/val split
                import hashlib
                h = hashlib.md5(f"{tx}_{ty}_{cx}_{cy}".encode()).hexdigest()
                split = "val" if int(h[:8], 16) / 0xFFFFFFFF < val_split else "train"

                # Save
                chip_name = f"{provider}_z{zoom}_{tx}_{ty}_{cx}_{cy}.png"
                img_path = OUTPUT_DIR / "images" / split / chip_name
                Image.fromarray(chip_img).save(img_path, "PNG")

                if labels:
                    lbl_path = OUTPUT_DIR / "labels" / split / f"{provider}_z{zoom}_{tx}_{ty}_{cx}_{cy}.txt"
                    with open(lbl_path, "w") as f:
                        for cat_id, cx_n, cy_n, w_n, h_n in labels:
                            f.write(f"{cat_id} {cx_n:.6f} {cy_n:.6f} {w_n:.6f} {h_n:.6f}\n")
                    labeled_chips += 1

                metadata[chip_name] = {
                    "bounds": chip_bounds,
                    "zoom": zoom,
                    "tile_x": tx, "tile_y": ty,
                    "chip_x": cx, "chip_y": cy,
                    "n_labels": len(labels),
                    "split": split,
                }

                chip_count += 1
                total_chips += 1

        if i % 50 == 0 or i == total_tiles - 1:
            pct_done = (i + 1) / total_tiles * 100
            print(f"  [{i+1}/{total_tiles}] {pct_done:.0f}% | "
                  f"{total_chips} chips ({labeled_chips} labeled)")

    # Save metadata
    meta_path = OUTPUT_DIR / "metadata.json"
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)

    # Generate dataset.yaml for YOLO
    from training_sites_database import CATEGORY_NAMES
    yaml_path = OUTPUT_DIR / "dataset.yaml"
    yaml_content = f"""# Auto-generated by tiles_to_training_chips.py
# Zoom: {zoom}, Chip size: {chip_size}px, Stride: {stride}px
path: {OUTPUT_DIR}
train: images/train
val: images/val

nc: {len(CATEGORY_NAMES)}
names:
"""
    for cat_id, name in sorted(CATEGORY_NAMES.items()):
        yaml_content += f"  {cat_id}: {name}\n"

    with open(yaml_path, "w") as f:
        f.write(yaml_content)

    # Summary
    print(f"\n{'='*60}")
    print(f"COMPLETE")
    print(f"  Total chips:      {total_chips}")
    print(f"  Labeled chips:    {labeled_chips} ({labeled_chips/max(total_chips,1)*100:.1f}%)")
    print(f"  Train split:      {sum(1 for v in metadata.values() if v['split']=='train')}")
    print(f"  Val split:        {sum(1 for v in metadata.values() if v['split']=='val')}")
    print(f"  Total labels:     {sum(v['n_labels'] for v in metadata.values())}")
    print(f"  Output:           {OUTPUT_DIR}")
    print(f"  Dataset YAML:     {yaml_path}")


def show_stats(zoom: int = 20):
    """Show statistics about available tiles and sites."""
    sites = sites_in_archive_bounds(load_sites())
    print(f"Sites in archive bounds: {len(sites)}")

    # Count by category
    from training_sites_database import CATEGORY_NAMES
    cats = defaultdict(int)
    for s in sites:
        cats[s["cat_name"]] += 1
    print("  By category:")
    for name, count in sorted(cats.items()):
        print(f"    {name}: {count}")

    # Tile coverage
    tile_set = set()
    for site in sites:
        for tx, ty in tiles_covering_site(site, zoom, radius_tiles=2):
            tile_set.add((tx, ty))

    existing = 0
    for tx, ty in tile_set:
        if (TILE_ARCHIVE / str(zoom) / str(tx) / f"{ty}.jpg").exists():
            existing += 1

    print(f"\nGoogle z{zoom} tiles covering sites (radius=2): {len(tile_set)}")
    print(f"  On disk: {existing}/{len(tile_set)} ({existing/max(len(tile_set),1)*100:.0f}%)")

    # Existing chips
    existing_chips = 0
    for split in ("train", "val"):
        img_dir = OUTPUT_DIR / "images" / split
        if img_dir.exists():
            existing_chips += len(list(img_dir.glob("*.png")))

    if existing_chips:
        print(f"\nExisting training chips: {existing_chips}")
        meta_path = OUTPUT_DIR / "metadata.json"
        if meta_path.exists():
            with open(meta_path) as f:
                meta = json.load(f)
            labeled = sum(1 for v in meta.values() if v.get("n_labels", 0) > 0)
            print(f"  Labeled: {labeled}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Google tiles → YOLO training chips")
    parser.add_argument("action", nargs="?", default="full",
                        choices=["full", "stats", "status"])
    parser.add_argument("--zoom", type=int, default=20,
                        help="Zoom level (default: 20, ~0.15m/px)")
    parser.add_argument("--provider", type=str, default="google_sat",
                        choices=["google_sat", "bing", "esri", "esri_clarity"],
                        help="Tile provider (default: google_sat)")
    parser.add_argument("--radius", type=int, default=3,
                        help="Tile radius around each site (default: 3)")
    parser.add_argument("--chip-size", type=int, default=256,
                        help="Chip size in pixels (default: 256, must be ≤ 256)")
    parser.add_argument("--stride", type=int, default=256,
                        help="Stride between chips (default: 256 = full tiles only)")
    parser.add_argument("--val-split", type=float, default=0.15,
                        help="Validation split fraction (default: 0.15)")
    parser.add_argument("--sites-only", action="store_true",
                        help="Only generate chips that contain at least one site")

    args = parser.parse_args()

    if args.action == "stats":
        show_stats(args.zoom)
    elif args.action == "status":
        show_stats(args.zoom)
        meta_path = OUTPUT_DIR / "metadata.json"
        if meta_path.exists():
            with open(meta_path) as f:
                meta = json.load(f)
            print(f"\n--- Chip generation status ---")
            print(f"Total chips in metadata: {len(meta)}")
            zooms = set(v.get("zoom") for v in meta.values())
            print(f"Zoom levels: {sorted(zooms)}")
            existing = 0
            for name in meta:
                for split in ("train", "val"):
                    if (OUTPUT_DIR / "images" / split / name).exists():
                        existing += 1
                        break
            print(f"Chips on disk: {existing}/{len(meta)}")
    else:
        process_chips(args.zoom, args.provider, args.radius,
                      args.chip_size, args.stride, args.val_split)
