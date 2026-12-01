"""
============================================================================
HAJAR HERITAGE SURVEYOR — Stage 2: Annotation Workflow
============================================================================
Tools and utilities for creating training data from satellite tiles.

WORKFLOW:
  1. Slice tiles into training chips (256x256 or 512x512)
  2. Generate annotation project for Label Studio or QGIS
  3. Bootstrap annotations using known heritage site locations
  4. Export annotations in YOLO format for training

PREREQUISITES:
  pip install rasterio shapely label-studio-sdk Pillow numpy --break-system-packages

USAGE:
  # Step 1: Slice tiles into chips
  python 02_annotation_workflow.py slice --tiles ./tiles --output ./chips --chip-size 512

  # Step 2: Bootstrap labels from known sites
  python 02_annotation_workflow.py bootstrap --chips ./chips --sites ./known_sites.geojson

  # Step 3: Generate Label Studio project
  python 02_annotation_workflow.py labelstudio --chips ./chips --output ./labelstudio_project

  # Step 4: Export YOLO-format labels after annotation
  python 02_annotation_workflow.py export-yolo --chips ./chips --output ./yolo_dataset
============================================================================
"""

import os
import json
import argparse
import math
from pathlib import Path
from typing import List, Dict, Tuple, Optional
from collections import defaultdict

from georef import (
    deserialize_transform as _deserialize_transform,
    pixel_size_meters as _pixel_size_meters,
)
from review_ingest import (
    ingest_reviewed_results as _ingest_reviewed_results,
    normalize_review_payload as _normalize_review_payload,
    REVIEW_DECISION_ALIASES,
)


# ============================================================================
# CATEGORY DEFINITIONS
# ============================================================================
# These must match across annotation, training, and inference

CATEGORIES = {
    0: {
        "name": "stone_settlement",
        "label": "Stone Settlement / Village",
        "description": "Rectangular or clustered stone foundations indicating habitation",
        "visual_cues": [
            "Rectangular outlines 3-20m per side",
            "Clustered structures with pathways between",
            "Often on ridgelines or elevated positions",
            "Shadow patterns indicating wall height",
            "Lighter color than surrounding terrain (exposed stone)",
        ],
        "typical_size_m": "10-100m across for clusters",
        "color": "#E8A838",
    },
    1: {
        "name": "terraced_field",
        "label": "Terraced Agriculture",
        "description": "Stepped terrain with retaining walls for farming on slopes",
        "visual_cues": [
            "Parallel horizontal lines across slopes",
            "Consistent step spacing (2-5m between terraces)",
            "South or east-facing slopes preferred",
            "Different vegetation/soil color per terrace level",
            "Dry-stone retaining walls visible as thin lines",
        ],
        "typical_size_m": "50-500m along slope",
        "color": "#6BBF59",
    },
    2: {
        "name": "falaj_channel",
        "label": "Falaj / Irrigation Channel",
        "description": "Linear water management infrastructure",
        "visual_cues": [
            "Thin linear features running downslope",
            "Often with periodic access shafts (circles in a line)",
            "Follows contour then descends gradually",
            "Vegetation line alongside in dry terrain",
            "May connect to settlement or terraced areas",
        ],
        "typical_size_m": "0.5-2m wide, 100-5000m long",
        "color": "#4A9BD9",
    },
    3: {
        "name": "burial_cairn",
        "label": "Burial Cairn / Tomb",
        "description": "Circular stone mounds used as burial sites",
        "visual_cues": [
            "Circular or oval stone mounds 3-10m diameter",
            "Often on hilltops or ridgelines",
            "Clustered in groups of 3-20+",
            "Shadow creates crescent/ring pattern",
            "Lighter than surrounding terrain",
        ],
        "typical_size_m": "3-15m diameter",
        "color": "#B07AA1",
    },
    4: {
        "name": "watchtower",
        "label": "Watchtower / Defensive Structure",
        "description": "Isolated circular or square towers on high ground",
        "visual_cues": [
            "Single prominent structure on high point",
            "Circular or square base 5-15m",
            "Strong shadow indicating significant height",
            "Often visible from/to other towers (line of sight)",
            "Strategic position overlooking wadi or pass",
        ],
        "typical_size_m": "5-15m diameter",
        "color": "#FF6B6B",
    },
    5: {
        "name": "rock_art_site",
        "label": "Potential Rock Art Area",
        "description": "Cliff faces and overhangs that may contain petroglyphs",
        "visual_cues": [
            "Vertical rock faces near water/wadis",
            "Overhangs providing shelter",
            "Proximity to known settlement areas",
            "Smooth rock surfaces at accessible heights",
            "NOTE: Cannot confirm rock art from satellite — flag for ground survey",
        ],
        "typical_size_m": "10-50m rock face",
        "color": "#FFD93D",
    },
}


