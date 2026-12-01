#!/usr/bin/env python3
"""
Binary Classifier Inference — Scan tiles for archaeology
=========================================================
Uses the trained ResNet18 classifier to score every 256px patch
across all tiles and output a ranked candidate list.

Usage:
  python scripts/classify_patches.py
  python scripts/classify_patches.py --threshold 0.7 --output candidates.json
"""

import argparse, json, os, sys
import numpy as np
from pathlib import Path
from PIL import Image
import torch
import torch.nn as nn
from torchvision import transforms, models
import rasterio


def load_model(model_path):
    model = models.resnet18(weights=None)
    model.fc = nn.Sequential(
        nn.Dropout(0.3), nn.Linear(512, 128), nn.ReLU(),
        nn.Dropout(0.2), nn.Linear(128, 1),
    )
    model.load_state_dict(torch.load(model_path, map_location="cpu"))
    model.eval()
    return model


def scan_tiles(model, tiles_dir, chip_size=256, stride=128, device="cpu"):
    transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    
    model = model.to(device)
    tiles_dir = Path(tiles_dir)
    results = []
    
    for tif_path in sorted(tiles_dir.glob("*.tif")):
        with rasterio.open(tif_path) as ds:
            img = ds.read()
            if img.max() < 10:
                continue
            h, w = img.shape[1], img.shape[2]
            bounds = ds.bounds
            
            for y in range(0, h - chip_size + 1, stride):
                for x in range(0, w - chip_size + 1, stride):
                    chip = img[:3, y:y+chip_size, x:x+chip_size]
                    if chip.max() < 10:
                        continue
                    
                    rgb = chip.transpose(1, 2, 0)
                    rgb = np.clip(rgb/10000*255, 0, 255).astype(np.uint8)
                    
                    tensor = transform(Image.fromarray(rgb)).unsqueeze(0).to(device)
                    with torch.no_grad():
                        score = torch.sigmoid(model(tensor)).item()
                    
                    cl = bounds.left + (x/w)*(bounds.right - bounds.left)
                    cr = bounds.left + ((x+chip_size)/w)*(bounds.right - bounds.left)
                    ct = bounds.top - (y/h)*(bounds.top - bounds.bottom)
                    cb = bounds.top - ((y+chip_size)/h)*(bounds.top - bounds.bottom)
                    
                    results.append({
                        'tile': tif_path.name,
                        'score': round(score, 4),
                        'center_lat': round((ct + cb) / 2, 6),
                        'center_lng': round((cl + cr) / 2, 6),
                        'bounds': {
                            'north': round(ct, 6), 'south': round(cb, 6),
                            'west': round(cl, 6), 'east': round(cr, 6),
                        },
                        'pixel_x': x, 'pixel_y': y,
                    })
    
    results.sort(key=lambda r: r['score'], reverse=True)
    return results


