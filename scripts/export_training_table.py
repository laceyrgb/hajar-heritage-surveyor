#!/usr/bin/env python3
"""
export_training_table.py — dump the RF training feature table to a local CSV.

Decouples evaluation from Earth Engine: instead of training + scoring the RF
server-side (which only yields an optimistic OOB number), we sample the same
26-band covariate stack at every training point ONCE and write it to
`data/rf_surface/training_table.csv`. All honest evaluation (spatial-block CV,
calibration, precision@k) then runs locally in sklearn via `rf_eval.py` — fast,
repeatable, version-controllable, no GEE round-trips.

Each row = one training point: 26 covariates + label + source + lng + lat.

USAGE:
  python scripts/export_training_table.py --aoi rak_survey_ext \
      --reviewed ops/cycles/cycle-003/review/reviewed_detections.json
"""

import argparse
import csv
import os
import sys

import ee

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rf_probability_surface import (  # reuse, don't duplicate
    AOI_PRESETS,
    SCALE_M,
    build_covariate_stack,
    build_training_points,
)

OUT_CSV = "data/rf_surface/training_table.csv"


def export(aoi_key="rak_survey_ext", reviewed_path=None, out_csv=OUT_CSV):
    ee.Initialize()
    bounds = AOI_PRESETS[aoi_key]
    aoi_geom = ee.Geometry.Rectangle([bounds["west"], bounds["south"],
                                      bounds["east"], bounds["north"]])

    print("Building covariate stack...")
    stack = build_covariate_stack(aoi_geom)
    band_names = stack.bandNames().getInfo()

    print("Building training points...")
    pts = build_training_points(bounds, reviewed_path)

    print("Sampling covariates at training points (with geometry)...")
    sampled = stack.sampleRegions(
        collection=pts,
        properties=["label", "source"],
        scale=SCALE_M,
        tileScale=8,
        geometries=True,
    )
    info = sampled.getInfo()
    feats = info.get("features", [])
    print(f"  Sampled {len(feats)} points")

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    header = ["lng", "lat", "label", "source"] + band_names
    rows = 0
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for ft in feats:
            props = ft.get("properties", {})
            geom = ft.get("geometry") or {}
            coords = geom.get("coordinates", [None, None])
            lng, lat = (coords[0], coords[1]) if len(coords) >= 2 else (None, None)
            # Skip points that fell outside the stack (no band values sampled).
            if any(props.get(b) is None for b in band_names):
                continue
            w.writerow([lng, lat, props.get("label"), props.get("source")]
                       + [props.get(b) for b in band_names])
            rows += 1
    print(f"\nWrote {rows} rows x {len(band_names)} covariates -> {out_csv}")
    if rows < len(feats):
        print(f"  ({len(feats) - rows} points dropped: outside stack / null bands)")
    return out_csv


def main():
    ap = argparse.ArgumentParser(description="Export RF training feature table to CSV")
    ap.add_argument("--aoi", default="rak_survey_ext", choices=list(AOI_PRESETS.keys()))
    ap.add_argument("--reviewed", default="ops/cycles/cycle-003/review/reviewed_detections.json")
    ap.add_argument("--out", default=OUT_CSV)
    args = ap.parse_args()
    export(args.aoi, args.reviewed, args.out)


if __name__ == "__main__":
    main()
