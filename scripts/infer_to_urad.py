#!/usr/bin/env python3
"""
Hajar → URAD Inference Pipeline
================================
Runs YOLOv8 inference on satellite imagery tiles and imports detections
into the URAD landscape_features database for human review.

Usage:
  python scripts/infer_to_urad.py --model runs/detect/hajar_v3/weights/best.pt
  python scripts/infer_to_urad.py --model best.pt --tiles ops/cycles/cycle-002/imagery --conf 0.15

Flow:
  1. Load trained YOLO model
  2. For each GeoTIFF tile: slice into overlapping chips, run inference
  3. Convert detections from pixel → geographic coordinates
  4. Insert high-confidence detections into URAD landscape_features
  5. Generate a review queue JSON for the Hajar dashboard
"""

import argparse, json, os, sys
import numpy as np
from pathlib import Path
from PIL import Image
import rasterio

# ---------------------------------------------------------------------------
# URAD Import
# ---------------------------------------------------------------------------

CATEGORY_TO_URAD = {
    0: ('field_system', 'URAD-LF'),       # stone_settlement
    1: ('terraced_field', 'URAD-LF'),     # terraced_field
    2: ('aflaj_channel', 'URAD-AF'),      # falaj_channel
    3: ('field_system', 'URAD-LF'),       # burial_cairn → generic
    4: ('field_system', 'URAD-LF'),       # watchtower → generic
    5: ('field_system', 'URAD-LF'),       # rock_art_site → generic
}

