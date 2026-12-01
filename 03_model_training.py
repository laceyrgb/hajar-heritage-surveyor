"""
============================================================================
HAJAR HERITAGE SURVEYOR — Stage 3: Model Training
============================================================================
YOLOv8-based object detection model for archaeological site detection
in satellite imagery of the UAE Al Hajar Mountains.

PREREQUISITES:
  pip install ultralytics torch torchvision albumentations --break-system-packages

USAGE:
  # Train from scratch with default config
  python 03_model_training.py train --dataset ./yolo_dataset/dataset.yaml

  # Train with custom hyperparameters
  python 03_model_training.py train --dataset ./yolo_dataset/dataset.yaml \
    --model yolov8m --epochs 150 --batch 8 --imgsz 640

  # Resume training
  python 03_model_training.py train --dataset ./yolo_dataset/dataset.yaml --resume

  # Evaluate model
  python 03_model_training.py eval --model ./runs/detect/hajar_v1/weights/best.pt \
    --dataset ./yolo_dataset/dataset.yaml

  # Quick test on single image
  python 03_model_training.py predict --model ./runs/detect/hajar_v1/weights/best.pt \
    --source ./test_images/

MODEL ARCHITECTURE NOTES:
  - YOLOv8m is recommended (good balance of speed and accuracy for 512px chips)
  - YOLOv8l if you have a strong GPU (RTX 3090+ / A100) and >500 training images
  - YOLOv8n for rapid prototyping on CPU or lightweight GPU

TRANSFER LEARNING STRATEGY:
  - Start with COCO-pretrained weights (general object detection)
  - Fine-tune on your annotated Hajar dataset
  - The model learns to adapt edge/texture detectors to stone structures
  - Archaeological features have enough visual similarity to COCO objects
    (buildings, walls, roads) that transfer learning works well
============================================================================
"""

import os
import json
import argparse
from pathlib import Path
from datetime import datetime


# ============================================================================
# TRAINING CONFIGURATION
# ============================================================================

# Default hyperparameters optimized for satellite archaeological detection
DEFAULT_CONFIG = {
    # Model
    "model": "yolov8m.pt",       # Medium model — good balance
    "task": "detect",

    # Training
    "epochs": 120,
    "batch": 16,                 # Reduce to 8 if GPU memory < 12GB
    "imgsz": 640,                # Input size (chips are 512, upscaled to 640)
    "patience": 25,              # Early stopping patience
    "save_period": 10,           # Save checkpoint every N epochs

    # Optimizer
    "optimizer": "AdamW",
    "lr0": 0.001,                # Initial learning rate
    "lrf": 0.01,                 # Final learning rate (lr0 * lrf)
    "momentum": 0.937,
    "weight_decay": 0.0005,
    "warmup_epochs": 5,
    "warmup_momentum": 0.8,

    # Augmentation — tuned for satellite imagery
    "augment": True,
    "hsv_h": 0.01,              # Low — satellite color is meaningful
    "hsv_s": 0.3,               # Moderate — handle seasonal variation
    "hsv_v": 0.3,               # Moderate — handle lighting variation
    "degrees": 180,              # Full rotation — archaeology has no "up"
    "translate": 0.1,
    "scale": 0.3,               # Scale augmentation important
    "shear": 0.0,               # No shear — distorts spatial relationships
    "perspective": 0.0,         # No perspective — satellite is nadir view
    "flipud": 0.5,              # Vertical flip OK for nadir imagery
    "fliplr": 0.5,              # Horizontal flip OK
    "mosaic": 0.8,              # Mosaic augmentation — very helpful
    "mixup": 0.1,               # Light mixup

    # Loss weights
    "box": 7.5,                 # Box loss weight
    "cls": 0.5,                 # Classification loss weight
    "dfl": 1.5,                 # Distribution focal loss weight

    # Other
    "workers": 4,
    "cache": True,              # Cache images in RAM (faster training)
    "amp": True,                # Mixed precision training
    "close_mosaic": 15,         # Disable mosaic for last N epochs
    "overlap_mask": True,
    "seed": 42,
}


