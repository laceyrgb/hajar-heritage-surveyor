"""Make project root importable so tests can `import review_ingest`, `import georef`, etc."""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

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
        path.parent.mkdir(parents=True, exist_ok=True)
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
