# CORONA Historical-Imagery Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn declassified CORONA NITF frames into transform-carrying 512px chips that the existing inference pipeline and review dashboard consume with zero changes, over a RAK/Musandam proving ground.

**Architecture:** A new importable `historical/` package (parallel to the digit-prefixed GEE Stage 1) handles acquire → georeference → registry. Chipping reuses the existing `02_annotation_workflow.py slice` after three surgical compatibility fixes (single-band PNG, configurable `--min-valid`, GeoTIFF-tag passthrough). A CORONA-specific guard rejects any chip lacking a transform so it can never hit `georef.py`'s `resolution=10` Sentinel fallback. All logic is unit-tested against synthetic single-band GeoTIFF fixtures with no network/GPU; real-NITF acquisition + RPC accuracy is a documented operator/manual gate.

**Tech Stack:** Python 3, rasterio 1.5.0 (`rasterio.rpc`, `rasterio.warp`, `WarpedVRT`), affine, numpy, Pillow, pytest, USGS EarthExplorer M2M API.

---

## Deviations from the spec (read first)

- **Georef uses rasterio, not `osgeo.gdal.Warp`.** The spec's Step 2 calls `gdal.Warp(dst, src, rpc=True, ...)`. Verified on 2026-05-29: `osgeo` and the `gdalwarp`/`gdal_translate` CLIs are **not installed**, but `rasterio` 1.5.0 (which bundles GDAL) **is**, including `rasterio.rpc.RPC` and `rasterio.warp`. We therefore georeference via `rasterio.vrt.WarpedVRT(src, rpcs=..., crs="EPSG:32640")`, which drives the same underlying GDAL RPC transformer. Same result, installed deps, consistent with the rest of the pipeline (already 100% rasterio).
- **The slicer is fixed, not replaced.** The spec offers a fallback `historical/corona_chip.py` "only if the compatibility check fails." The check (Task 4) finds exactly one real gap — single-band input produces no PNG — which is a 6-line fix to the existing slicer. Per YAGNI we fix the slicer and do **not** build the standalone chipper.
- **RPC math is not unit-tested.** GDAL owns the RPC orthorectification; we cannot synthesize valid RPC coefficients offline. Tests cover everything we own (control flow, tagging, skip-on-missing-georef, reprojection branch, tag passthrough, transform rejection). RPC absolute accuracy (p95 ≤ 25 m) is validated manually per the spec's "done gate" check 1 when real frames are in hand.

---

## File Structure

- `config.yaml` — **Modify.** Add `aoi.proving_ground` and `historical:` blocks.
- `historical/__init__.py` — **Create.** Marks the importable package.
- `historical/registry.py` — **Create.** Source-registry load/append/save + `scene_to_registry_row` (pure, testable).
- `historical/corona_acquire.py` — **Create.** EarthExplorer M2M search/download over the proving ground; writes the source registry. Pure `build_registry_from_results` separated from network I/O. Thin CLI. Supersedes `scripts/ingest_corona.py`.
- `historical/corona_georef.py` — **Create.** rasterio RPC/reproject each frame → UTM 40N GeoTIFF in `data/historical/corona/geotiff/`, tagged `era`/`source`/`mission`/`frame_id`; flags + skips frames with no georef info. Thin CLI.
- `historical/chip_guard.py` — **Create.** `find_chips_without_transform` / `assert_all_chips_have_transform` — the CORONA transform-rejection gate.
- `02_annotation_workflow.py` — **Modify.** (1) single-band grayscale PNG; (2) `--min-valid` CLI flag wired to `slice_tiles_to_chips`; (3) pass through `era`/`source`/`mission`/`frame_id` GeoTIFF tags into each chip's metadata.
- `tests/conftest.py` — **Modify.** Add a `make_geotiff` fixture factory (synthetic single/multi-band GeoTIFFs).
- `tests/test_historical_corona.py` — **Create.** All offline unit tests for the above.
- `scripts/ingest_corona.py` — **Delete** at the end (logic moved to `historical/corona_acquire.py`).
- `OPENCLAW_RUNBOOK.md` — **Modify.** Add the CORONA operator runbook (credentials, extract, georef, slice, manual accuracy gate).
- `ROADMAP.md` — **Modify.** Mark the foundation built; record the manual accuracy gate as the remaining empirical step.

---

## Task 1: Config additions

**Files:**
- Modify: `config.yaml` (after the `aoi:` block and as a new top-level `historical:` block)
- Test: `tests/test_historical_corona.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_historical_corona.py` with:

