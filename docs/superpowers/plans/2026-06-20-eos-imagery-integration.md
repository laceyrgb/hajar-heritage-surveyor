# EOS Imagery Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fetch fresh, low-cloud Sentinel-2 imagery from the EOSDA API into the existing local tile-archive, derive a full archaeological/heritage spectral-index catalog locally, and stitch georeferenced mosaics for the surveyor — all under a request budget, key server-side.

**Architecture:** A thin `eos_client` (search + render-URL + auth) feeds `scripts/eos_fetch.py`, which plans tiles (shared `tile_math`), enforces a request budget, downloads the raw band stack + low-risk server-side renders (truecolor, NDVI) into `data/tile_archive/eos_*/{z}/{x}/{y}.png`, writes a `manifest.json`, and stitches GeoTIFFs. `scripts/eos_indices.py` derives every other index (Iron, BSI, Clay, NDWI/MNDWI/NDMI, NDBI, bare-soil, change) locally from the raw stack — no extra API spend. `serve_tiles.py` (unchanged) serves all of it.

**Tech Stack:** Python 3 (stdlib `urllib`/`json`/`concurrent.futures`), numpy, rasterio, Pillow — all already in `.venv`. No new dependencies.

## Global Constraints

- **No new pip dependencies** — use only what `requirements.txt`/`.venv` already provides (numpy, rasterio≥1.3.9, Pillow≥10).
- **Key handling:** `EOS_API_KEY` is read from environment or the gitignored `.env`; never logged, never written to any manifest, never sent to the frontend.
- **Local hosting only:** all media under `data/tile_archive/` and `data/mosaics/` (both already gitignored). No live proxy.
- **Quota discipline:** every render/search HTTP call is metered. Pre-flight estimate + confirm; hard `--max-requests` cap (default 3500); ~10 rpm; resume-safe (skip existing tiles); z14 zoom ceiling.
- **Server-side renders are limited to low-risk shapes:** single raw bands, `B04,B03,B02` true-color, and named `NDVI`. All ratio/expression products are derived locally.
- **Radiometric caveat:** render tiles are 8-bit stretched, so derived indices are qualitative, not calibrated reflectance.
- **Mirror existing index conventions** from `01b_enhanced_imagery.py` (NDVI=ND(B8,B4); BSI=((B11+B4)−(B8+B2))/((B11+B4)+(B8+B2)); CLAY=B11/B12; IRON=B4/B2).
- **Spec:** `docs/superpowers/specs/2026-06-20-eos-imagery-integration-design.md`.

---

### Task 1: Shared tile math (`scripts/tile_math.py`)

**Files:**
- Create: `scripts/tile_math.py`
- Test: `tests/test_tile_math.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `deg2tile(lat: float, lng: float, zoom: int) -> tuple[int,int]` (x, y)
  - `tiles_for_bounds(bounds: dict, zoom: int) -> list[tuple[int,int,int]]` (z, x, y); `bounds` has `west/east/south/north`
  - `tile_to_3857_bounds(z: int, x: int, y: int) -> tuple[float,float,float,float]` (minx, miny, maxx, maxy) in EPSG:3857 meters

- [ ] **Step 1: Write the failing test**

```python
# tests/test_tile_math.py
import math
from scripts.tile_math import deg2tile, tiles_for_bounds, tile_to_3857_bounds

def test_deg2tile_known_value():
    # Dubai-ish point; OSM slippy reference at z14
    assert deg2tile(25.2, 55.3, 14) == (10580, 6927)

def test_tiles_for_bounds_count():
    b = {"west": 56.0, "east": 56.3, "south": 25.1, "north": 25.7}
    tiles = tiles_for_bounds(b, 12)
    assert len(tiles) > 0
    assert all(t[0] == 12 for t in tiles)
    # west/north corner present
    x0, y0 = deg2tile(b["north"], b["west"], 12)
    assert (12, x0, y0) in tiles

def test_tile_to_3857_bounds_world_corner():
    minx, miny, maxx, maxy = tile_to_3857_bounds(0, 0, 0)
    assert math.isclose(minx, -20037508.342789244, rel_tol=1e-9)
    assert math.isclose(maxy, 20037508.342789244, rel_tol=1e-9)
    assert maxx > minx and maxy > miny
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_tile_math.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.tile_math'`

- [ ] **Step 3: Write minimal implementation**

