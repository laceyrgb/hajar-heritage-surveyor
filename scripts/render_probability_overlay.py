#!/usr/bin/env python3
"""
Render the RF probability surface as a PNG with colormap + alpha for use
as a Leaflet ImageOverlay on the dashboard.

Low probability → fully transparent
High probability → opaque hot color (red/yellow)
"""

import json, os, sys
import numpy as np
import rasterio

SRC = "data/rf_surface/probability_surface.tif"
OUT_PNG = "web/public/rf_probability_overlay.png"
OUT_META = "web/public/rf_probability_overlay.json"


def hot_colormap(values):
    """
    Map values [0,1] to RGBA using an inferno-like ramp.
    Below 0.2 = fully transparent. 0.2-1.0 fades from purple → red → yellow.
    """
    h, w = values.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    v = np.clip(values, 0, 1)

    # Color stops: (threshold, R, G, B)
    stops = [
        (0.20,  20,  20, 100),  # dark purple
        (0.40, 130,  30, 130),  # purple
        (0.60, 220,  50,  60),  # red
        (0.80, 255, 140,  20),  # orange
        (1.00, 255, 240,  60),  # yellow
    ]

    for y in range(h):
        for x in range(w):
            val = v[y, x]
            if val < 0.2:
                continue
            # Find which segment
            prev_t, prev_r, prev_g, prev_b = stops[0]
            for t, r, g, b in stops[1:]:
                if val <= t:
                    frac = (val - prev_t) / max(t - prev_t, 1e-6)
                    cr = int(prev_r + (r - prev_r) * frac)
                    cg = int(prev_g + (g - prev_g) * frac)
                    cb = int(prev_b + (b - prev_b) * frac)
                    # Alpha scales from 100 at threshold 0.2 to 220 at 1.0
                    alpha = int(80 + (val - 0.2) * 180)
                    rgba[y, x] = [cr, cg, cb, min(alpha, 220)]
                    break
                prev_t, prev_r, prev_g, prev_b = t, r, g, b
    return rgba


def hot_colormap_vectorized(values):
    """Vectorized version — much faster than per-pixel loop."""
    h, w = values.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    v = np.clip(values, 0, 1)

    # Define the color ramp arrays
    stops_t = np.array([0.20, 0.40, 0.60, 0.80, 1.00])
    stops_r = np.array([ 20, 130, 220, 255, 255])
    stops_g = np.array([ 20,  30,  50, 140, 240])
    stops_b = np.array([100, 130,  60,  20,  60])

    # Interpolate each channel
    mask = v >= 0.20
    cr = np.interp(v, stops_t, stops_r)
    cg = np.interp(v, stops_t, stops_g)
    cb = np.interp(v, stops_t, stops_b)
    alpha = np.clip((v - 0.20) * 180 + 80, 0, 220)

    rgba[..., 0] = np.where(mask, cr, 0).astype(np.uint8)
    rgba[..., 1] = np.where(mask, cg, 0).astype(np.uint8)
    rgba[..., 2] = np.where(mask, cb, 0).astype(np.uint8)
    rgba[..., 3] = np.where(mask, alpha, 0).astype(np.uint8)
    return rgba


def main():
    if not os.path.exists(SRC):
        print(f"Source not found: {SRC}")
        sys.exit(1)

    print(f"Reading {SRC}...")
    with rasterio.open(SRC) as ds:
        prob = ds.read(1).astype(np.float32)
        bounds = ds.bounds
        h, w = prob.shape

    prob = np.nan_to_num(prob, nan=0.0, posinf=0.0, neginf=0.0)
    print(f"  Shape: {h}x{w}, range: [{prob.min():.3f}, {prob.max():.3f}], mean: {prob.mean():.3f}")
    print(f"  Pixels >= 0.4: {(prob >= 0.4).sum()} ({(prob >= 0.4).sum() / prob.size * 100:.1f}%)")

    print("Rendering colormap...")
    rgba = hot_colormap_vectorized(prob)

    try:
        from PIL import Image
    except ImportError:
        print("Install Pillow: pip install pillow")
        sys.exit(1)

    img = Image.fromarray(rgba, mode="RGBA")
    img.save(OUT_PNG, optimize=True)
    print(f"  Saved → {OUT_PNG} ({os.path.getsize(OUT_PNG) // 1024} KB)")

    meta = {
        "source": SRC,
        "bounds": {
            "north": bounds.top,
            "south": bounds.bottom,
            "east": bounds.right,
            "west": bounds.left,
        },
        "width": w,
        "height": h,
        "value_range": [0.0, 1.0],
        "alpha_threshold": 0.20,
        "colormap": "inferno-like (purple→red→yellow)",
        "description": "Random Forest archaeological probability surface — higher = more likely site",
    }
    with open(OUT_META, "w") as f:
        json.dump(meta, f, indent=2)
    print(f"  Metadata → {OUT_META}")


if __name__ == "__main__":
    main()
