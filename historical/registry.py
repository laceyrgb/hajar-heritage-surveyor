"""Source registry for declassified historical frames.

One row per acquired frame, tracking provenance and georef lifecycle so a
run is auditable and re-runnable.
"""

import json
from pathlib import Path

EMPTY = {"source": "corona", "frames": []}


def scene_to_registry_row(scene, dataset, downloaded=False):
    """Map an EarthExplorer scene-search result to a registry row."""
    display_id = scene.get("displayId") or ""
    return {
        "frame_id": scene.get("entityId"),
        "display_id": scene.get("displayId"),
        "dataset": dataset,
        "mission": display_id[:4] or None,
        "acquisition_date": (scene.get("temporalCoverage") or {}).get("startDate"),
        "download_date": None,
        "downloaded": downloaded,
        "license": "public domain (USGS declassified)",
        "rpc": None,             # filled by corona_georef: True/False
        "georef_status": "pending",  # pending | georeferenced | needs_manual_gcp
    }


def load_registry(path):
    p = Path(path)
    if p.exists():
        return json.loads(p.read_text())
    return dict(EMPTY, frames=[])


def append_frame(registry, row):
    registry.setdefault("frames", [])
    existing = {f.get("frame_id") for f in registry["frames"]}
    if row.get("frame_id") not in existing:
        registry["frames"].append(row)
    return registry


def update_frame_status(registry, frame_id, rpc, georef_status):
    """Record a georef result against the registry.

    Matches the row whose `frame_id` OR `display_id` equals `frame_id` (the
    on-disk frame name may be the display id rather than the cataloged entity
    id). If no row matches, inserts a minimal georef-only row so the georef
    lifecycle is always auditable, even for frames added manually to raw/.
    """
    registry.setdefault("frames", [])
    for row in registry["frames"]:
        if frame_id in (row.get("frame_id"), row.get("display_id")):
            row["rpc"] = rpc
            row["georef_status"] = georef_status
            return registry
    registry["frames"].append({
        "frame_id": frame_id,
        "display_id": None,
        "dataset": None,
        "mission": frame_id[:4] if frame_id else None,
        "acquisition_date": None,
        "download_date": None,
        "downloaded": True,
        "license": "public domain (USGS declassified)",
        "rpc": rpc,
        "georef_status": georef_status,
    })
    return registry


def save_registry(registry, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(registry, indent=2))
