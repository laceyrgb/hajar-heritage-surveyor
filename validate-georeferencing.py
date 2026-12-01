#!/usr/bin/env python3
"""
Validate georeferencing accuracy in the Hajar Heritage Surveyor pipeline.

Three checks:
  1. Chip metadata coverage   — what fraction of chips have an affine transform
  2. Inference path sanity    — the helpers in georef.py import + behave
  3. Known-site round-trip    — for each known site that falls inside a chip,
                                project its (lat,lng) → pixel → back to (lat,lng)
                                and report Haversine error
"""

import argparse
import json
import sys
from pathlib import Path
from statistics import median
from typing import Dict, List, Optional, Tuple

from georef import (
    deserialize_transform,
    haversine_meters,
    meters_per_degree,
    pixel_bbox_to_geo,
)


# ----------------------------------------------------------------------------
# Chip metadata coverage
# ----------------------------------------------------------------------------

def check_chip_metadata(chips_dir: Path) -> Dict:
    print("=== Chip metadata coverage ===")
    meta_path = chips_dir / "chips_metadata.json"
    if meta_path.exists():
        with open(meta_path) as f:
            chips = json.load(f).get("chips", [])
    else:
        chips = []
        for p in chips_dir.glob("*.json"):
            with open(p) as f:
                chips.append(json.load(f))

    if not chips:
        print(f"  no chip metadata found under {chips_dir}")
        return {"total": 0, "with_transform": 0}

    with_transform = sum(1 for c in chips if c.get("transform"))
    total = len(chips)
    print(f"  {with_transform}/{total} chips have transform "
          f"({100 * with_transform / total:.1f}% coverage)")

    if with_transform < total:
        no_centers = sum(
            1 for c in chips
            if not c.get("transform") and not (c.get("center_lat") and c.get("center_lng"))
        )
        if no_centers:
            print(f"  WARN {no_centers} chips have neither transform nor center coords")

    return {"total": total, "with_transform": with_transform}


# ----------------------------------------------------------------------------
# Inference helper sanity
# ----------------------------------------------------------------------------

def check_inference_helpers() -> Dict:
    print("\n=== Inference helpers (georef.py) ===")
    samples = [(0, "Equator"), (25.1, "UAE Hajar"), (50, "Mid-latitude")]
    for lat, label in samples:
        m_lat, m_lng = meters_per_degree(lat)
        print(f"  {label:12s} {lat:>5}°  lat={m_lat:.0f} m/deg  lng={m_lng:.0f} m/deg")

    # Sanity: at 25.1°N (UAE Hajar), m/deg lat ≈ 110,774 (WGS84 series).
    expected = 110_774
    actual_lat, _ = meters_per_degree(25.1)
    err = abs(actual_lat - expected)
    if err > 50:
        print(f"  ERROR meters_per_degree(25.1) off WGS84 by {err:.0f} m")
        return {"ok": False}

    # Synthetic round-trip: build a chip with a known affine transform at UAE
    # latitudes and verify pixel_bbox_to_geo recovers the input lat/lng.
    try:
        from affine import Affine
    except ImportError:
        try:
            from rasterio.transform import Affine
        except ImportError:
            print("  affine/rasterio not installed — skipping synthetic round-trip")
            return {"ok": True}

    chip_size = 512
    deg_per_px = 0.0001  # ~10 m at 25°N
    chip_w_lng, chip_n_lat = 56.1, 25.2
    transform = Affine(deg_per_px, 0, chip_w_lng, 0, -deg_per_px, chip_n_lat)
    georef = {"transform": transform, "crs": None,
              "bounds": {"west": chip_w_lng,
                         "east": chip_w_lng + chip_size * deg_per_px,
                         "north": chip_n_lat,
                         "south": chip_n_lat - chip_size * deg_per_px},
              "chip_size_px": chip_size}

    # Pick a target site near chip center; project lat/lng → pixel via inverse,
    # then back via pixel_bbox_to_geo, and measure Haversine error.
    target_lat, target_lng = 25.2, 56.1
    inv = ~transform
    px, py = inv * (target_lng, target_lat)
    rt_lat, rt_lng, _, _ = pixel_bbox_to_geo(
        [px - 0.5, py - 0.5, px + 0.5, py + 0.5], georef
    )
    rt_err = haversine_meters(target_lat, target_lng, rt_lat, rt_lng)
    print(f"  synthetic round-trip error: {rt_err:.4f} m (target <0.01)")
    if rt_err > 0.1:
        print("  ERROR synthetic round-trip exceeds 10 cm — math regressed")
        return {"ok": False}

    print("  helpers look healthy")
    return {"ok": True, "synthetic_roundtrip_m": rt_err}


# ----------------------------------------------------------------------------
# Known-site round-trip
# ----------------------------------------------------------------------------