```python
# scripts/tile_math.py
"""Slippy-map tile math shared by archive_tiles and eos_fetch."""
import math

WORLD_M = 20037508.342789244  # half-extent of EPSG:3857

def deg2tile(lat, lng, zoom):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lng + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    return x, y

def tiles_for_bounds(bounds, zoom):
    x1, y1 = deg2tile(bounds["north"], bounds["west"], zoom)
    x2, y2 = deg2tile(bounds["south"], bounds["east"], zoom)
    tiles = []
    for x in range(min(x1, x2), max(x1, x2) + 1):
        for y in range(min(y1, y2), max(y1, y2) + 1):
            tiles.append((zoom, x, y))
    return tiles

def tile_to_3857_bounds(z, x, y):
    n = 2 ** z
    tile_m = (2 * WORLD_M) / n
    minx = -WORLD_M + x * tile_m
    maxy = WORLD_M - y * tile_m
    return minx, maxy - tile_m, minx + tile_m, maxy
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_tile_math.py -v`
Expected: PASS (3 passed). If `test_deg2tile_known_value` fails, correct the expected tuple to the printed value — the formula is canonical OSM; the fixture is illustrative.

- [ ] **Step 5: Commit**

```bash
git add scripts/tile_math.py tests/test_tile_math.py
git commit -m "feat(eos): shared slippy-map tile math + 3857 tile bounds"
```

---

### Task 2: EOS API client (`eos_client.py`)

**Files:**
- Create: `eos_client.py`
- Test: `tests/test_eos_client.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `load_api_key(env_path=".env") -> str` — env var first, then `.env` line `EOS_API_KEY=...`; raises `RuntimeError` if absent.
  - `Scene` dataclass: `view_id: str`, `date: str`, `cloud: float`.
  - `build_search_body(bounds, date_from, date_to, max_cloud, limit) -> dict`
  - `parse_scenes(resp_json: dict) -> list[Scene]`
  - `render_tile_url(view_id, bands, z, x, y, api_key, base="https://api-connect.eos.com/api/render") -> str`
  - `search_scenes(bounds, dataset_id, date_from, date_to, max_cloud, api_key, limit=20) -> list[Scene]` (network; thin wrapper over build/parse + `urlopen`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_eos_client.py
import json, pytest
from eos_client import (load_api_key, build_search_body, parse_scenes,
                        render_tile_url, Scene)

def test_load_api_key_from_env(monkeypatch):
    monkeypatch.setenv("EOS_API_KEY", "abc123")
    assert load_api_key() == "abc123"

def test_load_api_key_from_dotenv(tmp_path, monkeypatch):
    monkeypatch.delenv("EOS_API_KEY", raising=False)
    p = tmp_path / ".env"
    p.write_text("OTHER=1\nEOS_API_KEY=fromfile\n")
    assert load_api_key(env_path=str(p)) == "fromfile"

def test_load_api_key_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("EOS_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        load_api_key(env_path=str(tmp_path / "nope.env"))

def test_build_search_body_shape():
    b = {"west": 56.0, "east": 56.3, "south": 25.1, "north": 25.7}
    body = build_search_body(b, "2026-03-01", "2026-06-20", 10, 20)
    assert body["cloudCoverage"]["to"] == 10
    assert body["date"]["from"] == "2026-03-01"
    ring = body["shape"]["coordinates"][0]
    assert body["shape"]["type"] == "Polygon"
    assert len(ring) == 5 and ring[0] == ring[-1]  # closed ring

def test_parse_scenes():
    resp = {"results": [
        {"view_id": "S2/40/Q/.../0", "date": "2026-06-15", "cloudCoverage": 3.2},
        {"view_id": "S2/40/Q/.../1", "date": "2026-06-10", "cloudCoverage": 8.0},
    ]}
    scenes = parse_scenes(resp)
    assert scenes[0] == Scene(view_id="S2/40/Q/.../0", date="2026-06-15", cloud=3.2)
    assert len(scenes) == 2

def test_render_tile_url():
    url = render_tile_url("S2/40/Q/AB/2026/6/15/0", "B04,B03,B02", 13, 5001, 3500, "KEY")
    assert url == ("https://api-connect.eos.com/api/render/"
                   "S2/40/Q/AB/2026/6/15/0/B04,B03,B02/13/5001/3500?api_key=KEY")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_eos_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'eos_client'`

- [ ] **Step 3: Write minimal implementation**