# ============================================================================
# KNOWN UAE HERITAGE SITES (Bootstrap Data)
# ============================================================================
# These are publicly documented archaeological sites in the UAE Hajar region.
# Used to bootstrap training labels — annotators should verify against imagery.

KNOWN_SITES = [
    # Documented sites from UAE heritage surveys
    {"lat": 25.1, "lng": 56.1, "category": 0, "name": "Wadi Al Helo Settlement", "source": "Sharjah Archaeology"},
    {"lat": 25.1, "lng": 56.1, "category": 5, "name": "Wadi Al Helo Rock Art", "source": "Sharjah Archaeology"},
    {"lat": 25.4, "lng": 56.2, "category": 3, "name": "Shimal Burial Cairns", "source": "RAK National Museum"},
    {"lat": 25.3, "lng": 56.2, "category": 0, "name": "Shimal Settlement", "source": "RAK National Museum"},
    {"lat": 25.0, "lng": 56.0, "category": 0, "name": "Hatta Heritage Village Area", "source": "Dubai Municipality"},
    {"lat": 25.3, "lng": 56.2, "category": 2, "name": "Masafi Falaj System", "source": "Fujairah Heritage"},
    {"lat": 25.1, "lng": 56.1, "category": 1, "name": "Wadi Shaam Terraces", "source": "Field Survey"},
    {"lat": 25.1, "lng": 56.1, "category": 1, "name": "Wadi Helo Upper Terraces", "source": "Field Survey"},
    {"lat": 25.3, "lng": 56.2, "category": 4, "name": "RAK Highland Watchtower", "source": "RAK Heritage"},
    {"lat": 25.2, "lng": 56.2, "category": 0, "name": "Bithnah Fort Area", "source": "Fujairah Heritage"},
    # Add more as you discover them through literature review / field work
]


# ============================================================================
# GEOREFERENCE HELPERS (stage-2 specific; shared math lives in georef.py)
# ============================================================================


def _serialize_transform(transform) -> List[float]:
    return [float(transform.a), float(transform.b), float(transform.c),
            float(transform.d), float(transform.e), float(transform.f)]


def _serialize_bounds(bounds) -> Dict[str, float]:
    return {
        "west": float(bounds.left),
        "south": float(bounds.bottom),
        "east": float(bounds.right),
        "north": float(bounds.top),
    }


def _bounds_contains_lnglat(bounds: Dict[str, float], lng: float, lat: float) -> bool:
    return bounds["west"] <= lng <= bounds["east"] and bounds["south"] <= lat <= bounds["north"]



def _load_site_list(site_arg: Optional[str]) -> List[Dict]:
    if not site_arg:
        return KNOWN_SITES

    site_path = Path(site_arg)
    with open(site_path) as f:
        payload = json.load(f)

    if isinstance(payload, dict) and payload.get("type") == "FeatureCollection":
        sites = []
        category_lookup = {meta["name"]: cat_id for cat_id, meta in CATEGORIES.items()}
        for feat in payload.get("features", []):
            coords = feat.get("geometry", {}).get("coordinates", [])
            props = feat.get("properties", {})
            if len(coords) < 2:
                continue
            category_value = props.get("category")
            if isinstance(category_value, str):
                category_id = category_lookup.get(category_value)
            else:
                category_id = category_value
            if category_id is None:
                continue
            sites.append({
                "lat": coords[1],
                "lng": coords[0],
                "category": int(category_id),
                "name": props.get("name", "Unnamed site"),
                "source": props.get("source", site_path.name),
            })
        return sites

    if isinstance(payload, list):
        return payload

    raise ValueError("Sites input must be a FeatureCollection or a JSON array")


