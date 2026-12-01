"""
============================================================================
HAJAR HERITAGE SURVEYOR — Stage 4: Inference & Dashboard Pipeline
============================================================================
Run the trained model across all tiles, post-process detections, and
generate output for the human-in-the-loop review dashboard.

PREREQUISITES:
  pip install ultralytics rasterio numpy shapely scikit-learn --break-system-packages

USAGE:
  # Full inference pipeline
  python 04_inference_pipeline.py run \
    --model ./runs/detect/hajar_v1/weights/best.pt \
    --tiles ./tiles \
    --output ./detections

  # With terrain filtering (recommended)
  python 04_inference_pipeline.py run \
    --model ./runs/detect/hajar_v1/weights/best.pt \
    --tiles ./tiles \
    --output ./detections \
    --min-confidence 0.3 \
    --terrain-filter \
    --cluster-distance 100

  # Export for dashboard
  python 04_inference_pipeline.py dashboard \
    --detections ./detections/detections.geojson \
    --output ./dashboard_data.json

  # Generate KML for Google Earth
  python 04_inference_pipeline.py kml \
    --detections ./detections/detections.geojson \
    --output ./hajar_detections.kml

OUTPUT:
  ./detections/
    ├── detections.geojson     # All detections with metadata
    ├── detections_raw.json    # Raw per-chip results
    ├── clusters.geojson       # Spatially clustered sites
    ├── dashboard_data.json    # Formatted for review dashboard
    ├── stats.json             # Detection statistics
    └── visualizations/        # Annotated chip images
        ├── chip_000001.png
        └── ...
============================================================================
"""

import os
import json
import math
import argparse
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

from georef import (
    deserialize_transform as _deserialize_transform,
    load_chip_georef as _load_chip_georef,
    meters_per_degree as _meters_per_degree,
    pixel_bbox_to_geo as _pixel_bbox_to_geo,
    pixel_size_meters as _pixel_size_meters,
)


# ============================================================================
# CATEGORY CONFIG (must match training)
# ============================================================================

CATEGORIES = {
    0: "stone_settlement",
    1: "terraced_field",
    2: "falaj_channel",
    3: "burial_cairn",
    4: "watchtower",
    5: "rock_art_site",
}

CATEGORY_LABELS = {
    "stone_settlement": "Probable Stone Settlement",
    "terraced_field": "Ancient Terraced Agriculture",
    "falaj_channel": "Possible Falaj System",
    "burial_cairn": "Possible Burial Cairns",
    "watchtower": "Defensive Structure / Watchtower",
    "rock_art_site": "Potential Rock Art Area",
}


@dataclass
class Detection:
    """Single detection result."""
    id: str
    chip_id: str
    category: str
    label: str
    confidence: float
    lat: float
    lng: float
    bbox_pixels: List[int]
    area_sq_m: float
    elevation_m: Optional[float] = None
    slope_deg: Optional[float] = None
    region: str = ""
    notes: str = ""
    imagery_date: str = ""
    status: str = "pending"
    cluster_id: Optional[int] = None
    bbox_lnglat: Optional[List[List[float]]] = None
    chip_bounds: Optional[Dict[str, float]] = None
    chip_crs: Optional[str] = None
    georef_source: str = "approximate"


# ============================================================================
# REGION ASSIGNMENT
# ============================================================================

REGIONS = [
    {"name": "Wadi Shaam", "bounds": [56.0, 25.1, 56.2, 25.2]},
    {"name": "Wadi Al Helo", "bounds": [56.1, 25.0, 56.2, 25.1]},
    {"name": "Masafi Corridor", "bounds": [56.1, 25.2, 56.3, 25.4]},
    {"name": "RAK Highlands", "bounds": [56.0, 25.4, 56.3, 25.5]},
    {"name": "Hatta Approaches", "bounds": [55.9, 24.9, 56.1, 25.1]},
    {"name": "Dibba Foothills", "bounds": [56.2, 25.4, 56.4, 25.6]},
]


def assign_region(lat: float, lng: float) -> str:
    """Assign a region name based on coordinates."""
    for region in REGIONS:
        b = region["bounds"]
        if b[0] <= lng <= b[2] and b[1] <= lat <= b[3]:
            return region["name"]
    return "General Survey Area"


# Georeferencing helpers live in georef.py so they can be imported by the
# validator (digit-prefixed filenames are illegal Python module names).


