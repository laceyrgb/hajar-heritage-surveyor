#!/usr/bin/env python3
"""
Satellite Tile Archiver — Comprehensive
========================================
Downloads tiles from multiple providers at high zoom for the full survey AOI,
plus maximum zoom at every known site and candidate location.

Designed for long-running batch archival. Resume-safe (skips existing tiles).

Usage:
  python scripts/archive_tiles.py full          # Full archive: z13-18 AOI + z19 at sites
  python scripts/archive_tiles.py --zoom 17-18  # Specific zoom range
  python scripts/archive_tiles.py status         # Show archive stats
"""

import argparse, json, math, os, sys, time
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError
from concurrent.futures import ThreadPoolExecutor, as_completed

PROVIDERS = {
    "esri": {
        "name": "Esri World Imagery",
        "url": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "ext": "jpg",
    },
    "esri_clarity": {
        "name": "Esri Clarity (HR)",
        "url": "https://clarity.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "ext": "jpg",
    },
    "google_sat": {
        "name": "Google Satellite",
        "url": "https://mt{s}.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
        "ext": "jpg",
        "subdomains": "0123",
    },
    "bing": {
        "name": "Bing Aerial",
        "url": "https://ecn.t{s}.tiles.virtualearth.net/tiles/a{q}.jpeg?g=14205&mkt=en-US",
        "ext": "jpg",
        "subdomains": "0123",
        "quadkey": True,
    },
}

# Extended AOI — generous buffer around the RAK survey area
AOI = {"west": 56.0, "east": 56.4, "south": 25.8, "north": 26.2}

OUTPUT_DIR = "data/tile_archive"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
MAX_WORKERS = 12
DELAY_PER_TILE = 0.02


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
        if x & mask:
            d += 1
        if y & mask:
            d += 2
        qk.append(str(d))
    return ''.join(qk)


def get_tiles_for_bounds(bounds, zoom):
    x1, y1 = deg2tile(bounds["north"], bounds["west"], zoom)
    x2, y2 = deg2tile(bounds["south"], bounds["east"], zoom)
    tiles = []
    for x in range(x1, x2 + 1):
        for y in range(y1, y2 + 1):
            tiles.append((zoom, x, y))
    return tiles


def get_tiles_for_points(points, zoom, radius_tiles=2):
    tiles = set()
    for lat, lng in points:
        cx, cy = deg2tile(lat, lng, zoom)
        for dx in range(-radius_tiles, radius_tiles + 1):
            for dy in range(-radius_tiles, radius_tiles + 1):
                tiles.add((zoom, cx + dx, cy + dy))
    return list(tiles)


def download_tile(provider_id, z, x, y, output_dir):
    provider = PROVIDERS[provider_id]
    ext = provider.get("ext", "jpg")
    out_path = Path(output_dir) / provider_id / str(z) / str(x) / f"{y}.{ext}"

    if out_path.exists() and out_path.stat().st_size > 500:
        return "cached"

    url = provider["url"]
    subs = provider.get("subdomains", "")
    if subs:
        s = subs[(x + y) % len(subs)]
        url = url.replace("{s}", s)

    if provider.get("quadkey"):
        qk = tile2quadkey(x, y, z)
        url = url.replace("{q}", qk)
    else:
        url = url.format(z=z, x=x, y=y)

    out_path.parent.mkdir(parents=True, exist_ok=True)

    for attempt in range(3):
        try:
            req = Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "image/jpeg,image/png,*/*",
                "Referer": "https://www.google.com/maps",
            })
            with urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) < 100:
                return "empty"
            with open(out_path, "wb") as f:
                f.write(data)
            return "ok"
        except (URLError, HTTPError, TimeoutError, OSError):
            if attempt < 2:
                time.sleep(1 + attempt)
            continue
    return "error"


def archive_provider(pid, tiles_by_zoom, output_dir):
    print(f"\n  {PROVIDERS[pid]['name']}")
    provider_new = 0
    provider_cached = 0
    provider_errors = 0

    for z in sorted(tiles_by_zoom.keys()):
        tiles = tiles_by_zoom[z]
        cached = 0
        downloaded = 0
        errors = 0
        t0 = time.time()

        def do_download(tile):
            _, x, y = tile
            time.sleep(DELAY_PER_TILE)
            return download_tile(pid, z, x, y, output_dir)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(do_download, t): t for t in tiles}
            done = 0
            for future in as_completed(futures):
                result = future.result()
                if result == "cached":
                    cached += 1
                elif result == "ok":
                    downloaded += 1
                else:
                    errors += 1
                done += 1
                if done % 500 == 0:
                    elapsed = time.time() - t0
                    rate = done / elapsed if elapsed > 0 else 0
                    print(f"    z{z}: {done}/{len(tiles)} ({rate:.0f}/s) — {downloaded} new, {cached} cached", flush=True)

        elapsed = time.time() - t0
        rate = len(tiles) / elapsed if elapsed > 0 else 0
        print(f"    z{z}: {len(tiles):>6} tiles in {elapsed:.0f}s ({rate:.0f}/s) — {downloaded} new, {cached} cached, {errors} errors")
        provider_new += downloaded
        provider_cached += cached
        provider_errors += errors

    return provider_new, provider_cached, provider_errors


