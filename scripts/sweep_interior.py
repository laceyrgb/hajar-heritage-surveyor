#!/usr/bin/env python3
"""Full-interior z20 sweep — parallel, terrain-pre-gated, resumable.

Sweeps the house detector over every z20-covered, terrain-suitable 68m window
of the Musandam interior, gates detections by the water-prior terrain mask,
dedupes, and writes a checkpointed detection stream. A separate build step
(build_review_set) turns the raw detections into a reviewable candidate file
ranked by proximity to known sites, with known sites seeded as tier-S anchors.

Uses the tested cores (house_detect, water_prior); this script is orchestration.

Usage:
  python scripts/sweep_interior.py            # run (resumes if checkpoint exists)
  python scripts/sweep_interior.py --bbox 56.1,25.9,56.4,26.1
"""
import argparse, json, math, os, sys, time
import multiprocessing as mp
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rasterio
import water_prior as wp
import house_detect as hd
import generate_candidate_chips as gc
import training_sites_database as tdb

CHIP_M = 68.0
M_LAT = 111320.0


def enumerate_windows(bbox):
    step_lat = CHIP_M / M_LAT
    wins = []
    lat = bbox["s"]
    while lat < bbox["n"]:
        m_lng = M_LAT * math.cos(math.radians(lat))
        step_lng = CHIP_M / m_lng
        lng = bbox["w"]
        while lng < bbox["e"]:
            wins.append((round(lat, 6), round(lng, 6)))
            lng += step_lng
        lat += step_lat
    return wins


def windows_around_known(radius_m):
    """Non-overlapping 68m windows tiling a `radius_m` box around each known
    settlement site — targeted sweep for the highest-value ground-truthing area
    (new sites cluster near known ones)."""
    sites = [s for s in tdb.get_all_sites()
             if s.get("category_name") == "stone_settlement" or s.get("category") == 0]
    wins = set()
    for s in sites:
        d_lat = radius_m / M_LAT
        d_lng = radius_m / (M_LAT * math.cos(math.radians(s["lat"])))
        bbox = {"s": s["lat"] - d_lat, "n": s["lat"] + d_lat,
                "w": s["lng"] - d_lng, "e": s["lng"] + d_lng}
        for w in enumerate_windows(bbox):
            wins.add(w)
    return sorted(wins)


def _worker(args):
    """Detect in one window. Returns (lat,lng, list-of-detection-dicts)."""
    lat, lng = args
    gc.CHIP_M = CHIP_M
    mpp = CHIP_M / gc.OUT_PX
    src, zoom = gc.pick_source(lat, lng)
    if src is None or zoom < 20:
        return (lat, lng, None)            # no z20 here
    img, win = gc.stitch_window(lat, lng, src, zoom)
    if img is None:
        return (lat, lng, None)
    dets = hd.detect_rectangles_segments(np.array(img), mpp=mpp)
    if not dets:
        return (lat, lng, [])
    m_lng = M_LAT * math.cos(math.radians(lat))
    o_lat = lat + (CHIP_M / 2) / M_LAT
    o_lng = lng - (CHIP_M / 2) / m_lng
    out = []
    for d in dets:
        poly = hd.pixel_box_to_lnglat(d.box_px, o_lng, o_lat, mpp)
        cx = sum(p[0] for p in poly[:-1]) / 4
        cy = sum(p[1] for p in poly[:-1]) / 4
        out.append({"lat": round(cy, 6), "lng": round(cx, 6),
                    "length_m": d.length_m, "width_m": d.width_m,
                    "area_m2": d.area_m2, "score": d.score, "poly": poly})
    return (lat, lng, out)


def run(windows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    det_jsonl = os.path.join(out_dir, "detections.jsonl")
    ckpt = os.path.join(out_dir, "checkpoint.json")
    # terrain pre-gate: keep only suitable windows
    ds = rasterio.open("data/terrain/elevation.tif")
    dem = ds.read(1).astype(float)
    inv = ~ds.transform
    suit = wp.terrain_suitability(dem, 30.0)

    def suitable(lat, lng):
        col, row = inv * (lng, lat)
        ci, ri = int(col), int(row)
        h, w = suit.shape
        return 0 <= ri < h and 0 <= ci < w and suit[ri, ci] > 0

    wins = [(la, ln) for la, ln in windows if suitable(la, ln)]
    done = set()
    if os.path.exists(ckpt):
        done = set(tuple(x) for x in json.load(open(ckpt))["done"])
        print(f"resuming: {len(done)} windows already done", flush=True)
    todo = [w for w in wins if w not in done]
    print(f"suitable windows: {len(wins)}  todo: {len(todo)}", flush=True)

    cores = max(1, mp.cpu_count() - 2)
    t0 = time.time()
    det_f = open(det_jsonl, "a")
    processed = 0
    ckpt_every = 500
    with mp.Pool(cores) as pool:
        for lat, lng, dets in pool.imap_unordered(_worker, todo, chunksize=16):
            done.add((lat, lng))
            if dets:
                for d in dets:
                    det_f.write(json.dumps(d) + "\n")
            processed += 1
            if processed % ckpt_every == 0:
                det_f.flush()
                json.dump({"done": list(done)}, open(ckpt, "w"))
                rate = processed / (time.time() - t0)
                eta = (len(todo) - processed) / rate / 60
                print(f"  {processed}/{len(todo)} ({rate:.0f}/s) ETA {eta:.0f}min", flush=True)
    det_f.close()
    json.dump({"done": list(done)}, open(ckpt, "w"))
    print(f"DONE sweep in {(time.time()-t0)/60:.1f}min — detections in {det_jsonl}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bbox", default="56.1,25.9,56.4,26.1")
    ap.add_argument("--around-known", type=float, default=None,
                    help="targeted mode: sweep this radius (m) around each known site")
    ap.add_argument("--out", default="data/interior_sweep", help="output dir")
    a = ap.parse_args()
    if a.around_known:
        wins = windows_around_known(a.around_known)
        print(f"targeted: {len(wins)} windows around known sites (r={a.around_known:.0f}m)", flush=True)
    else:
        w, s, e, n = (float(v) for v in a.bbox.split(","))
        wins = enumerate_windows({"w": w, "s": s, "e": e, "n": n})
    run(wins, a.out)


if __name__ == "__main__":
    main()
