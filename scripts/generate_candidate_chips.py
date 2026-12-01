#!/usr/bin/env python3
"""
generate_candidate_chips.py — Real imagery tile per flagged candidate
=====================================================================

Each RF candidate is just a pin + (optionally) a traced polygon. Reviewers
can't see what the scanner actually flagged without manually hunting the spot
on the basemap. This cuts a real satellite chip for EVERY candidate from the
cached tile archive, burns in the traced polygon + a center crosshair, and
wires `raw_chip_url` / `thumbnail` so the dashboard can show it inline.

Per candidate:
  1. Pick the best cached zoom (google_sat z20 -> z19 -> z18) whose tiles exist
  2. Stitch tiles into a fixed GROUND window (CHIP_M meters across) around the pin
  3. Resize to OUT_PX so every chip shows the same footprint regardless of zoom
  4. Draw the traced polygon (if a real high-res one exists) + center crosshair
  5. Save web/public/candidate_chips/{id}.png and set raw_chip_url/thumbnail

Usage:
  python scripts/generate_candidate_chips.py
  python scripts/generate_candidate_chips.py --candidates web/public/candidates_mountain.json
"""

import argparse
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw

TILE_SIZE = 256
CHIP_M = 180.0          # ground width/height of every chip, in meters
OUT_PX = 512            # output resolution (square)
# Source preference: (subdir, zoom). First one with a center tile present wins.
SOURCES = [
    ("google_sat", 20),
    ("google_sat", 19),
    ("google_sat", 18),
    ("esri", 18),
]
TILE_ROOT = "data/tile_archive"


def deg2tile_f(lat, lng, zoom):
    """Fractional tile coordinates (Web Mercator)."""
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = (lng + 180.0) / 360.0 * n
    y = (1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def meters_per_pixel(lat, zoom):
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** zoom)


def tile_path(src, zoom, tx, ty):
    return os.path.join(TILE_ROOT, src, str(zoom), str(tx), f"{ty}.jpg")


