"""
Build a YOLO-format training dataset from cycle-002 GeoTIFF tiles and the
training-sites database.

Steps:
  1. Slice each GeoTIFF into 512x512 chips (stride 256 = 50% overlap)
  2. Match training-site points to chip geographic bounds
  3. Create YOLO labels  (class  xcn  ycn  wn  hn)
  4. Split 80/20 train/val
  5. Copy cycle-003 hard negatives into the training set
  6. Write dataset.yaml for Ultralytics

Output: ops/cycles/cycle-002/dataset/yolo_v1/
"""

import os
import sys
import shutil
import random
import numpy as np
import rasterio
from rasterio.windows import Window
from PIL import Image
from pathlib import Path
from collections import Counter, defaultdict

# ── paths ────────────────────────────────────────────────────────────────
PROJECT = Path("/Users/colto/Projects/hajar-heritage-surveyor")
IMAGERY_DIR = PROJECT / "ops/cycles/cycle-002/imagery"
HARD_NEG_DIR = PROJECT / "ops/cycles/cycle-003/hard_negatives"
DATASET_DIR = PROJECT / "ops/cycles/cycle-002/dataset/yolo_v1"

CHIP_SIZE = 512
STRIDE = 256      # 50% overlap
NORM_BOX = 0.05   # normalised w/h for point-based sites
SEED = 42
TRAIN_RATIO = 0.80

# Categories (drop rock_art = 5)
CATEGORY_MAP = {
    0: 0,   # stone_settlement
    1: 1,   # terraced_field
    2: 2,   # falaj_channel
    3: 3,   # burial_cairn
    4: 4,   # watchtower
}
CATEGORY_NAMES = {
    0: "stone_settlement",
    1: "terraced_field",
    2: "falaj_channel",
    3: "burial_cairn",
    4: "watchtower",
}


def load_sites():
    """Import the training-sites database and filter to our 5 categories."""
    sys.path.insert(0, str(PROJECT))
    from training_sites_database import SITES
    out = []
    for s in SITES:
        cat = s[2]
        if cat in CATEGORY_MAP:
            out.append({
                "lat": s[0],
                "lng": s[1],
                "cat": CATEGORY_MAP[cat],
                "name": s[3],
            })
    return out


def sentinel_to_rgb(data: np.ndarray) -> np.ndarray:
    """
    Convert Sentinel-2 uint16 reflectance (bands 1-3 = R,G,B) to uint8 RGB.
    Clip at 3000 (typical max for visual bands) then scale to 0-255.
    """
    rgb = data[:3]                                 # (3, H, W)
    rgb = np.clip(rgb, 0, 3000).astype(np.float32)
    rgb = (rgb / 3000.0 * 255).astype(np.uint8)
    rgb = np.transpose(rgb, (1, 2, 0))             # (H, W, 3)
    return rgb


def chip_tile(tile_path: str, sites: list):
    """
    Slice one GeoTIFF into 512x512 chips.
    Returns list of (chip_image_np, labels, chip_id_str).
    """
    results = []
    ds = rasterio.open(tile_path)
    h, w = ds.shape   # pixel rows, cols
    transform = ds.transform
    tile_stem = Path(tile_path).stem  # e.g. tile_0_0

    # Read all bands once (bands ≤ 4)
    data = ds.read()  # (bands, H, W)

    # Pre-compute pixel coords for each site in this tile's CRS
    site_pixels = []
    for site in sites:
        # geographic -> pixel
        col, row = ~transform * (site["lng"], site["lat"])
        col, row = int(round(col)), int(round(row))
        site_pixels.append((row, col, site["cat"]))

    chip_id = 0
    for row_off in range(0, h - CHIP_SIZE + 1, STRIDE):
        for col_off in range(0, w - CHIP_SIZE + 1, STRIDE):
            # Extract chip
            chip = data[:, row_off:row_off + CHIP_SIZE, col_off:col_off + CHIP_SIZE]
            if chip.shape[1] != CHIP_SIZE or chip.shape[2] != CHIP_SIZE:
                continue

            # Convert to RGB
            rgb = sentinel_to_rgb(chip)

            # Check for mostly-nodata chips (skip if >50% black)
            if np.mean(rgb) < 5:
                continue

            # Find which sites fall in this chip
            labels = []
            for py, px, cat in site_pixels:
                if row_off <= py < row_off + CHIP_SIZE and col_off <= px < col_off + CHIP_SIZE:
                    # Normalised centre coords within chip
                    xcn = (px - col_off) / CHIP_SIZE
                    ycn = (py - row_off) / CHIP_SIZE
                    labels.append((cat, xcn, ycn, NORM_BOX, NORM_BOX))

            cid = f"{tile_stem}_c{chip_id:04d}"
            results.append((rgb, labels, cid))
            chip_id += 1

    ds.close()
    return results


def write_chip(img_np, labels, chip_id, img_dir, lbl_dir):
    """Save one chip image + label file."""
    img_path = img_dir / f"{chip_id}.png"
    lbl_path = lbl_dir / f"{chip_id}.txt"

    Image.fromarray(img_np).save(str(img_path))

    with open(lbl_path, "w") as f:
        for cls, xc, yc, wn, hn in labels:
            f.write(f"{cls} {xc:.6f} {yc:.6f} {wn:.6f} {hn:.6f}\n")