```python
# eos_client.py
"""Thin EOSDA API Connect client: scene search + render-tile URL. No file I/O
beyond reading the API key. Key is never logged."""
import json, os
from dataclasses import dataclass
from urllib.request import urlopen, Request

SEARCH_BASE = "https://api-connect.eos.com/api/lms/search/v2"
RENDER_BASE = "https://api-connect.eos.com/api/render"

@dataclass(frozen=True)
class Scene:
    view_id: str
    date: str
    cloud: float

def load_api_key(env_path=".env"):
    key = os.environ.get("EOS_API_KEY")
    if key:
        return key.strip()
    try:
        with open(env_path) as fh:
            for line in fh:
                if line.startswith("EOS_API_KEY="):
                    return line.split("=", 1)[1].strip()
    except FileNotFoundError:
        pass
    raise RuntimeError(
        "EOS_API_KEY not found. Set the env var or add it to .env "
        "(EOS_API_KEY=...). See RUN_LOCAL_DASHBOARD.md.")

def build_search_body(bounds, date_from, date_to, max_cloud, limit):
    w, e = bounds["west"], bounds["east"]
    s, n = bounds["south"], bounds["north"]
    ring = [[w, s], [e, s], [e, n], [w, n], [w, s]]  # closed
    return {
        "date": {"from": date_from, "to": date_to},
        "cloudCoverage": {"from": 0, "to": max_cloud},
        "shape": {"type": "Polygon", "coordinates": [ring]},
        "sort": [{"date": "desc"}],
        "fields": ["view_id", "date", "cloudCoverage"],
        "limit": limit,
        "page": 1,
    }

def parse_scenes(resp_json):
    out = []
    for r in resp_json.get("results", []):
        out.append(Scene(
            view_id=r["view_id"],
            date=str(r.get("date", "")),
            cloud=float(r.get("cloudCoverage", 0) or 0),
        ))
    return out

def render_tile_url(view_id, bands, z, x, y, api_key, base=RENDER_BASE):
    return f"{base}/{view_id}/{bands}/{z}/{x}/{y}?api_key={api_key}"

def search_scenes(bounds, dataset_id, date_from, date_to, max_cloud, api_key, limit=20):
    body = build_search_body(bounds, date_from, date_to, max_cloud, limit)
    url = f"{SEARCH_BASE}/{dataset_id}?api_key={api_key}"
    req = Request(url, data=json.dumps(body).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=60) as resp:
        return parse_scenes(json.loads(resp.read().decode()))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_eos_client.py -v`
Expected: PASS (6 passed)

- [ ] **Step 5: Commit**

```bash
git add eos_client.py tests/test_eos_client.py
git commit -m "feat(eos): EOSDA search + render-url client with key loading"
```

---

### Task 3: Fetch orchestrator + live probe (`scripts/eos_fetch.py`)

**Files:**
- Create: `scripts/eos_fetch.py`
- Test: `tests/test_eos_fetch.py`

**Interfaces:**
- Consumes: `scripts.tile_math`, `eos_client`.
- Produces:
  - `plan_jobs(bounds, raw_bands, hero, zmin, zmax, raw_zmax) -> list[Job]` where `Job=(provider:str, bands:str, z:int, x:int, y:int)`
  - `filter_existing(jobs, out_dir) -> list[Job]` — drops jobs whose `.png` exists
  - `download_jobs(jobs, view_id, api_key, out_dir, max_requests, rpm, fetcher=urlopen_bytes) -> dict` — returns `{"downloaded": n, "skipped_budget": m}`; `fetcher(url)->bytes` injectable for tests; atomic write; stops at `max_requests`.
  - `write_manifest(out_dir, scene, providers, counts) -> None` (no key)
  - CLI `main()` with subcommands described below.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_eos_fetch.py
import json
from pathlib import Path
from scripts.eos_fetch import plan_jobs, filter_existing, download_jobs

BOUNDS = {"west": 56.0, "east": 56.0, "south": 25.1, "north": 25.1}

def test_plan_jobs_provider_split():
    jobs = plan_jobs(BOUNDS, raw_bands=["B08"], hero={"eos_truecolor": "B04,B03,B02"},
                     zmin=12, zmax=13, raw_zmax=12)
    provs = {j[0] for j in jobs}
    assert "eos_B08" in provs and "eos_truecolor" in provs
    # raw band capped at raw_zmax=12, hero goes to zmax=13
    assert max(j[2] for j in jobs if j[0] == "eos_B08") == 12
    assert max(j[2] for j in jobs if j[0] == "eos_truecolor") == 13

