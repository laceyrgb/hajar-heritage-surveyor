#!/usr/bin/env python3
"""
render_overlay.py — render a probability-surface GeoTIFF to a dashboard overlay.

Produces a viridis-style PNG (transparent where P below --min-alpha) plus a
sidecar JSON with WGS84 bounds + colormap notes, matching the existing
web/public/rf_probability_overlay_v5.{png,json} the dashboard image layer reads.

USAGE:
  python scripts/render_overlay.py \
      --surface data/rf_surface/probability_surface_v7.tif \
      --out web/public/rf_probability_overlay_v7 \
      --label "v7 calibrated (spatial-CV ROC 0.835)"
"""
import argparse
import json

import numpy as np
import rasterio
from matplotlib import cm
from PIL import Image


def render(surface_path, out_prefix, label, min_alpha=0.15):
    with rasterio.open(surface_path) as ds:
        arr = ds.read(1).astype(np.float32)
        b = ds.bounds
    arr = np.nan_to_num(arr, nan=0.0)
    arr = np.clip(arr, 0.0, 1.0)

    rgba = (cm.viridis(arr) * 255).astype(np.uint8)   # (H,W,4)
    # transparent where probability is negligible, so the basemap shows through
    rgba[..., 3] = np.where(arr >= min_alpha, 200, 0).astype(np.uint8)

    png_path = f"{out_prefix}.png"
    Image.fromarray(rgba, mode="RGBA").save(png_path)

    meta = {
        "bounds": {"west": float(b.left), "east": float(b.right),
                   "south": float(b.bottom), "north": float(b.top)},
        "min": 0.0, "max": 1.0,
        "label": label,
        "_comment_render": "viridis: dark=low, yellow=high P(site). "
                           f"Generated from {surface_path}.",
    }
    json_path = f"{out_prefix}.json"
    with open(json_path, "w") as f:
        json.dump(meta, f, indent=2)

    flagged = float((arr >= 0.4).mean())
    print(f"Wrote {png_path} ({rgba.shape[1]}x{rgba.shape[0]}) + {json_path}")
    print(f"  bounds W{b.left:.3f} S{b.bottom:.3f} E{b.right:.3f} N{b.top:.3f}")
    print(f"  P>=0.4 covers {flagged*100:.1f}% of the grid")


def main():
    ap = argparse.ArgumentParser(description="Render probability surface to dashboard overlay")
    ap.add_argument("--surface", required=True)
    ap.add_argument("--out", required=True, help="output path prefix (no extension)")
    ap.add_argument("--label", default="RF probability surface")
    ap.add_argument("--min-alpha", type=float, default=0.15)
    args = ap.parse_args()
    render(args.surface, args.out, args.label, args.min_alpha)


if __name__ == "__main__":
    main()
