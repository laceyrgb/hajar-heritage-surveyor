#!/usr/bin/env python3
"""
merge_temporal_features.py — Attach temporal variance channels to training chips
================================================================================

Reads the training chip metadata and corresponding temporal feature .npy files,
then produces augmented training chips with extra channels.

OUTPUT CHANNELS (9 total):
  C1-C3: Google RGB (from original chip PNG)
  C4:    Temporal variance (std across providers)
  C5:    NDVI-proxy (vegetation index from visible bands)
  C6:    NDVI variance (stress difference across providers/seasons)

The first 3 channels stay compatible with standard YOLOv8 RGB training.
Channels 4-6 are archaeological feature detectors:
  - High temporal variance → anthropogenic change (construction, clearing)
  - High NDVI proxy → vegetation on buried structures
  - High NDVI variance → differential stress patterns

LAYOUT:
  data/augmented_chips/
  ├── images/          # 6-channel .npy files (or RGB PNGs)
  │   ├── train/
  │   └── val/
  ├── labels/          # Same YOLO labels (symlinked from training_chips)
  │   ├── train/
  │   └── val/
  └── dataset.yaml     # Updated for 6 channels

USAGE:
  python scripts/merge_temporal_features.py full
  python scripts/merge_temporal_features.py stats
  python scripts/merge_temporal_features.py clean  # Remove non-site temporal features
"""

import argparse
import json
import os
import sys
import warnings
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

warnings.filterwarnings("ignore", category=RuntimeWarning, module="sklearn")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHIPS_DIR = PROJECT_ROOT / "data" / "training_chips"
TEMPORAL_DIR = PROJECT_ROOT / "data" / "temporal_features"
TEMPORAL_PNG = PROJECT_ROOT / "data" / "temporal_features_png"
AUGMENTED_DIR = PROJECT_ROOT / "data" / "augmented_chips"


def load_chip_metadata() -> Dict:
    """Load training chip metadata with tile references."""
    meta_path = CHIPS_DIR / "metadata.json"
    if not meta_path.exists():
        print("ERROR: No metadata.json found. Run tiles_to_training_chips.py first.")
        sys.exit(1)
    with open(meta_path) as f:
        return json.load(f)


def find_temporal_feature(zoom: int, tile_x: int, tile_y: int) -> Optional[Path]:
    """Find temporal feature .npy for a given tile."""
    npy_path = TEMPORAL_DIR / str(zoom) / str(tile_x) / f"{tile_y}.npy"
    if npy_path.exists():
        return npy_path
    return None


def normalize_channel(ch: np.ndarray) -> np.ndarray:
    """Normalize a single channel to 0-255 uint8."""
    ch_min, ch_max = np.percentile(ch, [1, 99])
    if ch_max - ch_min < 1e-6:
        return np.zeros_like(ch, dtype=np.uint8)
    return np.clip((ch - ch_min) / (ch_max - ch_min) * 255, 0, 255).astype(np.uint8)


