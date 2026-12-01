#!/usr/bin/env python3
"""
Extract polygon outlines for each detection from the RF probability surface.

For each candidate point:
1. Find the connected high-probability region containing it
2. Extract the contour as a polygon
3. Compute area, perimeter, orientation, shape metrics
4. Save back into the candidates JSON with a `polygon` field

Usage:
  python scripts/extract_polygons.py
  python scripts/extract_polygons.py --threshold 0.35
"""

import argparse, json, math, os
import numpy as np
import rasterio
from skimage import measure
from scipy import ndimage


def haversine(lat1, lng1, lat2, lng2):
    R = 6371000
    p = math.pi / 180
    a = 0.5 - math.cos((lat2-lat1)*p)/2 + math.cos(lat1*p)*math.cos(lat2*p)*(1-math.cos((lng2-lng1)*p))/2
    return 2 * R * math.asin(math.sqrt(a))


def pixel_to_geo(row, col, transform):
    lng = transform.c + col * transform.a
    lat = transform.f + row * transform.e
    return lat, lng


def geo_to_pixel(lat, lng, transform):
    col = int((lng - transform.c) / transform.a)
    row = int((lat - transform.f) / transform.e)
    return row, col


def extract_polygon_for_point(prob, transform, lat, lng, threshold=0.35,
                               max_radius_pixels=20, min_pixels=3):
    """
    Extract a polygon around the given coordinate.
    Returns: dict with polygon coords, area_m2, perimeter_m, etc.
    """
    row, col = geo_to_pixel(lat, lng, transform)
    H, W = prob.shape
    if not (0 <= row < H and 0 <= col < W):
        return None

    # Extract a local window
    r0 = max(0, row - max_radius_pixels)
    r1 = min(H, row + max_radius_pixels + 1)
    c0 = max(0, col - max_radius_pixels)
    c1 = min(W, col + max_radius_pixels + 1)
    window = prob[r0:r1, c0:c1]

    # Threshold to binary
    binary = window >= threshold
    if not binary.any():
        return None

    # Connected components — find the one containing the seed pixel
    labels, num = ndimage.label(binary)
    seed_label = labels[row - r0, col - c0]
    if seed_label == 0:
        # Seed pixel isn't above threshold — find the nearest labeled region
        if num == 0:
            return None
        # Pick the closest labeled region
        from scipy.spatial import cKDTree
        for lbl in range(1, num + 1):
            mask = labels == lbl
            rs, cs = np.where(mask)
            dists = np.sqrt((rs - (row - r0))**2 + (cs - (col - c0))**2)
            if dists.min() < 3:
                seed_label = lbl
                break
        if seed_label == 0:
            return None

    region_mask = labels == seed_label
    if region_mask.sum() < min_pixels:
        return None

    # Extract contour (use marching squares on the region mask)
    contours = measure.find_contours(region_mask.astype(float), 0.5)
    if not contours:
        return None
    # Take the longest contour
    contour = max(contours, key=len)

    # Convert pixel coordinates (in window space) to geographic
    polygon_geo = []
    for pt in contour:
        local_row, local_col = pt
        global_row = r0 + local_row
        global_col = c0 + local_col
        lat_pt = transform.f + global_row * transform.e
        lng_pt = transform.c + global_col * transform.a
        polygon_geo.append([round(lng_pt, 6), round(lat_pt, 6)])

    # Compute geometric metrics
    pixel_size_lat_m = abs(transform.e) * 111320
    pixel_size_lng_m = abs(transform.a) * 111320 * math.cos(math.radians(lat))
    pixel_area_m2 = pixel_size_lat_m * pixel_size_lng_m
    area_m2 = region_mask.sum() * pixel_area_m2

    # Perimeter (rough — sum of contour segment lengths in meters)
    perimeter_m = 0
    for i in range(1, len(contour)):
        dr = (contour[i][0] - contour[i-1][0]) * pixel_size_lat_m
        dc = (contour[i][1] - contour[i-1][1]) * pixel_size_lng_m
        perimeter_m += math.sqrt(dr**2 + dc**2)

    # Bounding box
    rs, cs = np.where(region_mask)
    bbox_n = transform.f + (r0 + rs.min()) * transform.e
    bbox_s = transform.f + (r0 + rs.max() + 1) * transform.e
    bbox_w = transform.c + (c0 + cs.min()) * transform.a
    bbox_e = transform.c + (c0 + cs.max() + 1) * transform.a

    # Shape descriptors
    bbox_w_m = abs(bbox_e - bbox_w) * 111320 * math.cos(math.radians(lat))
    bbox_h_m = abs(bbox_n - bbox_s) * 111320
    aspect_ratio = max(bbox_w_m, bbox_h_m) / max(min(bbox_w_m, bbox_h_m), 1)
    # Compactness: 4π * area / perimeter² (1.0 = perfect circle, lower = elongated)
    compactness = (4 * math.pi * area_m2) / max(perimeter_m**2, 1)

    # Mean RF probability inside the region
    mean_prob = float(window[region_mask].mean())
    max_prob = float(window[region_mask].max())

    return {
        "coords": polygon_geo,  # [[lng, lat], ...]
        "area_m2": round(area_m2, 1),
        "perimeter_m": round(perimeter_m, 1),
        "pixel_count": int(region_mask.sum()),
        "bbox": {
            "north": round(bbox_n, 6), "south": round(bbox_s, 6),
            "east": round(bbox_e, 6), "west": round(bbox_w, 6),
        },
        "bbox_size_m": {"width": round(bbox_w_m, 1), "height": round(bbox_h_m, 1)},
        "aspect_ratio": round(aspect_ratio, 2),
        "compactness": round(compactness, 3),  # 0-1, higher = more circular
        "shape_class": classify_shape(aspect_ratio, compactness),
        "mean_probability": round(mean_prob, 4),
        "max_probability": round(max_prob, 4),
    }


