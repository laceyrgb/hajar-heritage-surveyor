"""
Georeferencing helpers shared by the inference pipeline and the validator.

Lives outside the digit-prefixed pipeline scripts so it can be imported
(Python module names cannot start with a digit, so `04_inference_pipeline`
is invokable as a script but not importable).

Coordinate accuracy:
- With a per-chip GeoTIFF affine transform: <5 m positional error
- Fallback to chip-center math + fixed m/deg: ~20-50 m at UAE latitudes
The pipeline always prefers transform-based math when metadata is present
and falls back gracefully with a `georef_source` field on the Detection.
"""

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple


def deserialize_transform(values):
    """Reconstruct an affine.Affine from a 6-element list (a,b,c,d,e,f)."""
    if not values or len(values) != 6:
        return None
    try:
        from affine import Affine
    except ImportError:
        from rasterio.transform import Affine
    return Affine(*values)


def meters_per_degree(latitude: float) -> Tuple[float, float]:
    """Latitude-aware meters per degree of (lat, lng).

    WGS84 series expansion (good to ~1 cm). Constants from Snyder 1987.
    Returns (m_per_deg_lat, m_per_deg_lng).
    """
    lat_rad = math.radians(latitude)
    m_per_deg_lat = (
        111132.92
        - 559.82 * math.cos(2 * lat_rad)
        + 1.175 * math.cos(4 * lat_rad)
        - 0.0023 * math.cos(6 * lat_rad)
    )
    m_per_deg_lng = (
        111412.84 * math.cos(lat_rad)
        - 93.5 * math.cos(3 * lat_rad)
        + 0.118 * math.cos(5 * lat_rad)
    )
    return m_per_deg_lat, max(m_per_deg_lng, 1e-6)


def pixel_size_meters(transform, crs, latitude: float) -> Tuple[float, float]:
    """Pixel size in meters from an affine transform.

    Projected CRS → use transform scale directly.
    Geographic CRS → multiply degree-scale by latitude-aware m/deg.
    """
    pixel_x = abs(float(transform.a))
    pixel_y = abs(float(transform.e))
    if crs and getattr(crs, "is_projected", False):
        return pixel_x, pixel_y
    m_per_deg_lat, m_per_deg_lng = meters_per_degree(latitude)
    return pixel_x * m_per_deg_lng, pixel_y * m_per_deg_lat


def load_chip_georef(chip_id: str, meta: Dict, image_path: Path) -> Dict:
    """Resolve georef for a chip in priority order:

      1. metadata `transform` (preferred — set by 02_annotation_workflow.py)
      2. accompanying GeoTIFF (read transform via rasterio)
      3. metadata `center_lat` / `center_lng` only (approximate fallback)

    The returned dict's `source` field records which path was taken.
    """
    georef = {
        "center_lat": meta.get("center_lat", 0),
        "center_lng": meta.get("center_lng", 0),
        "bounds": meta.get("bounds"),
        "transform": deserialize_transform(meta.get("transform")),
        "crs": None,
        "chip_size_px": meta.get("chip_size_px", 512),
        "source": "metadata-approximate",
    }

    if meta.get("crs"):
        try:
            import rasterio
            georef["crs"] = rasterio.crs.CRS.from_string(meta["crs"])
        except Exception:
            georef["crs"] = None

    if georef["transform"] is not None and georef["bounds"]:
        georef["source"] = "metadata-transform"
        return georef

    tif_path = image_path.with_suffix(".tif") if image_path.suffix.lower() != ".tif" else image_path
    if tif_path.exists():
        try:
            import rasterio
            with rasterio.open(tif_path) as src:
                bounds = src.bounds
                georef.update({
                    "transform": src.transform,
                    "crs": src.crs,
                    "bounds": {
                        "west": float(bounds.left),
                        "south": float(bounds.bottom),
                        "east": float(bounds.right),
                        "north": float(bounds.top),
                    },
                    "chip_size_px": src.width,
                    "center_lng": float((bounds.left + bounds.right) / 2),
                    "center_lat": float((bounds.bottom + bounds.top) / 2),
                    "source": "chip-geotiff",
                })
        except Exception:
            pass

    return georef


def pixel_bbox_to_geo(
    box_xyxy: List[float], georef: Dict
) -> Tuple[float, float, List[List[float]], float]:
    """Map a pixel-space bbox to (center_lat, center_lng, polygon, area_sq_m).

    Transform path → projected/geographic-aware, <5 m typical error.
    Fallback path → chip-center linearization, ~20-50 m error at UAE lats.
    Polygon is returned in [lng, lat] order (GeoJSON convention) closed.
    """
    x1, y1, x2, y2 = box_xyxy
    transform = georef.get("transform")
    crs = georef.get("crs")

    if transform is None:
        chip_size = georef.get("chip_size_px", 512)
        center_lat = georef.get("center_lat", 0)
        center_lng = georef.get("center_lng", 0)
        resolution = 10
        chip_extent_lat = (chip_size * resolution) / 111000
        chip_extent_lng = (chip_size * resolution) / 101000
        det_cx = (x1 + x2) / 2 / chip_size
        det_cy = (y1 + y2) / 2 / chip_size
        det_lat = center_lat + (0.5 - det_cy) * chip_extent_lat
        det_lng = center_lng + (det_cx - 0.5) * chip_extent_lng
        width_m = (x2 - x1) * resolution
        height_m = (y2 - y1) * resolution
        bbox_lnglat = [
            [center_lng + (x1 / chip_size - 0.5) * chip_extent_lng, center_lat + (0.5 - y2 / chip_size) * chip_extent_lat],
            [center_lng + (x2 / chip_size - 0.5) * chip_extent_lng, center_lat + (0.5 - y2 / chip_size) * chip_extent_lat],
            [center_lng + (x2 / chip_size - 0.5) * chip_extent_lng, center_lat + (0.5 - y1 / chip_size) * chip_extent_lat],
            [center_lng + (x1 / chip_size - 0.5) * chip_extent_lng, center_lat + (0.5 - y1 / chip_size) * chip_extent_lat],
            [center_lng + (x1 / chip_size - 0.5) * chip_extent_lng, center_lat + (0.5 - y2 / chip_size) * chip_extent_lat],
        ]
        return det_lat, det_lng, bbox_lnglat, width_m * height_m

    def map_xy(px, py):
        return transform * (px, py)

    center_x, center_y = map_xy((x1 + x2) / 2, (y1 + y2) / 2)
    corners = [
        map_xy(x1, y2),
        map_xy(x2, y2),
        map_xy(x2, y1),
        map_xy(x1, y1),
        map_xy(x1, y2),
    ]

    det_lng = float(center_x)
    det_lat = float(center_y)
    bbox_lnglat = [[float(lng), float(lat)] for lng, lat in corners]

    pixel_size_x_m, pixel_size_y_m = pixel_size_meters(transform, crs, det_lat)
    area_sq_m = abs((x2 - x1) * pixel_size_x_m * (y2 - y1) * pixel_size_y_m)
    return det_lat, det_lng, bbox_lnglat, area_sq_m


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 points in meters."""
    R = 6_371_000
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))