# ============================================================================
# CUSTOM AUGMENTATION PIPELINE (for more control)
# ============================================================================

def get_satellite_augmentation():
    """
    Custom augmentation pipeline using Albumentations.
    Designed for satellite/aerial imagery of archaeological sites.

    Returns config dict for YOLOv8's augmentation system.
    """
    # YOLOv8 uses its own augmentation pipeline, but we can also
    # preprocess images with albumentations before training.

    try:
        import albumentations as A

        transform = A.Compose([
            # Simulate different atmospheric conditions
            A.RandomBrightnessContrast(
                brightness_limit=0.15,
                contrast_limit=0.15,
                p=0.5
            ),
            # Simulate sensor noise
            A.GaussNoise(var_limit=(5, 25), p=0.3),
            # Simulate slight blur (atmospheric haze)
            A.GaussianBlur(blur_limit=(3, 5), p=0.2),
            # CLAHE — helps reveal subtle features
            A.CLAHE(clip_limit=2.0, p=0.3),
            # Random shadow (simulates time-of-day variation)
            A.RandomShadow(
                shadow_roi=(0, 0, 1, 1),
                num_shadows_limit=(1, 2),
                shadow_dimension=5,
                p=0.2
            ),
        ], bbox_params=A.BboxParams(
            format="yolo",
            label_fields=["class_labels"]
        ))

        return transform

    except ImportError:
        print("albumentations not installed — using YOLOv8 built-in augmentation only")
        return None


# ============================================================================
# TRAINING
# ============================================================================

def train_model(args):
    """Train YOLOv8 model on Hajar archaeological dataset."""
    from ultralytics import YOLO

    # Load config
    config = DEFAULT_CONFIG.copy()

    # Override with CLI args
    if args.model:
        config["model"] = args.model if args.model.endswith(".pt") else f"{args.model}.pt"
    if args.epochs:
        config["epochs"] = args.epochs
    if args.batch:
        config["batch"] = args.batch
    if args.imgsz:
        config["imgsz"] = args.imgsz

    # Project naming
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    project_name = args.project or "hajar_heritage"
    run_name = args.name or f"v{timestamp}"

    print("=" * 70)
    print("HAJAR HERITAGE SURVEYOR — Model Training")
    print("=" * 70)
    print(f"Model:    {config['model']}")
    print(f"Dataset:  {args.dataset}")
    print(f"Epochs:   {config['epochs']}")
    print(f"Batch:    {config['batch']}")
    print(f"Image:    {config['imgsz']}px")
    print(f"Project:  {project_name}/{run_name}")
    print()

    # Initialize model
    if args.resume:
        # Resume from last checkpoint
        model = YOLO(args.resume_from or f"runs/detect/{project_name}/weights/last.pt")
        print(f"Resuming from checkpoint...")
    else:
        model = YOLO(config["model"])
        print(f"Loaded pretrained {config['model']}")

    # Train
    results = model.train(
        data=args.dataset,
        epochs=config["epochs"],
        batch=config["batch"],
        imgsz=config["imgsz"],
        patience=config["patience"],
        save_period=config["save_period"],

        # Optimizer
        optimizer=config["optimizer"],
        lr0=config["lr0"],
        lrf=config["lrf"],
        momentum=config["momentum"],
        weight_decay=config["weight_decay"],
        warmup_epochs=config["warmup_epochs"],

        # Augmentation
        augment=config["augment"],
        hsv_h=config["hsv_h"],
        hsv_s=config["hsv_s"],
        hsv_v=config["hsv_v"],
        degrees=config["degrees"],
        translate=config["translate"],
        scale=config["scale"],
        shear=config["shear"],
        perspective=config["perspective"],
        flipud=config["flipud"],
        fliplr=config["fliplr"],
        mosaic=config["mosaic"],
        mixup=config["mixup"],
        close_mosaic=config["close_mosaic"],

        # Loss
        box=config["box"],
        cls=config["cls"],
        dfl=config["dfl"],

        # System
        workers=config["workers"],
        cache=config["cache"],
        amp=config["amp"],
        seed=config["seed"],

        # Output
        project=f"runs/detect",
        name=f"{project_name}_{run_name}",
        exist_ok=True,
        plots=True,
        verbose=True,
    )

    print(f"\nTraining complete!")
    print(f"Best model → runs/detect/{project_name}_{run_name}/weights/best.pt")

    # Save training config for reproducibility
    config_out = {
        "config": config,
        "dataset": str(args.dataset),
        "project": project_name,
        "run": run_name,
        "timestamp": timestamp,
    }
    config_path = f"runs/detect/{project_name}_{run_name}/training_config.json"
    with open(config_path, "w") as f:
        json.dump(config_out, f, indent=2)

    return results


