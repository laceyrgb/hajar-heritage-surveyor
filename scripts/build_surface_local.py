#!/usr/bin/env python3
"""
build_surface_local.py — build the probability surface with the LOCAL model.

Unlike rf_probability_surface.py (which trains + classifies inside Earth Engine
and only yields an OOB number), this:
  1. exports the RAW covariate stack from GEE in tiles (reusing the same tiling),
  2. trains the calibrated gradient-boosting model LOCALLY on the exported
     feature table (surface_model.py — EMIT-drop + declustering + expert weight
     + isotonic calibration), and
  3. predicts P(site) per pixel locally, writing a stitched GeoTIFF + mask.

This is what lets the measured no-new-data wins reach the actual surface.

USAGE:
  python scripts/build_surface_local.py \
      --aoi rak_survey_ext \
      --table data/rf_surface/training_table_v2.csv \
      --threshold 0.4 --out-prefix v7
"""
import argparse
import os
import sys
import tempfile

import ee
import numpy as np
import rasterio
from rasterio.transform import from_bounds

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import surface_model as sm
from rf_probability_surface import AOI_PRESETS, build_covariate_stack
import rf_eval

OUTPUT_DIR = "data/rf_surface"
EXPORT_SCALE_M = 60
N_COLS = N_ROWS = 5


def export_stack_array(stack, band_names, bounds):
    """Pull the raw covariate stack from GEE in tiles -> (bands, H, W) array."""
    w_deg = bounds["east"] - bounds["west"]
    h_deg = bounds["north"] - bounds["south"]
    px_w = int(w_deg * 111320 / EXPORT_SCALE_M)
    px_h = int(h_deg * 111320 / EXPORT_SCALE_M)
    nb = len(band_names)
    full = np.full((nb, px_h, px_w), np.nan, dtype=np.float32)

    tile_w, tile_h = px_w // N_COLS, px_h // N_ROWS
    tw_deg, th_deg = w_deg / N_COLS, h_deg / N_ROWS
    img = stack.toFloat()

    for tr in range(N_ROWS):
        for tc in range(N_COLS):
            t_west = bounds["west"] + tc * tw_deg
            t_north = bounds["north"] - tr * th_deg
            tw = tile_w if tc < N_COLS - 1 else px_w - tc * tile_w
            th = tile_h if tr < N_ROWS - 1 else px_h - tr * tile_h
            request = {
                "expression": img,
                "fileFormat": "GEO_TIFF",
                "grid": {
                    "dimensions": {"width": tw, "height": th},
                    "affineTransform": {
                        "scaleX": tw_deg / tw, "shearX": 0, "translateX": t_west,
                        "shearY": 0, "scaleY": -th_deg / th, "translateY": t_north,
                    },
                    "crsCode": "EPSG:4326",
                },
            }
            raw = ee.data.computePixels(request)
            with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
                tmp.write(raw)
                tmp_path = tmp.name
            with rasterio.open(tmp_path) as ds:
                tile = ds.read()  # (bands, th, tw)
            os.unlink(tmp_path)
            full[:, tr * tile_h:tr * tile_h + th, tc * tile_w:tc * tile_w + tw] = tile[:, :th, :tw]
            print(f"  stack tile [{tr},{tc}]: {tw}x{th}")

    transform = from_bounds(bounds["west"], bounds["south"],
                            bounds["east"], bounds["north"], px_w, px_h)
    return full, transform, px_w, px_h


def main():
    ap = argparse.ArgumentParser(description="Build probability surface with local calibrated model")
    ap.add_argument("--aoi", default="rak_survey_ext", choices=list(AOI_PRESETS.keys()))
    ap.add_argument("--table", default="data/rf_surface/training_table_v2.csv")
    ap.add_argument("--threshold", type=float, default=0.4)
    ap.add_argument("--out-prefix", default="v7")
    args = ap.parse_args()

    print("Training local model from table...")
    df = rf_eval.load_table(args.table)
    model, cols = sm.train_model(df, calibrate=True, use_weights=True)
    print(f"  trained calibrated GB on {len(df)} rows, {len(cols)} features (EMIT dropped)")

    ee.Initialize()
    bounds = AOI_PRESETS[args.aoi]
    aoi_geom = ee.Geometry.Rectangle([bounds["west"], bounds["south"],
                                      bounds["east"], bounds["north"]])
    print("Building covariate stack in GEE...")
    stack = build_covariate_stack(aoi_geom)
    band_names = stack.bandNames().getInfo()

    missing = [c for c in cols if c not in band_names]
    if missing:
        raise SystemExit(f"Model needs bands absent from the stack: {missing}")

    print("Exporting raw covariate stack (tiled)...")
    arr, transform, px_w, px_h = export_stack_array(stack, band_names, bounds)

    print("Predicting surface locally...")
    surface = sm.predict_surface(model, arr, cols, band_names)
    mask = (surface >= args.threshold).astype(np.float32)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    prof = {"driver": "GTiff", "dtype": "float32", "count": 1,
            "width": px_w, "height": px_h, "crs": "EPSG:4326",
            "transform": transform, "nodata": float("nan")}
    surf_path = os.path.join(OUTPUT_DIR, f"probability_surface_{args.out_prefix}.tif")
    mask_path = os.path.join(OUTPUT_DIR, f"candidate_mask_{args.out_prefix}.tif")
    with rasterio.open(surf_path, "w", **prof) as dst:
        dst.write(np.nan_to_num(surface, nan=0.0), 1)
    with rasterio.open(mask_path, "w", **prof) as dst:
        dst.write(np.nan_to_num(mask, nan=0.0), 1)

    valid = np.isfinite(surface)
    flagged = float((surface[valid] >= args.threshold).mean()) if valid.any() else 0.0
    print(f"\nWrote {surf_path} ({px_w}x{px_h})")
    print(f"Wrote {mask_path}")
    print(f"Candidate area at P>={args.threshold}: {flagged*100:.1f}% of AOI")


if __name__ == "__main__":
    main()
