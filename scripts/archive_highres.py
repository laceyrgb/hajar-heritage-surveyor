#!/usr/bin/env python3
"""
High-Resolution Targeted Tile Archiver
======================================
Downloads Google Satellite z20-z21 tiles (genuine native high-res, ~0.13m and
~0.067m/pixel at 25°N) around points of interest — candidates and reviewed sites.

Probing showed Google retains real imagery at z20/z21 over the RAK foothills
while Bing/Esri collapse to blank/upscaled tiles above z18-19. This archiver
targets only points-of-interest (not the full AOI) to keep the download bounded.

For academic / research use — imagery cached locally and served via serve_tiles.py.

Usage:
  python scripts/archive_highres.py            # all candidates + reviewed sites
  python scripts/archive_highres.py --zoom 20  # z20 only
  python scripts/archive_highres.py status
"""

import argparse, json, math, os, time
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError
from concurrent.futures import ThreadPoolExecutor, as_completed

OUTPUT_DIR = "data/tile_archive/google_sat"  # extends existing Google cache
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
GOOGLE_URL = "https://mt{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}"
MAX_WORKERS = 8
DELAY = 0.03


def deg2tile(lat, lng, zoom):
    lat_rad = math.radians(lat)
    n = 2 ** zoom
    x = int((lng + 180) / 360 * n)
    y = int((1 - math.log(math.tan(lat_rad) + 1 / math.cos(lat_rad)) / math.pi) / 2 * n)
    return x, y


def collect_points():
    """Gather all candidate + reviewed-site coordinates as points of interest."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    points = []

    candidate_files = [
        "web/public/candidates_mountain.json",
        "web/public/candidates_submerged.json",
        "web/public/rf_candidates.json",
    ]
    for f in candidate_files:
        fp = os.path.join(base, f)
        if os.path.exists(fp):
            data = json.load(open(fp))
            points.extend((d["lat"], d["lng"]) for d in data)

    review_fp = os.path.join(base, "ops/cycles/cycle-002/review/reviewed_all_rounds.json")
    if os.path.exists(review_fp):
        rev = json.load(open(review_fp))
        for d in rev.get("detections", []):
            if d.get("status") in ("confirmed", "flagged"):
                points.append((d["lat"], d["lng"]))

    # Dedupe to ~4-decimal precision (~11m)
    seen = set()
    unique = []
    for lat, lng in points:
        key = (round(lat, 4), round(lng, 4))
        if key not in seen:
            seen.add(key)
            unique.append((lat, lng))
    return unique


def tiles_for_points(points, zoom, radius=3):
    """All tiles within `radius` tiles of each point at the given zoom."""
    tiles = set()
    for lat, lng in points:
        cx, cy = deg2tile(lat, lng, zoom)
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                tiles.add((zoom, cx + dx, cy + dy))
    return list(tiles)


def download_tile(z, x, y, output_dir):
    out_path = Path(output_dir) / str(z) / str(x) / f"{y}.jpg"
    if out_path.exists() and out_path.stat().st_size > 500:
        return "cached"
    s = (x + y) % 4
    url = GOOGLE_URL.format(s=s, x=x, y=y, z=z)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": UA, "Referer": "https://www.google.com/maps"})
            with urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) < 500:
                return "blank"
            out_path.write_bytes(data)
            return "ok"
        except (URLError, HTTPError, TimeoutError, OSError):
            if attempt < 2:
                time.sleep(0.5 + attempt)
    return "error"


def archive(zooms, radius=3):
    points = collect_points()
    print(f"Points of interest: {len(points)} (candidates + confirmed/flagged sites)")

    all_tiles = {}
    for z in zooms:
        all_tiles[z] = tiles_for_points(points, z, radius)

    total = sum(len(t) for t in all_tiles.values())
    est_mb = total * 12 / 1024
    print(f"Tiles to fetch: {total:,} (~{est_mb:.0f}MB at ~12KB/tile)")
    print(f"Radius: {radius} tiles around each point\n")

    for z in sorted(all_tiles.keys()):
        tiles = all_tiles[z]
        new = cached = blank = errors = 0
        t0 = time.time()

        def do(tile):
            _, x, y = tile
            time.sleep(DELAY)
            return download_tile(z, x, y, OUTPUT_DIR)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(do, t): t for t in tiles}
            done = 0
            for fut in as_completed(futures):
                r = fut.result()
                if r == "ok": new += 1
                elif r == "cached": cached += 1
                elif r == "blank": blank += 1
                else: errors += 1
                done += 1
                if done % 1000 == 0:
                    rate = done / (time.time() - t0)
                    print(f"  z{z}: {done}/{len(tiles)} ({rate:.0f}/s) — {new} new, {cached} cached, {blank} blank", flush=True)

        elapsed = time.time() - t0
        print(f"  z{z}: {len(tiles):,} tiles in {elapsed:.0f}s — {new} new, {cached} cached, {blank} blank, {errors} err")


def show_status():
    base = Path(OUTPUT_DIR)
    if not base.exists():
        print("No Google archive yet")
        return
    zooms = {}
    total_bytes = 0
    for f in base.rglob("*.jpg"):
        z = f.relative_to(base).parts[0]
        zooms[z] = zooms.get(z, 0) + 1
        total_bytes += f.stat().st_size
    print(f"Google archive: {sum(zooms.values()):,} tiles, {total_bytes/1024/1024:.0f}MB")
    for z in sorted(zooms.keys(), key=int):
        print(f"  z{z}: {zooms[z]:,}")


def main():
    parser = argparse.ArgumentParser(description="High-res targeted Google tile archiver")
    parser.add_argument("command", nargs="?", default="run", choices=["run", "status"])
    parser.add_argument("--zoom", type=int, nargs="*", default=[20, 21])
    parser.add_argument("--radius", type=int, default=3, help="Tiles around each point")
    args = parser.parse_args()

    if args.command == "status":
        show_status()
    else:
        archive(args.zoom, args.radius)
        print("\nDone. Tiles served via serve_tiles.py at /tiles/google_sat/{z}/{x}/{y}.jpg")
        print("In the dashboard, 'Archive: Google' now covers z20-21 at all sites.")


if __name__ == "__main__":
    main()
