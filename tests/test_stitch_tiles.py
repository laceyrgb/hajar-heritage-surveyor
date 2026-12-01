import numpy as np
import rasterio
from pathlib import Path
from PIL import Image
from scripts.stitch_tiles import stitch_provider


def _put(dirp, z, x, y, val, bands=3):
    d = Path(dirp) / str(z) / str(x)
    d.mkdir(parents=True, exist_ok=True)
    if bands == 1:
        Image.fromarray(np.full((256, 256), val, np.uint8)).save(d / f"{y}.png")
    else:
        Image.fromarray(np.full((256, 256, 3), val, np.uint8)).save(d / f"{y}.png")


def test_stitch_2x2(tmp_path):
    prov = tmp_path / "eos_truecolor"
    for i, (x, y) in enumerate([(100, 200), (101, 200), (100, 201), (101, 201)]):
        _put(prov, 12, x, y, 10 + i)
    out = tmp_path / "mosaic.tif"
    info = stitch_provider(str(prov), 12, str(out))
    assert info["tiles"] == 4
    assert info["width"] == 512 and info["height"] == 512
    assert info["coverage"] == 1.0
    with rasterio.open(out) as ds:
        assert ds.crs.to_epsg() == 3857
        assert ds.transform.a > 0  # west-to-east pixel size positive
        assert ds.count == 3


def test_stitch_single_tile_full_coverage(tmp_path):
    prov = tmp_path / "eos_B08"
    _put(prov, 12, 100, 200, 50, bands=1)
    out = tmp_path / "m.tif"
    info = stitch_provider(str(prov), 12, str(out))
    assert info["coverage"] == 1.0
    with rasterio.open(out) as ds:
        assert ds.count == 1


def test_stitch_missing_tile_partial_coverage(tmp_path):
    prov = tmp_path / "eos_B08"
    # 2x2 footprint but only 3 tiles present -> 0.75 coverage, nodata gap
    _put(prov, 12, 100, 200, 50, bands=1)
    _put(prov, 12, 101, 200, 50, bands=1)
    _put(prov, 12, 100, 201, 50, bands=1)
    out = tmp_path / "m.tif"
    info = stitch_provider(str(prov), 12, str(out))
    assert info["coverage"] == 0.75
    with rasterio.open(out) as ds:
        block = ds.read(1)[256:, 256:]  # missing (101,201) corner
        assert (block == 0).all()