# ============================================================================
# TILE SLICING
# ============================================================================

def slice_tiles_to_chips(tiles_dir: str, output_dir: str, chip_size: int = 512,
                         overlap: int = 64, min_valid_pct: float = 0.8):
    """
    Slice large GeoTIFF tiles into training chips.

    Args:
        tiles_dir: Directory containing GeoTIFF tiles
        output_dir: Output directory for chips
        chip_size: Chip size in pixels (512 recommended for YOLOv8)
        overlap: Overlap between chips in pixels (helps catch objects on edges)
        min_valid_pct: Minimum percentage of valid (non-nodata) pixels
    """
    import rasterio
    from rasterio.windows import Window
    import numpy as np

    tiles_path = Path(tiles_dir)
    output_path = Path(output_dir)
    images_dir = output_path / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    chip_metadata = []
    chip_count = 0

    tif_files = list(tiles_path.glob("*.tif")) + list(tiles_path.glob("*.tiff"))
    print(f"Found {len(tif_files)} GeoTIFF tiles")

    for tif_path in tif_files:
        print(f"\nSlicing: {tif_path.name}")

        with rasterio.open(tif_path) as src:
            width = src.width
            height = src.height
            transform = src.transform
            crs = src.crs
            src_tags = src.tags()
            era_tags = {k: src_tags[k] for k in ("era", "source", "mission", "frame_id") if k in src_tags}

            step = chip_size - overlap

            for y in range(0, height - chip_size + 1, step):
                for x in range(0, width - chip_size + 1, step):
                    window = Window(x, y, chip_size, chip_size)
                    data = src.read(window=window)

                    # Check valid pixel percentage
                    valid_mask = np.all(data != 0, axis=0)
                    valid_pct = valid_mask.sum() / (chip_size * chip_size)
                    if valid_pct < min_valid_pct:
                        continue

                    chip_transform = rasterio.windows.transform(window, transform)
                    chip_bounds = rasterio.windows.bounds(window, transform)
                    center_lng = (chip_bounds[0] + chip_bounds[2]) / 2
                    center_lat = (chip_bounds[1] + chip_bounds[3]) / 2
                    pixel_size_x_m, pixel_size_y_m = _pixel_size_meters(chip_transform, crs, center_lat)

                    chip_id = f"chip_{chip_count:06d}"
                    chip_filename = f"{chip_id}.tif"

                    # Save chip as GeoTIFF (preserves georeference)
                    chip_profile = src.profile.copy()
                    chip_profile.update(
                        width=chip_size,
                        height=chip_size,
                        transform=chip_transform,
                    )

                    with rasterio.open(images_dir / chip_filename, "w", **chip_profile) as dst:
                        dst.write(data)

                    # Also save as PNG for annotation tools (single-band → grayscale)
                    from PIL import Image
                    if data.shape[0] >= 3:
                        rgb = data[:3].transpose(1, 2, 0)
                        rgb_norm = np.clip(rgb / max(np.percentile(rgb, 98), 1) * 255, 0, 255).astype(np.uint8)
                        Image.fromarray(rgb_norm).save(images_dir / f"{chip_id}.png")
                    else:
                        band = data[0]
                        p98 = max(np.percentile(band, 98), 1)
                        gray = np.clip(band / p98 * 255, 0, 255).astype(np.uint8)
                        Image.fromarray(gray, mode="L").save(images_dir / f"{chip_id}.png")

                    chip_metadata.append({
                        "id": chip_id,
                        "source_tile": tif_path.name,
                        "source_chip_tif": f"images/{chip_filename}",
                        "source_chip_png": f"images/{chip_id}.png",
                        "pixel_offset": [x, y],
                        "center_lng": round(center_lng, 6),
                        "center_lat": round(center_lat, 6),
                        "chip_size_px": chip_size,
                        "valid_pct": round(valid_pct, 3),
                        "crs": crs.to_string() if crs else None,
                        "transform": _serialize_transform(chip_transform),
                        "bounds": {
                            "west": round(chip_bounds[0], 6),
                            "south": round(chip_bounds[1], 6),
                            "east": round(chip_bounds[2], 6),
                            "north": round(chip_bounds[3], 6),
                        },
                        "pixel_size": {
                            "x": abs(float(chip_transform.a)),
                            "y": abs(float(chip_transform.e)),
                            "units": "map_units",
                        },
                        "pixel_size_m": {
                            "x": round(pixel_size_x_m, 4),
                            "y": round(pixel_size_y_m, 4),
                        },
                    })
                    if era_tags:
                        chip_metadata[-1].update(era_tags)
                    chip_count += 1

            print(f"  → {chip_count} chips so far")

    meta = {
        "chip_size": chip_size,
        "overlap": overlap,
        "total_chips": chip_count,
        "categories": {str(k): v["name"] for k, v in CATEGORIES.items()},
        "chips": chip_metadata,
    }
    with open(output_path / "chips_metadata.json", "w") as f:
        json.dump(meta, f, indent=2)

    print(f"\nTotal: {chip_count} chips → {output_path}")
    return chip_metadata