def classify_shape(aspect_ratio, compactness):
    """Classify the polygon shape heuristically."""
    if aspect_ratio > 4:
        return "linear"      # walls, falaj channels, paths
    elif compactness > 0.7:
        return "circular"    # cairns, towers, round structures
    elif aspect_ratio < 2 and compactness > 0.4:
        return "compact"     # settlements, single buildings
    elif aspect_ratio > 2:
        return "elongated"   # terraces, field walls
    else:
        return "irregular"   # complex sites, ruin clusters


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prob-surface", default="data/rf_surface/probability_surface.tif")
    parser.add_argument("--candidates", default="web/public/candidates_mountain.json")
    parser.add_argument("--threshold", type=float, default=0.35,
                        help="Probability threshold for region boundary")
    parser.add_argument("--output", default=None,
                        help="Output JSON (defaults to overwriting --candidates)")
    args = parser.parse_args()

    print(f"Loading probability surface: {args.prob_surface}")
    with rasterio.open(args.prob_surface) as ds:
        prob = np.nan_to_num(ds.read(1), nan=0.0, posinf=0.0, neginf=0.0)
        transform = ds.transform

    cands = json.load(open(args.candidates))
    print(f"Extracting polygons for {len(cands)} candidates (threshold={args.threshold})...")

    extracted = 0
    by_shape = {}
    for c in cands:
        poly = extract_polygon_for_point(prob, transform, c["lat"], c["lng"],
                                          threshold=args.threshold)
        if poly:
            c["polygon"] = poly
            c["area_sq_m"] = poly["area_m2"]  # update the existing field
            extracted += 1
            shape = poly["shape_class"]
            by_shape[shape] = by_shape.get(shape, 0) + 1

    print(f"\nExtracted {extracted}/{len(cands)} polygons")
    print(f"\nShape distribution:")
    for shape, count in sorted(by_shape.items(), key=lambda x: -x[1]):
        print(f"  {shape}: {count}")

    # Area statistics
    areas = [c["polygon"]["area_m2"] for c in cands if "polygon" in c]
    if areas:
        print(f"\nArea statistics (m²):")
        print(f"  Min: {min(areas):.0f}")
        print(f"  Median: {sorted(areas)[len(areas)//2]:.0f}")
        print(f"  Max: {max(areas):.0f}")
        print(f"  Mean: {sum(areas)/len(areas):.0f}")

    out = args.output or args.candidates
    with open(out, "w") as f:
        json.dump(cands, f, indent=2)
    print(f"\nSaved to {out}")


if __name__ == "__main__":
    main()
