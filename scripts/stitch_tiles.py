"""Stitch a provider's z-level XYZ tiles into one EPSG:3857 GeoTIFF.

Missing tiles are left as nodata (0). Usage:
  python scripts/stitch_tiles.py <provider_dir> <zoom> <out.tif>
e.g. python scripts/stitch_tiles.py data/tile_archive/eos_truecolor 13 data/mosaics/eos_truecolor_z13.tif
"""
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.tile_math import tile_to_3857_bounds

TILE = 256


def _list_tiles(provider_dir, zoom):
    base = Path(provider_dir) / str(zoom)
    out = []
    if not base.exists():
        return out
    for xdir in base.iterdir():
        if not xdir.is_dir():
            continue
        for ytile in xdir.glob("*.png"):
            out.append((int(xdir.name), int(ytile.stem), ytile))
    return out


def stitch_provider(provider_dir, zoom, out_tif):
    tiles = _list_tiles(provider_dir, zoom)
    if not tiles:
        raise FileNotFoundError(f"no tiles in {provider_dir}/{zoom}")
    xs = [t[0] for t in tiles]
    ys = [t[1] for t in tiles]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    ncols, nrows = (x1 - x0 + 1), (y1 - y0 + 1)

    sample = np.array(Image.open(tiles[0][2]))
    bands = 1 if sample.ndim == 2 else sample.shape[2]
    mosaic = np.zeros((bands, nrows * TILE, ncols * TILE), np.uint8)
    present = set()
    for (x, y, path) in tiles:
        arr = np.array(Image.open(path))
        if arr.ndim == 2:
            arr = arr[:, :, None]
        arr = np.transpose(arr[:, :, :bands], (2, 0, 1))
        r = (y - y0) * TILE
        c = (x - x0) * TILE
        mosaic[:, r:r + TILE, c:c + TILE] = arr
        present.add((x, y))

    minx, _, _, maxy = tile_to_3857_bounds(zoom, x0, y0)
    _, miny, maxx, _ = tile_to_3857_bounds(zoom, x1, y1)
    transform = from_bounds(minx, miny, maxx, maxy, ncols * TILE, nrows * TILE)

    Path(out_tif).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_tif, "w", driver="GTiff",
                       height=nrows * TILE, width=ncols * TILE, count=bands,
                       dtype="uint8", crs="EPSG:3857", transform=transform,
                       nodata=0) as ds:
        ds.write(mosaic)
    coverage = len(present) / (ncols * nrows)
    return {"width": ncols * TILE, "height": nrows * TILE, "tiles": len(tiles),
            "coverage": coverage}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(1)
    info = stitch_provider(sys.argv[1], int(sys.argv[2]), sys.argv[3])
    print(f"Wrote {sys.argv[3]}: {info['width']}x{info['height']}px, "
          f"{info['tiles']} tiles, coverage {info['coverage']:.1%}")