def apply_terrain_filter(results, terrain_dir="data/terrain"):
    """Remove candidates on uninhabitable terrain using the DEM-based mask."""
    mask_path = os.path.join(terrain_dir, "habitable_mask.tif")
    if not os.path.exists(mask_path):
        print(f"  No terrain mask at {mask_path} — skipping filter")
        return results, []

    import rasterio
    with rasterio.open(mask_path) as ds:
        mask = ds.read(1)
        transform = ds.transform

    slope_path = os.path.join(terrain_dir, "slope.tif")
    slope_data = None
    if os.path.exists(slope_path):
        with rasterio.open(slope_path) as ds:
            slope_data = ds.read(1).astype(float)

    passed = []
    filtered = []
    for r in results:
        lat, lng = r['center_lat'], r['center_lng']
        col = int((lng - transform.c) / transform.a)
        row = int((lat - transform.f) / transform.e)
        if 0 <= row < mask.shape[0] and 0 <= col < mask.shape[1]:
            if mask[row, col]:
                slope_val = float(slope_data[row, col]) if slope_data is not None else None
                r['terrain_slope'] = round(slope_val, 1) if slope_val else None
                passed.append(r)
            else:
                slope_val = float(slope_data[row, col]) if slope_data is not None else None
                filtered.append((r, f"slope={slope_val:.0f}°" if slope_val else "uninhabitable"))
        else:
            filtered.append((r, "outside DEM coverage"))
    return passed, filtered


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="runs/classifier/best.pt")
    parser.add_argument("--tiles", default="ops/cycles/cycle-002/imagery")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--output", default="ops/cycles/cycle-002/inference/classifier_candidates.json")
    parser.add_argument("--top", type=int, default=20, help="Show top N candidates")
    parser.add_argument("--terrain-filter", action="store_true", default=True,
                        help="Apply terrain habitability filter (default: on)")
    parser.add_argument("--no-terrain-filter", dest="terrain_filter", action="store_false")
    parser.add_argument("--terrain-dir", default="data/terrain")
    args = parser.parse_args()

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    print(f"Device: {device}")
    print(f"Model: {args.model}")

    model = load_model(args.model)
    results = scan_tiles(model, args.tiles, device=device)

    total = len(results)
    hits = [r for r in results if r['score'] >= args.threshold]
    print(f"\nScanned {total} patches across tiles")
    print(f"Candidates above {args.threshold}: {len(hits)} ({len(hits)/max(total,1)*100:.1f}%)")

    if args.terrain_filter:
        print(f"\nApplying terrain habitability filter...")
        hits, terrain_filtered = apply_terrain_filter(hits, args.terrain_dir)
        print(f"  Terrain filter: {len(terrain_filtered)} removed, {len(hits)} surviving")
        if terrain_filtered:
            for r, reason in terrain_filtered[:5]:
                print(f"    removed: score={r['score']:.3f} ({r['center_lat']:.4f}, {r['center_lng']:.4f}) — {reason}")
            if len(terrain_filtered) > 5:
                print(f"    ... and {len(terrain_filtered)-5} more")
    
    # Show top hits
    print(f"\n{'='*70}")
    print(f"TOP {args.top} CANDIDATES:")
    print(f"{'Rank':<5} {'Score':<8} {'Lat':<12} {'Lng':<12} {'Tile'}")
    print("-" * 70)
    for i, r in enumerate(results[:args.top]):
        marker = " ★" if r['score'] >= args.threshold else ""
        print(f"{i+1:<5} {r['score']:.4f}   {r['center_lat']:<12} {r['center_lng']:<12} {r['tile']}{marker}")
    
    # Cluster top hits (nearby patches)
    high_hits = [r for r in results if r['score'] >= args.threshold]
    clusters = []
    used = set()
    for i, r1 in enumerate(high_hits):
        if i in used:
            continue
        cluster = [r1]
        used.add(i)
        for j, r2 in enumerate(high_hits):
            if j in used:
                continue
            dist = ((r1['center_lat'] - r2['center_lat'])**2 + (r1['center_lng'] - r2['center_lng'])**2)**0.5
            if dist < 0.008:  # ~900m
                cluster.append(r2)
                used.add(j)
        if len(cluster) >= 1:
            avg_score = sum(r['score'] for r in cluster) / len(cluster)
            avg_lat = sum(r['center_lat'] for r in cluster) / len(cluster)
            avg_lng = sum(r['center_lng'] for r in cluster) / len(cluster)
            clusters.append({
                'patches': len(cluster),
                'avg_score': round(avg_score, 4),
                'center_lat': round(avg_lat, 6),
                'center_lng': round(avg_lng, 6),
            })
    
    clusters.sort(key=lambda c: c['avg_score'], reverse=True)
    
    print(f"\n{'='*70}")
    print(f"TOP CANDIDATE CLUSTERS (nearby patches grouped):")
    for i, c in enumerate(clusters[:10]):
        print(f"  {i+1}. Score={c['avg_score']:.4f}  Patches={c['patches']}  "
              f"({c['center_lat']:.5f}, {c['center_lng']:.5f})")
    
    # Save results
    os.makedirs(os.path.dirname(args.output) if os.path.dirname(args.output) else '.', exist_ok=True)
    with open(args.output, 'w') as f:
        json.dump({'threshold': args.threshold, 'total_patches': total,
                    'candidates': len(hits), 'results': results}, f, indent=2)
    print(f"\nFull results saved to: {args.output}")


if __name__ == "__main__":
    main()
