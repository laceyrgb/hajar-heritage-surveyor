"""
Hajar Heritage Surveyor — disciplined training-data cycle scaffolder.

Purpose:
Create one controlled acquisition -> annotation -> training -> inference ->
review -> reingestion workspace with operator-facing guidance and manifests.
"""

import argparse
import json
from datetime import datetime, UTC
from pathlib import Path


DEFAULT_DIRS = [
    "imagery",
    "chips",
    "annotation",
    "dataset",
    "training",
    "inference",
    "review",
    "reingestion",
    "logs",
]


def _write_if_missing(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(content)


def init_cycle(root: str, cycle_id: str, aoi: str, notes: str = ""):
    root_path = Path(root)
    cycle_path = root_path / cycle_id
    cycle_path.mkdir(parents=True, exist_ok=True)

    for dirname in DEFAULT_DIRS:
        (cycle_path / dirname).mkdir(parents=True, exist_ok=True)

    manifest = {
        "cycle_id": cycle_id,
        "created_at": datetime.now(UTC).isoformat(),
        "status": "initialized",
        "aoi": aoi,
        "notes": notes,
        "gates": {
            "acquisition_complete": False,
            "annotation_qc_complete": False,
            "dataset_export_complete": False,
            "training_complete": False,
            "inference_complete": False,
            "review_complete": False,
            "reingestion_complete": False,
        },
        "paths": {
            "imagery_dir": "imagery",
            "chips_dir": "chips",
            "annotation_dir": "annotation",
            "dataset_dir": "dataset",
            "training_dir": "training",
            "inference_dir": "inference",
            "review_dir": "review",
            "reingestion_dir": "reingestion",
        },
        "artifacts": {
            "chip_metadata": None,
            "labelstudio_tasks": None,
            "dataset_yaml": None,
            "best_model": None,
            "dashboard_data": None,
            "reviewed_results": None,
            "excluded_chip_ids": None,
        },
    }

    (cycle_path / "cycle_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    runbook = f"""# Cycle {cycle_id} — operator worksheet

## AOI
- {aoi}

## Goal
Run one disciplined end-to-end cycle from imagery acquisition through review reingestion.

## Folder map
- imagery/        raw or exported tiles for this cycle
- chips/          sliced chips + metadata
- annotation/     guides, labelstudio project, bootstrap labels, QA notes
- dataset/        exported YOLO dataset + manifests
- training/       training logs, run notes, selected weights path
- inference/      detections, dashboard_data.json, stats, visualizations
- review/         analyst-reviewed exports
- reingestion/    reviewed labels, excluded chips, survey queue
- logs/           operator notes and command history

## Suggested command sequence
```bash
# 1) Acquire imagery
python 01b_enhanced_imagery.py --output {cycle_path / 'imagery'} --aoi uae_hajar --mode multitemporal --sar --max-tiles 50

# 2) Slice imagery
python 02_annotation_workflow.py slice --tiles {cycle_path / 'imagery'} --output {cycle_path / 'chips'} --chip-size 512

# 3) Bootstrap + annotation assets
python 02_annotation_workflow.py bootstrap --chips {cycle_path / 'chips'}
python 02_annotation_workflow.py guide --output {cycle_path / 'annotation'}
python 02_annotation_workflow.py labelstudio --chips {cycle_path / 'chips'} --output {cycle_path / 'annotation' / 'labelstudio_project'}

# 4) Export first YOLO dataset
python 02_annotation_workflow.py export-yolo --chips {cycle_path / 'chips'} --output {cycle_path / 'dataset' / 'yolo_dataset_v1'}

# 5) Train bootstrap model
python 03_model_training.py train --dataset {cycle_path / 'dataset' / 'yolo_dataset_v1' / 'dataset.yaml'} --model yolov8n --epochs 50 --batch 16

# 6) Run inference over chips
python 04_inference_pipeline.py run --model RUNS_PATH/weights/best.pt --tiles {cycle_path / 'chips'} --output {cycle_path / 'inference'} --terrain-filter --cluster-distance 100

# 7) Analyst review
# Serve the repo root or cycle review package locally, then export reviewed_results.json from dashboard.

# 8) Reingest review decisions
python 02_annotation_workflow.py ingest-reviews --chips {cycle_path / 'chips'} --reviews {cycle_path / 'review' / 'reviewed_results.json'} --output-labels {cycle_path / 'reingestion' / 'review_labels'} --survey-output {cycle_path / 'reingestion' / 'review_survey_queue.json'} --excluded-chips-output {cycle_path / 'reingestion' / 'excluded_chip_ids.json'}

# 9) Export second dataset with reviewed labels merged
python 02_annotation_workflow.py export-yolo --chips {cycle_path / 'chips'} --output {cycle_path / 'dataset' / 'yolo_dataset_v2'} --extra-labels {cycle_path / 'reingestion' / 'review_labels'} --exclude-chips-file {cycle_path / 'reingestion' / 'excluded_chip_ids.json'}
```

## Decision gates
- Do not train unless bootstrap labels were imagery-checked.
- Do not reingest survey/ambiguous chips as negatives.
- Capture the chosen best model path in cycle_manifest.json before inference.
- Keep reviewed_results.json immutable once used for reingestion; version a new file for later edits.

## Operator note
Put freeform notes in logs/operator_notes.md.
"""
    _write_if_missing(cycle_path / "README.md", runbook)
    _write_if_missing(cycle_path / "logs" / "operator_notes.md", f"# Operator notes — {cycle_id}\n\n")
    _write_if_missing(
        cycle_path / "review" / "reviewed_results.template.json",
        json.dumps([
            {
                "detection_id": "DET-0001",
                "chip_id": "chip_000001",
                "category": "stone_settlement",
                "final_category": "stone_settlement",
                "bbox_pixels": [118, 95, 236, 244],
                "decision": "confirmed",
                "reviewed_at": "2026-03-22T17:00:00Z",
                "notes": "clear structural pattern",
                "hard_negative_reason": "",
            },
            {
                "detection_id": "DET-0002",
                "chip_id": "chip_000002",
                "category": "burial_cairn",
                "final_category": "burial_cairn",
                "bbox_pixels": [90, 90, 160, 160],
                "decision": "survey",
                "reviewed_at": "2026-03-22T17:10:00Z",
                "notes": "interesting but imagery is insufficient",
                "hard_negative_reason": "",
            }
        ], indent=2) + "\n",
    )
    _write_if_missing(
        cycle_path / "dataset" / "dataset_card.md",
        f"# Dataset card — {cycle_id}\n\n- Cycle ID: {cycle_id}\n- AOI: {aoi}\n- Status: draft\n- Notes: {notes or 'n/a'}\n",
    )

    print(f"Initialized cycle workspace at {cycle_path}")
    print(f"Manifest: {cycle_path / 'cycle_manifest.json'}")
    print(f"Worksheet: {cycle_path / 'README.md'}")


def main():
    parser = argparse.ArgumentParser(description="Hajar Heritage Surveyor cycle manager")
    subparsers = parser.add_subparsers(dest="command")

    p_init = subparsers.add_parser("init", help="Initialize a disciplined training-data cycle workspace")
    p_init.add_argument("--root", default="./ops/cycles", help="Root directory for cycle workspaces")
    p_init.add_argument("--cycle-id", required=True, help="Cycle identifier, e.g. cycle-001")
    p_init.add_argument("--aoi", default="uae_hajar", help="Area of interest label")
    p_init.add_argument("--notes", default="", help="Optional cycle notes")

    args = parser.parse_args()
    if args.command == "init":
        init_cycle(args.root, args.cycle_id, args.aoi, args.notes)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