def merge_chip(chip_name: str, meta: Dict, output_mode: str = "rgb_png") -> Optional[int]:
    """
    Merge a single chip with its temporal features.
    Returns number of channels written, or None if temporal data unavailable.
    """
    zoom = meta["zoom"]
    tx, ty = meta["tile_x"], meta["tile_y"]
    cx, cy = meta["chip_x"], meta["chip_y"]
    split = meta["split"]
    chip_size = 256  # Default tile size

    # Find temporal feature
    temporal_path = find_temporal_feature(zoom, tx, ty)
    if temporal_path is None:
        # Try z18 as fallback (most temporal data is z18)
        if zoom != 18:
            temporal_path = find_temporal_feature(18, tx, ty)
        if temporal_path is None:
            return None

    # Load temporal data
    temporal = np.load(temporal_path)  # (6, 256, 256)

    # Extract the chip subregion from temporal stack
    if cx + chip_size <= temporal.shape[1] and cy + chip_size <= temporal.shape[2]:
        temporal_chip = temporal[:, cy:cy+chip_size, cx:cx+chip_size]
    else:
        temporal_chip = temporal  # Full tile

    # Load RGB chip
    rgb_path = CHIPS_DIR / "images" / split / chip_name
    if not rgb_path.exists():
        return None

    rgb = np.array(Image.open(rgb_path).convert("RGB"), dtype=np.float32) / 255.0
    rgb = rgb.transpose(2, 0, 1)  # (3, H, W)

    # Extract temporal channels (C3=std, C4=ndvi_mean, C5=ndvi_var)
    temporal_var = temporal_chip[3]  # StdDev RGB → temporal variance
    ndvi_mean = temporal_chip[4]      # NDVI proxy
    ndvi_var = temporal_chip[5]       # NDVI variance

    # Normalize temporal channels to 0-1 range
    def norm01(arr):
        a_min, a_max = arr.min(), arr.max()
        if a_max - a_min < 1e-6:
            return np.zeros_like(arr)
        return (arr - a_min) / (a_max - a_min)

    temporal_var = norm01(temporal_var)
    ndvi_mean = norm01(ndvi_mean)
    ndvi_var = norm01(ndvi_var)

    # Stack: RGB + 3 temporal = 6 channels
    augmented = np.concatenate([
        rgb,                                    # 0-2: RGB
        temporal_var[np.newaxis, :, :],         # 3: temporal variance
        ndvi_mean[np.newaxis, :, :],            # 4: NDVI proxy
        ndvi_var[np.newaxis, :, :],             # 5: NDVI variance
    ], axis=0)  # (6, H, W)

    if output_mode == "rgb_png":
        # Generate enhanced RGB PNG (using temporal variance as alpha overlay)
        # R channel boosted by temporal variance, G by NDVI, B unchanged
        r = np.clip(rgb[0] + temporal_var * 0.5, 0, 1)
        g = np.clip(rgb[1] + ndvi_mean * 0.3, 0, 1)
        b = rgb[2]
        enhanced_rgb = np.stack([r, g, b], axis=0)
        enhanced_rgb = (enhanced_rgb * 255).astype(np.uint8).transpose(1, 2, 0)

        out_path = AUGMENTED_DIR / "images" / split / chip_name
        out_path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(enhanced_rgb).save(out_path, "PNG")

        # Symlink label
        lbl_src = CHIPS_DIR / "labels" / split / chip_name.replace(".png", ".txt")
        lbl_dst = AUGMENTED_DIR / "labels" / split / chip_name.replace(".png", ".txt")
        if lbl_src.exists():
            lbl_dst.parent.mkdir(parents=True, exist_ok=True)
            if not lbl_dst.exists():
                os.symlink(os.path.relpath(lbl_src, lbl_dst.parent), lbl_dst)

        return 3  # RGB channels written

    elif output_mode == "npy":
        # Save full 6-channel numpy array
        out_path = AUGMENTED_DIR / "arrays" / split / chip_name.replace(".png", ".npy")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(out_path, augmented.astype(np.float32))
        return 6

    return None


def process_all(output_mode: str = "rgb_png"):
    """Merge all chips that have temporal feature data."""
    metadata = load_chip_metadata()
    print(f"Loaded {len(metadata)} chip records")

    matched = 0
    missing_temporal = 0
    missing_rgb = 0

    for chip_name, meta in metadata.items():
        result = merge_chip(chip_name, meta, output_mode)
        if result is not None:
            matched += 1
        else:
            # Determine why it failed
            rgb_path = CHIPS_DIR / "images" / meta["split"] / chip_name
            if not rgb_path.exists():
                missing_rgb += 1
            else:
                missing_temporal += 1

        if (matched + missing_temporal + missing_rgb) % 500 == 0:
            print(f"  {matched} matched | {missing_temporal} no temporal | "
                  f"{missing_rgb} no RGB | "
                  f"{matched/(matched+missing_temporal+missing_rgb)*100:.0f}% hit rate")

    print(f"\n{'='*60}")
    print(f"MERGE COMPLETE")
    print(f"  Matched:           {matched}")
    print(f"  Missing temporal:  {missing_temporal} (no temporal data for this tile)")
    print(f"  Missing RGB:       {missing_rgb}")

    # Generate augmented dataset YAML
    yaml_path = AUGMENTED_DIR / "dataset.yaml"
    yaml_content = f"""# Augmented training dataset with temporal variance features
# Source: tiles_to_training_chips.py + temporal_stack.py
path: {AUGMENTED_DIR}
train: images/train
val: images/val

# 3-channel RGB (enhanced with temporal variance overlay)
# Standard YOLOv8 input — can train directly
nc: 6
names:
  0: stone_settlement
  1: terraced_field
  2: falaj_channel
  3: burial_cairn
  4: watchtower
  5: rock_art_site
"""
    with open(yaml_path, "w") as f:
        f.write(yaml_content)

    print(f"  Output:            {AUGMENTED_DIR}")
    print(f"  Dataset YAML:      {yaml_path}")