# ============================================================================
# BOOTSTRAP ANNOTATIONS FROM KNOWN SITES
# ============================================================================

def bootstrap_labels(chips_dir: str, sites: Optional[List[Dict]] = None,
                     box_size_m: float = 50):
    """
    Create initial bounding box annotations from known site locations.
    These serve as seed labels — annotators should verify and adjust.

    Args:
        chips_dir: Directory with chip metadata
        sites: List of known sites (defaults to KNOWN_SITES)
        box_size_m: Default bounding box size in meters
    """
    import rasterio

    if sites is None:
        sites = KNOWN_SITES

    chips_path = Path(chips_dir)
    with open(chips_path / "chips_metadata.json") as f:
        meta = json.load(f)

    chip_size = meta["chip_size"]
    chips = meta["chips"]

    labels_dir = chips_path / "labels"
    labels_dir.mkdir(exist_ok=True)

    matches = 0

    for site in sites:
        for chip in chips:
            bounds = chip.get("bounds")
            if bounds and not _bounds_contains_lnglat(bounds, site["lng"], site["lat"]):
                continue

            transform = _deserialize_transform(chip.get("transform"))
            chip_crs = rasterio.crs.CRS.from_string(chip["crs"]) if chip.get("crs") else None

            if transform is None:
                # Fallback for old metadata: keep the previous approximation path alive.
                dlat = abs(site["lat"] - chip["center_lat"])
                dlng = abs(site["lng"] - chip["center_lng"])
                chip_extent_lat = (chip_size * 10) / 111000
                chip_extent_lng = (chip_size * 10) / 101000
                if dlat >= chip_extent_lat / 2 or dlng >= chip_extent_lng / 2:
                    continue
                offset_lng = site["lng"] - (chip["center_lng"] - chip_extent_lng / 2)
                offset_lat = (chip["center_lat"] + chip_extent_lat / 2) - site["lat"]
                cx = offset_lng / chip_extent_lng
                cy = offset_lat / chip_extent_lat
                box_w = box_size_m / (chip_extent_lng * 101000)
                box_h = box_size_m / (chip_extent_lat * 111000)
            else:
                px, py = (~transform) * (site["lng"], site["lat"])
                if not (0 <= px < chip_size and 0 <= py < chip_size):
                    continue

                cx = px / chip_size
                cy = py / chip_size
                pixel_size_x_m, pixel_size_y_m = _pixel_size_meters(transform, chip_crs, site["lat"])
                box_w_px = box_size_m / max(pixel_size_x_m, 1e-6)
                box_h_px = box_size_m / max(pixel_size_y_m, 1e-6)
                box_w = box_w_px / chip_size
                box_h = box_h_px / chip_size

            cx = max(0.01, min(0.99, cx))
            cy = max(0.01, min(0.99, cy))
            box_w = min(max(box_w, 1 / chip_size), 0.5)
            box_h = min(max(box_h, 1 / chip_size), 0.5)

            label_file = labels_dir / f"{chip['id']}.txt"
            with open(label_file, "a") as f:
                f.write(f"{site['category']} {cx:.6f} {cy:.6f} {box_w:.6f} {box_h:.6f}\n")

            matches += 1
            print(f"  Bootstrapped: {site['name']} → {chip['id']}")

    print(f"\nBootstrapped {matches} labels from {len(sites)} known sites")
    return matches


