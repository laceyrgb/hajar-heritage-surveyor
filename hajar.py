#!/usr/bin/env python3
"""
Hajar Heritage Surveyor — operator entry point.

Wraps the numbered pipeline scripts (01_*, 02_*, 03_*, 04_*) so operators
don't have to memorize 5 long invocations. Use `--cycle <id>` to scope all
paths to a `ops/cycles/<id>/` workspace.

Quick reference (run `hajar.py --help` for the full list):

  hajar.py status                         show cycle gate status
  hajar.py acquire   --cycle cycle-001    pull imagery (stage 1)
  hajar.py slice     --cycle cycle-001    slice → chips (stage 2a)
  hajar.py bootstrap --cycle cycle-001    bootstrap labels (stage 2b)
  hajar.py annotate  --cycle cycle-001    write annotation guide + Label Studio project (stage 2c)
  hajar.py dataset   --cycle cycle-001    export YOLO dataset (stage 2d)
  hajar.py train     --cycle cycle-001    train YOLOv8 (stage 3)
  hajar.py infer     --cycle cycle-001 --model PATH   run inference (stage 4)
  hajar.py ingest    --cycle cycle-001    ingest reviews (stage 6a)
  hajar.py dataset-v2 --cycle cycle-001   re-export dataset with reviewed labels (stage 6b)
  hajar.py serve     [--port 8000]        serve the dashboard
  hajar.py validate  --cycle cycle-001    measure georef accuracy
  hajar.py test                           run the pytest suite

This is a thin orchestrator. It calls the existing scripts via subprocess
and never duplicates their logic. If you need a flag the wrapped script
supports but this CLI doesn't, edit hajar.py to pass it through, or call
the underlying script directly — its CLI is unchanged.
"""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional


ROOT = Path(__file__).parent
CYCLES_ROOT = ROOT / "ops" / "cycles"


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

class CyclePaths:
    """Resolve all standard paths inside a cycle workspace."""

    def __init__(self, cycle_id: Optional[str]):
        self.cycle_id = cycle_id
        if cycle_id:
            self.root = CYCLES_ROOT / cycle_id
        else:
            self.root = ROOT / "data"

    @property
    def imagery(self) -> Path: return self.root / ("imagery" if self.cycle_id else "tiles")
    @property
    def chips(self) -> Path: return self.root / "chips"
    @property
    def annotation(self) -> Path: return self.root / ("annotation" if self.cycle_id else "annotation")
    @property
    def labelstudio(self) -> Path: return self.annotation / "labelstudio_project"
    @property
    def dataset_v1(self) -> Path: return self.root / ("dataset/yolo_dataset_v1" if self.cycle_id else "yolo_dataset")
    @property
    def dataset_v2(self) -> Path: return self.root / ("dataset/yolo_dataset_v2" if self.cycle_id else "yolo_dataset_v2")
    @property
    def inference(self) -> Path: return self.root / ("inference" if self.cycle_id else "detections")
    @property
    def review(self) -> Path: return self.root / "review"
    @property
    def reviewed_results(self) -> Path: return self.review / "reviewed_results.json"
    @property
    def reingestion(self) -> Path: return self.root / "reingestion"
    @property
    def manifest(self) -> Path: return self.root / "cycle_manifest.json"


# ---------------------------------------------------------------------------
# Subprocess runner
# ---------------------------------------------------------------------------

def run(cmd: List[str], dry_run: bool = False) -> int:
    """Run a subprocess, echoing the command. Honors HAJAR_DRY_RUN env."""
    if os.environ.get("HAJAR_DRY_RUN"):
        dry_run = True
    pretty = " ".join(str(c) for c in cmd)
    print(f"$ {pretty}")
    if dry_run:
        return 0
    return subprocess.call([str(c) for c in cmd], cwd=ROOT)


def py(script: str, *args, dry_run: bool = False) -> int:
    return run([sys.executable, script, *args], dry_run=dry_run)


# ---------------------------------------------------------------------------
# Cycle status
# ---------------------------------------------------------------------------

GATE_PROBES = [
    # (gate_name, label, callable returning bool given CyclePaths)
    ("acquisition_complete",      "imagery",        lambda p: p.imagery.exists() and any(p.imagery.glob("*.tif"))),
    ("annotation_qc_complete",    "chips",          lambda p: (p.chips / "chips_metadata.json").exists()),
    ("dataset_export_complete",   "dataset v1",     lambda p: (p.dataset_v1 / "dataset.yaml").exists()),
    ("training_complete",         "model weights",  lambda p: any(p.root.glob("**/best.pt")) if p.root.exists() else False),
    ("inference_complete",        "detections",     lambda p: (p.inference / "dashboard_data.json").exists()),
    ("review_complete",           "reviewed JSON",  lambda p: p.reviewed_results.exists()),
    ("reingestion_complete",      "reingested labels", lambda p: (p.reingestion / "review_labels").exists()),
]


