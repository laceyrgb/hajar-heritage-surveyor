#!/usr/bin/env python3
"""
temporal_stack.py — Multi-provider composite training features
===============================================================

Stacks colocated Google, Bing, and Esri tiles (same z/x/y) to produce
multi-channel training features that capture temporal/seasonal variance
across different satellite capture dates.

WHY THIS WORKS FOR ARCHAEOLOGY:
  - Different providers captured imagery at different seasons/years
  - Buried stone structures cause differential vegetation stress
  - Temporal variance in NDVI-proxy highlights "something underneath"
  - PCA over 3 providers separates natural terrain from anthropogenic patterns
  - Multi-view angle compositing suppresses shadows from one pass

OUTPUT CHANNELS (6-channel composite):
  B1: Mean RGB (average across providers) — stable surface
  B2: StdDev RGB — temporal variance (high = something changed/is buried)
  B3: NDVI-proxy (visible green index from mean RGB) — vegetation health
  B4: NDVI-proxy variance — stress patterns across seasons
  B5: PCA-1 (dominant pattern across providers) — structural signal
  B6: PCA-2 (secondary pattern) — seasonal variation

USAGE:
  python scripts/temporal_stack.py build --zoom 18
  python scripts/temporal_stack.py build --zoom 16-18
  python scripts/temporal_stack.py stats
  python scripts/temporal_stack.py serve  # Start a tile server for the composites

OUTPUT:
  data/temporal_features/{z}/{x}/{y}.npy  (6-channel float32 numpy arrays)
  data/temporal_features_png/{z}/{x}/{y}.png  (false-color previews)

REQUIREMENTS:
  pip install numpy Pillow scikit-learn --break-system-packages
"""

import argparse
import json
import sys
import time
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

import warnings
import numpy as np
from PIL import Image

# Suppress sklearn PCA warnings on uniform tiles (ocean/desert)
warnings.filterwarnings("ignore", category=RuntimeWarning, module="sklearn")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TILE_ARCHIVE = PROJECT_ROOT / "data" / "tile_archive"
OUTPUT_DIR = PROJECT_ROOT / "data" / "temporal_features"
OUTPUT_PNG = PROJECT_ROOT / "data" / "temporal_features_png"

# Providers to stack (must exist in tile_archive/)
PROVIDERS = ["google_sat", "bing", "esri"]

# Provider-specific quirks
PROVIDER_ZOOM_LIMITS = {
    "google_sat": 21,
    "bing": 19,
    "esri": 19,
}


def ndvi_proxy(rgb: np.ndarray) -> np.ndarray:
    """
    NDVI proxy from visible RGB: (NIR_proxy - Red) / (NIR_proxy + Red)
    where NIR_proxy = 2*Green - Red (approximation for visible-only imagery).

    This is NOT real NDVI but correlates with vegetation health enough
    to detect differential stress patterns across providers/dates.
    """
    r, g, b = rgb[0], rgb[1], rgb[2]
    nir_approx = 2.0 * g - r
    nir_approx = np.clip(nir_approx, 0, 255)
    denom = nir_approx + r + 1e-6
    ndvi = (nir_approx - r) / denom
    return ndvi


def tile_to_array(path: Path) -> Optional[np.ndarray]:
    """Load a 256x256 JPEG tile as float32 RGB array, normalized to 0-1."""
    if not path.exists():
        return None
    try:
        img = Image.open(path).convert("RGB")
        if img.size != (256, 256):
            return None
        arr = np.array(img, dtype=np.float32) / 255.0
        return arr.transpose(2, 0, 1)  # (C, H, W)
    except Exception:
        return None


def compute_pca(stack_flat: np.ndarray, n_components: int = 2) -> np.ndarray:
    """
    PCA over the provider axis. stack_flat shape: (n_providers, n_pixels).
    Returns (n_components, n_pixels).
    """
    try:
        from sklearn.decomposition import PCA
    except ImportError:
        # Fallback: simple difference-based approximation
        print("  (sklearn not available — using difference-based PCA approximation)")
        # PC1 = mean (dominates)
        pc1 = np.mean(stack_flat, axis=0)
        # PC2 = first provider minus second (approximates direction of max variance)
        pc2 = stack_flat[0] - stack_flat[1] if stack_flat.shape[0] > 1 else pc1 * 0
        return np.stack([pc1, pc2], axis=0)

    pca = PCA(n_components=n_components, random_state=42)
    # Transpose: PCA expects (n_samples, n_features)
    transformed = pca.fit_transform(stack_flat.T).T
    return transformed