# ============================================================================
# LABEL STUDIO PROJECT GENERATION
# ============================================================================

def generate_labelstudio_config(output_dir: str):
    """
    Generate Label Studio project configuration for archaeological annotation.
    """
    config = f"""<View>
  <Header value="Hajar Heritage Surveyor — Archaeological Site Annotation"/>
  <Text name="instructions" value="Draw bounding boxes around archaeological features. Use the category labels below. Mark 'uncertain' if unsure."/>

  <Image name="image" value="$image"/>

  <RectangleLabels name="label" toName="image">
    {"".join(f'''
    <Label value="{cat['name']}" background="{cat['color']}"
           hotkey="{i+1}"/>''' for i, cat in CATEGORIES.items())}
  </RectangleLabels>

  <Choices name="certainty" toName="image" choice="single" showInline="true">
    <Choice value="confident"/>
    <Choice value="probable"/>
    <Choice value="uncertain"/>
  </Choices>

  <TextArea name="notes" toName="image" placeholder="Additional observations..."
            maxSubmissions="1" editable="true"/>
</View>"""

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "labeling_config.xml", "w") as f:
        f.write(config)

    print(f"Label Studio config → {output_path / 'labeling_config.xml'}")
    return config



def generate_labelstudio_tasks(chips_dir: str, output_dir: str,
                               image_url_prefix: str = "/data/local-files/?d=chips/images"):
    """
    Generate Label Studio import JSON from chips.
    """
    chips_path = Path(chips_dir)
    with open(chips_path / "chips_metadata.json") as f:
        meta = json.load(f)

    tasks = []
    for chip in meta["chips"]:
        task = {
            "data": {
                "image": f"{image_url_prefix}/{chip['id']}.png",
                "chip_id": chip["id"],
                "center_lat": chip["center_lat"],
                "center_lng": chip["center_lng"],
                "source_tile": chip["source_tile"],
                "bounds": chip.get("bounds"),
                "crs": chip.get("crs"),
                "transform": chip.get("transform"),
            },
        }

        label_file = chips_path / "labels" / f"{chip['id']}.txt"
        if label_file.exists():
            predictions = []
            with open(label_file) as lf:
                for line in lf:
                    parts = line.strip().split()
                    if len(parts) == 5:
                        cat_id, cx, cy, w, h = int(parts[0]), *[float(x) for x in parts[1:]]
                        predictions.append({
                            "type": "rectanglelabels",
                            "value": {
                                "x": (cx - w/2) * 100,
                                "y": (cy - h/2) * 100,
                                "width": w * 100,
                                "height": h * 100,
                                "rectanglelabels": [CATEGORIES[cat_id]["name"]],
                            },
                            "score": 0.8,
                        })
            if predictions:
                task["predictions"] = [{"result": predictions}]

        tasks.append(task)

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "tasks.json", "w") as f:
        json.dump(tasks, f, indent=2)

    print(f"Generated {len(tasks)} Label Studio tasks → {output_path / 'tasks.json'}")
    return tasks


# ============================================================================
# QGIS ANNOTATION SUPPORT
# ============================================================================

