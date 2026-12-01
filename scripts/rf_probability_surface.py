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
from training_sites_database import get_all_sites, CATEGORY_NAMES

AOI_PRESETS = {
    "rak_survey": {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2},
    # Extended east to cover the cycle-003 expert-added cluster on the eastern
    # Musandam/Dibba coast (reviewed points reach lng 56.5 / lat 26.2),
    # which falls outside rak_survey. Unions the original mountain survey area.
    "rak_survey_ext": {"west": 56.0, "east": 56.5, "south": 25.8, "north": 26.2},
    "uae_hajar":  {"west": 55.9, "east": 56.4, "south": 24.9, "north": 25.6},
}

SCALE_M = 30
OUTPUT_DIR = "data/rf_surface"


def build_covariate_stack(aoi_geom, year_start=2020, year_end=2025, cloud_max=15):
    """Build covariate stack with full spectral + hyperspectral + terrain layers."""

    # --- Sentinel-2: full spectral suite ---
    base_bands = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
          .filterBounds(aoi_geom)
          .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
          .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_max))
          .select(base_bands))

    summer = s2.filter(ee.Filter.calendarRange(5, 9, "month")).median()
    winter = s2.filter(ee.Filter.calendarRange(11, 3, "month")).median()
    alltime = s2.median()

    # 1-4: RGBNIR alltime median
    rgbnir = alltime.select(["B2", "B3", "B4", "B8"]).rename(
        ["blue_med", "green_med", "red_med", "nir_med"])

    # 5-6: NDVI summer + winter
    ndvi_summer = summer.normalizedDifference(["B8", "B4"]).rename("ndvi_summer")
    ndvi_winter = winter.normalizedDifference(["B8", "B4"]).rename("ndvi_winter")

    # 7: NDVI seasonal difference (vegetation stress proxy)
    ndvi_var = ndvi_summer.subtract(ndvi_winter).abs().rename("ndvi_variance")

    # 8: Soil brightness (SWIR1)
    soil_bright = alltime.select("B11").rename("soil_brightness")

    # 9-11: Red Edge bands — detect subtle vegetation stress over buried features
    re1 = alltime.select("B5").rename("red_edge_1")
    re2 = alltime.select("B6").rename("red_edge_2")
    re3 = alltime.select("B7").rename("red_edge_3")

    # 12: Narrow NIR (more sensitive than B8 for vegetation vigor)
    nir_narrow = alltime.select("B8A").rename("nir_narrow")

    # 13: SWIR2 — carbonate and clay mineral absorption
    swir2 = alltime.select("B12").rename("swir2")

    # 14: Clay Minerals Ratio (SWIR1/SWIR2) — ancient construction materials
    clay_ratio = alltime.select("B11").divide(alltime.select("B12").add(1)).rename("clay_ratio")

    # 15: Iron Oxide Index (Red/Blue) — iron accumulation at ancient sites
    iron_index = alltime.select("B4").divide(alltime.select("B2").add(1)).rename("iron_index")

    # 16: Red Edge NDVI (more sensitive than standard NDVI for crop marks)
    re_ndvi = alltime.normalizedDifference(["B7", "B5"]).rename("red_edge_ndvi")

    # 17: Bare Soil Index — highlights exposed ruins and disturbed ground
    bsi = alltime.expression(
        "((SWIR + RED) - (NIR + BLUE)) / ((SWIR + RED) + (NIR + BLUE) + 0.001)",
        {"SWIR": alltime.select("B11"), "RED": alltime.select("B4"),
         "NIR": alltime.select("B8"), "BLUE": alltime.select("B2")}
    ).rename("bare_soil_index")

    # 18-20: SRTM terrain
    dem = ee.Image("USGS/SRTMGL1_003").clip(aoi_geom)
    terrain_prods = ee.Terrain.products(dem)
    elevation = terrain_prods.select("elevation")
    slope = terrain_prods.select("slope")
    aspect = terrain_prods.select("aspect")

    # 20a-20e: Morphometric "siting-logic" features (DEM-derived, predictive layers).
    # Replace the dumb raw-elevation prior with real archaeological siting context
    # — landform position, ruggedness, concavity, and water/wadi access — which is
    # what actually predicts settlement/burial placement. Addresses the diagnosed
    # terrain-proxying (the model otherwise leans on absolute elevation alone).
    def _focal(img, reducer, radius_m):
        return img.reduceNeighborhood(reducer, ee.Kernel.circle(radius_m, "meters"))

    # Topographic Position Index: local (300 m) and meso (2 km). + = spur/terrace
    # edge, - = channel/basin. Sites favor fans, terraces and ridge spurs.
    tpi_300 = elevation.subtract(_focal(elevation, ee.Reducer.mean(), 300)).rename("tpi_300m")
    tpi_2000 = elevation.subtract(_focal(elevation, ee.Reducer.mean(), 2000)).rename("tpi_2000m")
    # Terrain ruggedness — sites often sit on locally flat ground within rugged terrain.
    roughness = _focal(elevation, ee.Reducer.stdDev(), 300).rename("roughness")
    # Curvature proxy (concave - / convex +) at fine scale.
    curvature = elevation.subtract(_focal(elevation, ee.Reducer.mean(), 90)).multiply(-1).rename("curvature")
    # NOTE: a valley/wadi-proximity feature (distance to drainage) is high-value but a
    # large euclidean distance kernel is pathologically slow in GEE; defer to a
    # HydroSHEDS flow-accumulation based version. tpi_2000 already captures valley vs
    # upland position as a cheaper proxy.

    # 21-22: SAR
    sar = (ee.ImageCollection("COPERNICUS/S1_GRD")
           .filterBounds(aoi_geom)
           .filterDate(f"{year_start}-01-01", f"{year_end}-12-31")
           .filter(ee.Filter.eq("instrumentMode", "IW"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
           .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
           .select(["VV", "VH"])
           .median())

    vv = sar.select("VV").rename("sar_vv")
    vh = sar.select("VH").rename("sar_vh")

    # 23-26: EMIT hyperspectral mineral indices
    # Select ONLY the ~12 wavelength bands we need from each scene BEFORE median
    # to keep the computation graph small
    emit_raw = (ee.ImageCollection("NASA/EMIT/L2A/RFL")
                .filterBounds(aoi_geom)
                .filterDate("2022-01-01", "2026-01-01"))

    emit_count = emit_raw.size().getInfo()
    if emit_count > 0:
        # EMIT bands are named reflectance_0..284, wavelengths in metadata
        # Pre-mapped indices (verified from reflectance_wavelengths property):
        emit_band_map = {
            850: "reflectance_63",   900: "reflectance_70",   950: "reflectance_76",
            1850: "reflectance_197", 1900: "reflectance_204", 1950: "reflectance_211",
            2160: "reflectance_239", 2210: "reflectance_246", 2250: "reflectance_251",
            2300: "reflectance_258", 2340: "reflectance_263", 2380: "reflectance_269",
        }
        select_bands = list(set(emit_band_map.values()))
        print(f"  EMIT: {emit_count} scenes, selecting {len(select_bands)} wavelength bands")

        emit_slim = emit_raw.select(select_bands).median().clip(aoi_geom)

        def eb(nm):
            return emit_band_map[nm]

        clay_depth = emit_slim.select(eb(2160)).add(emit_slim.select(eb(2250))) \
            .divide(2).subtract(emit_slim.select(eb(2210))).rename("emit_clay_depth")

        carb_depth = emit_slim.select(eb(2300)).add(emit_slim.select(eb(2380))) \
            .divide(2).subtract(emit_slim.select(eb(2340))).rename("emit_carbonate")

        iron_depth = emit_slim.select(eb(850)).add(emit_slim.select(eb(950))) \
            .divide(2).subtract(emit_slim.select(eb(900))).rename("emit_iron_oxide")

        moisture = emit_slim.select(eb(1850)).add(emit_slim.select(eb(1950))) \
            .divide(2).subtract(emit_slim.select(eb(1900))).rename("emit_moisture")
    else:
        print("  EMIT: no scenes available")
        clay_depth = ee.Image(0).rename("emit_clay_depth").clip(aoi_geom)
        carb_depth = ee.Image(0).rename("emit_carbonate").clip(aoi_geom)
        iron_depth = ee.Image(0).rename("emit_iron_oxide").clip(aoi_geom)
        moisture = ee.Image(0).rename("emit_moisture").clip(aoi_geom)

    stack = (rgbnir
             .addBands(ndvi_summer).addBands(ndvi_winter)
             .addBands(ndvi_var).addBands(soil_bright)
             .addBands(re1).addBands(re2).addBands(re3)
             .addBands(nir_narrow).addBands(swir2)
             .addBands(clay_ratio).addBands(iron_index)
             .addBands(re_ndvi).addBands(bsi)
             .addBands(elevation).addBands(slope).addBands(aspect)
             .addBands(tpi_300).addBands(tpi_2000).addBands(roughness)
             .addBands(curvature)
             .addBands(vv).addBands(vh)
             .addBands(clay_depth.unmask(0))
             .addBands(carb_depth.unmask(0))
             .addBands(iron_depth.unmask(0))
             .addBands(moisture.unmask(0)))

    band_names = stack.bandNames().getInfo()
    print(f"Covariate stack: {len(band_names)} bands")
    for i, b in enumerate(band_names):
        print(f"  {i+1:2d}. {b}")

    return stack


def build_training_points(aoi_bounds, reviewed_path=None):
    """Build labeled training FeatureCollection for the RF."""
    sites = get_all_sites()

    b = aoi_bounds
    buf = 0.05
    aoi_sites = [s for s in sites if
                 b["south"]-buf <= s["lat"] <= b["north"]+buf and
                 b["west"]-buf <= s["lng"] <= b["east"]+buf]

    pos_features = []
    for s in aoi_sites:
        pt = ee.Geometry.Point([s["lng"], s["lat"]])
        pos_features.append(ee.Feature(pt, {"label": 1, "source": "training_db",
                                             "category": s["category"]}))
    print(f"  Positive sites in AOI: {len(pos_features)}")

    neg_review = []
    pos_review = []
    if reviewed_path and os.path.exists(reviewed_path):
        data = json.load(open(reviewed_path))
        dets = data.get("detections", data) if isinstance(data, dict) else data
        for d in dets:
            status = d.get("status")
            pt = ee.Geometry.Point([d["lng"], d["lat"]])
            if status == "dismissed":
                neg_review.append(ee.Feature(pt, {"label": 0, "source": "reviewed_negative"}))
            elif status in ("confirmed", "flagged"):
                pos_review.append(ee.Feature(pt, {"label": 1,
                                                  "source": f"reviewed_{status}",
                                                  "category": -1}))
        print(f"  Reviewed positives (confirmed + flagged): {len(pos_review)}")
        print(f"  Reviewed negatives (dismissed): {len(neg_review)}")
    pos_features = pos_features + pos_review

    aoi_geom = ee.Geometry.Rectangle([b["west"], b["south"], b["east"], b["north"]])
    n_random = max(len(pos_features) * 2, 200)
    random_neg = (ee.FeatureCollection.randomPoints(aoi_geom, n_random, seed=42)
                  .map(lambda f: f.set("label", 0).set("source", "random")))

    all_points = ee.FeatureCollection(pos_features + neg_review).merge(random_neg)
    print(f"  Total training points: ~{len(pos_features) + len(neg_review) + n_random}")

    return all_points


def train_and_export(aoi_key="rak_survey", reviewed_path=None, threshold=0.3):
    """Train RF in GEE, export probability surface as GeoTIFF."""
    ee.Initialize()

    bounds = AOI_PRESETS[aoi_key]
    aoi_geom = ee.Geometry.Rectangle([bounds["west"], bounds["south"],
                                      bounds["east"], bounds["north"]])

    print("Building covariate stack...")
    stack = build_covariate_stack(aoi_geom)
    band_names = stack.bandNames()

    print("\nBuilding training points...")
    training_pts = build_training_points(bounds, reviewed_path)

    print("\nSampling covariates at training points...")
    training_data = stack.sampleRegions(
        collection=training_pts,
        properties=["label"],
        scale=SCALE_M,
        tileScale=8,
        geometries=False
    )
    sample_count = training_data.size().getInfo()
    print(f"  Sampled {sample_count} points")

    print("\nTraining Random Forest (200 trees)...")
    classifier = (ee.Classifier.smileRandomForest(numberOfTrees=200, seed=42)
                  .train(features=training_data,
                         classProperty="label",
                         inputProperties=band_names))

    importance = classifier.explain().get("importance").getInfo()
    sorted_imp = sorted(importance.items(), key=lambda x: -x[1])
    print("\nFeature importance (top 10):")
    for i, (feat, imp) in enumerate(sorted_imp[:10]):
        print(f"  {i+1:2d}. {feat}: {imp:.4f}")

    oob = classifier.explain().get("outOfBagErrorEstimate").getInfo()
    print(f"\nOOB error rate: {oob:.4f} ({(1-oob)*100:.1f}% accuracy)")

    print("\nClassifying full AOI...")
    probability = stack.classify(classifier.setOutputMode("PROBABILITY"))
    candidate_mask = probability.gte(threshold).rename("candidate_mask")

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    export_scale = 60  # 60m export to stay within GEE memory limits
    w_deg = bounds["east"] - bounds["west"]
    h_deg = bounds["north"] - bounds["south"]
    px_w = int(w_deg * 111320 / export_scale)
    px_h = int(h_deg * 111320 / export_scale)

    # Export in 2x2 tiles to avoid memory limits, then stitch
    import rasterio
    from rasterio.transform import from_bounds

    n_cols, n_rows = 5, 5
    tile_w = px_w // n_cols
    tile_h = px_h // n_rows
    tile_w_deg = w_deg / n_cols
    tile_h_deg = h_deg / n_rows

    for name, image in [("probability_surface", probability),
                        ("candidate_mask", candidate_mask)]:
        filepath = os.path.join(OUTPUT_DIR, f"{name}.tif")
        full_array = np.zeros((px_h, px_w), dtype=np.float32)

        for tr in range(n_rows):
            for tc in range(n_cols):
                t_west = bounds["west"] + tc * tile_w_deg
                t_north = bounds["north"] - tr * tile_h_deg
                tw = tile_w if tc < n_cols - 1 else px_w - tc * tile_w
                th = tile_h if tr < n_rows - 1 else px_h - tr * tile_h

                request = {
                    "expression": image.toFloat(),
                    "fileFormat": "GEO_TIFF",
                    "grid": {
                        "dimensions": {"width": tw, "height": th},
                        "affineTransform": {
                            "scaleX": tile_w_deg / tw, "shearX": 0,
                            "translateX": t_west,
                            "shearY": 0, "scaleY": -tile_h_deg / th,
                            "translateY": t_north,
                        },
                        "crsCode": "EPSG:4326",
                    },
                }
                raw = ee.data.computePixels(request)
                import tempfile
                with tempfile.NamedTemporaryFile(suffix=".tif", delete=False) as tmp:
                    tmp.write(raw)
                    tmp_path = tmp.name
                with rasterio.open(tmp_path) as ds:
                    tile_data = ds.read(1)
                os.unlink(tmp_path)

                y0 = tr * tile_h
                x0 = tc * tile_w
                full_array[y0:y0+th, x0:x0+tw] = tile_data[:th, :tw]
                print(f"  {name} tile [{tr},{tc}]: {tw}x{th}")

        transform = from_bounds(bounds["west"], bounds["south"],
                                bounds["east"], bounds["north"], px_w, px_h)
        profile = {
            "driver": "GTiff", "dtype": "float32", "count": 1,
            "width": px_w, "height": px_h,
            "crs": "EPSG:4326", "transform": transform,
        }
        with rasterio.open(filepath, "w", **profile) as dst:
            dst.write(full_array, 1)
        print(f"  Exported {name}: {os.path.getsize(filepath)//1024}KB ({px_w}x{px_h})")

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
                marker = " <-- MISSED"
            elif status == "dismissed" and r["rf_probability"] >= 0.3:
                marker = " <-- FP"
            print(f"  {r['id']:<10} P={r['rf_probability']:.4f}  "
                  f"(classifier={r['confidence']:.3f}){marker}")

    confirmed_flagged = results["confirmed"] + results["flagged"]
    cf_probs = [r["rf_probability"] for r in confirmed_flagged if r["rf_probability"] >= 0]
    dis_probs = [r["rf_probability"] for r in results["dismissed"] if r["rf_probability"] >= 0]

    print(f"\n{'='*70}")
    print(f"THRESHOLD SWEEP")
    print(f"{'Thresh':<8} {'TP kept':<10} {'FP leaked':<12} {'Precision':<12} {'Recall'}")
    print("-" * 60)
    for t in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7]:
        tp = sum(1 for p in cf_probs if p >= t)
        fp = sum(1 for p in dis_probs if p >= t)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0
        rec = tp / len(cf_probs) if cf_probs else 0
        print(f"{t:<8.1f} {tp}/{len(cf_probs):<8} {fp}/{len(dis_probs):<10} "
              f"{prec:<12.1%} {rec:.1%}")

    mask_path = os.path.join(surface_dir, "candidate_mask.tif")
    if os.path.exists(mask_path):
        import rasterio
        with rasterio.open(mask_path) as ds:
            mask = ds.read(1)
        mask = np.nan_to_num(mask, nan=0.0, posinf=0.0, neginf=0.0)
        total_px = mask.size
        cand_px = int(mask.sum())
        print(f"\nCandidate area: {cand_px}/{total_px} pixels "
              f"({cand_px/total_px*100:.1f}% of AOI)")


def main():
    parser = argparse.ArgumentParser(description="RF Archaeological Probability Surface")
    sub = parser.add_subparsers(dest="cmd")

    p_build = sub.add_parser("build", help="Train RF and export probability surface")
    p_build.add_argument("--aoi", default="rak_survey", choices=list(AOI_PRESETS.keys()))
    p_build.add_argument("--reviewed", default="ops/cycles/cycle-002/review/reviewed_detections.json")
    p_build.add_argument("--threshold", type=float, default=0.3)

    p_val = sub.add_parser("validate", help="Validate surface against reviewed detections")
    p_val.add_argument("--reviewed", required=True)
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
