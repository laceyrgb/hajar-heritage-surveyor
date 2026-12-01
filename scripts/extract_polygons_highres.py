#!/usr/bin/env python3
"""
High-resolution polygon extraction from cached Google z20 tiles.

The 60m RF probability surface produces fuzzy ~200m blobs that don't trace
actual structures. This instead segments the real high-res imagery (0.13m/px
at z20) around each pin to outline the visible feature.

Method per candidate:
  1. Stitch cached Google z20 tiles covering a box around the pin
  2. Grayscale + local-contrast structure map (stone/walls differ from desert)
  3. Adaptive threshold + morphology → binary structure mask
  4. Keep the connected component containing (or nearest) the pin center
  5. Trace its contour → geographic polygon, ANCHORED to the pin
  6. Fall back to a small box at the pin if no clear structure

Usage:
  python scripts/extract_polygons_highres.py --candidates web/public/candidates_mountain.json
"""

import argparse, json, math, os
import numpy as np

TILE_DIR = "data/tile_archive/google_sat"
TILE_SIZE = 256
ZOOM = 20
BOX_RADIUS_M = 120  # half-width of the analysis window around the pin


def deg2tile_f(lat, lng, zoom):
    """Fractional tile coordinates."""
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = (lng + 180) / 360 * n
    y = (1 - math.log(math.tan(lat_rad) + 1 / math.cos(lat_rad)) / math.pi) / 2 * n
    return x, y


def tile_to_deg(x, y, zoom):
    n = 2 ** zoom
    lng = x / n * 360 - 180
    lat_rad = math.atan(math.sinh(math.pi * (1 - 2 * y / n)))
    return math.degrees(lat_rad), lng


def meters_per_pixel(lat, zoom):
    return 156543.03392 * math.cos(math.radians(lat)) / (2 ** zoom)