def import_to_urad(detections, dry_run=False):
    """Insert detections into URAD MySQL database."""
    import mysql.connector
    
    if dry_run:
        print(f"[DRY RUN] Would import {len(detections)} detections to URAD")
        return len(detections)
    
    conn = mysql.connector.connect(
        host='localhost', port=3306,
        user='root', password='root',
        database='urad'
    )
    cursor = conn.cursor()
    
    # Get current max ID for feature code generation
    cursor.execute("SELECT COUNT(*) FROM landscape_features")
    existing = cursor.fetchone()[0]
    
    imported = 0
    for i, det in enumerate(detections):
        feature_type, code_prefix = CATEGORY_TO_URAD.get(det['class_id'], ('field_system', 'URAD-LF'))
        feature_code = f"{code_prefix}-AI-{existing + i + 1:04d}"
        
        lat = det['lat']
        lng = det['lng']
        region = 'Ras Al Khaimah' if lat > 25.5 else 'Hajar Mountains'
        sub_region = 'RAK Foothills' if lat > 25.8 else None
        
        cursor.execute("""
            INSERT INTO landscape_features
            (featureCode, featureType, name, region, subRegion, latExact, lngExact, areaM2, `condition`,
             constructionMaterial, waterSource, occupationPeriod, threatFactors)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            feature_code, feature_type,
            f"AI: {det['class_name']} ({det['confidence']:.0%})",
            region, sub_region,
            lat, lng,
            2500,  # default 50m x 50m
            'Unknown',
            'Unknown', 'Unknown', 'Unknown',
            f"AI detection, confidence={det['confidence']:.3f}, tile={det.get('tile','?')}"
        ))
        imported += 1
    
    conn.commit()
    cursor.close()
    conn.close()
    print(f"Imported {imported} AI detections into URAD landscape_features")
    return imported


# ---------------------------------------------------------------------------
# Inference
# ---------------------------------------------------------------------------

def run_inference(model_path, tiles_dir, conf_threshold=0.15, chip_size=256, stride=128, 
                  import_to_db=True, dry_run=False):
    """Run YOLO inference on all tiles and return detections."""
    from ultralytics import YOLO
    
    model = YOLO(model_path)
    tiles_dir = Path(tiles_dir)
    all_detections = []
    
    for tif_path in sorted(tiles_dir.glob("*.tif")):
        with rasterio.open(tif_path) as ds:
            img = ds.read()
            if img.max() < 10:
                continue
            h, w = img.shape[1], img.shape[2]
            bounds = ds.bounds
            
            for y in range(0, h - chip_size + 1, stride):
                for x in range(0, w - chip_size + 1, stride):
                    chip = img[:, y:y+chip_size, x:x+chip_size]
                    if chip.max() < 10:
                        continue
                    
                    rgb = chip[:3].transpose(1, 2, 0)
                    rgb = np.clip(rgb/10000*255, 0, 255).astype(np.uint8)
                    
                    # Save temp PNG for YOLO
                    tmp = Path("/tmp") / f"_hajar_infer_{os.getpid()}.png"
                    Image.fromarray(rgb).save(tmp)
                    
                    results = model(tmp, conf=conf_threshold, imgsz=256, verbose=False)
                    
                    for r in results:
                        boxes = r.boxes
                        if boxes is None:
                            continue
                        for box in boxes:
                            cls_id = int(box.cls[0])
                            conf = float(box.conf[0])
                            xyxy = box.xyxy[0].tolist()
                            
                            # Pixel → geographic
                            cl = bounds.left + (x/w)*(bounds.right - bounds.left)
                            cr = bounds.left + ((x+chip_size)/w)*(bounds.right - bounds.left)
                            ct = bounds.top - (y/h)*(bounds.top - bounds.bottom)
                            cb = bounds.top - ((y+chip_size)/h)*(bounds.top - bounds.bottom)
                            
                            cx_px = (xyxy[0] + xyxy[2]) / 2
                            cy_px = (xyxy[1] + xyxy[3]) / 2
                            
                            lng_center = bounds.left + ((x + cx_px)/w)*(bounds.right - bounds.left)
                            lat_center = bounds.top - ((y + cy_px)/h)*(bounds.top - bounds.bottom)
                            
                            all_detections.append({
                                'class_id': cls_id,
                                'class_name': model.names[cls_id],
                                'confidence': round(conf, 4),
                                'lat': round(lat_center, 6),
                                'lng': round(lng_center, 6),
                                'tile': tif_path.name,
                                'bbox_px': [round(v, 1) for v in xyxy],
                            })
                    
                    tmp.unlink(missing_ok=True)
    
    all_detections.sort(key=lambda d: d['confidence'], reverse=True)
    print(f"Inference: {len(all_detections)} detections across {len(list(tiles_dir.glob('*.tif')))} tiles")
    
    if import_to_db and all_detections:
        imported = import_to_urad(all_detections, dry_run=dry_run)
        print(f"URAD: {imported} records inserted")
    
    return all_detections


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Hajar → URAD Inference Pipeline")
    parser.add_argument("--model", required=True, help="Path to YOLO best.pt")
    parser.add_argument("--tiles", default="ops/cycles/cycle-002/imagery", help="Directory of GeoTIFF tiles")
    parser.add_argument("--conf", type=float, default=0.15, help="Confidence threshold")
    parser.add_argument("--chip-size", type=int, default=256)
    parser.add_argument("--stride", type=int, default=128)
    parser.add_argument("--output", help="Save detections JSON to file")
    parser.add_argument("--no-import", action="store_true", help="Skip URAD database import")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be imported without inserting")
    
    args = parser.parse_args()
    
    detections = run_inference(
        args.model, args.tiles, args.conf, args.chip_size, args.stride,
        import_to_db=not args.no_import,
        dry_run=args.dry_run,
    )
    
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(detections, f, indent=2)
        print(f"Saved {len(detections)} detections to {args.output}")
    
    if detections:
        cats = {}
        for d in detections:
            cats[d['class_name']] = cats.get(d['class_name'], 0) + 1
        print(f"\nDetection summary:")
        for cat, count in sorted(cats.items()):
            print(f"  {cat}: {count}")
        high_conf = [d for d in detections if d['confidence'] > 0.5]
        print(f"\nHigh confidence (>0.5): {len(high_conf)}")
        for d in high_conf[:5]:
            print(f"  {d['confidence']:.3f} {d['class_name']} ({d['lat']:.4f}, {d['lng']:.4f})")


if __name__ == "__main__":
    main()