# ============================================================================
# INFERENCE ENGINE
# ============================================================================

def run_inference_on_tiles(model_path: str, tiles_dir: str, output_dir: str,
                           imgsz: int = 640, conf_threshold: float = 0.25,
                           iou_threshold: float = 0.45, batch_size: int = 8):
    """
    Run YOLOv8 inference across all tiles/chips.

    Args:
        model_path: Path to trained .pt model
        tiles_dir: Directory with image chips (PNG or TIFF)
        output_dir: Output directory for results
        imgsz: Inference image size
        conf_threshold: Minimum confidence threshold
        iou_threshold: NMS IoU threshold
        batch_size: Batch size for inference
    """
    from ultralytics import YOLO

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    viz_dir = output_path / "visualizations"
    viz_dir.mkdir(exist_ok=True)

    print(f"Loading model: {model_path}")
    model = YOLO(model_path)

    tiles_path = Path(tiles_dir)
    image_files = sorted(
        list(tiles_path.glob("**/*.png")) +
        list(tiles_path.glob("**/*.tif")) +
        list(tiles_path.glob("**/*.tiff")) +
        list(tiles_path.glob("**/*.jpg"))
    )
    print(f"Found {len(image_files)} images for inference")

    chip_meta = {}
    meta_file = tiles_path / "chips_metadata.json"
    if meta_file.exists():
        with open(meta_file) as f:
            meta = json.load(f)
        for chip in meta.get("chips", []):
            chip_meta[chip["id"]] = chip

    all_detections = []
    det_count = 0

    print(f"\nRunning inference (conf≥{conf_threshold}, IoU≥{iou_threshold})...")
    print("-" * 60)

    results = model.predict(
        source=image_files,
        imgsz=imgsz,
        conf=conf_threshold,
        iou=iou_threshold,
        batch=batch_size,
        save=False,
        verbose=False,
        stream=True,
    )

    for i, result in enumerate(results):
        image_path = Path(result.path)
        chip_id = image_path.stem
        meta = chip_meta.get(chip_id, {})
        georef = _load_chip_georef(chip_id, meta, image_path)

        if result.boxes is None or len(result.boxes) == 0:
            continue

        for box in result.boxes:
            cls_id = int(box.cls.item())
            conf = float(box.conf.item())
            x1, y1, x2, y2 = box.xyxy[0].tolist()

            category = CATEGORIES.get(cls_id, "unknown")
            det_lat, det_lng, bbox_lnglat, area_sq_m = _pixel_bbox_to_geo([x1, y1, x2, y2], georef)

            detection = Detection(
                id=f"DET-{det_count:04d}",
                chip_id=chip_id,
                category=category,
                label=CATEGORY_LABELS.get(category, category),
                confidence=round(conf, 4),
                lat=round(det_lat, 6),
                lng=round(det_lng, 6),
                bbox_pixels=[int(x1), int(y1), int(x2), int(y2)],
                area_sq_m=round(area_sq_m, 1),
                region=assign_region(det_lat, det_lng),
                imagery_date=meta.get("imagery_date", ""),
                bbox_lnglat=[[round(lng, 6), round(lat, 6)] for lng, lat in bbox_lnglat],
                chip_bounds=georef.get("bounds"),
                chip_crs=georef.get("crs").to_string() if georef.get("crs") else meta.get("crs"),
                georef_source=georef.get("source", "approximate"),
            )
            all_detections.append(detection)
            det_count += 1

        if len(result.boxes) > 0:
            result.save(filename=str(viz_dir / f"{chip_id}.png"))

        if (i + 1) % 100 == 0:
            print(f"  Processed {i+1}/{len(image_files)} images, {det_count} detections")

    print(f"\nTotal: {det_count} raw detections from {len(image_files)} images")
    georef_counts = {}
    for det in all_detections:
        georef_counts[det.georef_source] = georef_counts.get(det.georef_source, 0) + 1
    if georef_counts:
        print("Georeferencing sources:")
        for source, count in sorted(georef_counts.items()):
            print(f"  {source}: {count}")
    return all_detections


# ============================================================================
# TERRAIN FILTERING
# ============================================================================

