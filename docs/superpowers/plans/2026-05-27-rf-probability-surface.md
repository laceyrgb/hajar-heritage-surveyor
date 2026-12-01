# RF Probability Surface Implementation Plan (Phase 1)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Random Forest probability surface in Google Earth Engine that scores every 10m pixel in the RAK survey area for archaeological likelihood, replacing the post-hoc terrain filter and binary classifier.

**Architecture:** A single Python script (`scripts/rf_probability_surface.py`) that (1) builds an 18-band covariate stack in GEE from Sentinel-2, Sentinel-1 SAR, SRTM DEM, and MERIT Hydro, (2) trains a 500-tree Random Forest on 376 known sites + reviewed negatives, (3) exports a probability surface GeoTIFF, and (4) validates against cycle-002 reviewed data. Reuses existing GEE helper functions from `01b_enhanced_imagery.py`.

**Tech Stack:** Google Earth Engine Python API (`ee`), `rasterio`, `numpy`, existing `training_sites_database.py`, existing `01b_enhanced_imagery.py` GEE helpers.

---

### Task 1: Build covariate stack assembly

**Files:**
- Create: `scripts/rf_probability_surface.py`
- Read: `01b_enhanced_imagery.py` (reuse `get_multitemporal_composite`, `get_sar_composite`, `get_enhanced_terrain`, `get_aoi`)

- [ ] **Step 1: Create script with covariate stack builder**

```python
#!/usr/bin/env python3
"""
Random Forest Archaeological Probability Surface
=================================================
Two-stage pipeline Stage 1 (Berganzo-Besga 2021 / Orengo 2020 method).

Builds an 18-band environmental covariate stack in Google Earth Engine,
trains a Random Forest on known sites + reviewed negatives, and exports
a per-pixel P(archaeology) surface for the survey area.

Usage:
  python scripts/rf_probability_surface.py build --aoi rak_survey
  python scripts/rf_probability_surface.py validate --reviewed reviewed_detections.json
"""

import argparse, json, os, sys
import ee
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from training_sites_database import get_all_sites, get_hajar_aoi_sites, CATEGORY_NAMES

AOI_PRESETS = {
    "rak_survey": {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2},
    "uae_hajar":  {"west": 55.9, "east": 56.4, "south": 24.9, "north": 25.6},
}

SCALE_M = 30
OUTPUT_DIR = "data/rf_surface"


def build_covariate_stack(aoi_geom, year_start=2020, year_end=2025, cloud_max=15):
    """Build 18-band covariate stack for RF training and inference."""

    # --- Sentinel-2: seasonal medians + spectral indices ---
    base_bands = ["B2", "B3", "B4", "B8", "B11"]
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(aoi_geom)
          .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max))
          .select(base_bands))

    # Summer (May-Sep) and winter (Nov-Mar) composites
    summer = s2.filter(ee.Filter.calendarRange(5, 9, "month")).median()
    winter = s2.filter(ee.Filter.calendarRange(11, 3, "month")).median()
    alltime = s2.median()

    # Bands 1-4: RGBNIR alltime median
    rgbnir = alltime.select(["B2", "B3", "B4", "B8"]).rename(
        ["blue_med", "green_med", "red_med", "nir_med"])

    # Bands 5-6: NDVI summer + winter
    ndvi_summer = summer.normalizedDifference(["B8", "B4"]).rename("ndvi_summer")
    ndvi_winter = winter.normalizedDifference(["B8", "B4"]).rename("ndvi_winter")

    # Band 7: NDVI temporal variance
    ndvi_var = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
                .filterBounds(aoi_geom)
                .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
                .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max))
                .select(["B8", "B4"])
                .map(lambda img: img.normalizedDifference(["B8", "B4"]))
                .reduce(ee.Reducer.stdDev())
                .rename("ndvi_variance"))

    # Band 8: Soil brightness (SWIR)
    soil_bright = alltime.select("B11").rename("soil_brightness")

    # --- SRTM terrain: elevation, slope, aspect, TRI, TWI ---
    dem = ee.Image("USGS/SRTMGL1_003").clip(aoi_geom)
    terrain = ee.Terrain.products(dem)
    elevation = terrain.select("elevation")  # Band 9
    slope = terrain.select("slope")          # Band 10
    aspect = terrain.select("aspect")        # Band 11

    # Band 12: TRI
    kernel = ee.Kernel.circle(radius=150, units="meters")
    tri = elevation.reduceNeighborhood(ee.Reducer.stdDev(), kernel).rename("tri")

    # Band 13: Topographic Wetness Index (ln(upstream_area / tan(slope)))
    slope_rad = slope.multiply(3.14159 / 180)
    tan_slope = slope_rad.tan().max(0.001)
    flow_acc = ee.Image("MERIT/Hydro/v1_0_1").select("upg").clip(aoi_geom)
    twi = flow_acc.max(1).log().subtract(tan_slope.log()).rename("twi")

    # Band 14: Flow accumulation
    flow = flow_acc.rename("flow_acc")

    # Band 15: Distance to nearest drainage channel (high flow = channel)
    channels = flow_acc.gt(100).selfMask()
    dist_to_wadi = channels.fastDistanceTransform(256).sqrt().multiply(SCALE_M).rename("dist_wadi")

    # --- Sentinel-1 SAR ---
    sar = (ee.ImageCollection("COPERNICUS/S1_GRD")
           .filterBounds(aoi_geom)
           .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
           .select(["VV", "VH"])
           .median())

    # Bands 16-17: VV, VH backscatter
    vv = sar.select("VV").rename("sar_vv")
    vh = sar.select("VH").rename("sar_vh")

    # Band 18: VV/VH ratio
    vv_vh = sar.select("VV").subtract(sar.select("VH")).rename("sar_vv_vh_ratio")

    stack = (rgbnir
             .addBands(ndvi_summer).addBands(ndvi_winter)
             .addBands(ndvi_var).addBands(soil_bright)
             .addBands(elevation).addBands(slope).addBands(aspect)
             .addBands(tri).addBands(twi)
             .addBands(flow).addBands(dist_to_wadi)
             .addBands(vv).addBands(vh).addBands(vv_vh))

    band_names = stack.bandNames().getInfo()
    print(f"Covariate stack: {len(band_names)} bands")
    for i, b in enumerate(band_names):
        print(f"  {i+1:2d}. {b}")

    return stack


```