# ============================================================================
# EVALUATION
# ============================================================================

def evaluate_model(args):
    """Evaluate trained model on test set."""
    from ultralytics import YOLO

    print("=" * 70)
    print("HAJAR HERITAGE SURVEYOR — Model Evaluation")
    print("=" * 70)

    model = YOLO(args.model)

    results = model.val(
        data=args.dataset,
        batch=args.batch or 16,
        imgsz=args.imgsz or 640,
        split="test",
        plots=True,
        verbose=True,
    )

    # Print per-class metrics
    print("\n" + "=" * 70)
    print("PER-CLASS RESULTS")
    print("=" * 70)

    if hasattr(results, "results_dict"):
        for k, v in results.results_dict.items():
            print(f"  {k}: {v:.4f}")

    return results


# ============================================================================
# PREDICTION (for testing)
# ============================================================================

def predict(args):
    """Run prediction on test images."""
    from ultralytics import YOLO

    model = YOLO(args.model)

    results = model.predict(
        source=args.source,
        imgsz=args.imgsz or 640,
        conf=args.conf or 0.25,
        iou=args.iou or 0.45,
        save=True,
        save_txt=True,
        save_conf=True,
        project="runs/predict",
        name="hajar_test",
    )

    print(f"\nPredictions saved → runs/predict/hajar_test/")
    return results


# ============================================================================
# MODEL OPTIMIZATION & EXPORT
# ============================================================================

def export_model(args):
    """Export model for deployment."""
    from ultralytics import YOLO

    model = YOLO(args.model)

    # Export to ONNX (platform-independent, good for deployment)
    print("Exporting to ONNX...")
    model.export(
        format="onnx",
        imgsz=args.imgsz or 640,
        simplify=True,
        dynamic=False,
    )

    # Export to TensorRT if NVIDIA GPU available
    try:
        print("Exporting to TensorRT...")
        model.export(
            format="engine",
            imgsz=args.imgsz or 640,
            half=True,  # FP16 for speed
        )
    except Exception as e:
        print(f"TensorRT export skipped: {e}")

    print("Export complete!")


# ============================================================================
# TRAINING STRATEGY GUIDE
# ============================================================================