def apply_terrain_filter(detections: List[Detection], dem_path: Optional[str] = None,
                         terrain_dir: str = "data/terrain") -> List[Detection]:
    """
    Filter detections using DEM-based habitability mask (slope, flow, TRI).
    Falls back to elevation-only heuristics if no terrain mask exists.
    """
    import rasterio

    mask_path = os.path.join(terrain_dir, "habitable_mask.tif")
    slope_path = os.path.join(terrain_dir, "slope.tif")
    elev_path = os.path.join(terrain_dir, "elevation.tif")

    has_mask = os.path.exists(mask_path)
    mask_data = mask_transform = slope_data = elev_data = None

    if has_mask:
        with rasterio.open(mask_path) as ds:
            mask_data = ds.read(1)
            mask_transform = ds.transform
        if os.path.exists(slope_path):
            with rasterio.open(slope_path) as ds:
                slope_data = ds.read(1).astype(float)
        if os.path.exists(elev_path):
            with rasterio.open(elev_path) as ds:
                elev_data = ds.read(1).astype(float)
    elif dem_path:
        with rasterio.open(dem_path) as dem:
            for det in detections:
                try:
                    row, col = dem.index(det.lng, det.lat)
                    det.elevation_m = float(dem.read(1)[row, col])
                except (IndexError, ValueError):
                    pass

    filtered = []
    removed_count = 0

    for det in detections:
        keep = True

        if has_mask and mask_data is not None:
            col = int((det.lng - mask_transform.c) / mask_transform.a)
            row = int((det.lat - mask_transform.f) / mask_transform.e)
            if 0 <= row < mask_data.shape[0] and 0 <= col < mask_data.shape[1]:
                if not mask_data[row, col]:
                    keep = False
                if slope_data is not None:
                    det.notes = f"slope={slope_data[row, col]:.0f}°"
                if elev_data is not None:
                    det.elevation_m = float(elev_data[row, col])
            else:
                keep = False
        else:
            if det.elevation_m is not None:
                if det.elevation_m < 50 or det.elevation_m > 1800:
                    keep = False

        if det.area_sq_m < 25 or det.area_sq_m > 500000:
            keep = False

        if keep:
            filtered.append(det)
        else:
            removed_count += 1

    print(f"Terrain filter: {removed_count} detections removed, {len(filtered)} remaining")
    return filtered


# ============================================================================
# SPATIAL CLUSTERING (NMS at geo level)
# ============================================================================

def cluster_detections(detections: List[Detection],
                       distance_m: float = 100) -> List[Detection]:
    """
    Cluster nearby detections of the same category using DBSCAN.
    Merges overlapping detections from adjacent chips.
    """
    from sklearn.cluster import DBSCAN

    if not detections:
        return detections

    by_category = {}
    for det in detections:
        by_category.setdefault(det.category, []).append(det)

    clustered = []

    for category, dets in by_category.items():
        if len(dets) < 2:
            for d in dets:
                d.cluster_id = 0
            clustered.extend(dets)
            continue

        coords = []
        for d in dets:
            meters_per_deg_lat, meters_per_deg_lng = _meters_per_degree(d.lat)
            coords.append([d.lat * meters_per_deg_lat, d.lng * meters_per_deg_lng])
        coords = np.array(coords)

        db = DBSCAN(eps=distance_m, min_samples=1).fit(coords)

        cluster_map = {}
        for det, label in zip(dets, db.labels_):
            det.cluster_id = int(label)
            if label not in cluster_map or det.confidence > cluster_map[label].confidence:
                cluster_map[label] = det

        for label, rep in cluster_map.items():
            cluster_size = sum(1 for l in db.labels_ if l == label)
            if cluster_size > 1:
                rep.notes += f" [Cluster of {cluster_size} detections merged]"
                rep.confidence = min(0.99, rep.confidence * (1 + 0.05 * (cluster_size - 1)))
            clustered.append(rep)

    print(f"Clustering: {len(detections)} → {len(clustered)} unique sites")
    return clustered


# ============================================================================
# AUTO-GENERATED ML ANALYSIS NOTES
# ============================================================================