- [ ] **Step 2: Run to verify EE connects and stack builds**

```bash
source .venv/bin/activate
python -c "
import ee; ee.Initialize()
import sys; sys.path.insert(0,'.')
exec(open('scripts/rf_probability_surface.py').read())
aoi = ee.Geometry.Rectangle([56.0, 25.8, 56.4, 26.2])
stack = build_covariate_stack(aoi)
print('Band count:', stack.bandNames().size().getInfo())
"
```

Expected: prints 18 band names without error.

- [ ] **Step 3: Commit**

```bash
git add scripts/rf_probability_surface.py
git commit -m "feat: RF probability surface — covariate stack builder (18 bands)"
```

---

### Task 2: Training data preparation

**Files:**
- Modify: `scripts/rf_probability_surface.py`

- [ ] **Step 1: Add training point generation function**

Append to `scripts/rf_probability_surface.py`:

```python
def build_training_points(aoi_bounds, reviewed_path=None):
    """
    Build labeled training FeatureCollection for the RF.
    Positive = known sites, Negative = dismissed candidates + stratified random.
    """
    sites = get_all_sites()

    # Filter to extended AOI (with buffer for edge sites)
    b = aoi_bounds
    buf = 0.05
    aoi_sites = [s for s in sites if
                 b["south"]-buf <= s["lat"] <= b["north"]+buf and
                 b["west"]-buf <= s["lng"] <= b["east"]+buf]

    # Positive points from training sites DB
    pos_features = []
    for s in aoi_sites:
        pt = ee.Geometry.Point([s["lng"], s["lat"]])
        pos_features.append(ee.Feature(pt, {"label": 1, "source": "training_db",
                                             "category": s["category"]}))

    # Negative points from reviewed dismissed candidates
    neg_review = []
    if reviewed_path and os.path.exists(reviewed_path):
        data = json.load(open(reviewed_path))
        dets = data.get("detections", data) if isinstance(data, dict) else data
        for d in dets:
            if d.get("status") == "dismissed":
                pt = ee.Geometry.Point([d["lng"], d["lat"]])
                neg_review.append(ee.Feature(pt, {"label": 0, "source": "reviewed_negative"}))
        print(f"  Reviewed negatives: {len(neg_review)}")

    # Stratified random negatives across AOI (away from known sites)
    aoi_geom = ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]])
    random_neg = (ee.FeatureCollection.randomPoints(aoi_geom, len(pos_features) * 8, seed=42)
                  .map(lambda f: f.set("label", 0).set("source", "random")))

    # Filter random negatives: remove any within 200m of a positive site
    pos_fc = ee.FeatureCollection(pos_features)
    buffered_sites = pos_fc.map(lambda f: f.buffer(200))
    merged_buffer = buffered_sites.union(1).geometry()
    random_neg = random_neg.filter(ee.Filter.Not(
        ee.Filter.withinDistance(distance=200, leftField=".geo", rightValue=merged_buffer)
    ))

    all_points = ee.FeatureCollection(pos_features + neg_review).merge(random_neg)

    pos_count = len(pos_features)
    neg_count = len(neg_review) + random_neg.size().getInfo()
    print(f"  Training points: {pos_count} positive, {neg_count} negative")

    return all_points
```