def _chip_contains(chip: Dict, lat: float, lng: float) -> bool:
    bounds = chip.get("bounds")
    if not bounds:
        return False
    if isinstance(bounds, dict):
        return (
            bounds["west"] <= lng <= bounds["east"]
            and bounds["south"] <= lat <= bounds["north"]
        )
    if isinstance(bounds, (list, tuple)) and len(bounds) == 4:
        return bounds[0] <= lng <= bounds[2] and bounds[1] <= lat <= bounds[3]
    return False


def _site_to_pixel(chip: Dict, lat: float, lng: float) -> Optional[Tuple[float, float]]:
    """Invert the chip's affine transform to find pixel (x,y) for a (lat,lng)."""
    transform = deserialize_transform(chip.get("transform"))
    if transform is None:
        return None
    try:
        inv = ~transform
    except Exception:
        return None
    px, py = inv * (lng, lat)
    return float(px), float(py)


def known_site_roundtrip(chips_dir: Path, project_root: Path, max_sites: int = 50) -> Dict:
    print("\n=== Known-site round-trip accuracy ===")

    sys.path.insert(0, str(project_root))
    try:
        from training_sites_database import SITES
    except Exception as exc:
        print(f"  could not import training_sites_database: {exc}")
        return {"checked": 0}

    meta_path = chips_dir / "chips_metadata.json"
    if not meta_path.exists():
        print(f"  no chips_metadata.json at {meta_path} — run 02 slice first")
        return {"checked": 0}

    with open(meta_path) as f:
        chips = json.load(f).get("chips", [])

    if not chips:
        print("  empty chips_metadata.json")
        return {"checked": 0}

    chip_size = chips[0].get("chip_size_px", 512)

    errors_m: List[float] = []
    skipped_no_chip = 0
    skipped_no_transform = 0

    for site in SITES[:max_sites]:
        site_id, name, category, lat, lng, country = site[:6]
        containing = [c for c in chips if _chip_contains(c, lat, lng)]
        if not containing:
            skipped_no_chip += 1
            continue
        chip = containing[0]
        pixel = _site_to_pixel(chip, lat, lng)
        if pixel is None:
            skipped_no_transform += 1
            continue
        px, py = pixel
        # Round-trip via the same path inference uses: a 1px box centered on the site.
        georef = {
            "transform": deserialize_transform(chip.get("transform")),
            "crs": None,
            "bounds": chip.get("bounds"),
            "center_lat": chip.get("center_lat"),
            "center_lng": chip.get("center_lng"),
            "chip_size_px": chip.get("chip_size_px", chip_size),
        }
        det_lat, det_lng, _, _ = pixel_bbox_to_geo(
            [px - 0.5, py - 0.5, px + 0.5, py + 0.5], georef
        )
        err = haversine_meters(lat, lng, det_lat, det_lng)
        errors_m.append(err)

    if not errors_m:
        print(f"  no sites mapped (skipped: no-chip={skipped_no_chip}, "
              f"no-transform={skipped_no_transform})")
        return {"checked": 0, "skipped_no_chip": skipped_no_chip,
                "skipped_no_transform": skipped_no_transform}

    errors_m.sort()
    p50 = median(errors_m)
    p95 = errors_m[int(0.95 * (len(errors_m) - 1))]
    p_max = errors_m[-1]
    under_5m = sum(1 for e in errors_m if e <= 5)

    print(f"  checked {len(errors_m)} sites "
          f"(skipped: no-chip={skipped_no_chip}, no-transform={skipped_no_transform})")
    print(f"  median error: {p50:.2f} m")
    print(f"  p95 error:    {p95:.2f} m")
    print(f"  max error:    {p_max:.2f} m")
    print(f"  under 5m:     {under_5m}/{len(errors_m)} "
          f"({100 * under_5m / len(errors_m):.1f}%)")
    if p95 > 5:
        print("  WARN p95 > 5m — investigate transform fidelity")

    return {
        "checked": len(errors_m),
        "p50_m": p50,
        "p95_m": p95,
        "max_m": p_max,
        "under_5m_pct": 100 * under_5m / len(errors_m),
    }


# ----------------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--chips", default="./data/chips",
                        help="Chips directory containing chips_metadata.json")
    parser.add_argument("--max-sites", type=int, default=50,
                        help="Max known sites to round-trip (default 50)")
    parser.add_argument("--json", action="store_true",
                        help="Write summary to georef_validation_report.json")
    args = parser.parse_args()

    project_root = Path(__file__).parent
    chips_dir = Path(args.chips)
    if not chips_dir.is_absolute():
        chips_dir = project_root / chips_dir

    print("=" * 60)
    print("Hajar Heritage Surveyor — georef validation")
    print("=" * 60)

    summary = {
        "chip_metadata": check_chip_metadata(chips_dir),
        "helpers": check_inference_helpers(),
        "roundtrip": known_site_roundtrip(chips_dir, project_root, args.max_sites),
    }

    if args.json:
        out = project_root / "georef_validation_report.json"
        with open(out, "w") as f:
            json.dump(summary, f, indent=2)
        print(f"\nreport written to {out}")


if __name__ == "__main__":
    main()