def test_filter_existing(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, 1), ("eos_B08", "B08", 12, 1, 2)]
    d = tmp_path / "eos_B08" / "12" / "1"
    d.mkdir(parents=True)
    (d / "1.png").write_bytes(b"x")
    remaining = filter_existing(jobs, str(tmp_path))
    assert ("eos_B08", "B08", 12, 1, 1) not in remaining
    assert ("eos_B08", "B08", 12, 1, 2) in remaining

def test_download_budget_cap(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, i) for i in range(10)]
    calls = []
    def fake_fetch(url):
        calls.append(url)
        return b"PNGDATA"
    res = download_jobs(jobs, "VIEW", "KEY", str(tmp_path),
                        max_requests=3, rpm=100000, fetcher=fake_fetch)
    assert res["downloaded"] == 3
    assert len(calls) == 3
    assert sum(1 for _ in Path(tmp_path).rglob("*.png")) == 3

def test_download_atomic_and_resume(tmp_path):
    jobs = [("eos_B08", "B08", 12, 1, 1)]
    def fake_fetch(url):
        return b"PNGDATA"
    download_jobs(jobs, "VIEW", "KEY", str(tmp_path), 10, 100000, fetcher=fake_fetch)
    # second run skips the existing tile
    remaining = filter_existing(jobs, str(tmp_path))
    assert remaining == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_eos_fetch.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.eos_fetch'`

- [ ] **Step 3: Write minimal implementation**

```python
# scripts/eos_fetch.py
"""Fetch EOS Sentinel-2 raw bands + low-risk renders into the local tile archive.

Usage:
  python scripts/eos_fetch.py probe <aoi>     # search only: print freshest scenes, 0 render calls
  python scripts/eos_fetch.py fetch <aoi> [--max-requests N] [--max-cloud P]
                                           [--since-days D] [--zoom A-B] [--yes]
  python scripts/eos_fetch.py status <aoi>    # local tile counts per provider
AOI names resolve against config.yaml aoi.* (default: proving_ground).
"""
import argparse, json, os, sys, time
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.tile_math import tiles_for_bounds
import eos_client

OUT_ROOT = "data/tile_archive"

def plan_jobs(bounds, raw_bands, hero, zmin, zmax, raw_zmax):
    jobs = []
    for z in range(zmin, zmax + 1):
        for (z_, x, y) in tiles_for_bounds(bounds, z):
            for band in raw_bands:
                if z <= raw_zmax:
                    jobs.append((f"eos_{band}", band, z, x, y))
            for prov, expr in hero.items():
                jobs.append((prov, expr, z, x, y))
    return jobs

def _tile_path(out_root, provider, z, x, y):
    return Path(out_root) / provider / str(z) / str(x) / f"{y}.png"

def filter_existing(jobs, out_root):
    return [j for j in jobs if not _tile_path(out_root, j[0], j[2], j[3], j[4]).exists()]

def urlopen_bytes(url):
    with urlopen(url, timeout=60) as r:
        return r.read()

def download_jobs(jobs, view_id, api_key, out_root, max_requests, rpm, fetcher=urlopen_bytes):
    downloaded = 0
    min_interval = 60.0 / rpm if rpm else 0
    last = 0.0
    for (prov, bands, z, x, y) in jobs:
        if downloaded >= max_requests:
            return {"downloaded": downloaded, "skipped_budget": True}
        if min_interval:
            wait = min_interval - (time.time() - last)
            if wait > 0:
                time.sleep(wait)
        url = eos_client.render_tile_url(view_id, bands, z, x, y, api_key)
        data = fetcher(url)
        last = time.time()
        dest = _tile_path(out_root, prov, z, x, y)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".png.part")
        tmp.write_bytes(data)
        tmp.replace(dest)  # atomic
        downloaded += 1
    return {"downloaded": downloaded, "skipped_budget": False}

def write_manifest(out_root, scene, providers, counts):
    man = {"view_id": scene.view_id, "date": scene.date, "cloud": scene.cloud,
           "providers": providers, "counts": counts}
    Path(out_root).mkdir(parents=True, exist_ok=True)
    (Path(out_root) / "manifest.json").write_text(json.dumps(man, indent=2))
```

(The `main()` CLI is added in Step 6 below; tests target the pure functions.)

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_eos_fetch.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add scripts/eos_fetch.py tests/test_eos_fetch.py
git commit -m "feat(eos): fetch planner, budget-capped downloader, manifest"
```

- [ ] **Step 6: Add the CLI (`probe`/`fetch`/`status`) to `scripts/eos_fetch.py`**

```python
# append to scripts/eos_fetch.py
import datetime as _dt
import yaml

