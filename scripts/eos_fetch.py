"""Fetch EOS Sentinel-2 raw bands + low-risk renders into the local tile archive.

Usage:
  python scripts/eos_fetch.py probe  <aoi>            # search only: print freshest scenes, 0 render calls
  python scripts/eos_fetch.py fetch  <aoi> [opts]     # download tiles under a request budget
  python scripts/eos_fetch.py status <aoi>            # plan size + local tile counts

Options (fetch): --max-requests N  --max-cloud P  --since-days D  --zoom A-B  --yes
AOI names resolve against config.yaml aoi.* (default: proving_ground).

Server-side renders are limited to low-risk shapes (raw single bands, B04,B03,B02
true-color, named NDVI). All expression indices are derived locally by eos_indices.py.
"""
import argparse
import datetime as _dt
import json
import os
import sys
import time
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scripts.tile_math import tiles_for_bounds
import eos_client

OUT_ROOT = "data/tile_archive"


# ---------------------------------------------------------------- planning ---
def plan_jobs(bounds, raw_bands, hero, zmin, zmax, raw_zmax):
    """Return list of Job tuples (provider, bands, z, x, y).

    Raw bands are capped at raw_zmax (analytical zoom); hero renders go to zmax.
    """
    jobs = []
    for z in range(zmin, zmax + 1):
        for (_z, x, y) in tiles_for_bounds(bounds, z):
            if z <= raw_zmax:
                for band in raw_bands:
                    jobs.append((f"eos_{band}", band, z, x, y))
            for prov, expr in hero.items():
                jobs.append((prov, expr, z, x, y))
    return jobs


def _tile_path(out_root, provider, z, x, y):
    return Path(out_root) / provider / str(z) / str(x) / f"{y}.png"


def filter_existing(jobs, out_root):
    return [j for j in jobs if not _tile_path(out_root, j[0], j[2], j[3], j[4]).exists()]


# -------------------------------------------------------------- downloading ---
def urlopen_bytes(url):
    with urlopen(url, timeout=60) as r:
        return r.read()


def download_jobs(jobs, view_id, api_key, out_root, max_requests, rpm, fetcher=urlopen_bytes):
    """Download up to max_requests tiles, atomically, honoring an rpm rate cap.

    `fetcher(url) -> bytes` is injectable for tests. Returns counts dict.
    """
    downloaded = 0
    min_interval = 60.0 / rpm if rpm else 0.0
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
    """Write run manifest. Never includes the API key."""
    man = {"view_id": scene.view_id, "date": scene.date, "cloud": scene.cloud,
           "providers": list(providers), "counts": counts}
    Path(out_root).mkdir(parents=True, exist_ok=True)
    (Path(out_root) / "eos_manifest.json").write_text(json.dumps(man, indent=2))


# ----------------------------------------------------------------- cli glue ---
def _load_cfg(path="config.yaml"):
    import yaml
    with open(path) as fh:
        return yaml.safe_load(fh)


def _aoi_bounds(cfg, name):
    a = cfg["aoi"].get(name) or cfg["aoi"]["primary"]
    return {k: a[k] for k in ("west", "east", "south", "north")}


def _eos_cfg(cfg):
    return cfg.get("imagery", {}).get("eos", {}) or {}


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

    zmin = eos.get("zoom_min", 11)
    zmax = eos.get("zoom_max", 14)
    if args.zoom:
        zmin, zmax = (int(v) for v in args.zoom.split("-"))
    raw_zmax = min(eos.get("raw_zoom_max", 13), zmax)
    raw_bands = eos.get("raw_bands", ["B02", "B03", "B04", "B05", "B08", "B8A", "B11", "B12"])
    hero = {"eos_truecolor": "B04,B03,B02", "eos_ndvi": "NDVI"}
    budget = args.max_requests if args.max_requests is not None else eos.get("max_requests", 3500)

    jobs = filter_existing(plan_jobs(bounds, raw_bands, hero, zmin, zmax, raw_zmax), OUT_ROOT)
    print(f"Plan: {len(jobs)} new tiles (budget {budget}, rpm {eos.get('rpm', 10)}). "
          f"~{min(len(jobs), budget)} requests this run.")
    if args.cmd == "status":
        return
    if not args.yes:
        if input("Spend quota now? [y/N] ").strip().lower() != "y":
            print("Aborted.")
            return
    res = download_jobs(jobs, scene.view_id, key, OUT_ROOT, budget, eos.get("rpm", 10))
    counts = {}
    for prov in {j[0] for j in jobs}:
        counts[prov] = sum(1 for _ in (Path(OUT_ROOT) / prov).rglob("*.png"))
    write_manifest(OUT_ROOT, scene, sorted(counts), counts)
    print(f"Downloaded {res['downloaded']} tiles. Budget hit: {res['skipped_budget']}.")
    if res["skipped_budget"]:
        print("Resume with the same command to continue (existing tiles are skipped).")


if __name__ == "__main__":
    main()
