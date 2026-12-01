#!/usr/bin/env python3
"""corona_acquire.py — search/download declassified CORONA over the proving ground.

CORONA / ARGON / KH-7 / KH-9 declassified imagery is PUBLIC DOMAIN and free via
the USGS M2M API. Defaults to the RAK/Musandam proving-ground bbox. Writes a
source registry (provenance + georef lifecycle) to
data/historical/corona/source_registry.json.

PREREQUISITES (one-time, free): see OPENCLAW_RUNBOOK.md (USGS ERS account +
M2M access + application token in USGS_USERNAME / USGS_TOKEN).
"""

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

from historical import registry as reg

M2M = "https://m2m.cr.usgs.gov/api/api/json/stable/"
OUT_DIR = Path("data/historical/corona")
RAW_DIR = OUT_DIR / "raw"
# Concerned area: the eastern Hajar corridor — west, south, east, north
# (config.yaml aoi.concerned_area). Unions the RAK proving ground, the Musandam
# mountain interior, and the Kalba/Khatm Al Melaha east coast. This is the
# operational CORONA target; aoi.proving_ground is the smaller georef-validation
# subset within it.
DEFAULT_BBOX = [55.8, 24.9, 56.5, 26.2]
DEFAULT_DATASETS = ["corona2", "declassii", "declassiii"]


def api(endpoint, payload, token=None):
    """POST a JSON request to the M2M API; return the parsed `data` field."""
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(M2M + endpoint, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Auth-Token", token)
    with urllib.request.urlopen(req, timeout=120) as resp:
        out = json.loads(resp.read().decode("utf-8"))
    if out.get("errorCode"):
        raise RuntimeError(f"{endpoint} -> {out['errorCode']}: {out.get('errorMessage')}")
    return out.get("data")


def login():
    user, tok = os.environ.get("USGS_USERNAME"), os.environ.get("USGS_TOKEN")
    if not user or not tok:
        raise SystemExit(
            "Set USGS_USERNAME and USGS_TOKEN (see header for the one-time setup)."
        )
    # login-token exchanges an application token for a session API key.
    return api("login-token", {"username": user, "token": tok})


PAGE_SIZE = 100


def search(token, dataset, bbox, max_results=10000):
    """Page through ALL scenes intersecting bbox.

    M2M scene-search returns at most one page; for a large AOI (e.g. the whole
    UAE) the hits exceed one page, so we follow `nextRecord` until exhausted.
    `max_results` is a safety ceiling, not the expected count — if it's reached
    the caller should warn that more frames may exist (see main()).
    """
    w, s, e, n = bbox
    results = []
    starting = 1
    while len(results) < max_results:
        payload = {
            "datasetName": dataset,
            "maxResults": min(PAGE_SIZE, max_results - len(results)),
            "startingNumber": starting,
            "sceneFilter": {
                "spatialFilter": {
                    "filterType": "mbr",
                    "lowerLeft": {"latitude": s, "longitude": w},
                    "upperRight": {"latitude": n, "longitude": e},
                }
            },
        }
        data = api("scene-search", payload, token) or {}
        batch = data.get("results", [])
        results.extend(batch)
        total = data.get("totalHits") or 0
        next_record = data.get("nextRecord")
        # Stop when the page is empty, the API offers no next cursor, or we've
        # collected every hit. The empty/no-cursor guards prevent an infinite loop.
        if not batch or not next_record or len(results) >= total:
            break
        starting = next_record
    return results


def download(token, dataset, entity_ids):
    """Resolve product download URLs and fetch the files."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    opts = api("download-options", {"datasetName": dataset, "entityIds": entity_ids}, token)
    downloads = [
        {"entityId": o["entityId"], "productId": o["id"]}
        for o in (opts or [])
        if o.get("available")
    ]
    if not downloads:
        print(f"  [{dataset}] no downloadable products available")
        return 0
    req = api("download-request", {"downloads": downloads}, token)
    ready = (req or {}).get("availableDownloads", [])
    # Some products need preparation; poll download-retrieve for the rest.
    if (req or {}).get("preparingDownloads"):
        for _ in range(10):
            time.sleep(15)
            more = api("download-retrieve", {"label": req.get("label")}, token) or {}
            ready += more.get("available", [])
            if more.get("available"):
                break
    got = 0
    for d in ready:
        url = d.get("url")
        if not url:
            continue
        fname = RAW_DIR / (d.get("displayId") or d.get("entityId") or f"scene_{got}")
        fname = fname.with_suffix(".tgz")
        print(f"  downloading {fname.name} ...")
        urllib.request.urlretrieve(url, fname)
        got += 1
    return got


def build_registry_from_results(registry, results, dataset, downloaded=False):
    """Append a registry row per scene result. Pure; no network."""
    for scene in results:
        reg.append_frame(registry, reg.scene_to_registry_row(scene, dataset, downloaded))
    return registry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", nargs=4, type=float, default=DEFAULT_BBOX,
                    metavar=("W", "S", "E", "N"))
    ap.add_argument("--datasets", nargs="+", default=DEFAULT_DATASETS)
    ap.add_argument("--max-results", type=int, default=10000,
                    help="Safety ceiling on frames per dataset (search pages through all hits)")
    ap.add_argument("--download", action="store_true", help="also download scenes")
    args = ap.parse_args()

    token = login()
    print(f"Logged in. AOI bbox={args.bbox}  datasets={args.datasets}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    registry = reg.load_registry(OUT_DIR / "source_registry.json")
    manifest = {"bbox": args.bbox, "datasets": {}}
    for ds in args.datasets:
        try:
            results = search(token, ds, args.bbox, args.max_results)
        except RuntimeError as e:
            print(f"  [{ds}] search failed: {e}")
            manifest["datasets"][ds] = {"error": str(e)}
            continue
        print(f"  [{ds}] {len(results)} scenes over AOI")
        if len(results) >= args.max_results:
            print(f"  [{ds}] WARNING: hit the --max-results ceiling ({args.max_results}); "
                  "more frames may exist — re-run with a higher --max-results to be exhaustive.")
        downloaded = bool(args.download and results)
        # Catalogue every found frame as not-yet-downloaded; actual download
        # status is reflected by file presence in raw/, not stamped before the fetch.
        build_registry_from_results(registry, results, ds, downloaded=False)
        manifest["datasets"][ds] = {
            "count": len(results),
            "scenes": [
                {"entityId": r.get("entityId"), "displayId": r.get("displayId"),
                 "acquisitionDate": (r.get("temporalCoverage") or {}).get("startDate"),
                 "browse": [b.get("browsePath") for b in (r.get("browse") or [])]}
                for r in results
            ],
        }
        if downloaded:
            ids = [r["entityId"] for r in results]
            n = download(token, ds, ids)
            print(f"  [{ds}] downloaded {n} files -> {RAW_DIR}")

    reg.save_registry(registry, OUT_DIR / "source_registry.json")
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    api("logout", {}, token)
    total = sum(d.get("count", 0) for d in manifest["datasets"].values())
    print(f"\n{total} declassified scenes catalogued -> {OUT_DIR/'source_registry.json'}")
    if not args.download:
        print("Re-run with --download to fetch the scene files into raw/.")


if __name__ == "__main__":
    main()