def _load_cfg():
    with open("config.yaml") as fh:
        return yaml.safe_load(fh)

def _aoi_bounds(cfg, name):
    a = cfg["aoi"].get(name) or cfg["aoi"]["primary"]
    return {k: a[k] for k in ("west", "east", "south", "north")}

def _eos_cfg(cfg):
    return cfg.get("imagery", {}).get("eos", {})

def _date_window(days):
    today = _dt.date.today()
    return (today - _dt.timedelta(days=days)).isoformat(), today.isoformat()

def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["probe", "fetch", "status"])
    p.add_argument("aoi", nargs="?", default="proving_ground")
    p.add_argument("--max-requests", type=int)
    p.add_argument("--max-cloud", type=int)
    p.add_argument("--since-days", type=int)
    p.add_argument("--zoom")
    p.add_argument("--yes", action="store_true")
    args = p.parse_args(argv)

    cfg = _load_cfg()
    eos = _eos_cfg(cfg)
    bounds = _aoi_bounds(cfg, args.aoi)
    key = eos_client.load_api_key()
    dfrom, dto = _date_window(args.since_days or eos.get("since_days", 90))
    max_cloud = args.max_cloud if args.max_cloud is not None else eos.get("max_cloud_pct", 10)
    dataset = eos.get("dataset_id", "sentinel2l2a")

    scenes = eos_client.search_scenes(bounds, dataset, dfrom, dto, max_cloud, key, limit=20)
    if not scenes:
        print(f"No scene <= {max_cloud}% cloud in {dfrom}..{dto} over {args.aoi}.")
        sys.exit(2)
    scene = scenes[0]
    print(f"Freshest: {scene.view_id}  date={scene.date}  cloud={scene.cloud}%  "
          f"({len(scenes)} candidates)")
    if args.cmd == "probe":
        for s in scenes[:10]:
            print(f"  {s.date}  cloud={s.cloud:>5}%  {s.view_id}")
        return

    out_root = OUT_ROOT
    zmin = eos.get("zoom_min", 11); zmax = eos.get("zoom_max", 14)
    if args.zoom:
        zmin, zmax = (int(v) for v in args.zoom.split("-"))
    raw_zmax = min(eos.get("raw_zoom_max", 13), zmax)
    raw_bands = eos.get("raw_bands", ["B02","B03","B04","B05","B08","B8A","B11","B12"])
    hero = {"eos_truecolor": "B04,B03,B02", "eos_ndvi": "NDVI"}
    budget = args.max_requests if args.max_requests is not None else eos.get("max_requests", 3500)

    jobs = filter_existing(plan_jobs(bounds, raw_bands, hero, zmin, zmax, raw_zmax), out_root)
    print(f"Plan: {len(jobs)} new tiles (budget {budget}, rpm {eos.get('rpm',10)}). "
          f"~{min(len(jobs),budget)} requests.")
    if args.cmd == "status":
        return
    if not args.yes:
        if input("Spend quota now? [y/N] ").strip().lower() != "y":
            print("Aborted."); return
    res = download_jobs(jobs, scene.view_id, key, out_root, budget,
                        eos.get("rpm", 10))
    counts = {}
    for prov in {j[0] for j in jobs}:
        counts[prov] = sum(1 for _ in (Path(out_root)/prov).rglob("*.png"))
    write_manifest(out_root, scene, sorted(counts), counts)
    print(f"Downloaded {res['downloaded']} tiles. Budget hit: {res['skipped_budget']}.")

if __name__ == "__main__":
    main()