def cmd_status(args) -> int:
    if args.cycle:
        paths = CyclePaths(args.cycle)
        if not paths.root.exists():
            print(f"Cycle workspace not found: {paths.root}")
            print(f"Initialize with: python cycle_manager.py init --cycle-id {args.cycle}")
            return 1
        print(f"Cycle: {args.cycle}  ({paths.root})\n")
    else:
        paths = CyclePaths(None)
        print(f"No --cycle given; checking flat layout under {paths.root}\n")

    manifest_gates = {}
    if paths.manifest.exists():
        with open(paths.manifest) as f:
            manifest = json.load(f)
        manifest_gates = manifest.get("gates", {})

    for gate, label, probe in GATE_PROBES:
        try:
            done = probe(paths)
        except Exception:
            done = False
        marker = "[x]" if done else "[ ]"
        recorded = manifest_gates.get(gate)
        suffix = ""
        if recorded is not None and recorded != done:
            suffix = f"  (manifest says: {recorded})"
        print(f"  {marker} {gate:30s} {label}{suffix}")
    return 0


# ---------------------------------------------------------------------------
# Pipeline stages
# ---------------------------------------------------------------------------

def cmd_acquire(args) -> int:
    paths = CyclePaths(args.cycle)
    paths.imagery.mkdir(parents=True, exist_ok=True)
    extra = ["--sar"] if args.sar else []
    return py("01b_enhanced_imagery.py",
              "--output", paths.imagery,
              "--aoi", args.aoi,
              "--mode", args.mode,
              *extra,
              "--max-tiles", str(args.max_tiles),
              dry_run=args.dry_run)


def cmd_slice(args) -> int:
    paths = CyclePaths(args.cycle)
    paths.chips.mkdir(parents=True, exist_ok=True)
    return py("02_annotation_workflow.py", "slice",
              "--tiles", paths.imagery,
              "--output", paths.chips,
              "--chip-size", str(args.chip_size),
              dry_run=args.dry_run)


def cmd_bootstrap(args) -> int:
    paths = CyclePaths(args.cycle)
    return py("02_annotation_workflow.py", "bootstrap",
              "--chips", paths.chips,
              dry_run=args.dry_run)


def cmd_annotate(args) -> int:
    paths = CyclePaths(args.cycle)
    paths.annotation.mkdir(parents=True, exist_ok=True)
    rc = py("02_annotation_workflow.py", "guide",
            "--output", paths.annotation,
            dry_run=args.dry_run)
    if rc != 0:
        return rc
    return py("02_annotation_workflow.py", "labelstudio",
              "--chips", paths.chips,
              "--output", paths.labelstudio,
              dry_run=args.dry_run)


def cmd_dataset(args) -> int:
    paths = CyclePaths(args.cycle)
    return py("02_annotation_workflow.py", "export-yolo",
              "--chips", paths.chips,
              "--output", paths.dataset_v1,
              dry_run=args.dry_run)


def cmd_train(args) -> int:
    paths = CyclePaths(args.cycle)
    return py("03_model_training.py", "train",
              "--dataset", paths.dataset_v1 / "dataset.yaml",
              "--model", args.model,
              "--epochs", str(args.epochs),
              "--batch", str(args.batch),
              dry_run=args.dry_run)


def cmd_infer(args) -> int:
    paths = CyclePaths(args.cycle)
    if not args.model:
        print("--model PATH required (e.g. ./runs/detect/hajar_v1/weights/best.pt)")
        return 2
    extra = ["--terrain-filter"] if args.terrain_filter else []
    return py("04_inference_pipeline.py", "run",
              "--model", args.model,
              "--tiles", paths.chips,
              "--output", paths.inference,
              *extra,
              "--cluster-distance", str(args.cluster_distance),
              dry_run=args.dry_run)


def cmd_ingest(args) -> int:
    paths = CyclePaths(args.cycle)
    if not paths.reviewed_results.exists():
        print(f"No reviewed_results.json at {paths.reviewed_results}")
        print("Export reviewed_detections.json from the dashboard, then save it as that path.")
        return 1
    return py("02_annotation_workflow.py", "ingest-reviews",
              "--chips", paths.chips,
              "--reviews", paths.reviewed_results,
              "--output-labels", paths.reingestion / "review_labels",
              "--survey-output", paths.reingestion / "review_survey_queue.json",
              "--excluded-chips-output", paths.reingestion / "excluded_chip_ids.json",
              dry_run=args.dry_run)