def process_tile(tx: int, ty: int, zoom: int) -> Optional[Tuple[np.ndarray, Dict]]:
    """
    Stack providers for a single tile. Returns (6-channel array, stats dict).
    """
    arrays = []
    providers_found = []

    for provider in PROVIDERS:
        if zoom > PROVIDER_ZOOM_LIMITS.get(provider, 18):
            continue
        path = TILE_ARCHIVE / provider / str(zoom) / str(tx) / f"{ty}.jpg"
        arr = tile_to_array(path)
        if arr is not None:
            arrays.append(arr)
            providers_found.append(provider)

    if len(arrays) < 2:
        return None  # Need at least 2 for meaningful comparison

    stack = np.stack(arrays, axis=0)  # (N, C, H, W)
    n_providers, n_channels, h, w = stack.shape

    # Channel 1: Mean RGB (stable surface)
    mean_rgb = np.mean(stack, axis=0)  # (C, H, W)

    # Channel 2: StdDev RGB (temporal variance)
    std_rgb = np.std(stack, axis=0)  # (C, H, W)
    std_scalar = np.mean(std_rgb, axis=0)  # (H, W) — single-channel variance

    # Channel 3: NDVI-proxy from mean
    ndvi_mean = ndvi_proxy(mean_rgb * 255)  # (H, W)

    # Channel 4: NDVI-proxy variance — stress difference between providers
    ndvi_per_provider = np.array([ndvi_proxy(arr * 255) for arr in arrays])  # (N, H, W)
    ndvi_var = np.std(ndvi_per_provider, axis=0)  # (H, W)

    # Channel 5-6: PCA over providers (grayscale intensity)
    # Stack per-pixel luminance across providers
    luminance = np.array([0.299 * a[0] + 0.587 * a[1] + 0.114 * a[2]
                          for a in arrays])  # (N, H, W)
    lum_flat = luminance.reshape(n_providers, -1)  # (N, H*W)
    pca_result = compute_pca(lum_flat, n_components=2)  # (2, H*W)
    pca1 = pca_result[0].reshape(h, w)  # Dominant structural pattern
    pca2 = pca_result[1].reshape(h, w)  # Seasonal / temporal variation

    # Compose 6-channel output
    # Channels: R_mean, G_mean, B_mean, temporal_variance, ndvi_mean, ndvi_var
    composite = np.stack([
        mean_rgb[0], mean_rgb[1], mean_rgb[2],  # RGB mean
        std_scalar,                               # Temporal variance
        ndvi_mean,                                # NDVI proxy
        ndvi_var,                                 # NDVI variance
    ], axis=0).astype(np.float32)

    stats = {
        "providers": providers_found,
        "n_providers": len(providers_found),
        "mean_brightness": float(np.mean(mean_rgb)),
        "temporal_variance": float(np.mean(std_scalar)),
        "ndvi_range": [float(np.min(ndvi_mean)), float(np.max(ndvi_mean))],
        "ndvi_var_range": [float(np.min(ndvi_var)), float(np.max(ndvi_var))],
    }

    return composite, stats