def window_tiles(lat, lng, zoom):
    """Tile (tx,ty) range covering the CHIP_M window at this zoom."""
    mpp = meters_per_pixel(lat, zoom)
    radius_px = CHIP_M / 2.0 / mpp
    fx, fy = deg2tile_f(lat, lng, zoom)
    cx, cy = fx * TILE_SIZE, fy * TILE_SIZE
    tx0, tx1 = int((cx - radius_px) // TILE_SIZE), int((cx + radius_px) // TILE_SIZE)
    ty0, ty1 = int((cy - radius_px) // TILE_SIZE), int((cy + radius_px) // TILE_SIZE)
    return [(tx, ty) for tx in range(tx0, tx1 + 1) for ty in range(ty0, ty1 + 1)]


def pick_source(lat, lng):
    """Highest-res source whose tiles FULLY cover the window (no black gaps).
    Falls back to a coarser zoom rather than rendering a chip full of holes."""
    for src, zoom in SOURCES:
        tiles = window_tiles(lat, lng, zoom)
        if tiles and all(os.path.exists(tile_path(src, zoom, tx, ty)) for tx, ty in tiles):
            return src, zoom
    return None, None


def stitch_window(lat, lng, src, zoom):
    """
    Stitch tiles into a CHIP_M-meter window centered on (lat,lng).
    Returns (PIL.Image resized to OUT_PX, window dict) or (None, None).
    window carries the tile-pixel transform needed to project geo -> chip px.
    """
    mpp = meters_per_pixel(lat, zoom)
    radius_px = CHIP_M / 2.0 / mpp

    fx, fy = deg2tile_f(lat, lng, zoom)
    cx, cy = fx * TILE_SIZE, fy * TILE_SIZE
    px_left, px_top = cx - radius_px, cy - radius_px
    px_right, px_bottom = cx + radius_px, cy + radius_px

    tx0, tx1 = int(px_left // TILE_SIZE), int(px_right // TILE_SIZE)
    ty0, ty1 = int(px_top // TILE_SIZE), int(px_bottom // TILE_SIZE)

    canvas = np.zeros(((ty1 - ty0 + 1) * TILE_SIZE, (tx1 - tx0 + 1) * TILE_SIZE, 3), dtype=np.uint8)
    found = False
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            p = tile_path(src, zoom, tx, ty)
            if os.path.exists(p):
                try:
                    img = np.array(Image.open(p).convert("RGB"))
                    ry, rx = (ty - ty0) * TILE_SIZE, (tx - tx0) * TILE_SIZE
                    canvas[ry:ry + TILE_SIZE, rx:rx + TILE_SIZE] = img[:TILE_SIZE, :TILE_SIZE]
                    found = True
                except Exception:
                    pass
    if not found:
        return None, None

    cx0 = int(round(px_left - tx0 * TILE_SIZE))
    cy0 = int(round(px_top - ty0 * TILE_SIZE))
    side = int(round(2 * radius_px))
    crop = canvas[cy0:cy0 + side, cx0:cx0 + side]
    if crop.shape[0] < 8 or crop.shape[1] < 8 or crop.max() < 5:
        return None, None

    img = Image.fromarray(crop).resize((OUT_PX, OUT_PX), Image.LANCZOS)
    window = {"zoom": zoom, "px_left": px_left, "px_top": px_top, "side_px": 2 * radius_px}
    return img, window


def geo_to_chip(plng, plat, window):
    """Project a geographic point to chip pixel coords."""
    fx, fy = deg2tile_f(plat, plng, window["zoom"])
    gpx, gpy = fx * TILE_SIZE, fy * TILE_SIZE
    x = (gpx - window["px_left"]) / window["side_px"] * OUT_PX
    y = (gpy - window["px_top"]) / window["side_px"] * OUT_PX
    return x, y


def draw_overlay(img, cand, window):
    """Burn the traced polygon (high-res only) + center crosshair onto the chip."""
    draw = ImageDraw.Draw(img, "RGBA")
    poly = cand.get("polygon") or {}
    # Only draw real high-res structure outlines, not the fuzzy 60m RF blobs.
    if poly.get("source", "").startswith("google_z") and poly.get("coords"):
        pts = [geo_to_chip(lng, lat, window) for lng, lat in poly["coords"]]
        if len(pts) >= 3:
            draw.line(pts + [pts[0]], fill=(96, 165, 250, 235), width=3)
            draw.polygon(pts, fill=(96, 165, 250, 45))

    # Center crosshair on the flagged pin
    c = OUT_PX / 2
    arm, gap = 22, 7
    col = (255, 215, 0, 255)
    draw.line([(c - arm, c), (c - gap, c)], fill=col, width=2)
    draw.line([(c + gap, c), (c + arm, c)], fill=col, width=2)
    draw.line([(c, c - arm), (c, c - gap)], fill=col, width=2)
    draw.line([(c, c + gap), (c, c + arm)], fill=col, width=2)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", default="web/public/candidates_mountain.json")
    ap.add_argument("--outdir", default="web/public/candidate_chips")
    args = ap.parse_args()

    cands = json.load(open(args.candidates))
    os.makedirs(args.outdir, exist_ok=True)
    rel_dir = os.path.basename(args.outdir.rstrip("/"))

    got = miss = 0
    by_zoom = {}
    for i, c in enumerate(cands):
        src, zoom = pick_source(c["lat"], c["lng"])
        if src is None:
            c["raw_chip_url"] = c["thumbnail"] = None
            c["chip_zoom"] = None
            miss += 1
            continue
        img, window = stitch_window(c["lat"], c["lng"], src, zoom)
        if img is None:
            c["raw_chip_url"] = c["thumbnail"] = None
            c["chip_zoom"] = None
            miss += 1
            continue
        img = draw_overlay(img, c, window)
        fname = f"{c['id']}.png"
        img.save(os.path.join(args.outdir, fname), "PNG")
        url = f"{rel_dir}/{fname}"
        c["raw_chip_url"] = url
        c["thumbnail"] = url
        c["chip_zoom"] = zoom
        c["chip_source"] = src
        c["chip_ground_m"] = CHIP_M
        got += 1
        by_zoom[(src, zoom)] = by_zoom.get((src, zoom), 0) + 1
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(cands)} ({got} chips, {miss} no imagery)")

    json.dump(cands, open(args.candidates, "w"), indent=2)
    print(f"\nGenerated {got}/{len(cands)} candidate chips -> {args.outdir}")
    print(f"No cached imagery: {miss}")
    print("By source/zoom:", {f"{s}_z{z}": n for (s, z), n in sorted(by_zoom.items())})
    print(f"Updated raw_chip_url/thumbnail in {args.candidates}")


if __name__ == "__main__":
    main()