```python
from pathlib import Path
import yaml

REPO = Path(__file__).resolve().parents[1]


def test_config_has_proving_ground_and_historical():
    cfg = yaml.safe_load((REPO / "config.yaml").read_text())
    pg = cfg["aoi"]["proving_ground"]
    assert pg["west"] == 56.0
    assert pg["east"] == 56.3
    assert pg["south"] == 25.1
    assert pg["north"] == 25.7
    hist = cfg["historical"]
    assert hist["source"] == "corona"
    assert hist["target_crs"] == "EPSG:32640"
    assert hist["accuracy_target_m"] == 25
    assert hist["require_rpc"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_historical_corona.py::test_config_has_proving_ground_and_historical -v`
Expected: FAIL with `KeyError: 'proving_ground'`.

- [ ] **Step 3: Edit `config.yaml`**

Inside the existing `aoi:` block, directly after the `primary:` mapping (before `expansion_zones:`), add:

```yaml
  proving_ground:
    name: "RAK/Musandam foothills"
    # Extent of the 26 RAK-emirate sites in uae_archaeological_sites_v2.json,
    # plus ~3km (~0.03 deg) buffer. Extends north of aoi.primary (north=25.6).
    west: 56.0
    east: 56.3
    south: 25.1
    north: 25.7
```

At the end of `config.yaml`, add a new top-level block:

```yaml
# --- Historical imagery (CORONA foundation, sub-project 0) ---
historical:
  source: "corona"
  mission_filter: null          # null = all CORONA missions over AOI
  target_crs: "EPSG:32640"      # UTM 40N — pixel sizes in meters
  accuracy_target_m: 25         # loose, discovery-first
  require_rpc: true             # frames without georef info are flagged + skipped in v1
  min_valid_pct: 0.5            # CORONA nodata borders need a looser gate than Sentinel
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_historical_corona.py::test_config_has_proving_ground_and_historical -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add config.yaml tests/test_historical_corona.py
git commit -m "Add CORONA proving-ground + historical config blocks"
```

---

## Task 2: Synthetic GeoTIFF fixture

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Read the current conftest**

Run: `cat tests/conftest.py`
(It is 197 bytes — confirm what is already exported before appending.)

- [ ] **Step 2: Append a fixture factory to `tests/conftest.py`**

```python
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin


@pytest.fixture
def make_geotiff(tmp_path):
    """Write a small synthetic GeoTIFF and return its path.

    Defaults mimic a CORONA frame: single-band uint8, ~2 m GSD, UTM 40N,
    nodata=0, large enough to yield at least one 512px chip.
    """
    def _make(name="frame.tif", bands=1, size=1100, res=2.0,
              crs="EPSG:32640", origin=(400000.0, 2790000.0),
              tags=None, nodata=0):
        path = tmp_path / name
        transform = from_origin(origin[0], origin[1], res, res)
        rng = np.random.default_rng(0)
        data = rng.integers(1, 255, size=(bands, size, size)).astype("uint8")
        profile = dict(driver="GTiff", height=size, width=size, count=bands,
                       dtype="uint8", crs=crs, transform=transform, nodata=nodata)
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(data)
            if tags:
                dst.update_tags(**tags)
        return path
    return _make
```

- [ ] **Step 3: Verify the fixture imports cleanly**

Run: `python -m pytest tests/ -q`
Expected: existing 42 review-ingest tests + the Task-1 config test still PASS; no collection errors.

- [ ] **Step 4: Commit**

```bash
git add tests/conftest.py
git commit -m "Add synthetic GeoTIFF fixture factory for historical tests"
```

---

## Task 3: Source registry helpers

**Files:**
- Create: `historical/__init__.py`
- Create: `historical/registry.py`
- Test: `tests/test_historical_corona.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_historical_corona.py`:

```python
from historical import registry as reg


def test_scene_to_registry_row_maps_fields():
    scene = {
        "entityId": "DS1234",
        "displayId": "DS1102-1009DF076",
        "temporalCoverage": {"startDate": "1968-03-21"},
    }
    row = reg.scene_to_registry_row(scene, dataset="corona2")
    assert row["frame_id"] == "DS1234"
    assert row["display_id"] == "DS1102-1009DF076"
    assert row["dataset"] == "corona2"
    assert row["mission"] == "DS11"
    assert row["acquisition_date"] == "1968-03-21"
    assert row["downloaded"] is False
    assert row["georef_status"] == "pending"
    assert "public domain" in row["license"].lower()


def test_append_frame_dedupes_by_frame_id():
    registry = {"source": "corona", "frames": []}
    row = reg.scene_to_registry_row({"entityId": "A", "displayId": "DS11A"}, "corona2")
    reg.append_frame(registry, row)
    reg.append_frame(registry, row)  # same frame_id again
    assert len(registry["frames"]) == 1


def test_registry_round_trip(tmp_path):
    path = tmp_path / "sub" / "source_registry.json"
    registry = {"source": "corona", "frames": []}
    reg.append_frame(registry, reg.scene_to_registry_row(
        {"entityId": "A", "displayId": "DS11A"}, "corona2"))
    reg.save_registry(registry, path)
    loaded = reg.load_registry(path)
    assert loaded["frames"][0]["frame_id"] == "A"
    # load of a missing file returns an empty registry, not an error
    assert reg.load_registry(tmp_path / "nope.json") == {"source": "corona", "frames": []}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_historical_corona.py -k registry -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'historical'`.