- [ ] **Step 2: Test training point generation**

```bash
source .venv/bin/activate
python -c "
import ee; ee.Initialize()
import sys; sys.path.insert(0,'.')
exec(open('scripts/rf_probability_surface.py').read())
bounds = AOI_PRESETS['rak_survey']
pts = build_training_points(bounds, 'ops/cycles/cycle-002/review/reviewed_detections.json')
print('Total features:', pts.size().getInfo())
print('Label distribution:', pts.aggregate_histogram('label').getInfo())
"
```

Expected: ~200 positives, ~1600+ negatives, label histogram shows `{0: N, 1: M}`.

- [ ] **Step 3: Commit**

```bash
git add scripts/rf_probability_surface.py
git commit -m "feat: RF training point generation from sites DB + reviewed negatives"
```

---

### Task 3: RF training and probability surface export

**Files:**
- Modify: `scripts/rf_probability_surface.py`

- [ ] **Step 1: Add RF training + export functions**

Append to `scripts/rf_probability_surface.py`:

```python
def train_and_export(aoi_key="rak_survey", reviewed_path=None, threshold=0.3):
    """Train RF in GEE, export probability surface as GeoTIFF."""
    ee.Initialize()

    bounds = AOI_PRESETS[aoi_key]
    aoi_geom = ee.Geometry.Rectangle([bounds["west"], bounds["south"],
                                      bounds["east"], bounds["north"]])

    print("Building covariate stack...")
    stack = build_covariate_stack(aoi_geom)
    band_names = stack.bandNames()

    print("Building training points...")
    training_pts = build_training_points(bounds, reviewed_path)

    print("Sampling covariates at training points...")
    training_data = stack.sampleRegions(
        collection=training_pts,
        properties=["label"],
        scale=SCALE_M,
        geometries=True
    )
    sample_count = training_data.size().getInfo()
    print(f"  Sampled {sample_count} points")

    print("Training Random Forest (500 trees)...")
    classifier = (ee.Classifier.smileRandomForest(numberOfTrees=500, seed=42)
                  .train(features=training_data,
                         classProperty="label",
                         inputProperties=band_names))

    # Feature importance
    importance = classifier.explain().get("importance").getInfo()
    sorted_imp = sorted(importance.items(), key=lambda x: -x[1])
    print("\nFeature importance (top 10):")
    for i, (feat, imp) in enumerate(sorted_imp[:10]):
        print(f"  {i+1:2d}. {feat}: {imp:.4f}")

    # OOB error
    oob = classifier.explain().get("outOfBagErrorEstimate").getInfo()
    print(f"\nOOB error rate: {oob:.4f} ({(1-oob)*100:.1f}% accuracy)")

    # Classify the full AOI → probability surface
    print("\nClassifying full AOI...")
    probability = stack.classify(classifier.setOutputMode("PROBABILITY"))
    candidate_mask = probability.gte(threshold).rename("candidate_mask")

    # Export
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    w_deg = bounds["east"] - bounds["west"]
    h_deg = bounds["north"] - bounds["south"]
    px_w = int(w_deg * 111320 / SCALE_M)
    px_h = int(h_deg * 111320 / SCALE_M)

    for name, image in [("probability_surface", probability),
                        ("candidate_mask", candidate_mask)]:
        filepath = os.path.join(OUTPUT_DIR, f"{name}.tif")
        request = {
            "expression": image.toFloat(),
            "fileFormat": "GEO_TIFF",
            "grid": {
                "dimensions": {"width": px_w, "height": px_h},
                "affineTransform": {
                    "scaleX": w_deg / px_w, "shearX": 0,
                    "translateX": bounds["west"],
                    "shearY": 0, "scaleY": -h_deg / px_h,
                    "translateY": bounds["north"],
                },
                "crsCode": "EPSG:4326",
            },
        }
        data = ee.data.computePixels(request)
        with open(filepath, "wb") as f:
            f.write(data)
        print(f"  Exported {name}: {len(data)//1024}KB ({px_w}x{px_h})")

    # Save stats
    stats = {
        "aoi": aoi_key,
        "bounds": bounds,
        "oob_error": oob,
        "oob_accuracy": 1 - oob,
        "training_samples": sample_count,
        "threshold": threshold,
        "feature_importance": dict(sorted_imp),
        "band_names": band_names.getInfo(),
    }
    with open(os.path.join(OUTPUT_DIR, "rf_model_stats.json"), "w") as f:
        json.dump(stats, f, indent=2)
    print(f"\nModel stats saved to {OUTPUT_DIR}/rf_model_stats.json")

    return stats
```