def stitch_tiles(lat, lng, radius_m):
    """Load cached z20 tiles into one array covering ±radius_m around (lat,lng)."""
    from PIL import Image

    mpp = meters_per_pixel(lat, ZOOM)
    radius_px = int(radius_m / mpp)

    cx, cy = deg2tile_f(lat, lng, ZOOM)
    center_px_x = cx * TILE_SIZE
    center_px_y = cy * TILE_SIZE

    px_left = center_px_x - radius_px
    px_right = center_px_x + radius_px
    px_top = center_px_y - radius_px
    px_bottom = center_px_y + radius_px

    tx0 = int(px_left // TILE_SIZE)
    tx1 = int(px_right // TILE_SIZE)
    ty0 = int(px_top // TILE_SIZE)
    ty1 = int(px_bottom // TILE_SIZE)

    n_cols = tx1 - tx0 + 1
    n_rows = ty1 - ty0 + 1
    canvas = np.zeros((n_rows * TILE_SIZE, n_cols * TILE_SIZE, 3), dtype=np.uint8)

    found_any = False
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            path = os.path.join(TILE_DIR, str(ZOOM), str(tx), f"{ty}.jpg")
            if os.path.exists(path):
                try:
                    img = np.array(Image.open(path).convert("RGB"))
                    ry = (ty - ty0) * TILE_SIZE
                    rx = (tx - tx0) * TILE_SIZE
                    canvas[ry:ry+TILE_SIZE, rx:rx+TILE_SIZE] = img[:TILE_SIZE, :TILE_SIZE]
                    found_any = True
                except Exception:
                    pass

    if not found_any:
        return None, None

    # Crop to the exact window
    crop_x0 = int(px_left - tx0 * TILE_SIZE)
    crop_y0 = int(px_top - ty0 * TILE_SIZE)
    crop_x1 = crop_x0 + 2 * radius_px
    crop_y1 = crop_y0 + 2 * radius_px
    crop = canvas[crop_y0:crop_y1, crop_x0:crop_x1]

    # Geo-reference of the crop: top-left corner
    tl_lat, tl_lng = lat, lng  # placeholder; compute precise corner
    tl_px_x = px_left
    tl_px_y = px_top
    tl_lat = tile_to_deg(0, tl_px_y / TILE_SIZE, ZOOM)[0]
    tl_lng = tile_to_deg(tl_px_x / TILE_SIZE, 0, ZOOM)[1]
    transform = {"tl_lat": tl_lat, "tl_lng": tl_lng, "mpp": mpp,
                 "px_left": tl_px_x, "px_top": tl_px_y}
    return crop, transform


def segment_structure(rgb, pin_row, pin_col):
    """
    Segment the visible structure near the pin center.
    Stone structures / walls / cleared areas differ in brightness + texture
    from surrounding desert. Use local contrast + adaptive threshold.
    """
    from scipy import ndimage
    from skimage import measure, filters, morphology

    gray = rgb.mean(axis=2)

    # Local texture: standard deviation in a small window highlights edges/walls.
    # Vectorized via E[x^2]-E[x]^2 (generic_filter+np.std is ~1000x slower here).
    win = 5
    local_m = ndimage.uniform_filter(gray, size=win)
    local_sq = ndimage.uniform_filter(gray * gray, size=win)
    texture = np.sqrt(np.maximum(local_sq - local_m * local_m, 0.0))

    # Combine: structures stand out as either bright OR high-texture vs local mean
    local_mean = ndimage.uniform_filter(gray, size=31)
    bright_anom = np.abs(gray - local_mean)

    score = (bright_anom / (bright_anom.max() + 1e-6)) * 0.5 + \
            (texture / (texture.max() + 1e-6)) * 0.5

    # Threshold via Otsu on the score
    try:
        thresh = filters.threshold_otsu(score)
    except Exception:
        thresh = score.mean() + score.std()
    binary = score > thresh

    # Morphology: close gaps, remove specks
    binary = morphology.binary_closing(binary, morphology.disk(3))
    binary = morphology.remove_small_objects(binary, min_size=30)

    # Connected components; keep the one containing the pin (or nearest)
    labels, n = ndimage.label(binary)
    if n == 0:
        return None

    seed_label = labels[pin_row, pin_col]
    if seed_label == 0:
        # nearest labelled region to the pin
        best, best_d = 0, 1e9
        for lbl in range(1, n + 1):
            rs, cs = np.where(labels == lbl)
            d = np.min((rs - pin_row) ** 2 + (cs - pin_col) ** 2)
            if d < best_d:
                best_d, best = d, lbl
        # only accept if reasonably close (< 40 px ~ 5m)
        if best_d > 40 ** 2:
            return None
        seed_label = best

    mask = labels == seed_label

    # Reject if it's the whole window (segmentation failed / uniform area)
    if mask.sum() > 0.6 * mask.size:
        return None

    contours = measure.find_contours(mask.astype(float), 0.5)
    if not contours:
        return None
    contour = max(contours, key=len)
    # Simplify contour to ~20 points
    from skimage.measure import approximate_polygon
    simplified = approximate_polygon(contour, tolerance=2.0)
    return simplified if len(simplified) >= 3 else contour


def extract_for_candidate(lat, lng):
    """Return a geo polygon dict for one candidate, or None."""
    crop, tf = stitch_tiles(lat, lng, BOX_RADIUS_M)
    if crop is None or crop.shape[0] < 20:
        return None

    pin_row = crop.shape[0] // 2
    pin_col = crop.shape[1] // 2

    contour = segment_structure(crop, pin_row, pin_col)
    if contour is None:
        return None

    # Convert pixel contour → geo coords
    mpp = tf["mpp"]
    coords = []
    for r, c in contour:
        # Global pixel position
        gpx = tf["px_left"] + c
        gpy = tf["px_top"] + r
        plat, _ = tile_to_deg(0, gpy / TILE_SIZE, ZOOM)
        _, plng = tile_to_deg(gpx / TILE_SIZE, 0, ZOOM)
        coords.append([round(plng, 7), round(plat, 7)])

    # Metrics
    lats = [p[1] for p in coords]
    lngs = [p[0] for p in coords]
    h_m = (max(lats) - min(lats)) * 111320
    w_m = (max(lngs) - min(lngs)) * 111320 * math.cos(math.radians(lat))
    # Shoelace area in meters
    pts_m = [((p[0] - lngs[0]) * 111320 * math.cos(math.radians(lat)),
              (p[1] - lats[0]) * 111320) for p in coords]
    area = abs(sum(pts_m[i][0]*pts_m[i-1][1] - pts_m[i-1][0]*pts_m[i][1]
                   for i in range(len(pts_m)))) / 2
    perim = sum(math.dist(pts_m[i], pts_m[i-1]) for i in range(len(pts_m)))
    aspect = max(w_m, h_m) / max(min(w_m, h_m), 1)
    compactness = (4 * math.pi * area) / max(perim ** 2, 1)

    if aspect > 4:
        shape = "linear"
    elif compactness > 0.6:
        shape = "circular"
    elif aspect < 2 and compactness > 0.35:
        shape = "compact"
    elif aspect > 2:
        shape = "elongated"
    else:
        shape = "irregular"

    return {
        "coords": coords,
        "area_m2": round(area, 1),
        "perimeter_m": round(perim, 1),
        "bbox_size_m": {"width": round(w_m, 1), "height": round(h_m, 1)},
        "aspect_ratio": round(aspect, 2),
        "compactness": round(compactness, 3),
        "shape_class": shape,
        "source": "google_z20_segmentation",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", default="web/public/candidates_mountain.json")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    cands = json.load(open(args.candidates))
    print(f"Extracting high-res polygons for {len(cands)} candidates...")

    got = miss = 0
    by_shape = {}
    for i, c in enumerate(cands):
        poly = extract_for_candidate(c["lat"], c["lng"])
        if poly:
            c["polygon"] = poly
            c["area_sq_m"] = poly["area_m2"]
            got += 1
            by_shape[poly["shape_class"]] = by_shape.get(poly["shape_class"], 0) + 1
        else:
            # Remove the old (misaligned) 60m polygon rather than keep a bad one
            c.pop("polygon", None)
            miss += 1
        if (i + 1) % 25 == 0:
            print(f"  {i+1}/{len(cands)} ({got} traced, {miss} no clear structure)")

    print(f"\nTraced {got}/{len(cands)} structures from z20 imagery")
    print(f"No clear structure (polygon removed): {miss}")
    print(f"Shape distribution: {by_shape}")
    if got:
        areas = [c["polygon"]["area_m2"] for c in cands if "polygon" in c]
        print(f"Area: min={min(areas):.0f} median={sorted(areas)[len(areas)//2]:.0f} max={max(areas):.0f} m²")

    out = args.output or args.candidates
    json.dump(cands, open(out, "w"), indent=2)
    print(f"Saved → {out}")


if __name__ == "__main__":
    main()