- [ ] **Step 3: Create the package**

Create `historical/__init__.py` (empty file):

```python
"""Historical-imagery foundation (CORONA sub-project 0).

Importable modules with thin CLI wrappers, parallel to the digit-prefixed
GEE Stage 1 scripts (which cannot be imported because module names cannot
start with a digit).
"""
```

Create `historical/registry.py`:

```python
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


def save_registry(registry, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(registry, indent=2))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_historical_corona.py -k registry -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add historical/__init__.py historical/registry.py tests/test_historical_corona.py
git commit -m "Add historical package + source registry helpers"
```

---

## Task 4: Slicer compatibility fixes (single-band PNG, --min-valid, tag passthrough)

**Files:**
- Modify: `02_annotation_workflow.py` (slice function ~lines 296-336, CLI ~line 844-848, dispatch ~line 881)
- Test: `tests/test_historical_corona.py`

This is the spec's "explicit compatibility check." The check finds: single-band input writes a GeoTIFF chip but **no PNG** (`if data.shape[0] >= 3:`), and `slice` has no CLI `--min-valid` (it always uses the hardcoded 0.8 default, too strict for CORONA nodata borders). We fix both and add GeoTIFF-tag passthrough so CORONA chips carry `era`/`source`/`mission`/`frame_id`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_historical_corona.py`:

```python
import importlib.util
import json

import numpy as np
from PIL import Image


def _load_annotation_module():
    spec = importlib.util.spec_from_file_location(
        "annotation_workflow", REPO / "02_annotation_workflow.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_slice_single_band_writes_png_and_propagates_tags(make_geotiff, tmp_path):
    tiles = tmp_path / "tiles"
    tiles.mkdir()
    make_geotiff(name="../tiles/c.tif", bands=1, size=1100,
                 tags={"era": "historical", "source": "corona",
                       "mission": "DS11", "frame_id": "DS1234"})
    out = tmp_path / "chips"
    mod = _load_annotation_module()
    mod.slice_tiles_to_chips(str(tiles), str(out), chip_size=512,
                             overlap=64, min_valid_pct=0.5)

    meta = json.loads((out / "chips_metadata.json").read_text())
    assert meta["total_chips"] >= 1
    chip = meta["chips"][0]
    # single-band PNG now exists and is mode "L"
    png = out / chip["source_chip_png"]
    assert png.exists()
    assert Image.open(png).mode == "L"
    # transform + crs present (required by georef.py), tags propagated
    assert len(chip["transform"]) == 6
    assert chip["crs"] == "EPSG:32640"
    assert chip["era"] == "historical"
    assert chip["source"] == "corona"
    assert chip["mission"] == "DS11"
    assert chip["frame_id"] == "DS1234"
```

Note: `make_geotiff` writes under `tmp_path`; the `name="../tiles/c.tif"` places it in the sibling `tiles/` dir. If the fixture rejects `..`, instead write to the default location and copy into `tiles/` in the test — but the relative name works because `tmp_path / "../tiles/c.tif"` resolves within the same pytest tmp tree.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_historical_corona.py -k single_band -v`
Expected: FAIL — `png.exists()` is False (single-band path writes no PNG).

- [ ] **Step 3: Fix the PNG branch in `02_annotation_workflow.py`**

Replace the existing PNG block (currently):

```python
                    # Also save as PNG for annotation tools
                    from PIL import Image
                    if data.shape[0] >= 3:
                        rgb = data[:3].transpose(1, 2, 0)
                        rgb_norm = np.clip(rgb / max(np.percentile(rgb, 98), 1) * 255, 0, 255).astype(np.uint8)
                        Image.fromarray(rgb_norm).save(images_dir / f"{chip_id}.png")
```

with:

```python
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
```

- [ ] **Step 4: Add GeoTIFF-tag passthrough**

Just after `crs = src.crs` inside the `with rasterio.open(tif_path) as src:` block (around line 264), add:

```python
            src_tags = src.tags()
            era_tags = {k: src_tags[k] for k in ("era", "source", "mission", "frame_id") if k in src_tags}
```

Then immediately after the `chip_metadata.append({...})` call (after the closing `})` near line 336), add:

```python
                    if era_tags:
                        chip_metadata[-1].update(era_tags)
```

- [ ] **Step 5: Add the `--min-valid` CLI flag and wire it**

In `main()`, in the `p_slice` block (around line 844-848), add after the `--overlap` line:

```python
    p_slice.add_argument("--min-valid", type=float, default=0.8, dest="min_valid",
                         help="Minimum fraction of non-nodata pixels per chip")