def make_preview_png(composite: np.ndarray, path: Path):
    """
    Generate a false-color PNG preview from the 6-channel composite.
    R = temporal variance, G = NDVI mean, B = mean brightness
    """
    h, w = composite.shape[1], composite.shape[2]

    # Normalize each channel to 0-255
    r = composite[3]  # temporal variance
    g = composite[4]  # NDVI mean
    b = np.mean(composite[:3], axis=0)  # mean brightness

    def norm(ch):
        ch_min, ch_max = np.percentile(ch, [1, 99])
        if ch_max - ch_min < 1e-6:
            return np.zeros_like(ch, dtype=np.uint8)
        return np.clip((ch - ch_min) / (ch_max - ch_min) * 255, 0, 255).astype(np.uint8)

    rgb = np.stack([norm(r), norm(g), norm(b)], axis=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(path, "PNG")


def collect_tiles(zoom: int) -> List[Tuple[int, int]]:
    """Find all (x,y) tiles that exist in at least 2 providers at given zoom."""
    tile_sets = {}
    for provider in PROVIDERS:
        if zoom > PROVIDER_ZOOM_LIMITS.get(provider, 18):
            continue
        pdir = TILE_ARCHIVE / provider / str(zoom)
        tiles = set()
        if pdir.exists():
            for xdir in pdir.iterdir():
                if xdir.is_dir():
                    for img in xdir.glob("*.jpg"):
                        try:
                            x = int(xdir.name)
                            y = int(img.stem)
                            tiles.add((x, y))
                        except ValueError:
                            continue
        tile_sets[provider] = tiles
        print(f"  {provider}: {len(tiles)} tiles")

    # Tiles present in at least 2 providers
    all_tiles = set()
    for provider, tiles in tile_sets.items():
        all_tiles |= tiles

    min_providers = 2
    common = []
    for t in all_tiles:
        count = sum(1 for tiles in tile_sets.values() if t in tiles)
        if count >= min_providers:
            common.append(t)

    return common


def build(zoom_range: str, limit: Optional[int] = None):
    """Build temporal feature composites for a zoom range."""
    if "-" in zoom_range:
        z_start, z_end = map(int, zoom_range.split("-"))
    else:
        z_start = z_end = int(zoom_range)

    print(f"Building temporal features for z{z_start}-{z_end}")
    print(f"Output: {OUTPUT_DIR}")

    grand_total = 0
    grand_skipped = 0

    for zoom in range(z_start, z_end + 1):
        print(f"\n--- z{zoom} ---")
        tiles = collect_tiles(zoom)
        print(f"  Tiles in ≥2 providers: {len(tiles)}")

        if limit:
            tiles = tiles[:limit]
            print(f"  (limited to {limit})")

        zoom_total = 0
        zoom_skipped = 0

        for i, (tx, ty) in enumerate(tiles):
            npy_path = OUTPUT_DIR / str(zoom) / str(tx) / f"{ty}.npy"

            # Skip if already done
            if npy_path.exists():
                zoom_skipped += 1
                if i % 500 == 0:
                    print(f"  [{i}/{len(tiles)}] ...")
                continue

            result = process_tile(tx, ty, zoom)
            if result is None:
                continue

            composite, stats = result

            # Save numpy array
            npy_path.parent.mkdir(parents=True, exist_ok=True)
            np.save(npy_path, composite)

            # Save preview PNG
            png_path = OUTPUT_PNG / str(zoom) / str(tx) / f"{ty}.png"
            make_preview_png(composite, png_path)

            zoom_total += 1
            grand_total += 1

            if i % 200 == 0:
                pct = (i + 1) / len(tiles) * 100
                print(f"  [{i+1}/{len(tiles)}] {pct:.0f}% | "
                      f"processed {zoom_total} | skipped {zoom_skipped}")

        grand_skipped += zoom_skipped
        print(f"  z{zoom} done: {zoom_total} processed, {zoom_skipped} skipped")

    print(f"\n{'='*60}")
    print(f"COMPLETE: {grand_total} processed, {grand_skipped} skipped")
    print(f"Numpy arrays: {OUTPUT_DIR}")
    print(f"PNG previews: {OUTPUT_PNG}")

    # Summary stats
    total_size = 0
    for npy in OUTPUT_DIR.rglob("*.npy"):
        total_size += npy.stat().st_size
    print(f"Total size: {total_size / 1024**2:.1f} MB")


def show_stats():
    """Show statistics about what can be stacked."""
    print("Multi-provider temporal stacking availability")
    print("=" * 60)

    for zoom in range(13, 21):
        tiles = collect_tiles(zoom)
        if not tiles:
            continue

        # Count how many have 3 providers vs 2
        p3 = 0
        p2 = 0
        for tx, ty in tiles:
            count = 0
            for provider in PROVIDERS:
                if zoom > PROVIDER_ZOOM_LIMITS.get(provider, 18):
                    continue
                path = TILE_ARCHIVE / provider / str(zoom) / str(tx) / f"{ty}.jpg"
                if path.exists():
                    count += 1
            if count >= 3:
                p3 += 1
            elif count >= 2:
                p2 += 1

        existing = 0
        for tx, ty in tiles:
            if (OUTPUT_DIR / str(zoom) / str(tx) / f"{ty}.npy").exists():
                existing += 1

        print(f"  z{zoom}: {len(tiles):>5} tiles (3-prov: {p3}, 2-prov: {p2}) | "
              f"already built: {existing}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Multi-provider temporal feature stacking for archaeological detection")
    parser.add_argument("action", nargs="?", default="stats",
                        choices=["build", "stats"])
    parser.add_argument("--zoom", type=str, default="18",
                        help="Zoom level or range (e.g., '18' or '16-18')")
    parser.add_argument("--limit", type=int, default=None,
                        help="Limit tiles per zoom (for testing)")

    args = parser.parse_args()

    if args.action == "stats":
        show_stats()
    else:
        build(args.zoom, args.limit)