def generate_qgis_project(chips_dir: str, output_dir: str):
    """
    Generate a QGIS-compatible GeoJSON for annotation overlay.
    Annotators can use QGIS with the satellite basemap + this layer.
    """
    chips_path = Path(chips_dir)
    with open(chips_path / "chips_metadata.json") as f:
        meta = json.load(f)

    features = []
    for chip in meta["chips"]:
        bounds = chip.get("bounds")
        if bounds:
            west, south, east, north = bounds["west"], bounds["south"], bounds["east"], bounds["north"]
        else:
            half_deg = 0.025
            west = chip["center_lng"] - half_deg
            south = chip["center_lat"] - half_deg
            east = chip["center_lng"] + half_deg
            north = chip["center_lat"] + half_deg
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [west, south],
                    [east, south],
                    [east, north],
                    [west, north],
                    [west, south],
                ]],
            },
            "properties": {
                "chip_id": chip["id"],
                "source_tile": chip["source_tile"],
                "center_lat": chip["center_lat"],
                "center_lng": chip["center_lng"],
            },
        })

    site_features = []
    for site in KNOWN_SITES:
        site_features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [site["lng"], site["lat"]],
            },
            "properties": {
                "name": site["name"],
                "category": CATEGORIES[site["category"]]["name"],
                "source": site["source"],
            },
        })

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with open(output_path / "chip_grid.geojson", "w") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, indent=2)

    with open(output_path / "known_sites.geojson", "w") as f:
        json.dump({"type": "FeatureCollection", "features": site_features}, f, indent=2)

    qml_content = generate_qgis_style()
    with open(output_path / "site_style.qml", "w") as f:
        f.write(qml_content)

    print(f"QGIS files → {output_path}/")
    print(f"  chip_grid.geojson   — Grid overlay")
    print(f"  known_sites.geojson — Known heritage sites")
    print(f"  site_style.qml      — Category symbology")



def generate_qgis_style():
    """Generate QGIS QML style for category coloring."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<qgis>
  <renderer-v2 type="categorizedSymbol" attr="category">
    <categories>
      <category symbol="0" value="stone_settlement" label="Stone Settlement"/>
      <category symbol="1" value="terraced_field" label="Terraced Agriculture"/>
      <category symbol="2" value="falaj_channel" label="Falaj Channel"/>
      <category symbol="3" value="burial_cairn" label="Burial Cairn"/>
      <category symbol="4" value="watchtower" label="Watchtower"/>
      <category symbol="5" value="rock_art_site" label="Rock Art Site"/>
    </categories>
  </renderer-v2>
</qgis>"""


# ============================================================================
# ANNOTATION GUIDELINES DOCUMENT
# ============================================================================

def generate_annotation_guide(output_dir: str):
    """
    Generate an annotation guidelines document for human labelers.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    guide = """# HAJAR HERITAGE SURVEYOR — Annotation Guidelines
# ================================================

## Purpose
You are labeling satellite imagery to train an ML model that detects
ancient archaeological sites in the UAE Al Hajar Mountains.

## General Rules
1. Draw TIGHT bounding boxes around features — include the full extent
   but minimize empty space.
2. If multiple structures form a single settlement, draw ONE box around
   the cluster (not individual buildings).
3. Mark certainty level for every annotation:
   - CONFIDENT: Clear archaeological feature, unmistakable
   - PROBABLE: Likely archaeological, but could be natural formation
   - UNCERTAIN: Possible feature, needs ground verification
4. Add notes for anything unusual or noteworthy.
5. When in doubt, ANNOTATE IT — false positives can be filtered out,
   but missed sites are lost.
6. Chip footprints and bootstrap seeds are now transform-based. If a
   known-site seed looks offset, trust the imagery and adjust it rather
   than assuming the seed is exact.

## Category Guides

"""

    for cat_id, cat in CATEGORIES.items():
        guide += f"""### {cat_id}. {cat['label']}
{cat['description']}

**Visual Cues:**
"""
        for cue in cat["visual_cues"]:
            guide += f"  - {cue}\n"
        guide += f"\n**Typical Size:** {cat['typical_size_m']}\n\n"

    guide += """
## Common Pitfalls
- **Natural geology vs. human construction**: Geological layering can
  mimic terracing. Look for consistent spacing and perpendicular retaining walls.
- **Modern structures**: Exclude any modern buildings, roads, or infrastructure.
  Look for weathering, partial collapse, and integration with terrain.
- **Shadow interpretation**: Morning/evening imagery creates shadows that
  reveal wall heights. Use shadow direction consistently.
- **Wadi beds**: Natural wadi erosion patterns can resemble channels.
  Falaj systems are straighter and often have periodic shaft openings.