```

Change the dispatch (around line 881) from:

```python
        slice_tiles_to_chips(args.tiles, args.output, args.chip_size, args.overlap)
```

to:

```python
        slice_tiles_to_chips(args.tiles, args.output, args.chip_size, args.overlap, args.min_valid)
```

- [ ] **Step 6: Run test to verify it passes**

Run: `python -m pytest tests/test_historical_corona.py -k single_band -v`
Expected: PASS.

- [ ] **Step 7: Regression — multi-band slicing still works**

Append this test and run the whole historical file:

```python
def test_slice_multiband_still_writes_rgb_png(make_geotiff, tmp_path):
    tiles = tmp_path / "tiles"
    tiles.mkdir()
    make_geotiff(name="../tiles/m.tif", bands=4, size=1100)
    out = tmp_path / "chips"
    mod = _load_annotation_module()
    mod.slice_tiles_to_chips(str(tiles), str(out), chip_size=512,
                             overlap=64, min_valid_pct=0.5)
    meta = json.loads((out / "chips_metadata.json").read_text())
    chip = meta["chips"][0]
    assert Image.open(out / chip["source_chip_png"]).mode == "RGB"
    assert "era" not in chip  # no tags on a plain Sentinel-style tile
```

Run: `python -m pytest tests/test_historical_corona.py -v`
Expected: all PASS.

- [ ] **Step 8: Commit**

```bash
git add 02_annotation_workflow.py tests/test_historical_corona.py
git commit -m "Slicer: single-band PNG, --min-valid CLI, GeoTIFF-tag passthrough"
```

---

## Task 5: CORONA georeferencing (rasterio RPC / reproject → UTM 40N)

**Files:**
- Create: `historical/corona_georef.py`
- Test: `tests/test_historical_corona.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_historical_corona.py`:

```python
import rasterio
from historical import corona_georef


def test_georef_reprojects_and_tags(make_geotiff, tmp_path):
    # Source already carries a CRS + transform (UTM 39N) but no RPC.
    src = make_geotiff(name="src.tif", bands=1, size=600, crs="EPSG:32639",
                       origin=(500000.0, 2790000.0))
    out_dir = tmp_path / "geotiff"
    result = corona_georef.georeference_frame(
        src, out_dir, frame_id="DS1234", mission="DS11", target_crs="EPSG:32640")
    assert result["georef_status"] == "georeferenced"
    out = out_dir / result["output"]
    assert out.exists()
    with rasterio.open(out) as ds:
        assert ds.crs.to_epsg() == 32640
        tags = ds.tags()
        assert tags["source"] == "corona"
        assert tags["era"] == "historical"
        assert tags["frame_id"] == "DS1234"
        assert tags["mission"] == "DS11"


def test_georef_skips_frame_without_georef_info(tmp_path):
    # A frame with neither RPC nor a real CRS/transform must be flagged + skipped.
    import numpy as np
    from rasterio.transform import Affine
    bad = tmp_path / "bad.tif"
    with rasterio.open(bad, "w", driver="GTiff", height=64, width=64, count=1,
                       dtype="uint8", crs=None, transform=Affine.identity()) as dst:
        dst.write(np.zeros((1, 64, 64), dtype="uint8"))
    out_dir = tmp_path / "geotiff"
    result = corona_georef.georeference_frame(
        bad, out_dir, frame_id="BAD1", mission="DS11", target_crs="EPSG:32640")
    assert result["georef_status"] == "needs_manual_gcp"
    assert result["rpc"] is False
    assert not (out_dir / f"BAD1.tif").exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_historical_corona.py -k georef -v`
Expected: FAIL — `cannot import name 'corona_georef'`.

- [ ] **Step 3: Create `historical/corona_georef.py`**

```python
"""Georeference declassified CORONA frames to UTM 40N (EPSG:32640).

Priority per frame:
  1. RPC sensor model (preferred for raw NITF) → WarpedVRT RPC transform.
  2. An existing real CRS + non-identity transform → reproject to target CRS.
  3. Neither → flag "needs_manual_gcp" and skip (RPC-only is v1 scope;
     GCP-tight georef is a later sub-project).

RPC orthorectification accuracy (~15-25 m, no DEM) is the source of the
"loose" tier and is validated manually against ground-truth sites, not here.
"""

import argparse
from pathlib import Path

import rasterio
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, calculate_default_transform, reproject

RAW_DIR = Path("data/historical/corona/raw")
GEOTIFF_DIR = Path("data/historical/corona/geotiff")
FRAME_GLOBS = ("*.tif", "*.tiff", "*.ntf", "*.nitf", "*.NTF")
TAG_KEYS = ("era", "source", "mission", "frame_id")