- [ ] **Step 2: Run RF training and export**

```bash
source .venv/bin/activate
python -c "
import sys; sys.path.insert(0,'.')
exec(open('scripts/rf_probability_surface.py').read())
stats = train_and_export('rak_survey', 'ops/cycles/cycle-002/review/reviewed_detections.json')
"
```

Expected: prints feature importance, OOB accuracy (target >85%), exports probability_surface.tif and candidate_mask.tif to `data/rf_surface/`.

- [ ] **Step 3: Commit**

```bash
git add scripts/rf_probability_surface.py data/rf_surface/rf_model_stats.json
git commit -m "feat: RF training + probability surface export (Phase 1 core)"
```

---

### Task 4: Validation against cycle-002 reviewed data

**Files:**
- Modify: `scripts/rf_probability_surface.py`

- [ ] **Step 1: Add validation function**

Append to `scripts/rf_probability_surface.py`:

```python
def validate(reviewed_path, surface_dir=OUTPUT_DIR):
    """Check RF probability surface against human-reviewed detections."""
    import rasterio

    prob_path = os.path.join(surface_dir, "probability_surface.tif")
    if not os.path.exists(prob_path):
        print(f"ERROR: {prob_path} not found — run 'build' first")
        return

    with rasterio.open(prob_path) as ds:
        prob = ds.read(1).astype(float)
        transform = ds.transform

    data = json.load(open(reviewed_path))
    detections = data.get("detections", data) if isinstance(data, dict) else data

    results = {"confirmed": [], "flagged": [], "dismissed": []}

    for d in detections:
        lat, lng = d["lat"], d["lng"]
        col = int((lng - transform.c) / transform.a)
        row = int((lat - transform.f) / transform.e)

        if 0 <= row < prob.shape[0] and 0 <= col < prob.shape[1]:
            p = float(prob[row, col])
        else:
            p = -1.0

        results[d["status"]].append({
            "id": d["id"],
            "lat": lat, "lng": lng,
            "confidence": d.get("confidence", 0),
            "rf_probability": round(p, 4),
        })

    print("=" * 70)
    print("RF PROBABILITY SURFACE VALIDATION")
    print("=" * 70)

    for status in ["confirmed", "flagged", "dismissed"]:
        group = results[status]
        if not group:
            continue
        probs = [r["rf_probability"] for r in group if r["rf_probability"] >= 0]
        avg_p = sum(probs) / len(probs) if probs else 0
        print(f"\n{status.upper()} ({len(group)})  avg P(arch) = {avg_p:.4f}")
        for r in sorted(group, key=lambda x: -x["rf_probability"]):
            marker = ""
            if status in ("confirmed", "flagged") and r["rf_probability"] < 0.3:
                marker = " ← MISSED"
            elif status == "dismissed" and r["rf_probability"] >= 0.3:
                marker = " ← FALSE POSITIVE"
            print(f"  {r['id']:<10} P={r['rf_probability']:.4f}  "
                  f"(classifier={r['confidence']:.3f}){marker}")

    # Summary stats
    thresholds = [0.1, 0.2, 0.3, 0.4, 0.5]
    confirmed_flagged = results["confirmed"] + results["flagged"]
    cf_probs = [r["rf_probability"] for r in confirmed_flagged if r["rf_probability"] >= 0]
    dis_probs = [r["rf_probability"] for r in results["dismissed"] if r["rf_probability"] >= 0]

    print(f"\n{'='*70}")
    print(f"THRESHOLD SWEEP")
    print(f"{'Thresh':<8} {'TP kept':<10} {'FP leaked':<12} {'Precision':<12} {'Recall'}")
    print("-" * 60)
    for t in thresholds:
        tp = sum(1 for p in cf_probs if p >= t)
        fp = sum(1 for p in dis_probs if p >= t)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0
        rec = tp / len(cf_probs) if cf_probs else 0
        print(f"{t:<8.1f} {tp}/{len(cf_probs):<8} {fp}/{len(dis_probs):<10} "
              f"{prec:<12.1%} {rec:.1%}")

    # Candidate area
    mask_path = os.path.join(surface_dir, "candidate_mask.tif")
    if os.path.exists(mask_path):
        with rasterio.open(mask_path) as ds:
            mask = ds.read(1)
        total_px = mask.size
        cand_px = mask.sum()
        print(f"\nCandidate area: {cand_px}/{total_px} pixels "
              f"({cand_px/total_px*100:.1f}% of AOI)")
```