## Keyboard Shortcuts (Label Studio)
- 1: Stone Settlement
- 2: Terraced Agriculture
- 3: Falaj Channel
- 4: Burial Cairn
- 5: Watchtower
- 6: Rock Art Site
"""

    with open(output_path / "ANNOTATION_GUIDE.md", "w") as f:
        f.write(guide)

    print(f"Annotation guide → {output_path / 'ANNOTATION_GUIDE.md'}")


# ============================================================================
# EXPORT TO YOLO FORMAT
# ============================================================================

def _category_name_to_id() -> Dict[str, int]:
    return {meta["name"]: cat_id for cat_id, meta in CATEGORIES.items()}



def ingest_reviewed_results(chips_dir: str, reviews_path: str, output_labels_dir: Optional[str] = None,
                            survey_output: Optional[str] = None,
                            excluded_chips_output: Optional[str] = None):
    """Thin CLI wrapper. Logic lives in review_ingest.py for testability."""
    return _ingest_reviewed_results(
        chips_dir=chips_dir,
        reviews_path=reviews_path,
        output_labels_dir=output_labels_dir,
        survey_output=survey_output,
        excluded_chips_output=excluded_chips_output,
        category_name_to_id=_category_name_to_id(),
    )



def export_yolo_dataset(chips_dir: str, output_dir: str,
                        train_split: float = 0.8, val_split: float = 0.15,
                        extra_labels_dir: Optional[str] = None,
                        exclude_chips_file: Optional[str] = None):
    """
    Export annotated data in YOLOv8 format.

    If extra_labels_dir is provided, reviewed labels from that directory override
    baseline labels in chips/labels for matching chip IDs.

    If exclude_chips_file is provided, listed chip IDs are fully excluded from the
    exported dataset (useful for survey / holdout items that should not become negatives).
    """
    import random

    chips_path = Path(chips_dir)
    output_path = Path(output_dir)

    for split in ["train", "val", "test"]:
        (output_path / split / "images").mkdir(parents=True, exist_ok=True)
        (output_path / split / "labels").mkdir(parents=True, exist_ok=True)

    labels_dir = chips_path / "labels"
    images_dir = chips_path / "images"
    extra_dir = Path(extra_labels_dir) if extra_labels_dir else None
    excluded_chip_ids = set()
    if exclude_chips_file:
        with open(exclude_chips_file) as f:
            loaded = json.load(f)
        excluded_chip_ids = set(loaded if isinstance(loaded, list) else [])

    label_map: Dict[str, Optional[Path]] = {}
    if labels_dir.exists():
        for label_file in labels_dir.glob("*.txt"):
            label_map[label_file.stem] = label_file

    if extra_dir and extra_dir.exists():
        for label_file in extra_dir.glob("*.txt"):
            label_map[label_file.stem] = label_file

    annotated = []
    for chip_id, label_path in label_map.items():
        if chip_id in excluded_chip_ids:
            continue
        image_file = images_dir / f"{chip_id}.png"
        if image_file.exists():
            annotated.append((image_file, label_path))

    all_images = set(p.stem for p in images_dir.glob("*.png"))
    usable_images = all_images - excluded_chip_ids
    labeled_images = set(chip_id for chip_id in label_map.keys() if chip_id not in excluded_chip_ids)
    negatives = usable_images - labeled_images

    neg_sample = random.sample(list(negatives), min(len(negatives), max(len(annotated) * 2, 1))) if negatives else []
    for chip_id in neg_sample:
        annotated.append((images_dir / f"{chip_id}.png", None))

    random.shuffle(annotated)

    n = len(annotated)
    n_train = int(n * train_split)
    n_val = int(n * val_split)

    splits = {
        "train": annotated[:n_train],
        "val": annotated[n_train:n_train + n_val],
        "test": annotated[n_train + n_val:],
    }

    import shutil
    for split_name, items in splits.items():
        for img_path, label_path in items:
            shutil.copy2(img_path, output_path / split_name / "images" / img_path.name)
            if label_path:
                shutil.copy2(label_path, output_path / split_name / "labels" / label_path.name)
            else:
                (output_path / split_name / "labels" / f"{img_path.stem}.txt").touch()

        print(f"  {split_name}: {len(items)} images ({sum(1 for _, l in items if l)} annotated)")

    yaml_content = f"""# Hajar Heritage Surveyor — YOLOv8 Dataset
# Auto-generated by 02_annotation_workflow.py