def _has_real_georef(src):
    """True if the source carries a usable CRS + non-identity transform."""
    return src.crs is not None and src.transform != Affine.identity()


def _write_tagged(data, profile, out_path, frame_id, mission):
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
        rpcs = src.rpcs if hasattr(src, "rpcs") else None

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
            dst_arr = rasterio.band  # placeholder to satisfy linters; not used
            import numpy as np
            out_data = np.zeros((src.count, height, width), dtype=src.dtypes[0])
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=out_data[i - 1],
                    src_transform=src.transform, src_crs=src.crs,
                    dst_transform=transform, dst_crs=target_crs,
                    resampling=Resampling.bilinear)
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
    done = skipped = 0
    for f in frames:
        frame_id = f.stem
        res = georeference_frame(f, args.out, frame_id=frame_id, mission=frame_id[:4],
                                 target_crs=args.target_crs)
        if res["georef_status"] == "georeferenced":
            done += 1
            print(f"  georeferenced {f.name} -> {res['output']} (rpc={res['rpc']})")
        else:
            skipped += 1
            print(f"  SKIP {f.name}: no RPC and no usable CRS/transform (needs manual GCP)")
    print(f"\n{done} georeferenced, {skipped} skipped -> {args.out}")


if __name__ == "__main__":
    main()
```

Note: remove the stray `dst_arr = rasterio.band` line if your linter complains — it is harmless but unused; keep the `import numpy as np` and the `reproject` loop.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_historical_corona.py -k georef -v`
Expected: 2 PASS.

- [ ] **Step 5: Commit**

```bash
git add historical/corona_georef.py tests/test_historical_corona.py
git commit -m "Add CORONA georeferencing (rasterio RPC/reproject -> UTM 40N)"
```

---

## Task 6: Transform-rejection guard

**Files:**
- Create: `historical/chip_guard.py`
- Test: `tests/test_historical_corona.py`

The spec's hard requirement: a CORONA chip without a transform MUST be rejected, never silently routed to `georef.py`'s `resolution=10` (Sentinel-2 GSD) fallback — at ~2 m GSD that is ~5x wrong.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_historical_corona.py`:

```python
from historical import chip_guard


def test_guard_flags_chip_missing_transform():
    meta = {"chips": [
        {"id": "chip_000000", "transform": [2, 0, 4e5, 0, -2, 2.79e6], "crs": "EPSG:32640"},
        {"id": "chip_000001", "transform": None, "crs": "EPSG:32640"},
        {"id": "chip_000002", "transform": [2, 0, 4e5, 0, -2, 2.79e6], "crs": None},
    ]}
    bad = chip_guard.find_chips_without_transform(meta)
    assert set(bad) == {"chip_000001", "chip_000002"}


def test_assert_raises_on_missing_transform(tmp_path):
    import json
    p = tmp_path / "chips_metadata.json"
    p.write_text(json.dumps({"chips": [{"id": "x", "transform": None, "crs": None}]}))
    try:
        chip_guard.assert_all_chips_have_transform(p)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "resolution=10" in str(e)


def test_assert_passes_when_all_have_transform(tmp_path):
    import json
    p = tmp_path / "chips_metadata.json"
    p.write_text(json.dumps({"chips": [
        {"id": "a", "transform": [2, 0, 4e5, 0, -2, 2.79e6], "crs": "EPSG:32640"}]}))
    assert chip_guard.assert_all_chips_have_transform(p) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_historical_corona.py -k guard -v`
Expected: FAIL — `cannot import name 'chip_guard'`.

- [ ] **Step 3: Create `historical/chip_guard.py`**

```python
"""Reject CORONA chips that lack a real transform.

`georef.py`'s fallback hardcodes resolution=10 (Sentinel-2 GSD). At CORONA's
~2 m GSD that fallback is ~5x wrong, so CORONA chips without a transform+CRS
must fail loud rather than be silently mislocated.
"""

import json
from pathlib import Path


def find_chips_without_transform(chips_metadata):
    bad = []
    for chip in chips_metadata.get("chips", []):
        t = chip.get("transform")
        if not t or len(t) != 6 or not chip.get("crs"):
            bad.append(chip.get("id"))
    return bad


def assert_all_chips_have_transform(chips_metadata_path):
    meta = json.loads(Path(chips_metadata_path).read_text())
    bad = find_chips_without_transform(meta)
    if bad:
        raise ValueError(
            f"{len(bad)} CORONA chip(s) lack a transform/CRS and would hit the "
            f"resolution=10 Sentinel fallback in georef.py: {bad[:10]}")
    return len(meta.get("chips", []))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_historical_corona.py -k guard -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add historical/chip_guard.py tests/test_historical_corona.py
