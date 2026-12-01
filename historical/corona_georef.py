"""Georeference declassified CORONA frames to UTM 40N (EPSG:32640).

Priority per frame:
  1. RPC sensor model (preferred for raw NITF) -> WarpedVRT RPC transform.
  2. An existing real CRS + non-identity transform -> reproject to target CRS.
  3. Neither -> flag "needs_manual_gcp" and skip (RPC-only is v1 scope;
     GCP-tight georef is a later sub-project).

RPC orthorectification accuracy (~15-25 m, no DEM) is the source of the
"loose" tier and is validated manually against ground-truth sites, not here.
"""

import argparse
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, calculate_default_transform, reproject

from historical import registry as reg

RAW_DIR = Path("data/historical/corona/raw")
GEOTIFF_DIR = Path("data/historical/corona/geotiff")
FRAME_GLOBS = ("*.tif", "*.tiff", "*.ntf", "*.nitf", "*.NTF", "*.NITF")
REGISTRY_NAME = "source_registry.json"


def _has_real_georef(src):
    """True if the source carries a usable CRS + non-identity transform."""
    return src.crs is not None and src.transform != Affine.identity()


def _write_tagged(data, profile, out_path, frame_id, mission):
    """Write `data` to a GeoTIFF at out_path, tagging era/source/mission/frame_id."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(data)
        dst.update_tags(era="historical", source="corona",
                        mission=mission or "", frame_id=frame_id or "")


def georeference_frame(src_path, out_dir, frame_id, mission, target_crs="EPSG:32640"):
    """Georeference a single frame. Returns a registry-style result dict."""
    out_dir = Path(out_dir)
    out_path = out_dir / f"{frame_id}.tif"
    with rasterio.open(src_path) as src:
        rpcs = src.rpcs  # always present on a rasterio dataset; None when no RPC metadata

        if rpcs:
            with WarpedVRT(src, rpcs=rpcs, crs=target_crs,
                           resampling=Resampling.bilinear) as vrt:
                profile = vrt.profile.copy()
                profile.update(driver="GTiff")
                _write_tagged(vrt.read(), profile, out_path, frame_id, mission)
            return {"frame_id": frame_id, "output": out_path.name,
                    "rpc": True, "georef_status": "georeferenced"}

        if _has_real_georef(src):
            transform, width, height = calculate_default_transform(
                src.crs, target_crs, src.width, src.height, *src.bounds)
            profile = src.profile.copy()
            profile.update(driver="GTiff", crs=target_crs, transform=transform,
                           width=width, height=height)
            out_data = np.zeros((src.count, height, width), dtype=src.dtypes[0])
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=out_data[i - 1],
                    src_transform=src.transform, src_crs=src.crs,
                    dst_transform=transform, dst_crs=target_crs,
                    resampling=Resampling.bilinear)
            if out_data.max() == 0:
                import warnings
                warnings.warn(
                    f"Frame {frame_id}: reprojected output is all zeros "
                    "(possible empty/corrupt source or no projection coverage).")
            _write_tagged(out_data, profile, out_path, frame_id, mission)
            return {"frame_id": frame_id, "output": out_path.name,
                    "rpc": False, "georef_status": "georeferenced"}

    return {"frame_id": frame_id, "output": None,
            "rpc": False, "georef_status": "needs_manual_gcp"}


def _frames_in(raw_dir):
    raw_dir = Path(raw_dir)
    frames = []
    for pat in FRAME_GLOBS:
        frames.extend(raw_dir.glob(pat))
    return sorted(set(frames))


def main():
    ap = argparse.ArgumentParser(description="Georeference CORONA frames to UTM 40N")
    ap.add_argument("--raw", default=str(RAW_DIR), help="Directory of raw frames")
    ap.add_argument("--out", default=str(GEOTIFF_DIR), help="Output GeoTIFF directory")
    ap.add_argument("--target-crs", default="EPSG:32640")
    args = ap.parse_args()

    frames = _frames_in(args.raw)
    if not frames:
        raise SystemExit(
            f"No frames found in {args.raw}. Acquire first (historical/corona_acquire.py) "
            "and extract product archives. See OPENCLAW_RUNBOOK.md.")
    # The registry lives alongside raw/ (written by corona_acquire); load it so
    # each georef result is persisted into the frame's lifecycle, auditable + re-runnable.
    registry_path = Path(args.raw).parent / REGISTRY_NAME
    registry = reg.load_registry(registry_path)

    done = skipped = 0
    for f in frames:
        frame_id = f.stem
        res = georeference_frame(f, args.out, frame_id=frame_id, mission=frame_id[:4],
                                 target_crs=args.target_crs)
        reg.update_frame_status(registry, frame_id, res["rpc"], res["georef_status"])
        if res["georef_status"] == "georeferenced":
            done += 1
            print(f"  georeferenced {f.name} -> {res['output']} (rpc={res['rpc']})")
        else:
            skipped += 1
            print(f"  SKIP {f.name}: no RPC and no usable CRS/transform (needs manual GCP)")

    reg.save_registry(registry, registry_path)
    print(f"\n{done} georeferenced, {skipped} skipped -> {args.out}")
    print(f"registry updated -> {registry_path}")


if __name__ == "__main__":
    main()