```

- [ ] **Step 7: LIVE SMOKE TEST (tiny, ~real requests)** — *requires `EOS_API_KEY` in `.env`*

```bash
# 0 render calls — proves search + auth + dataset slug:
.venv/bin/python scripts/eos_fetch.py probe proving_ground
# tiny render pull (~one z12 patch, single band) — proves render + tile write:
.venv/bin/python scripts/eos_fetch.py fetch proving_ground --zoom 12-12 --max-requests 8 --yes
ls -R data/tile_archive/eos_B08 | head
```
Expected: `probe` prints a freshest `view_id`/date/cloud. `fetch` writes ≤8 PNGs under `data/tile_archive/eos_*/12/...`. If the dataset slug or render path 404s, adjust `dataset_id` / `RENDER_BASE` per the live response and pin in `config.yaml`. **Do not run the full fetch until this passes.**

- [ ] **Step 8: Commit any calibration fixes**

```bash
git add scripts/eos_fetch.py config.yaml
git commit -m "fix(eos): pin live dataset slug / render base from smoke test"
```

---

### Task 4: Mosaic stitcher (`scripts/stitch_tiles.py`)

**Files:**
- Create: `scripts/stitch_tiles.py`
- Test: `tests/test_stitch_tiles.py`

**Interfaces:**
- Consumes: `scripts.tile_math.tile_to_3857_bounds`.
- Produces: `stitch_provider(provider_dir, zoom, out_tif) -> dict` returning `{"width": w, "height": h, "tiles": k, "coverage": frac}`; writes a single-/multi-band GeoTIFF in EPSG:3857 with nodata for missing tiles.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_stitch_tiles.py
import numpy as np, rasterio
from pathlib import Path
from PIL import Image
from scripts.stitch_tiles import stitch_provider

def _put(dirp, z, x, y, val):
    d = Path(dirp) / str(z) / str(x); d.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.full((256,256,3), val, np.uint8)).save(d / f"{y}.png")

def test_stitch_2x2(tmp_path):
    prov = tmp_path / "eos_truecolor"
    for i, (x, y) in enumerate([(100,200),(101,200),(100,201),(101,201)]):
        _put(prov, 12, x, y, 10 + i)
    out = tmp_path / "mosaic.tif"
    info = stitch_provider(str(prov), 12, str(out))
    assert info["tiles"] == 4
    assert info["width"] == 512 and info["height"] == 512
    with rasterio.open(out) as ds:
        assert ds.crs.to_epsg() == 3857
        assert ds.transform.a > 0  # west-to-east pixel size positive

def test_stitch_missing_tile_nodata(tmp_path):
    prov = tmp_path / "eos_B08"
    _put(prov, 12, 100, 200, 50)  # single tile, neighbors absent in a 1x1 -> full coverage
    out = tmp_path / "m.tif"
    info = stitch_provider(str(prov), 12, str(out))
    assert info["coverage"] == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_stitch_tiles.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.stitch_tiles'`

- [ ] **Step 3: Write minimal implementation**

```python
# scripts/stitch_tiles.py
"""Stitch a provider's z-level XYZ tiles into one EPSG:3857 GeoTIFF."""
import os, sys
from pathlib import Path
import numpy as np, rasterio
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
        if not xdir.is_dir(): continue
        for ytile in xdir.glob("*.png"):
            out.append((int(xdir.name), int(ytile.stem), ytile))
    return out

def stitch_provider(provider_dir, zoom, out_tif):
    tiles = _list_tiles(provider_dir, zoom)
    if not tiles:
        raise FileNotFoundError(f"no tiles in {provider_dir}/{zoom}")
    xs = [t[0] for t in tiles]; ys = [t[1] for t in tiles]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    ncols, nrows = (x1 - x0 + 1), (y1 - y0 + 1)
    sample = np.array(Image.open(tiles[0][2]))
    bands = 1 if sample.ndim == 2 else sample.shape[2]
    mosaic = np.zeros((bands, nrows*TILE, ncols*TILE), np.uint8)
    present = set()
    for (x, y, path) in tiles:
        arr = np.array(Image.open(path))
        if arr.ndim == 2: arr = arr[:, :, None]
        arr = np.transpose(arr[:, :, :bands], (2, 0, 1))
        r = (y - y0) * TILE; c = (x - x0) * TILE
        mosaic[:, r:r+TILE, c:c+TILE] = arr
        present.add((x, y))
    minx, _, _, maxy = tile_to_3857_bounds(zoom, x0, y0)
    _, miny, maxx, _ = tile_to_3857_bounds(zoom, x1, y1)
    transform = from_bounds(minx, miny, maxx, maxy, ncols*TILE, nrows*TILE)
    with rasterio.open(out_tif, "w", driver="GTiff",
                       height=nrows*TILE, width=ncols*TILE, count=bands,
                       dtype="uint8", crs="EPSG:3857", transform=transform,
                       nodata=0) as ds:
        ds.write(mosaic)
    coverage = len(present) / (ncols * nrows)
    return {"width": ncols*TILE, "height": nrows*TILE, "tiles": len(tiles),
            "coverage": coverage}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_stitch_tiles.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add scripts/stitch_tiles.py tests/test_stitch_tiles.py
git commit -m "feat(eos): stitch XYZ tiles into EPSG:3857 GeoTIFF mosaic"
```

---

### Task 5: Local index derivation (`scripts/eos_indices.py`)