def show_stats():
    """Show overlap between training chips and temporal features."""
    metadata = load_chip_metadata()
    print(f"Chip records: {len(metadata)}")

    # Count by zoom
    zooms = {}
    for meta in metadata.values():
        z = meta["zoom"]
        zooms[z] = zooms.get(z, 0) + 1
    print("By zoom:")
    for z in sorted(zooms):
        print(f"  z{z}: {zooms[z]} chips")

    # Temporal feature availability
    temporal_zooms = {}
    if TEMPORAL_DIR.exists():
        for zdir in TEMPORAL_DIR.iterdir():
            if zdir.is_dir():
                try:
                    z = int(zdir.name)
                    count = sum(1 for _ in zdir.rglob("*.npy"))
                    temporal_zooms[z] = count
                except ValueError:
                    pass
    print("\nTemporal features by zoom:")
    for z in sorted(temporal_zooms):
        print(f"  z{z}: {temporal_zooms[z]} tiles ({temporal_zooms[z]*1.5:.0f} MB est.)")

    # Overlap: how many chips have temporal data
    matched = 0
    for chip_name, meta in metadata.items():
        zoom = meta["zoom"]
        tx, ty = meta["tile_x"], meta["tile_y"]
        if find_temporal_feature(zoom, tx, ty) or find_temporal_feature(18, tx, ty):
            matched += 1

    print(f"\nChips with temporal data: {matched}/{len(metadata)} "
          f"({matched/max(len(metadata),1)*100:.0f}%)")


def clean_temporal():
    """
    Remove temporal features that don't overlap with any training chip tile.
    Keeps only tiles referenced in chip metadata.
    """
    metadata = load_chip_metadata()

    # Collect unique (zoom, x, y) tuples from chip metadata
    chip_tiles = set()
    for meta in metadata.values():
        chip_tiles.add((meta["zoom"], meta["tile_x"], meta["tile_y"]))
        # Also keep z18 temporal data as fallback
        chip_tiles.add((18, meta["tile_x"], meta["tile_y"]))

    print(f"Training chip tiles: {len(chip_tiles)}")

    total_removed = 0
    total_kept = 0
    total_size_before = 0
    total_size_after = 0

    if TEMPORAL_DIR.exists():
        for zdir in TEMPORAL_DIR.iterdir():
            if not zdir.is_dir():
                continue
            try:
                zoom = int(zdir.name)
            except ValueError:
                continue

            for xdir in zdir.iterdir():
                if not xdir.is_dir():
                    continue
                try:
                    tx = int(xdir.name)
                except ValueError:
                    continue

                for npy_file in xdir.glob("*.npy"):
                    try:
                        ty = int(npy_file.stem)
                    except ValueError:
                        continue

                    total_size_before += npy_file.stat().st_size

                    if (zoom, tx, ty) in chip_tiles:
                        total_kept += 1
                        total_size_after += npy_file.stat().st_size
                    else:
                        npy_file.unlink()
                        # Also remove corresponding PNG
                        png_path = TEMPORAL_PNG / str(zoom) / str(tx) / f"{ty}.png"
                        if png_path.exists():
                            png_path.unlink()
                        total_removed += 1

        # Clean empty directories
        for base in [TEMPORAL_DIR, TEMPORAL_PNG]:
            for zdir in sorted(base.iterdir(), reverse=True):
                if zdir.is_dir():
                    for xdir in sorted(zdir.iterdir(), reverse=True):
                        if xdir.is_dir() and not any(xdir.iterdir()):
                            xdir.rmdir()
                    if not any(zdir.iterdir()):
                        zdir.rmdir()

    print(f"\nCLEANUP COMPLETE")
    print(f"  Kept:    {total_kept} files ({total_size_after/1024**3:.1f} GB)")
    print(f"  Removed: {total_removed} files "
          f"({(total_size_before-total_size_after)/1024**3:.1f} GB freed)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Merge temporal variance features into training chips")
    parser.add_argument("action", nargs="?", default="stats",
                        choices=["full", "stats", "clean"])
    parser.add_argument("--mode", default="rgb_png",
                        choices=["rgb_png", "npy"],
                        help="Output format: enhanced RGB PNG or 6-channel NPY")

    args = parser.parse_args()

    if args.action == "stats":
        show_stats()
    elif args.action == "clean":
        clean_temporal()
    else:
        process_all(args.mode)
