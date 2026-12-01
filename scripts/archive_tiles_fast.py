#!/usr/bin/env python3
"""
Fast Satellite Tile Archiver (async)
====================================
Downloads tiles from ALL providers SIMULTANEOUSLY using async I/O.
100-200 concurrent connections per provider, ~200-500 tiles/sec total.

Usage:
  python scripts/archive_tiles_fast.py full
  python scripts/archive_tiles_fast.py --zoom 17-18
  python scripts/archive_tiles_fast.py status
"""

import argparse, asyncio, json, math, os, sys, time
from pathlib import Path

import aiohttp

PROVIDERS = {
    "esri": {
        "name": "Esri World Imagery",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    },
    "esri_clarity": {
        "name": "Esri Clarity (HR)",
        "url": "https://clarity.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    },
    "google_sat": {
        "name": "Google Satellite",
        "url": "https://mt{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
        "subdomains": "0123",
    },
    "bing": {
        "name": "Bing Aerial",
        "url": "https://ecn.t{s}.tiles.virtualearth.net/tiles/a{q}.jpeg?g=14205&mkt=en-US",
        "subdomains": "0123",
        "quadkey": True,
    },
}

AOI = {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2}
OUTPUT_DIR = "data/tile_archive"
CONCURRENCY_PER_PROVIDER = 80
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def deg2tile(lat, lng, zoom):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lng + 180) / 360 * n)
    y = int((1 - math.log(math.tan(lat_rad) + 1 / math.cos(lat_rad)) / math.pi) / 2 * n)
    return x, y


def tile2quadkey(x, y, z):
    qk = []
    for i in range(z, 0, -1):
        d = 0
        mask = 1 << (i - 1)
        if x & mask: d += 1
        if y & mask: d += 2
        qk.append(str(d))
    return ''.join(qk)


def get_tiles_for_bounds(bounds, zoom):
    x1, y1 = deg2tile(bounds["north"], bounds["west"], zoom)
    x2, y2 = deg2tile(bounds["south"], bounds["east"], zoom)
    return [(zoom, x, y) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1)]


def get_tiles_for_points(points, zoom, radius=2):
    tiles = set()
    for lat, lng in points:
        cx, cy = deg2tile(lat, lng, zoom)
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                tiles.add((zoom, cx + dx, cy + dy))
    return list(tiles)


def make_url(pid, z, x, y):
    p = PROVIDERS[pid]
    url = p["url"]
    subs = p.get("subdomains", "")
    if subs:
        url = url.replace("{s}", subs[(x + y) % len(subs)])
    if p.get("quadkey"):
        url = url.replace("{q}", tile2quadkey(x, y, z))
    else:
        url = url.format(z=z, x=x, y=y)
    return url


async def download_one(session, sem, pid, z, x, y, output_dir, stats):
    out_path = Path(output_dir) / pid / str(z) / str(x) / f"{y}.jpg"
    if out_path.exists() and out_path.stat().st_size > 500:
        stats["cached"] += 1
        return

    url = make_url(pid, z, x, y)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    async with sem:
        for attempt in range(3):
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > 100:
                            out_path.write_bytes(data)
                            stats["new"] += 1
                            return
                    elif resp.status == 429:
                        await asyncio.sleep(2 + attempt * 2)
                        continue
                    else:
                        stats["errors"] += 1
                        return
            except (asyncio.TimeoutError, aiohttp.ClientError, OSError):
                if attempt < 2:
                    await asyncio.sleep(0.5 + attempt)
                continue
        stats["errors"] += 1


async def archive_provider(pid, tiles_by_zoom, output_dir):
    print(f"\n  {PROVIDERS[pid]['name']}")
    headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*"}
    connector = aiohttp.TCPConnector(limit=CONCURRENCY_PER_PROVIDER, ttl_dns_cache=300)
    sem = asyncio.Semaphore(CONCURRENCY_PER_PROVIDER)

    async with aiohttp.ClientSession(headers=headers, connector=connector) as session:
        for z in sorted(tiles_by_zoom.keys()):
            tiles = tiles_by_zoom[z]
            stats = {"new": 0, "cached": 0, "errors": 0}
            t0 = time.time()

            tasks = [download_one(session, sem, pid, z, x, y, output_dir, stats)
                     for z2, x, y in tiles]

            # Process in chunks and report progress
            chunk = 2000
            for i in range(0, len(tasks), chunk):
                batch = tasks[i:i + chunk]
                await asyncio.gather(*batch)
                elapsed = time.time() - t0
                done = min(i + chunk, len(tasks))
                rate = (stats["new"] + stats["cached"]) / elapsed if elapsed > 0 else 0
                if done < len(tasks):
                    print(f"    z{z}: {done}/{len(tiles)} ({rate:.0f}/s)", flush=True)

            elapsed = time.time() - t0
            rate = len(tiles) / elapsed if elapsed > 0 else 0
            print(f"    z{z}: {len(tiles):>6,} tiles in {elapsed:.0f}s ({rate:.0f}/s) — "
                  f"{stats['new']} new, {stats['cached']} cached, {stats['errors']} errors")


async def archive_all(provider_ids, tiles_by_zoom, output_dir):
    # Run ALL providers simultaneously
    await asyncio.gather(*[
        archive_provider(pid, tiles_by_zoom, output_dir)
        for pid in provider_ids
    ])