def main():
    random.seed(SEED)
    np.random.seed(SEED)

    sites = load_sites()
    print(f"Loaded {len(sites)} training sites (5 categories)")

    # ── chip all tiles ────────────────────────────────────────────────────
    all_chips = []  # (rgb_np, labels, chip_id)
    tile_files = sorted(IMAGERY_DIR.glob("tile_*.tif"))
    print(f"Processing {len(tile_files)} tiles ...")

    for tf in tile_files:
        chips = chip_tile(str(tf), sites)
        all_chips.extend(chips)
        pos = sum(1 for _, lbl, _ in chips if lbl)
        neg = sum(1 for _, lbl, _ in chips if not lbl)
        print(f"  {tf.name}: {len(chips)} chips ({pos} pos, {neg} neg)")

    total = len(all_chips)
    pos_chips = [(c, l, i) for c, l, i in all_chips if l]
    neg_chips = [(c, l, i) for c, l, i in all_chips if not l]
    print(f"\nTotal chips from tiles: {total}")
    print(f"  Positive (has labels): {len(pos_chips)}")
    print(f"  Negative (background): {len(neg_chips)}")

    # Label distribution
    all_labels = []
    for _, labels, _ in all_chips:
        for cls, *_ in labels:
            all_labels.append(cls)
    print(f"\nLabel distribution:")
    for cls_id, name in sorted(CATEGORY_NAMES.items()):
        cnt = all_labels.count(cls_id)
        print(f"  {cls_id} ({name}): {cnt}")

    # ── split train/val ───────────────────────────────────────────────────
    # Stratified: put positive chips 80/20, then split negatives 80/20
    random.shuffle(pos_chips)
    random.shuffle(neg_chips)

    n_pos_train = int(len(pos_chips) * TRAIN_RATIO)
    n_neg_train = int(len(neg_chips) * TRAIN_RATIO)

    train_chips = pos_chips[:n_pos_train] + neg_chips[:n_neg_train]
    val_chips = pos_chips[n_pos_train:] + neg_chips[n_neg_train:]

    random.shuffle(train_chips)
    random.shuffle(val_chips)

    # ── create output dirs ────────────────────────────────────────────────
    for split in ("train", "val"):
        for sub in ("images", "labels"):
            d = DATASET_DIR / split / sub
            d.mkdir(parents=True, exist_ok=True)

    # ── write chips ───────────────────────────────────────────────────────
    for img, labels, cid in train_chips:
        write_chip(img, labels, cid, DATASET_DIR / "train/images", DATASET_DIR / "train/labels")
    for img, labels, cid in val_chips:
        write_chip(img, labels, cid, DATASET_DIR / "val/images", DATASET_DIR / "val/labels")

    print(f"\nWritten: {len(train_chips)} train, {len(val_chips)} val")

    # ── add hard negatives to training set ────────────────────────────────
    hn_img_dir = HARD_NEG_DIR / "images"
    hn_lbl_dir = HARD_NEG_DIR / "labels"
    hn_count = 0
    if hn_img_dir.exists():
        for img_file in sorted(hn_img_dir.glob("*.png")):
            stem = img_file.stem
            lbl_file = hn_lbl_dir / f"{stem}.txt"
            # Copy image (resize to 512x512 to match dataset)
            img = Image.open(str(img_file)).convert("RGB")
            img = img.resize((CHIP_SIZE, CHIP_SIZE), Image.LANCZOS)
            dst_img = DATASET_DIR / "train/images" / f"hn_{stem}.png"
            img.save(str(dst_img))
            # Copy empty label
            dst_lbl = DATASET_DIR / "train/labels" / f"hn_{stem}.txt"
            if lbl_file.exists():
                shutil.copy2(str(lbl_file), str(dst_lbl))
            else:
                dst_lbl.write_text("")
            hn_count += 1
        print(f"Copied {hn_count} hard-negative images to train/")

    # ── write dataset.yaml ────────────────────────────────────────────────
    yaml_path = DATASET_DIR / "dataset.yaml"
    yaml_content = f"""# Hajar Heritage Surveyor — YOLO v1 Dataset
# Auto-generated by build_yolo_dataset.py

path: {DATASET_DIR}
train: train/images
val: val/images

nc: {len(CATEGORY_NAMES)}
names:
"""
    for cls_id in sorted(CATEGORY_NAMES.keys()):
        yaml_content += f"  {cls_id}: {CATEGORY_NAMES[cls_id]}\n"

    yaml_path.write_text(yaml_content)
    print(f"\nDataset YAML: {yaml_path}")

    # ── final summary ─────────────────────────────────────────────────────
    final_train = len(list((DATASET_DIR / "train/images").glob("*.png")))
    final_val = len(list((DATASET_DIR / "val/images").glob("*.png")))
    print(f"\n{'='*60}")
    print(f"DATASET SUMMARY")
    print(f"{'='*60}")
    print(f"Output: {DATASET_DIR}")
    print(f"Train images: {final_train}")
    print(f"Val images:   {final_val}")
    print(f"Total:        {final_train + final_val}")
    print(f"Hard negatives in train: {hn_count}")
    print(f"Chip size: {CHIP_SIZE}x{CHIP_SIZE}, stride: {STRIDE}")
    print(f"Categories: {len(CATEGORY_NAMES)}")
    for k, v in sorted(CATEGORY_NAMES.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
