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
    assert hist["min_valid_pct"] == 0.5
    assert hist["mission_filter"] is None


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


def test_update_frame_status_matches_by_frame_id_or_display_id():
    registry = {"source": "corona", "frames": [
        reg.scene_to_registry_row({"entityId": "A", "displayId": "DS11A"}, "corona2"),
    ]}
    # match by display_id (the on-disk frame stem is often the display id)
    reg.update_frame_status(registry, "DS11A", rpc=True, georef_status="georeferenced")
    assert len(registry["frames"]) == 1
    assert registry["frames"][0]["rpc"] is True
    assert registry["frames"][0]["georef_status"] == "georeferenced"


def test_update_frame_status_inserts_when_no_match():
    registry = {"source": "corona", "frames": []}
    reg.update_frame_status(registry, "DS9999", rpc=False,
                            georef_status="needs_manual_gcp")
    assert len(registry["frames"]) == 1
    row = registry["frames"][0]
    assert row["frame_id"] == "DS9999"
    assert row["rpc"] is False
    assert row["georef_status"] == "needs_manual_gcp"
    assert row["downloaded"] is True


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
    make_geotiff(name="tiles/c.tif", bands=1, size=1100,
                 tags={"era": "historical", "source": "corona",
                       "mission": "DS11", "frame_id": "DS1234"})
    out = tmp_path / "chips"
    mod = _load_annotation_module()
    mod.slice_tiles_to_chips(str(tiles), str(out), chip_size=512,
                             overlap=64, min_valid_pct=0.5)

    meta = json.loads((out / "chips_metadata.json").read_text())
    assert meta["total_chips"] >= 1
    chip = meta["chips"][0]
    png = out / chip["source_chip_png"]
    assert png.exists()
    assert Image.open(png).mode == "L"
    assert len(chip["transform"]) == 6
    assert chip["crs"] == "EPSG:32640"
    assert chip["era"] == "historical"
    assert chip["source"] == "corona"
    assert chip["mission"] == "DS11"
    assert chip["frame_id"] == "DS1234"


def test_slice_multiband_still_writes_rgb_png(make_geotiff, tmp_path):
    tiles = tmp_path / "tiles"
    tiles.mkdir()
    make_geotiff(name="tiles/m.tif", bands=4, size=1100)
    out = tmp_path / "chips"
    mod = _load_annotation_module()
    mod.slice_tiles_to_chips(str(tiles), str(out), chip_size=512,
                             overlap=64, min_valid_pct=0.5)
    meta = json.loads((out / "chips_metadata.json").read_text())
    chip = meta["chips"][0]
    assert Image.open(out / chip["source_chip_png"]).mode == "RGB"
    assert "era" not in chip  # no tags on a plain Sentinel-style tile


import rasterio
from historical import corona_georef


# NOTE: the RPC branch of corona_georef is intentionally untested — valid GDAL RPC
# coefficients can't be synthesized offline; RPC accuracy is a manual gate (see plan).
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
    assert not (out_dir / "BAD1.tif").exists()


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


def test_default_bbox_is_concerned_area():
    # west, south, east, north of the eastern Hajar corridor (aoi.concerned_area)
    assert corona_acquire.DEFAULT_BBOX == [55.8, 24.9, 56.5, 26.2]


def _fake_paged_api(total):
    """Return a stand-in for corona_acquire.api that pages `total` synthetic
    scenes, honoring startingNumber/maxResults like the real M2M endpoint."""
    calls = {"n": 0}

    def fake(endpoint, payload, token=None):
        calls["n"] += 1
        assert endpoint == "scene-search"
        sf = payload
        start = sf.get("startingNumber", 1)
        page = sf["maxResults"]
        lo = start - 1
        hi = min(lo + page, total)
        results = [{"entityId": f"E{i}", "displayId": f"DS11_{i}"} for i in range(lo, hi)]
        next_record = hi + 1 if hi < total else None
        return {"results": results, "totalHits": total, "nextRecord": next_record}

    return fake, calls


def test_search_pages_through_all_hits(monkeypatch):
    fake, calls = _fake_paged_api(total=250)
    monkeypatch.setattr(corona_acquire, "api", fake)
    results = corona_acquire.search("tok", "corona2", [55.0, 25.0, 56.0, 26.0])
    # all 250 collected, no duplicates, paged in 100-sized requests (3 calls)
    ids = [r["entityId"] for r in results]
    assert len(ids) == 250
    assert len(set(ids)) == 250
    assert calls["n"] == 3


def test_search_respects_max_results_ceiling(monkeypatch):
    fake, _ = _fake_paged_api(total=10_000)
    monkeypatch.setattr(corona_acquire, "api", fake)
    results = corona_acquire.search("tok", "corona2", [55.0, 25.0, 56.0, 26.0],
                                    max_results=150)
    assert len(results) == 150  # stops at the ceiling, does not run away


def test_search_stops_on_empty_page(monkeypatch):
    # totalHits lies high but the API returns an empty batch — must not loop forever.
    def fake(endpoint, payload, token=None):
        return {"results": [], "totalHits": 999, "nextRecord": None}
    monkeypatch.setattr(corona_acquire, "api", fake)
    assert corona_acquire.search("tok", "corona2", [55.0, 25.0, 56.0, 26.0]) == []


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