git commit -m "Add CORONA transform-rejection guard"
```

---

## Task 7: Acquire module (refactor `scripts/ingest_corona.py` into `historical/`)

**Files:**
- Create: `historical/corona_acquire.py`
- Delete: `scripts/ingest_corona.py`
- Test: `tests/test_historical_corona.py`

Network I/O stays untested; the pure registry-building function is tested.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_historical_corona.py`:

```python
from historical import corona_acquire


def test_build_registry_from_results_is_pure():
    results = [
        {"entityId": "A", "displayId": "DS11A", "temporalCoverage": {"startDate": "1968-01-01"}},
        {"entityId": "B", "displayId": "DS11B", "temporalCoverage": {"startDate": "1968-02-02"}},
    ]
    registry = {"source": "corona", "frames": []}
    corona_acquire.build_registry_from_results(registry, results, dataset="corona2")
    ids = [f["frame_id"] for f in registry["frames"]]
    assert ids == ["A", "B"]
    assert registry["frames"][0]["dataset"] == "corona2"


def test_default_bbox_is_proving_ground():
    # west, south, east, north of the RAK/Musandam proving ground
    assert corona_acquire.DEFAULT_BBOX == [56.0, 25.1, 56.3, 25.7]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_historical_corona.py -k "acquire or proving_ground" -v`
Expected: FAIL — `cannot import name 'corona_acquire'`.

- [ ] **Step 3: Create `historical/corona_acquire.py`**

Port the network code from `scripts/ingest_corona.py` (the `api`, `login`, `search`, `download` functions verbatim), then add the pure builder and a proving-ground default bbox. Header:

```python
#!/usr/bin/env python3
"""corona_acquire.py — search/download declassified CORONA over the proving ground.

CORONA / ARGON / KH-7 / KH-9 declassified imagery is PUBLIC DOMAIN and free via
the USGS M2M API. Defaults to the RAK/Musandam proving-ground bbox. Writes a
source registry (provenance + georef lifecycle) to
data/historical/corona/source_registry.json.

PREREQUISITES (one-time, free): see OPENCLAW_RUNBOOK.md (USGS ERS account +
M2M access + application token in USGS_USERNAME / USGS_TOKEN).
"""

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

from historical import registry as reg

M2M = "https://m2m.cr.usgs.gov/api/api/json/stable/"
OUT_DIR = Path("data/historical/corona")
RAW_DIR = OUT_DIR / "raw"
# Proving ground: west, south, east, north (config.yaml aoi.proving_ground)
DEFAULT_BBOX = [56.0, 25.1, 56.3, 25.7]
DEFAULT_DATASETS = ["corona2", "declassii", "declassiii"]
```

Then paste the `api`, `login`, `search`, and `download` functions from `scripts/ingest_corona.py` unchanged **except** point `download`'s output at `RAW_DIR` instead of `OUT_DIR`. Add the pure builder:

```python
def build_registry_from_results(registry, results, dataset, downloaded=False):
    """Append a registry row per scene result. Pure; no network."""
    for scene in results:
        reg.append_frame(registry, reg.scene_to_registry_row(scene, dataset, downloaded))
    return registry
```

Replace `main()` so it writes the source registry (and still a manifest for browse URLs):

```python
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX,
                    metavar=("W", "S", "E", "N"))
    ap.add_argument("--datasets", nargs="+", default=DEFAULT_DATASETS)
    ap.add_argument("--max-results", type=int, default=200)
    ap.add_argument("--download", action="store_true", help="also download scenes")
    args = ap.parse_args()

    token = login()
    print(f"Logged in. AOI bbox={args.bbox}  datasets={args.datasets}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    registry = reg.load_registry(OUT_DIR / "source_registry.json")
    manifest = {"bbox": args.bbox, "datasets": {}}
    for ds in args.datasets:
        try:
            results = search(token, ds, args.bbox, args.max_results)
        except RuntimeError as e:
            print(f"  [{ds}] search failed: {e}")
            manifest["datasets"][ds] = {"error": str(e)}
            continue
        print(f"  [{ds}] {len(results)} scenes over AOI")
        downloaded = bool(args.download and results)
        build_registry_from_results(registry, results, ds, downloaded)
        manifest["datasets"][ds] = {
            "count": len(results),
            "scenes": [
                {"entityId": r.get("entityId"), "displayId": r.get("displayId"),
                 "browse": [b.get("browsePath") for b in (r.get("browse") or [])]}
                for r in results
            ],
        }
        if downloaded:
            ids = [r["entityId"] for r in results]
            n = download(token, ds, ids)
            print(f"  [{ds}] downloaded {n} files -> {RAW_DIR}")

    reg.save_registry(registry, OUT_DIR / "source_registry.json")
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    api("logout", {}, token)
    total = sum(d.get("count", 0) for d in manifest["datasets"].values())
    print(f"\n{total} declassified scenes catalogued -> {OUT_DIR/'source_registry.json'}")
    if not args.download:
        print("Re-run with --download to fetch the scene files into raw/.")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_historical_corona.py -k "acquire or proving_ground" -v`