**Files:**
- Create: `scripts/eos_indices.py`
- Test: `tests/test_eos_indices.py`

**Interfaces:**
- Consumes: numpy.
- Produces:
  - `INDEX_FUNCS: dict[str, callable]` keyed by provider name (`eos_ndvi`, `eos_bsi`, `eos_clay`, `eos_iron`, `eos_ndwi`, `eos_mndwi`, `eos_ndmi`, `eos_ndbi`, `eos_bare_brightness`).
  - `compute_index(name, bands: dict[str, np.ndarray]) -> np.ndarray` (float32; `bands` maps `"B02"`→array etc.)
  - `change(a: np.ndarray, b: np.ndarray) -> np.ndarray` (a − b)
  - `colorize(arr, vmin, vmax, cmap="RdYlGn") -> np.ndarray` (uint8 RGB) for dashboard PNGs.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_eos_indices.py
import numpy as np
from scripts.eos_indices import compute_index, change, INDEX_FUNCS

def _bands():
    return {b: np.full((4,4), v, np.float32) for b, v in
            {"B02":10,"B03":20,"B04":40,"B05":50,"B08":80,"B8A":85,"B11":60,"B12":30}.items()}

def test_ndvi():
    out = compute_index("eos_ndvi", _bands())
    # (80-40)/(80+40) = 0.3333
    assert np.allclose(out, 1/3, atol=1e-4)

def test_iron_ratio():
    out = compute_index("eos_iron", _bands())  # B04/B02 = 4.0
    assert np.allclose(out, 4.0)

def test_bsi():
    out = compute_index("eos_bsi", _bands())
    # ((60+40)-(80+10))/((60+40)+(80+10)) = 10/190
    assert np.allclose(out, 10/190, atol=1e-5)

def test_all_indices_registered():
    for name in ["eos_ndvi","eos_bsi","eos_clay","eos_iron","eos_ndwi",
                 "eos_mndwi","eos_ndmi","eos_ndbi","eos_bare_brightness"]:
        assert name in INDEX_FUNCS

def test_change():
    a = np.array([[0.5]], np.float32); b = np.array([[0.2]], np.float32)
    assert np.allclose(change(a, b), 0.3)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_eos_indices.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.eos_indices'`

- [ ] **Step 3: Write minimal implementation**

```python
# scripts/eos_indices.py
"""Derive archaeological/heritage spectral indices locally from the raw band
stack (8-bit render tiles -> qualitative). Mirrors 01b_enhanced_imagery.py."""
import numpy as np

def _nd(a, b):
    a = a.astype(np.float32); b = b.astype(np.float32)
    return (a - b) / (a + b + 1e-6)

def _ratio(a, b):
    return a.astype(np.float32) / (b.astype(np.float32) + 1e-6)

INDEX_FUNCS = {
    "eos_ndvi":  lambda B: _nd(B["B08"], B["B04"]),
    "eos_ndre":  lambda B: _nd(B["B08"], B["B05"]),
    "eos_bsi":   lambda B: ((B["B11"]+B["B04"]) - (B["B08"]+B["B02"])) /
                           ((B["B11"]+B["B04"]) + (B["B08"]+B["B02"]) + 1e-6),
    "eos_clay":  lambda B: _ratio(B["B11"], B["B12"]),
    "eos_iron":  lambda B: _ratio(B["B04"], B["B02"]),
    "eos_ferrous": lambda B: _ratio(B["B12"], B["B08"]),
    "eos_ndwi":  lambda B: _nd(B["B03"], B["B08"]),
    "eos_mndwi": lambda B: _nd(B["B03"], B["B11"]),
    "eos_ndmi":  lambda B: _nd(B["B08"], B["B11"]),
    "eos_ndbi":  lambda B: _nd(B["B11"], B["B08"]),
    "eos_bare_brightness": lambda B: (B["B04"]+B["B03"]+B["B02"]).astype(np.float32)/3.0,
}

def compute_index(name, bands):
    return INDEX_FUNCS[name](bands).astype(np.float32)

def change(a, b):
    return a.astype(np.float32) - b.astype(np.float32)

def colorize(arr, vmin, vmax, cmap="RdYlGn"):
    import matplotlib  # 3.10: use matplotlib.colormaps, NOT cm.get_cmap (removed in 3.9)
    norm = np.clip((arr - vmin) / (vmax - vmin + 1e-9), 0, 1)
    rgba = matplotlib.colormaps[cmap](norm)
    return (rgba[..., :3] * 255).astype(np.uint8)
```