STRATEGY_GUIDE = """
================================================================================
HAJAR HERITAGE SURVEYOR — Training Strategy Guide
================================================================================

PHASE 1: BOOTSTRAP (50-100 annotated images)
  - Use YOLOv8n (nano) for quick iteration
  - Train 50 epochs, evaluate, examine false positives
  - Focus annotations on high-confidence known sites
  - Goal: Validate that the model can learn the task at all

  python 03_model_training.py train \\
    --dataset ./yolo_dataset/dataset.yaml \\
    --model yolov8n --epochs 50 --batch 16

PHASE 2: ACTIVE LEARNING LOOP (100-300 images)
  - Run inference on unlabeled tiles
  - Sort by confidence (medium confidence = most informative)
  - Manually label the most uncertain predictions
  - Re-train with expanded dataset
  - Repeat 3-5 cycles

  python 04_inference_pipeline.py run \\
    --model ./runs/detect/hajar_v1/weights/best.pt \\
    --tiles ./tiles --output ./new_detections
  
  # Review new_detections, add to training set, retrain

PHASE 3: PRODUCTION MODEL (300+ images)
  - Switch to YOLOv8m or YOLOv8l
  - Train 120+ epochs with full augmentation
  - Use multi-scale training (--imgsz 640 with scale augmentation)
  - Validate on held-out test tiles (not just random chips)

  python 03_model_training.py train \\
    --dataset ./yolo_dataset/dataset.yaml \\
    --model yolov8m --epochs 150 --batch 8

PHASE 4: FINE-TUNING PER CATEGORY
  - If specific categories underperform (e.g., falaj channels):
    1. Collect more examples of that category
    2. Increase its weight in training (class weights)
    3. Add category-specific augmentation
    4. Consider a separate specialized model

HARDWARE RECOMMENDATIONS:
  - Minimum: GTX 1060 6GB (batch=4, YOLOv8n)
  - Recommended: RTX 3080 10GB (batch=16, YOLOv8m)
  - Ideal: RTX 4090 24GB or A100 (batch=32, YOLOv8l)
  - Cloud: Google Colab Pro ($10/mo), Lambda ($1.10/hr A100)
  - Casey's setup: Consider Jetson Orin for edge inference after training

EXPECTED PERFORMANCE TARGETS:
  - Phase 1 mAP@0.5: 0.3-0.5 (rough detections)
  - Phase 2 mAP@0.5: 0.5-0.7 (usable with human review)
  - Phase 3 mAP@0.5: 0.7-0.85 (production quality)
  - Per-class targets vary: settlements > terraces > cairns > falaj

KEY AUGMENTATION INSIGHT:
  Satellite imagery is rotation-invariant (no "up" direction), so
  full 360° rotation augmentation is critical. This effectively 
  4x your training data. Shear and perspective should be OFF because
  satellite imagery is nearly perfectly nadir (top-down).
================================================================================
"""


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description="Hajar Heritage Surveyor — Model Training")
    subparsers = parser.add_subparsers(dest="command")

    # Train
    p_train = subparsers.add_parser("train", help="Train model")
    p_train.add_argument("--dataset", required=True, help="Dataset YAML path")
    p_train.add_argument("--model", default=None, help="Model size (yolov8n/s/m/l/x)")
    p_train.add_argument("--epochs", type=int, default=None)
    p_train.add_argument("--batch", type=int, default=None)
    p_train.add_argument("--imgsz", type=int, default=None)
    p_train.add_argument("--project", default=None, help="Project name")
    p_train.add_argument("--name", default=None, help="Run name")
    p_train.add_argument("--resume", action="store_true")
    p_train.add_argument("--resume-from", default=None, help="Checkpoint path")

    # Eval
    p_eval = subparsers.add_parser("eval", help="Evaluate model")
    p_eval.add_argument("--model", required=True)
    p_eval.add_argument("--dataset", required=True)
    p_eval.add_argument("--batch", type=int, default=None)
    p_eval.add_argument("--imgsz", type=int, default=None)

    # Predict
    p_pred = subparsers.add_parser("predict", help="Run prediction")
    p_pred.add_argument("--model", required=True)
    p_pred.add_argument("--source", required=True, help="Image/directory path")
    p_pred.add_argument("--imgsz", type=int, default=None)
    p_pred.add_argument("--conf", type=float, default=None)
    p_pred.add_argument("--iou", type=float, default=None)

    # Export
    p_export = subparsers.add_parser("export", help="Export model for deployment")
    p_export.add_argument("--model", required=True)
    p_export.add_argument("--imgsz", type=int, default=None)

    # Strategy guide
    p_guide = subparsers.add_parser("strategy", help="Print training strategy guide")

    args = parser.parse_args()

    if args.command == "train":
        train_model(args)
    elif args.command == "eval":
        evaluate_model(args)
    elif args.command == "predict":
        predict(args)
    elif args.command == "export":
        export_model(args)
    elif args.command == "strategy":
        print(STRATEGY_GUIDE)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