Expected: 2 PASS.

- [ ] **Step 5: Delete the superseded script**

```bash
git rm scripts/ingest_corona.py
```

- [ ] **Step 6: Confirm nothing references the old path**

Run: `grep -rn "ingest_corona" . --include='*.py' --include='*.md' --include='*.mjs' --include='*.jsx' --include='*.tsx' | grep -v docs/superpowers/plans`
Expected: only matches inside `historical/corona_acquire.py` header or none. If `OPENCLAW_RUNBOOK.md` / `ROADMAP.md` reference it, fix in Task 9.

- [ ] **Step 7: Commit**

```bash
git add historical/corona_acquire.py
git commit -m "Move CORONA acquire into historical package; write source registry"
```

---

## Task 8: End-to-end synthetic pipeline test (georef → slice → guard → georef.py round-trip)

**Files:**
- Test: `tests/test_historical_corona.py`

Proves the foundation's load-bearing claim end to end with no network: a georeferenced frame slices into transform-carrying chips that `georef.py` consumes via the `metadata-transform` path (not the fallback).

- [ ] **Step 1: Write the test**

Append to `tests/test_historical_corona.py`:

```python
from pathlib import Path as _P

import georef
from historical import chip_guard as _guard
from historical import corona_georef as _gr


def test_end_to_end_synthetic(make_geotiff, tmp_path):
    # 1) a "raw" frame already in UTM 39N (stands in for an RPC-warpable frame)
    src = make_geotiff(name="raw.tif", bands=1, size=1100, crs="EPSG:32639",
                       origin=(500000.0, 2790000.0))
    gt_dir = tmp_path / "geotiff"
    res = _gr.georeference_frame(src, gt_dir, frame_id="DS1234", mission="DS11",
                                 target_crs="EPSG:32640")
    assert res["georef_status"] == "georeferenced"

    # 2) slice the georeferenced GeoTIFF with the existing chipper
    out = tmp_path / "chips"
    mod = _load_annotation_module()
    mod.slice_tiles_to_chips(str(gt_dir), str(out), chip_size=512,
                             overlap=64, min_valid_pct=0.5)

    # 3) the guard passes — every chip carries a transform + CRS
    n = _guard.assert_all_chips_have_transform(out / "chips_metadata.json")
    assert n >= 1

    # 4) georef.py uses the metadata-transform path (not resolution=10 fallback)
    meta = json.loads((out / "chips_metadata.json").read_text())
    chip = meta["chips"][0]
    g = georef.load_chip_georef(chip["id"], chip, _P(out / chip["source_chip_tif"]))
    assert g["source"] == "metadata-transform"
    assert g["transform"] is not None
    # a pixel bbox maps into the chip's geographic bounds, not (0,0)
    lat, lng, poly, area = georef.pixel_bbox_to_geo([10, 10, 100, 100], g)
    assert area > 0
    assert lat != 0 and lng != 0
```

- [ ] **Step 2: Run the full historical suite**

Run: `python -m pytest tests/test_historical_corona.py -v`
Expected: every test PASS (config, registry, slicer x2, georef x2, guard x3, acquire x2, end-to-end).

- [ ] **Step 3: Run the entire test suite + py_compile (mirrors CI)**

Run: `python -m pytest tests/ -q && python -m py_compile 02_annotation_workflow.py historical/*.py georef.py`
Expected: all PASS; py_compile silent.

- [ ] **Step 4: Commit**

```bash
git add tests/test_historical_corona.py
git commit -m "End-to-end synthetic CORONA pipeline test (georef -> slice -> guard -> georef.py)"
```

---

## Task 9: Operator runbook + roadmap

**Files:**
- Modify: `OPENCLAW_RUNBOOK.md`
- Modify: `ROADMAP.md`

- [ ] **Step 1: Add the CORONA runbook section to `OPENCLAW_RUNBOOK.md`**

Append:

