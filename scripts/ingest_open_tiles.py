#!/usr/bin/env python3
"""
ingest_open_tiles.py — cache OPENLY-LICENSED tiles into the local archive
==========================================================================

Only sources that are both access-free AND redistributable are included, so
the cache is safe to keep and share (unlike Google/Esri, whose ToS forbids
bulk caching — those stay as live layers only):

  - EOX Sentinel-2 cloudless 2024  (10m, CC-BY 4.0)  — global gap-filler base
  - OpenAerialMap UAV captures     (2-5cm, CC-BY 4.0) — the 4 dashboard layers

Tiles are written to data/tile_archive/<name>/<z>/<x>/<y>.<ext>, matching the
existing archive layout so they serve through /tiles and the dashboard.
Stdlib only (threads + urllib); no extra dependencies.

Usage:
  python scripts/ingest_open_tiles.py                 # all sources
  python scripts/ingest_open_tiles.py --only s2cloudless_2024
"""

import argparse
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

OUT_ROOT = Path("data/tile_archive")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/120 Safari/537.36"
WORKERS = 16

AOI = {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2}

SOURCES = {
    # EOX Sentinel-2 cloudless: WMTS RESTful -> /{z}/{row=y}/{col=x}. Native ~10m (z14).
    "s2cloudless_2024": {
        "url": "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg",
        "ext": "jpg", "bounds": AOI, "zooms": range(8, 15),
    },
    # OpenAerialMap UAV orthos: XYZ -> /{z}/{x}/{y}. Cap at z21 (~7cm); dashboard
    # tile-stretch covers deeper zoom.
    "oam_al_ghail": {
        "url": "https://tiles.openaerialmap.org/6202466c7b3a50000743047a/0/6202466c7b3a50000743047b/{z}/{x}/{y}",
        "ext": "jpg", "bounds": {"west": 56.1, "east": 56.1, "south": 25.4, "north": 25.4},
        "zooms": range(16, 22),
    },
    "oam_rak_villa": {
        "url": "https://tiles.openaerialmap.org/5c1dbf628211cc00060769be/0/5c1dbf628211cc00060769bf/{z}/{x}/{y}",
        "ext": "jpg", "bounds": {"west": 55.5, "east": 55.5, "south": 25.1, "north": 25.1},
        "zooms": range(16, 22),
    },
    "oam_cedre": {
        "url": "https://tiles.openaerialmap.org/5fff0f65c46165000547372b/0/5fff0f65c46165000547372c/{z}/{x}/{y}",
        "ext": "jpg", "bounds": {"west": 55.4, "east": 55.4, "south": 25.1, "north": 25.1},
        "zooms": range(16, 22),
    },
    "oam_al_wagan": {
        "url": "https://tiles.openaerialmap.org/600d0a2701e6c7000542b612/0/600d0a2701e6c7000542b613/{z}/{x}/{y}",
        "ext": "jpg", "bounds": {"west": 55.3, "east": 55.4, "south": 23.6, "north": 23.6},
        "zooms": range(16, 22),
    },
}


def deg2tile(lat, lng, z):
    n = 2 ** z
    x = int((lng + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def tile_list(src):
    b = src["bounds"]
    tiles = []
    for z in src["zooms"]:
        x0, y0 = deg2tile(b["north"], b["west"], z)
        x1, y1 = deg2tile(b["south"], b["east"], z)
        for x in range(min(x0, x1), max(x0, x1) + 1):
            for y in range(min(y0, y1), max(y0, y1) + 1):
                tiles.append((z, x, y))
    return tiles


def run_source(name, src):
    tiles = tile_list(src)
    stats = {"got": 0, "skip": 0, "empty": 0, "fail": 0}
    lock = Lock()
    print(f"[{name}] {len(tiles)} tiles (z{min(src['zooms'])}-{max(src['zooms'])})", flush=True)

    def fetch(t):
        z, x, y = t
        out = OUT_ROOT / name / str(z) / str(x) / f"{y}.{src['ext']}"
        if out.exists():
            with lock: stats["skip"] += 1
            return
        url = src["url"].format(z=z, x=x, y=y)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if len(data) > 200:
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(data)
                with lock: stats["got"] += 1
            else:
                with lock: stats["empty"] += 1
        except Exception:
            with lock: stats["fail"] += 1

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        for i, _ in enumerate(ex.map(fetch, tiles), 1):
            if i % 500 == 0:
                print(f"  [{name}] {i}/{len(tiles)} got={stats['got']} skip={stats['skip']} empty={stats['empty']} fail={stats['fail']}", flush=True)
    print(f"[{name}] DONE got={stats['got']} skip={stats['skip']} empty={stats['empty']} fail={stats['fail']}", flush=True)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", help="subset of source names")
    args = ap.parse_args()
    for name in (args.only or list(SOURCES.keys())):
        if name not in SOURCES:
            print(f"unknown source {name}; have {list(SOURCES)}")
            continue
        run_source(name, SOURCES[name])


if __name__ == "__main__":
    main()