def generate_notes(det: Detection) -> str:
    """Generate descriptive analysis notes for each detection."""
    notes = []

    if det.confidence > 0.85:
        notes.append("High-confidence detection.")
    elif det.confidence > 0.65:
        notes.append("Moderate confidence — review recommended.")
    else:
        notes.append("Low confidence — may be natural formation or noise.")

    if det.category == "stone_settlement":
        if det.area_sq_m > 5000:
            notes.append(f"Large structure complex (~{det.area_sq_m:.0f}m²), possible multi-building settlement.")
        else:
            notes.append(f"Compact structure (~{det.area_sq_m:.0f}m²), possible single dwelling or enclosure.")
    elif det.category == "terraced_field":
        notes.append(f"Terraced area ~{det.area_sq_m:.0f}m². Check for retaining wall patterns.")
    elif det.category == "falaj_channel":
        notes.append("Linear subsurface feature. Look for periodic shaft openings.")
    elif det.category == "burial_cairn":
        notes.append(f"Circular stone mound(s) ~{det.area_sq_m:.0f}m². Check for clustering pattern.")
    elif det.category == "watchtower":
        notes.append("Isolated elevated structure. Check line-of-sight to other towers.")

    if det.elevation_m:
        notes.append(f"Elevation: {det.elevation_m:.0f}m.")

    if det.georef_source != "metadata-approximate":
        notes.append(f"Georef: {det.georef_source}.")
    else:
        notes.append("Georef fallback: approximate chip-center offset.")

    return " ".join(notes)


# ============================================================================
# OUTPUT FORMATS
# ============================================================================

def export_geojson(detections: List[Detection], output_path: str):
    """Export detections as GeoJSON FeatureCollection."""
    features = []
    for det in detections:
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [det.lng, det.lat],
            },
            "properties": {
                "id": det.id,
                "chip_id": det.chip_id,
                "category": det.category,
                "label": det.label,
                "confidence": det.confidence,
                "area_sq_m": det.area_sq_m,
                "region": det.region,
                "elevation_m": det.elevation_m,
                "notes": det.notes,
                "status": det.status,
                "imagery_date": det.imagery_date,
                "cluster_id": det.cluster_id,
                "bbox_pixels": det.bbox_pixels,
                "bbox_lnglat": det.bbox_lnglat,
                "chip_bounds": det.chip_bounds,
                "chip_crs": det.chip_crs,
                "georef_source": det.georef_source,
            },
        }
        features.append(feature)

    geojson = {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "name": "Hajar Heritage Surveyor — Detections",
            "generated": datetime.utcnow().isoformat(),
            "total_detections": len(detections),
            "qa": {
                "georef_note": "Point geometry uses bbox center. bbox_lnglat stores the transform-derived footprint polygon when available.",
            },
        },
    }

    with open(output_path, "w") as f:
        json.dump(geojson, f, indent=2)

    print(f"GeoJSON → {output_path} ({len(detections)} features)")



def export_dashboard_json(detections: List[Detection], output_path: str):
    """
    Export detections in the format expected by the React review dashboard.
    Includes the fields needed for analyst review, chip preview, and reviewed export.
    """
    output_file = Path(output_path)
    dashboard_data = []

    for det in detections:
        chip_id = det.chip_id or ""
        annotated_chip = f"visualizations/{chip_id}.png" if chip_id else None
        raw_chip = f"../chips/images/{chip_id}.png" if chip_id else None

        dashboard_data.append({
            "id": det.id,
            "chip_id": chip_id,
            "lat": det.lat,
            "lng": det.lng,
            "confidence": det.confidence,
            "category": det.category,
            "label": det.label,
            "region": det.region,
            "elevation_m": det.elevation_m or 0,
            "area_sq_m": det.area_sq_m,
            "imagery_date": det.imagery_date or "2025-11-14",
            "thumbnail": annotated_chip,
            "annotated_chip_url": annotated_chip,
            "raw_chip_url": raw_chip,
            "bbox_pixels": det.bbox_pixels,
            "bbox_lnglat": det.bbox_lnglat,
            "chip_bounds": det.chip_bounds,
            "chip_crs": det.chip_crs,
            "georef_source": det.georef_source,
            "cluster_id": det.cluster_id,
            "notes": det.notes,
            "status": det.status,
            "review_notes": "",
            "reviewed_at": None,
        })

    with open(output_file, "w") as f:
        json.dump(dashboard_data, f, indent=2)

    print(f"Dashboard JSON → {output_file} ({len(dashboard_data)} detections)")
    print("\nAnalyst review fields included:")
    print("  chip_id, bbox_pixels, bbox_lnglat, chip_bounds, cluster_id,")
    print("  annotated_chip_url, raw_chip_url, review_notes, reviewed_at")
    print(f"Use this file directly in the review dashboard when served with the output folder.")