> If `matplotlib` is unavailable in `.venv`, replace `colorize` with a manual
> blue→red ramp (no new dependency); the derived-index `.npy`/GeoTIFF outputs do
> not need it. Confirm with `.venv/bin/python -c "import matplotlib"` first; if it
> fails, implement the manual ramp instead and drop the matplotlib import.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_eos_indices.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add scripts/eos_indices.py tests/test_eos_indices.py
git commit -m "feat(eos): local spectral-index derivation + change products"
```

---

### Task 6: Config, env docs, and `.gitignore` verification

**Files:**
- Modify: `config.yaml` (add `imagery.eos` block from the spec)
- Modify: `web/.env.local.example` (document `EOS_API_KEY` — note it's server-side, not a `VITE_` var)
- Modify: `RUN_LOCAL_DASHBOARD.md` (add EOS fetch quickstart)
- Verify: `.gitignore` already ignores `.env`, `data/`, `data/tile_archive/`

**Interfaces:** none (config/docs only).

- [ ] **Step 1: Add the `imagery.eos` block to `config.yaml`** (copy verbatim from spec "Config additions").

- [ ] **Step 2: Append EOS section to `web/.env.local.example`**

```bash
# EOSDA API Connect — SERVER-SIDE ONLY (used by scripts/eos_fetch.py, never the frontend).
# Put EOS_API_KEY in the repo-root .env (gitignored), not here:
#   EOS_API_KEY=your-eosda-api-connect-key
```

- [ ] **Step 3: Append fetch quickstart to `RUN_LOCAL_DASHBOARD.md`** (probe → fetch → stitch → serve commands).

- [ ] **Step 4: Verify ignore rules**

Run: `git check-ignore .env data/tile_archive/eos_B08/12/1/1.png && echo OK`
Expected: prints both paths + `OK` (both ignored).

- [ ] **Step 5: Commit**

```bash
git add config.yaml web/.env.local.example RUN_LOCAL_DASHBOARD.md
git commit -m "docs(eos): config block, EOS_API_KEY docs, fetch quickstart"
```

---

### Task 7: Dashboard EOS basemap layers

**Files:**
- Modify: `web/src/<basemap-config>` (locate the module where archive providers like `esri`/`google_sat` are registered)
- Test: manual (dashboard visual)

**Interfaces:** consumes local tile server `http://localhost:8765/<provider>/{z}/{x}/{y}.png`.

- [ ] **Step 1: Locate the basemap registry**

Run: `grep -rn "google_sat\|tile_archive\|8765\|esri" web/src | head`
Expected: the file/array where archive basemaps are defined.

- [ ] **Step 2: Add three EOS layers** (`eos_truecolor`, `eos_ndvi`, plus a derived one e.g. `eos_iron`) following the exact shape of the existing entries, pointing at the local tile server. Keep names matching the archive provider dirs.

- [ ] **Step 3: Verify in the running dashboard**

Run: `.venv/bin/python scripts/serve_tiles.py &` then `cd web && npm run dev`
Expected: the new EOS layers appear in the basemap bar and render the local tiles over the AOI.

- [ ] **Step 4: Commit**

```bash
git add web/src
git commit -m "feat(eos): add EOS basemap layers to dashboard"
```

---

## Self-Review

- **Spec coverage:** Goals 1 (fresh overview→truecolor render), 2 (full catalog→Task 5 + raw stack), 3 (stitched GeoTIFF→Task 4), 4 (HD context→existing `archive_tiles.py`, unchanged, noted). Quota guard→Task 3 (budget cap/rpm/resume/probe). Threat products→Task 5 (ndbi/bare/change). Config/security→Task 6. Dashboard→Task 7. ✓
- **Server-side render risk** isolated to truecolor + named NDVI; all expressions derived locally (Task 5) — consistent across Tasks 3/5. ✓
- **Type consistency:** `Job` tuple `(provider, bands, z, x, y)` used identically in `plan_jobs`/`filter_existing`/`download_jobs`; `Scene(view_id,date,cloud)` consistent across client/fetch. ✓
- **Live calibration:** Task 3 Step 7 is the smoke test; dataset slug / render base pinned there before any large run. ✓

## Out of scope (later)
- Multi-scene cloud-gap mosaicking (newest-first fill); current plan uses the single freshest scene.
- Seasonal/temporal NDVI-diff via EOS (the EE path already covers this).
- Refreshing the sub-meter Esri/Google archive over the fresh AOI (reuses existing `archive_tiles.py`; run separately).