```markdown
## CORONA historical-imagery foundation (sub-project 0)

Satellite/archival only — no drones (regional conflict). Proving ground =
RAK/Musandam (`config.yaml` → `aoi.proving_ground`).

1. **Credentials (one-time, free).** Register at https://ers.cr.usgs.gov/register,
   request M2M access at https://ers.cr.usgs.gov/profile/access (~1 day), generate
   an application token, then:
   `export USGS_USERNAME=... USGS_TOKEN=...`
2. **Acquire (search, then download):**
   `python -m historical.corona_acquire`            # catalogue → source_registry.json
   `python -m historical.corona_acquire --download` # fetch products into data/historical/corona/raw/
   If M2M ordering requires scan-on-demand, use the EarthExplorer UI as the manual
   fallback and drop frames into `data/historical/corona/raw/`.
3. **Extract** product archives (`.tgz`) so the NITF/TIFF frames sit in `raw/`.
4. **Georeference → UTM 40N:**
   `python -m historical.corona_georef`             # raw/ → geotiff/, tagged; no-RPC frames skipped
5. **Chip (reuses the Sentinel chipper):**
   `python 02_annotation_workflow.py slice --tiles data/historical/corona/geotiff \
       --output data/historical/corona/chips --min-valid 0.5`
6. **Guard + self-consistency:**
   `python -c "from historical.chip_guard import assert_all_chips_have_transform as a; \
       print(a('data/historical/corona/chips/chips_metadata.json'))"`
   `python validate-georeferencing.py --chips data/historical/corona/chips`
7. **Done gate (manual, load-bearing).** Overlay several georeferenced frames on the
   modern basemap / the 26 RAK ground-truth sites and measure positional offset at
   known features. **Target p95 ≤ 25 m.** This — not the self-consistency check — is
   the real acceptance test (the validator's round-trip only proves transform
   invertibility, not world alignment).
```

- [ ] **Step 2: Update `ROADMAP.md`**

Under `## Done`, add:

```markdown
### Sub-project 0 — CORONA historical-imagery foundation (May 2026)
- `historical/` package: `corona_acquire` (M2M search/download over the RAK proving
  ground → source registry), `corona_georef` (rasterio RPC/reproject → UTM 40N,
  tagged), `chip_guard` (rejects transform-less chips before the resolution=10 fallback).
- Slicer reuse unblocked: single-band grayscale PNG, `--min-valid` CLI flag, and
  `era`/`source`/`mission`/`frame_id` GeoTIFF-tag passthrough into chip metadata.
- Full offline test suite (synthetic single-band GeoTIFF fixtures) incl. an
  end-to-end georef → slice → guard → `georef.py` round-trip.
- **Remaining empirical step (operator):** run the acquire→georef→slice→overlay gate
  on real frames and confirm p95 ≤ 25 m (OPENCLAW_RUNBOOK.md → CORONA section).
```

If `ROADMAP.md` or `OPENCLAW_RUNBOOK.md` reference `scripts/ingest_corona.py`, repoint them to `historical/corona_acquire.py`.

- [ ] **Step 3: Final verification**

Run: `python -m pytest tests/ -q && grep -rn "ingest_corona.py" . --include='*.md' | grep -v docs/superpowers/plans`
Expected: tests PASS; grep returns nothing.

- [ ] **Step 4: Commit**

```bash
git add OPENCLAW_RUNBOOK.md ROADMAP.md
git commit -m "Document CORONA foundation runbook + roadmap status"
```

---

## Self-Review

**Spec coverage:**
- Step 1 Acquire (M2M, proving-ground bbox, source registry, manual fallback, creds) → Tasks 3, 7, 9.
- Step 2 Georeference (RPC → UTM 40N, RPC-only/skip-no-RPC, tags) → Task 5 (rasterio substituted for `osgeo.gdal`, documented up top).
- Step 3 Chip (reuse slicer; explicit single-band + min_valid compatibility check; fallback chipper) → Task 4 (check done; slicer fixed; standalone chipper intentionally not built per YAGNI — noted in Deviations).
- Config additions → Task 1.
- Validation/done gate (manual accuracy + `validate-georeferencing.py` self-consistency) → Task 9 runbook; self-consistency reuse called out.
- Error handling: no-scenes/auth-fail loud (acquire `login()` raises; georef raises on empty raw dir) → Tasks 5, 7; no-RPC flag+skip → Task 5; single vs multi-band → Task 4; transform rejection → Task 6.
- Testing: synthetic GeoTIFF fixture, metadata-contract, transform-rejection, CI coverage → Tasks 2, 4, 6, 8.
- Out-of-scope items (GCP-tight georef, KH-9, inference, change-detection, time-slider, AOI expansion) → not built; only the manual accuracy gate remains.

**Placeholder scan:** No TBD/"handle edge cases"/"similar to". One linter-only note flagged inline in Task 5 (`dst_arr` stray line — remove if desired). All code blocks are complete.

**Type consistency:** `scene_to_registry_row(scene, dataset, downloaded=False)` used consistently in Tasks 3/7. `georeference_frame(src_path, out_dir, frame_id, mission, target_crs=...)` returns `{frame_id, output, rpc, georef_status}` — consumed identically in Tasks 5/8. `assert_all_chips_have_transform(path) -> int` and `find_chips_without_transform(meta) -> list` consistent in Tasks 6/8. Chip-metadata keys (`transform`, `crs`, `source_chip_png`, `source_chip_tif`, `era`/`source`/`mission`/`frame_id`) match the existing slicer output and `georef.py`'s reader.