def export_kml(detections: List[Detection], output_path: str):
    """Export detections as KML for Google Earth."""
    CATEGORY_COLORS = {
        "stone_settlement": "ff38a8e8",
        "terraced_field": "ff59bf6b",
        "falaj_channel": "ffd99b4a",
        "burial_cairn": "ffa17ab0",
        "watchtower": "ff6b6bff",
        "rock_art_site": "ff3dd9ff",
    }

    kml = ['<?xml version="1.0" encoding="UTF-8"?>']
    kml.append('<kml xmlns="http://www.opengis.net/kml/2.2">')
    kml.append('<Document>')
    kml.append('  <name>Hajar Heritage Surveyor — Detections</name>')
    kml.append(f'  <description>Generated {datetime.utcnow().isoformat()}</description>')

    for cat, color in CATEGORY_COLORS.items():
        kml.append(f'  <Style id="style_{cat}">')
        kml.append(f'    <IconStyle><color>{color}</color><scale>1.2</scale>')
        kml.append('      <Icon><href>http://maps.google.com/mapfiles/kml/shapes/target.png</href></Icon>')
        kml.append('    </IconStyle>')
        kml.append('  </Style>')

    for det in detections:
        kml.append('  <Placemark>')
        kml.append(f'    <name>{det.label}</name>')
        kml.append(f'    <styleUrl>#style_{det.category}</styleUrl>')
        kml.append(f'    <description><![CDATA[')
        kml.append(f'      <b>ID:</b> {det.id}<br/>')
        kml.append(f'      <b>Confidence:</b> {det.confidence*100:.1f}%<br/>')
        kml.append(f'      <b>Region:</b> {det.region}<br/>')
        kml.append(f'      <b>Area:</b> {det.area_sq_m:.0f} m²<br/>')
        kml.append(f'      <b>Georef:</b> {det.georef_source}<br/>')
        if det.elevation_m:
            kml.append(f'      <b>Elevation:</b> {det.elevation_m:.0f}m<br/>')
        kml.append(f'      <b>Notes:</b> {det.notes}<br/>')
        kml.append(f'    ]]></description>')
        kml.append(f'    <Point><coordinates>{det.lng},{det.lat},0</coordinates></Point>')
        kml.append('  </Placemark>')

    kml.append('</Document>')
    kml.append('</kml>')

    with open(output_path, "w") as f:
        f.write("\n".join(kml))

    print(f"KML → {output_path} ({len(detections)} placemarks)")
    print("Open in Google Earth Pro to visualize on terrain")



def export_stats(detections: List[Detection], output_path: str):
    """Export detection statistics."""
    stats = {
        "total": len(detections),
        "by_category": {},
        "by_region": {},
        "by_georef_source": {},
        "confidence_distribution": {
            "high_0.8+": sum(1 for d in detections if d.confidence >= 0.8),
            "medium_0.5-0.8": sum(1 for d in detections if 0.5 <= d.confidence < 0.8),
            "low_0.3-0.5": sum(1 for d in detections if 0.3 <= d.confidence < 0.5),
        },
        "generated": datetime.utcnow().isoformat(),
    }

    for det in detections:
        stats["by_category"][det.category] = stats["by_category"].get(det.category, 0) + 1
        stats["by_region"][det.region] = stats["by_region"].get(det.region, 0) + 1
        stats["by_georef_source"][det.georef_source] = stats["by_georef_source"].get(det.georef_source, 0) + 1

    with open(output_path, "w") as f:
        json.dump(stats, f, indent=2)

    print(f"\nDetection Statistics:")
    print(f"  Total: {stats['total']}")
    for cat, count in sorted(stats["by_category"].items()):
        print(f"  {cat}: {count}")

    return stats


# ============================================================================
# MAIN PIPELINE
# ============================================================================