def build_tile_plan(zoom_range, site_points=None, candidate_points=None,
                    bounds=None, full_bbox=False):
    """Plan tiles per zoom.

    Default: full-bbox up to z18, point-targeted at z19+ (keeps high-zoom
    downloads bounded). When `full_bbox` is set (e.g. an explicit --bbox sweep),
    every requested zoom gets full-bounds coverage of `bounds`.
    """
    aoi = bounds or AOI
    tiles_by_zoom = {}
    for z in zoom_range:
        if full_bbox or z <= 18:
            tiles = get_tiles_for_bounds(aoi, z)
        else:
            pts = (site_points or []) + (candidate_points or [])
            tiles = get_tiles_for_points(pts, z, radius=2) if pts else []
        tiles_by_zoom[z] = tiles
    return tiles_by_zoom


def print_plan(tiles_by_zoom, providers):
    total = 0
    for z in sorted(tiles_by_zoom.keys()):
        count = len(tiles_by_zoom[z])
        total += count
        print(f"  z{z}: {count:>7,} tiles (~{count * 30 / 1024:.0f}MB)")
    print(f"  Total per provider: {total:>7,} tiles")
    print(f"  x{len(providers)} providers: {total * len(providers):>7,} tiles")
    print(f"  Estimated storage: {total * len(providers) * 30 / 1024 / 1024:.1f}GB")


def show_status(output_dir):
    print(f"\nTILE ARCHIVE STATUS — {output_dir}")
    print("=" * 60)
    total_files = 0
    total_bytes = 0
    for pid in PROVIDERS:
        pdir = Path(output_dir) / pid
        if not pdir.exists():
            print(f"  {pid}: (not started)")
            continue
        zooms = {}
        for f in pdir.rglob("*.jpg"):
            z = f.relative_to(pdir).parts[0]
            zooms[z] = zooms.get(z, 0) + 1
            total_bytes += f.stat().st_size
            total_files += 1
        print(f"  {pid}: {sum(zooms.values()):,} tiles ({total_bytes / 1024 / 1024:.1f}MB)")
        for z in sorted(zooms.keys(), key=int):
            print(f"    z{z}: {zooms[z]:,}")
    print(f"\n  Total: {total_files:,} tiles, {total_bytes / 1024 / 1024:.1f}MB")


def load_points():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    site_points = []
    try:
        from training_sites_database import get_all_sites
        b = AOI
        site_points = [(s["lat"], s["lng"]) for s in get_all_sites()
                       if b["south"] - 0.1 <= s["lat"] <= b["north"] + 0.1
                       and b["west"] - 0.1 <= s["lng"] <= b["east"] + 0.1]
    except ImportError:
        pass

    candidate_points = []
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for p in ["web/public/rf_candidates.json"]:
        fp = os.path.join(base, p)
        if os.path.exists(fp):
            data = json.load(open(fp))
            candidate_points.extend((d["lat"], d["lng"]) for d in data)

    rev_path = os.path.join(base, "ops/cycles/cycle-002/review/reviewed_detections.json")
    if os.path.exists(rev_path):
        rev = json.load(open(rev_path))
        for d in rev.get("detections", []):
            if d.get("status") in ("confirmed", "flagged"):
                site_points.append((d["lat"], d["lng"]))

    return site_points, candidate_points


def main():
    parser = argparse.ArgumentParser(description="Fast Tile Archiver (async)")
    parser.add_argument("command", nargs="?", default="run",
                        choices=["full", "run", "status"])
    parser.add_argument("--zoom", default=None)
    parser.add_argument("--provider", nargs="*", default=None,
                        choices=list(PROVIDERS.keys()))
    parser.add_argument("--output", default=OUTPUT_DIR)
    parser.add_argument("--bbox", default=None,
                        help="W,S,E,N — full-bounds sweep of this bbox at every "
                             "requested zoom (overrides the default AOI and the "
                             "z19+ point-targeting). E.g. 56.1,25.9,56.4,26.2")
    args = parser.parse_args()

    bounds = None
    if args.bbox:
        w, s, e, n = (float(v) for v in args.bbox.split(","))
        bounds = {"west": w, "south": s, "east": e, "north": n}

    if args.command == "status":
        show_status(args.output)
        return

    provider_ids = args.provider or list(PROVIDERS.keys())
    site_points, candidate_points = load_points()
    print(f"Sites: {len(site_points)}, Candidates: {len(candidate_points)}")

    if args.command == "full":
        zoom_range = range(13, 20)
    elif args.zoom:
        if "-" in args.zoom:
            a, b = map(int, args.zoom.split("-"))
            zoom_range = range(a, b + 1)
        else:
            zoom_range = [int(args.zoom)]
    else:
        zoom_range = range(13, 19)

    tiles_by_zoom = build_tile_plan(zoom_range, site_points, candidate_points,
                                    bounds=bounds, full_bbox=bool(bounds))
    print(f"\nProviders: {', '.join(provider_ids)} (ALL PARALLEL)")
    print(f"Concurrency: {CONCURRENCY_PER_PROVIDER} per provider = {CONCURRENCY_PER_PROVIDER * len(provider_ids)} total")
    print(f"\nPlan:")
    print_plan(tiles_by_zoom, provider_ids)

    t0 = time.time()
    asyncio.run(archive_all(provider_ids, tiles_by_zoom, args.output))
    elapsed = time.time() - t0

    print(f"\n{'='*60}")
    print(f"DONE in {elapsed/60:.1f} min")
    show_status(args.output)


if __name__ == "__main__":
    main()