def cmd_dataset_v2(args) -> int:
    paths = CyclePaths(args.cycle)
    return py("02_annotation_workflow.py", "export-yolo",
              "--chips", paths.chips,
              "--output", paths.dataset_v2,
              "--extra-labels", paths.reingestion / "review_labels",
              "--exclude-chips-file", paths.reingestion / "excluded_chip_ids.json",
              dry_run=args.dry_run)


# ---------------------------------------------------------------------------
# Dashboard / validation / tests
# ---------------------------------------------------------------------------

def cmd_serve(args) -> int:
    print(f"Serving dashboard at http://localhost:{args.port}/")
    print("Ctrl+C to stop.")
    return run([sys.executable, "-m", "http.server", str(args.port)])


def cmd_validate(args) -> int:
    paths = CyclePaths(args.cycle)
    extra = ["--json"] if args.json else []
    return py("validate-georeferencing.py",
              "--chips", paths.chips,
              "--max-sites", str(args.max_sites),
              *extra,
              dry_run=args.dry_run)


def cmd_test(args) -> int:
    extra = list(args.pytest_args)
    if extra and extra[0] == "--":
        extra = extra[1:]
    return run([sys.executable, "-m", "pytest", "tests/", *extra])


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _add_cycle_arg(p):
    p.add_argument("--cycle", help="Cycle workspace id (e.g. cycle-001). Without it, uses flat ./data/ paths.")


def _add_dry_run(p):
    p.add_argument("--dry-run", action="store_true", help="Print commands but don't execute.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hajar.py",
        description=__doc__.split("\n")[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("status", help="Show pipeline-stage gate status")
    _add_cycle_arg(p)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("acquire", help="Stage 1: pull imagery via Earth Engine")
    _add_cycle_arg(p); _add_dry_run(p)
    p.add_argument("--aoi", default="uae_hajar")
    p.add_argument("--mode", default="multitemporal")
    p.add_argument("--sar", action="store_true", default=True, help="Include Sentinel-1 SAR (default on)")
    p.add_argument("--max-tiles", type=int, default=50)
    p.set_defaults(func=cmd_acquire)

    p = sub.add_parser("slice", help="Stage 2a: slice tiles into chips")
    _add_cycle_arg(p); _add_dry_run(p)
    p.add_argument("--chip-size", type=int, default=512)
    p.set_defaults(func=cmd_slice)

    p = sub.add_parser("bootstrap", help="Stage 2b: bootstrap labels from sites database")
    _add_cycle_arg(p); _add_dry_run(p)
    p.set_defaults(func=cmd_bootstrap)

    p = sub.add_parser("annotate", help="Stage 2c: write annotation guide + Label Studio project")
    _add_cycle_arg(p); _add_dry_run(p)
    p.set_defaults(func=cmd_annotate)

    p = sub.add_parser("dataset", help="Stage 2d: export YOLO dataset (v1)")
    _add_cycle_arg(p); _add_dry_run(p)
    p.set_defaults(func=cmd_dataset)

    p = sub.add_parser("train", help="Stage 3: train YOLOv8")
    _add_cycle_arg(p); _add_dry_run(p)
    p.add_argument("--model", default="yolov8n", help="yolov8n (bootstrap) or yolov8m (production)")
    p.add_argument("--epochs", type=int, default=50)
    p.add_argument("--batch", type=int, default=16)
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("infer", help="Stage 4: run inference + clustering")
    _add_cycle_arg(p); _add_dry_run(p)
    p.add_argument("--model", required=True, help="Path to trained best.pt")
    p.add_argument("--terrain-filter", action="store_true", default=True)
    p.add_argument("--cluster-distance", type=int, default=100)
    p.set_defaults(func=cmd_infer)

    p = sub.add_parser("ingest", help="Stage 6a: ingest analyst-reviewed results")
    _add_cycle_arg(p); _add_dry_run(p)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("dataset-v2", help="Stage 6b: re-export YOLO dataset with reviewed labels")
    _add_cycle_arg(p); _add_dry_run(p)
    p.set_defaults(func=cmd_dataset_v2)

    p = sub.add_parser("serve", help="Serve the review dashboard locally")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("validate", help="Measure georef accuracy against known sites")
    _add_cycle_arg(p); _add_dry_run(p)
    p.add_argument("--max-sites", type=int, default=50)
    p.add_argument("--json", action="store_true", help="Write a JSON report next to the script")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("test", help="Run the pytest suite")
    p.add_argument("pytest_args", nargs=argparse.REMAINDER,
                   help="Args forwarded to pytest. Prefix with `--`, e.g. `hajar.py test -- -k decision`.")
    p.set_defaults(func=cmd_test)

    return parser


def main():
    args = build_parser().parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