def run_pipeline(args):
    """Run full inference pipeline."""
    print("=" * 70)
    print("HAJAR HERITAGE SURVEYOR — Inference Pipeline")
    print("=" * 70)

    output_path = Path(args.output)
    output_path.mkdir(parents=True, exist_ok=True)

    print("\n[1/5] Running model inference...")
    detections = run_inference_on_tiles(
        model_path=args.model,
        tiles_dir=args.tiles,
        output_dir=args.output,
        imgsz=args.imgsz,
        conf_threshold=args.min_confidence,
        iou_threshold=args.iou,
    )

    if args.terrain_filter:
        print("\n[2/5] Applying terrain filter...")
        detections = apply_terrain_filter(
            detections,
            dem_path=args.dem if hasattr(args, "dem") else None
        )
    else:
        print("\n[2/5] Terrain filter: SKIPPED")

    print("\n[3/5] Clustering nearby detections...")
    detections = cluster_detections(detections, distance_m=args.cluster_distance)

    print("\n[4/5] Generating analysis notes...")
    for det in detections:
        det.notes = generate_notes(det) + (" " + det.notes if det.notes else "")

    print("\n[5/5] Exporting results...")
    export_geojson(detections, str(output_path / "detections.geojson"))
    export_dashboard_json(detections, str(output_path / "dashboard_data.json"))
    export_kml(detections, str(output_path / "detections.kml"))
    export_stats(detections, str(output_path / "stats.json"))

    print("\n" + "=" * 70)
    print("PIPELINE COMPLETE")
    print("=" * 70)
    print(f"Results → {output_path}/")
    print(f"  detections.geojson    — For QGIS / GIS tools")
    print(f"  dashboard_data.json   — For review dashboard (drop into React app)")
    print(f"  detections.kml        — For Google Earth Pro")
    print(f"  stats.json            — Summary statistics")
    print(f"  visualizations/       — Annotated chip images")



def _load_detections_from_geojson(detections_path: str) -> List[Detection]:
    with open(detections_path) as f:
        geojson = json.load(f)

    dets = []
    for feat in geojson["features"]:
        p = feat["properties"]
        c = feat["geometry"]["coordinates"]
        dets.append(Detection(
            id=p["id"],
            chip_id=p.get("chip_id", ""),
            category=p["category"],
            label=p["label"],
            confidence=p["confidence"],
            lat=c[1],
            lng=c[0],
            bbox_pixels=p.get("bbox_pixels", []),
            area_sq_m=p["area_sq_m"],
            elevation_m=p.get("elevation_m"),
            region=p["region"],
            notes=p.get("notes", ""),
            imagery_date=p.get("imagery_date", ""),
            status=p.get("status", "pending"),
            cluster_id=p.get("cluster_id"),
            bbox_lnglat=p.get("bbox_lnglat"),
            chip_bounds=p.get("chip_bounds"),
            chip_crs=p.get("chip_crs"),
            georef_source=p.get("georef_source", "approximate"),
        ))
    return dets



def main():
    parser = argparse.ArgumentParser(description="Hajar Heritage Surveyor — Inference Pipeline")
    subparsers = parser.add_subparsers(dest="command")

    p_run = subparsers.add_parser("run", help="Run full inference pipeline")
    p_run.add_argument("--model", required=True, help="Trained model path (.pt)")
    p_run.add_argument("--tiles", required=True, help="Tiles/chips directory")
    p_run.add_argument("--output", required=True, help="Output directory")
    p_run.add_argument("--imgsz", type=int, default=640)
    p_run.add_argument("--min-confidence", type=float, default=0.3)
    p_run.add_argument("--iou", type=float, default=0.45)
    p_run.add_argument("--terrain-filter", action="store_true")
    p_run.add_argument("--dem", default=None, help="DEM GeoTIFF path")
    p_run.add_argument("--cluster-distance", type=float, default=100,
                       help="Clustering distance in meters")

    p_dash = subparsers.add_parser("dashboard", help="Export for review dashboard")
    p_dash.add_argument("--detections", required=True, help="GeoJSON detections file")
    p_dash.add_argument("--output", required=True, help="Output JSON path")

    p_kml = subparsers.add_parser("kml", help="Export KML for Google Earth")
    p_kml.add_argument("--detections", required=True, help="GeoJSON detections file")
    p_kml.add_argument("--output", required=True, help="Output KML path")

    args = parser.parse_args()

    if args.command == "run":
        run_pipeline(args)
    elif args.command == "dashboard":
        export_dashboard_json(_load_detections_from_geojson(args.detections), args.output)
    elif args.command == "kml":
        export_kml(_load_detections_from_geojson(args.detections), args.output)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
