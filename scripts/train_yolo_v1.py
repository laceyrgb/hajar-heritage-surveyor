"""
Train YOLOv8n on the Hajar Heritage v1 dataset.

Usage:
    python scripts/train_yolo_v1.py
"""

from ultralytics import YOLO
from pathlib import Path

PROJECT = Path("/Users/colto/Projects/hajar-heritage-surveyor")
DATASET_YAML = PROJECT / "ops/cycles/cycle-002/dataset/yolo_v1/dataset.yaml"
WEIGHTS = PROJECT / "yolov8n.pt"

model = YOLO(str(WEIGHTS))

results = model.train(
    data=str(DATASET_YAML),
    epochs=50,
    imgsz=512,
    batch=16,
    device="mps",
    patience=15,
    name="hajar_v1",
    project=str(PROJECT / "runs/detect"),
    exist_ok=True,
    # Augmentation — moderate for small dataset
    hsv_h=0.015,
    hsv_s=0.4,
    hsv_v=0.3,
    degrees=15.0,
    translate=0.1,
    scale=0.3,
    flipud=0.5,
    fliplr=0.5,
    mosaic=1.0,
    mixup=0.1,
)

print("\n" + "=" * 60)
print("TRAINING COMPLETE")
print("=" * 60)
print(f"Results dir: {results.save_dir}")