path: {output_path.absolute()}
train: train/images
val: val/images
test: test/images

nc: {len(CATEGORIES)}
names:
"""
    for cat_id in sorted(CATEGORIES.keys()):
        yaml_content += f"  {cat_id}: {CATEGORIES[cat_id]['name']}\n"

    with open(output_path / "dataset.yaml", "w") as f:
        f.write(yaml_content)

    print(f"\nYOLO dataset → {output_path}/")
    if extra_dir:
        print(f"Merged reviewed labels from → {extra_dir}")
    if exclude_chips_file:
        print(f"Excluded chip IDs from → {exclude_chips_file}")
    print(f"Dataset config → {output_path / 'dataset.yaml'}")
    return output_path / "dataset.yaml"


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="Hajar Heritage Surveyor — Annotation Workflow")
    subparsers = parser.add_subparsers(dest="command")

    p_slice = subparsers.add_parser("slice", help="Slice tiles into training chips")
    p_slice.add_argument("--tiles", required=True, help="Tiles directory")
    p_slice.add_argument("--output", required=True, help="Output directory")
    p_slice.add_argument("--chip-size", type=int, default=512)
    p_slice.add_argument("--overlap", type=int, default=64)
    p_slice.add_argument("--min-valid", type=float, default=0.8, dest="min_valid",
                         help="Minimum fraction of non-nodata pixels per chip")

    p_boot = subparsers.add_parser("bootstrap", help="Bootstrap labels from known sites")
    p_boot.add_argument("--chips", required=True, help="Chips directory")
    p_boot.add_argument("--sites", default=None, help="GeoJSON of known sites (optional)")

    p_ls = subparsers.add_parser("labelstudio", help="Generate Label Studio project")
    p_ls.add_argument("--chips", required=True, help="Chips directory")
    p_ls.add_argument("--output", required=True, help="Output directory")

    p_qgis = subparsers.add_parser("qgis", help="Generate QGIS project files")
    p_qgis.add_argument("--chips", required=True, help="Chips directory")
    p_qgis.add_argument("--output", required=True, help="Output directory")

    p_export = subparsers.add_parser("export-yolo", help="Export YOLO dataset")
    p_export.add_argument("--chips", required=True, help="Chips directory")
    p_export.add_argument("--output", required=True, help="Output directory")
    p_export.add_argument("--extra-labels", default=None, help="Optional reviewed-labels directory to merge/override")
    p_export.add_argument("--exclude-chips-file", default=None, help="Optional JSON list of chip IDs to exclude from dataset export")

    p_ingest = subparsers.add_parser("ingest-reviews", help="Convert reviewed detections into YOLO labels")
    p_ingest.add_argument("--chips", required=True, help="Chips directory")
    p_ingest.add_argument("--reviews", required=True, help="Reviewed results JSON file")
    p_ingest.add_argument("--output-labels", default=None, help="Output directory for reviewed YOLO label files")
    p_ingest.add_argument("--survey-output", default=None, help="Optional path for survey queue JSON")
    p_ingest.add_argument("--excluded-chips-output", default=None, help="Optional path for excluded chip ID JSON")

    p_guide = subparsers.add_parser("guide", help="Generate annotation guidelines")
    p_guide.add_argument("--output", required=True, help="Output directory")

    args = parser.parse_args()

    if args.command == "slice":
        slice_tiles_to_chips(args.tiles, args.output, args.chip_size, args.overlap, args.min_valid)
    elif args.command == "bootstrap":
        bootstrap_labels(args.chips, sites=_load_site_list(args.sites))
    elif args.command == "labelstudio":
        generate_labelstudio_config(args.output)
        generate_labelstudio_tasks(args.chips, args.output)
    elif args.command == "qgis":
        generate_qgis_project(args.chips, args.output)
    elif args.command == "export-yolo":
        export_yolo_dataset(args.chips, args.output, extra_labels_dir=args.extra_labels, exclude_chips_file=args.exclude_chips_file)
    elif args.command == "ingest-reviews":
        ingest_reviewed_results(args.chips, args.reviews, args.output_labels, args.survey_output, args.excluded_chips_output)
    elif args.command == "guide":
        generate_annotation_guide(args.output)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