- [ ] **Step 2: Run validation**

```bash
source .venv/bin/activate
python -c "
import sys; sys.path.insert(0,'.')
exec(open('scripts/rf_probability_surface.py').read())
validate('ops/cycles/cycle-002/review/reviewed_detections.json')
"
```

Expected: confirmed sites get high P, dismissed sites get low P, threshold sweep shows best operating point.

- [ ] **Step 3: Commit**

```bash
git add scripts/rf_probability_surface.py
git commit -m "feat: RF validation against reviewed cycle-002 data"
```

---

### Task 5: CLI interface

**Files:**
- Modify: `scripts/rf_probability_surface.py`

- [ ] **Step 1: Add CLI argument parser**

Append to `scripts/rf_probability_surface.py`:

```python
def main():
    parser = argparse.ArgumentParser(description="RF Archaeological Probability Surface")
    sub = parser.add_subparsers(dest="cmd")

    p_build = sub.add_parser("build", help="Train RF and export probability surface")
    p_build.add_argument("--aoi", default="rak_survey", choices=list(AOI_PRESETS.keys()))
    p_build.add_argument("--reviewed", default="ops/cycles/cycle-002/review/reviewed_detections.json",
                         help="Path to reviewed detections JSON (dismissed = negative labels)")
    p_build.add_argument("--threshold", type=float, default=0.3,
                         help="Probability threshold for candidate mask")

    p_val = sub.add_parser("validate", help="Validate surface against reviewed detections")
    p_val.add_argument("--reviewed", required=True, help="Path to reviewed detections JSON")
    p_val.add_argument("--surface-dir", default=OUTPUT_DIR)

    args = parser.parse_args()

    if args.cmd == "build":
        train_and_export(args.aoi, args.reviewed, args.threshold)
    elif args.cmd == "validate":
        validate(args.reviewed, args.surface_dir)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Test full CLI flow**

```bash
source .venv/bin/activate
python scripts/rf_probability_surface.py build --aoi rak_survey
python scripts/rf_probability_surface.py validate --reviewed ops/cycles/cycle-002/review/reviewed_detections.json
```

Expected: builds surface, then validates it. Both commands complete without error.

- [ ] **Step 3: Commit**

```bash
git add scripts/rf_probability_surface.py
git commit -m "feat: RF probability surface CLI (build + validate)"
```

---

### Task 6: Integration smoke test

**Files:**
- Read: `data/rf_surface/probability_surface.tif`
- Read: `data/rf_surface/rf_model_stats.json`

- [ ] **Step 1: Verify outputs exist and are sane**

```bash
ls -la data/rf_surface/
python -c "
import json, rasterio, numpy as np
stats = json.load(open('data/rf_surface/rf_model_stats.json'))
print(f'OOB accuracy: {stats[\"oob_accuracy\"]:.1%}')
print(f'Top 5 features: {list(stats[\"feature_importance\"].keys())[:5]}')

with rasterio.open('data/rf_surface/probability_surface.tif') as ds:
    p = ds.read(1)
    print(f'Surface shape: {p.shape}')
    print(f'P range: [{p.min():.3f}, {p.max():.3f}]')
    print(f'Mean P: {p.mean():.4f}')
    pcts = [10, 25, 50, 75, 90, 95, 99]
    vals = np.percentile(p[p > 0], pcts)
    for pct, v in zip(pcts, vals):
        print(f'  p{pct}: {v:.4f}')

with rasterio.open('data/rf_surface/candidate_mask.tif') as ds:
    m = ds.read(1)
    print(f'Candidate area: {m.sum()}/{m.size} ({m.sum()/m.size*100:.1f}%)')
"
```

Expected:
- OOB accuracy > 85%
- probability_surface.tif has reasonable P distribution (most pixels low, some high)
- candidate_mask covers 5-20% of AOI
- Top features include slope, ndvi_variance, soil_brightness, or similar archaeological-relevant covariates

- [ ] **Step 2: Final commit with .gitignore update**

```bash
echo "data/rf_surface/*.tif" >> .gitignore
git add scripts/rf_probability_surface.py data/rf_surface/rf_model_stats.json .gitignore
git commit -m "feat: Phase 1 complete — RF probability surface for archaeological detection"
```