def build_tile_plan(zoom_range, site_points=None, candidate_points=None):
    """Build a dict of {zoom: [(z,x,y), ...]} for the full archive plan."""
    tiles_by_zoom = {}

    for z in zoom_range:
        if z <= 18:
            tiles = get_tiles_for_bounds(AOI, z)
        else:
            # z19+ only at specific locations
            pts = []
            if site_points:
                pts.extend(site_points)
            if candidate_points:
                pts.extend(candidate_points)
            if pts:
                tiles = get_tiles_for_points(pts, z, radius_tiles=2)
            else:
                tiles = []
        tiles_by_zoom[z] = tiles

    return tiles_by_zoom


def print_plan(tiles_by_zoom, providers):
    total = 0
    for z in sorted(tiles_by_zoom.keys()):
        count = len(tiles_by_zoom[z])
        total += count
        est_mb = count * 30 / 1024
        print(f"  z{z}: {count:>7,} tiles (~{est_mb:.0f}MB)")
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
            parts = f.relative_to(pdir).parts
            z = parts[0]
            zooms[z] = zooms.get(z, 0) + 1
            total_bytes += f.stat().st_size
            total_files += 1
        size = sum(f.stat().st_size for f in pdir.rglob("*.jpg"))
        print(f"  {pid}: {sum(zooms.values()):,} tiles ({size/1024/1024:.1f}MB)")
        for z in sorted(zooms.keys(), key=int):
            print(f"    z{z}: {zooms[z]:,}")
    print(f"\n  Total: {total_files:,} tiles, {total_bytes/1024/1024:.1f}MB")


def main():
    parser = argparse.ArgumentParser(description="Satellite Tile Archiver")
    parser.add_argument("command", nargs="?", default="run",
                        choices=["full", "run", "status"],
                        help="'full' = z13-18 AOI + z19 sites; 'status' = show stats")
    parser.add_argument("--zoom", default=None, help="Override zoom range, e.g. '17-18'")
    parser.add_argument("--provider", nargs="*", default=None,
                        choices=list(PROVIDERS.keys()))
    parser.add_argument("--output", default=OUTPUT_DIR)
    args = parser.parse_args()

    if args.command == "status":
        show_status(args.output)
        return

    provider_ids = args.provider or list(PROVIDERS.keys())

    # Load site locations for z19
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    site_points = []
    try:
        from training_sites_database import get_all_sites
        sites = get_all_sites()
        b = AOI
        site_points = [(s["lat"], s["lng"]) for s in sites
                       if b["south"] - 0.1 <= s["lat"] <= b["north"] + 0.1
                       and b["west"] - 0.1 <= s["lng"] <= b["east"] + 0.1]
        print(f"Training sites in extended AOI: {len(site_points)}")
    except ImportError:
        pass

    candidate_points = []
    cand_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "web", "public", "rf_candidates.json")
    if os.path.exists(cand_path):
        data = json.load(open(cand_path))
        candidate_points = [(d["lat"], d["lng"]) for d in data]
        print(f"RF candidate locations: {len(candidate_points)}")

    # Also load reviewed confirmed+flagged
    review_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "ops", "cycles", "cycle-002", "review", "reviewed_detections.json")
    if os.path.exists(review_path):
        rev = json.load(open(review_path))
        dets = rev.get("detections", [])
        confirmed_flagged = [(d["lat"], d["lng"]) for d in dets
                             if d.get("status") in ("confirmed", "flagged")]
        site_points.extend(confirmed_flagged)
        print(f"Confirmed+flagged sites: {len(confirmed_flagged)}")

    if args.command == "full":
        zoom_range = range(13, 20)  # z13-19
    elif args.zoom:
        if "-" in args.zoom:
            z_start, z_end = map(int, args.zoom.split("-"))
            zoom_range = range(z_start, z_end + 1)
        else:
            zoom_range = [int(args.zoom)]
    else:
        zoom_range = range(13, 19)  # z13-18 default

    print(f"\nProviders: {', '.join(provider_ids)}")
    print(f"Zoom range: z{min(zoom_range)}-z{max(zoom_range)}")

    tiles_by_zoom = build_tile_plan(zoom_range, site_points, candidate_points)
    print(f"\nArchive plan:")
    print_plan(tiles_by_zoom, provider_ids)

    print(f"\n{'='*60}")
    print("DOWNLOADING")
    print(f"{'='*60}")

    grand_new = 0
    grand_cached = 0
    t_start = time.time()

    for pid in provider_ids:
        new, cached, errors = archive_provider(pid, tiles_by_zoom, args.output)
        grand_new += new
        grand_cached += cached

    elapsed = time.time() - t_start
    print(f"\n{'='*60}")
    print(f"COMPLETE: {grand_new:,} new + {grand_cached:,} cached in {elapsed/60:.1f} min")
    show_status(args.output)


if __name__ == "__main__":
    main()
