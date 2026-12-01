# Hajar Heritage Surveyor

[![CI](https://github.com/laceyrgb/hajar-heritage-surveyor/actions/workflows/ci.yml/badge.svg)](https://github.com/laceyrgb/hajar-heritage-surveyor/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10+-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](./LICENSE)
![Status](https://img.shields.io/badge/status-active%20research-orange)

<p align="center">
  <img src="./assets/social-preview.png" alt="Hajar Heritage Surveyor — remote-sensing archaeology pipeline" width="800">
</p>

Remote-sensing archaeology pipeline for the **UAE Al Hajar Mountains**. Detects candidate settlements, terraced fields, falaj channels, burial cairns, watchtowers, and rock-art sites from satellite imagery using a two-stage Random Forest + YOLOv8 pipeline, with mandatory human review of every detection before export.

> **Status:** active research workspace — codebase compiles and runs end-to-end, dashboard is wired to a real Leaflet map, but the project is not "press button, find sites." It is a curated active-learning loop.


## Data and coordinate policy

Coordinates in this repository are snapped to 0.1 degrees and site-identifying
labels are removed. Georeferenced imagery is not published here. See
[WITHHELD.md](./WITHHELD.md) for the full list of what was withheld and why.
Exact geometries are available to reviewers on request.

## 🛰 Public review dashboard

**Try it:** [**laceyrgb.github.io/hajar-heritage-surveyor**](https://laceyrgb.github.io/hajar-heritage-surveyor/)

Anyone can review AI-generated candidate detections in the browser. Pick a candidate, cross-check across 14 basemap layers (Esri, Google, Yandex, Wayback historical, hillshade, etc.), confirm / flag / dismiss, and download your reviewed JSON. **Submit it back via a [review issue](https://github.com/laceyrgb/hajar-heritage-surveyor/issues/new?template=submit-review.yml)** and it gets merged into the next training cycle. Full contributor guide: [CONTRIBUTING.md](./CONTRIBUTING.md).

## What's in the box

A 5-stage pipeline, numbered in execution order:

| Stage | File | Does |
|---|---|---|
| 1 | `01_imagery_acquisition.py` / `01b_enhanced_imagery.py` | Pulls Sentinel-2 (and optional Sentinel-1 SAR) tiles via Google Earth Engine |
| 2 | `02_annotation_workflow.py` | Slices tiles → 512px chips, bootstraps labels from the regional sites database, exports YOLO + Label Studio formats |
| 3 | `03_model_training.py` | YOLOv8 training (`n` for bootstrap, `m` for production) |
| 4 | `04_inference_pipeline.py` | Inference + clustering + GeoJSON/KML/dashboard export |
| 5 | `hajar-surveyor-dashboard.browser.jsx` | Human review dashboard (Leaflet + satellite, autosaves to localStorage, exports JSON/GeoJSON/CSV) |

The active-learning loop closes via `02_annotation_workflow.py ingest-reviews`, which folds confirmed/dismissed detections back into the next training cycle. Full operator steps are in **[`OPENCLAW_RUNBOOK.md`](./OPENCLAW_RUNBOOK.md)**.

## Training-sites database

`training_sites_database.py` is the canonical regional reference dataset. Current totals (regenerate with `python generate_training_sites_stats.py`):

- **445 sites** across **11 countries** (Bahrain, Israel, Jordan, Kuwait, Lebanon, Oman, Palestine, Saudi, Syria, UAE, Yemen)
- **162 inside the UAE Hajar AOI**
- 6 categories: stone_settlement (185), watchtower (89), burial_cairn (66), falaj_channel (32), terraced_field (57), rock_art_site (16)

`scripts/verify_documentation.py` checks docs and code agree on these counts.

## Run the dashboard locally

Zero-build path:

```bash
python3 -m http.server 8000
# open http://localhost:8000/
```

`index.html` loads `hajar-surveyor-dashboard.browser.jsx` (CDN React + Babel). The dashboard looks for detection data in:

1. `./dashboard_data.json`
2. `./data/detections/dashboard_data.json`
3. `/dashboard_data.json`

…and falls back to mock detections if none exist. Review state autosaves to browser localStorage. See [`RUN_LOCAL_DASHBOARD.md`](./RUN_LOCAL_DASHBOARD.md) for chip-image serving notes.

For a bundled build, port `hajar-surveyor-dashboard.jsx` (the ES-module variant) into a Vite or Next app.

## Run the pipeline

Either via the operator wrapper (recommended — wraps every stage with sensible defaults and cycle-aware paths):

```bash
pip install -r requirements.txt
earthengine authenticate
python cycle_manager.py init --cycle-id cycle-001 --aoi uae_hajar

python hajar.py status   --cycle cycle-001          # show gate state
python hajar.py acquire  --cycle cycle-001          # stage 1
python hajar.py slice    --cycle cycle-001          # stage 2a
python hajar.py bootstrap --cycle cycle-001         # stage 2b
python hajar.py annotate  --cycle cycle-001         # stage 2c
python hajar.py dataset  --cycle cycle-001          # stage 2d
python hajar.py train    --cycle cycle-001          # stage 3
python hajar.py infer    --cycle cycle-001 --model PATH/best.pt   # stage 4
python hajar.py serve                                # serve dashboard
# ... reviewer exports reviewed_detections.json ...
python hajar.py ingest      --cycle cycle-001       # stage 6a
python hajar.py dataset-v2  --cycle cycle-001       # stage 6b → retrain
```

Or call the underlying scripts directly (no behavior difference — `hajar.py` is a thin subprocess wrapper):

```bash
python 01b_enhanced_imagery.py --aoi uae_hajar --mode multitemporal --sar --max-tiles 50
python 02_annotation_workflow.py slice --tiles ./data/tiles --output ./data/chips --chip-size 512
python 02_annotation_workflow.py bootstrap --chips ./data/chips
python 02_annotation_workflow.py export-yolo --chips ./data/chips --output ./data/yolo_dataset
python 03_model_training.py train --dataset ./data/yolo_dataset/dataset.yaml --model yolov8n --epochs 50
python 04_inference_pipeline.py run --model ./runs/detect/hajar_heritage_*/weights/best.pt \
  --tiles ./data/chips/images --output ./data/detections --terrain-filter
```

Full decision gates, error table, and the active-learning loop are in [`OPENCLAW_RUNBOOK.md`](./OPENCLAW_RUNBOOK.md).

## Repo layout

```
hajar-heritage-surveyor/
├── hajar.py                          # operator entry point — `python hajar.py --help`
├── 01_*.py … 04_*.py                # numbered pipeline stages (also callable directly)
├── georef.py                         # shared coordinate-math helpers (importable from validator + stages 2 & 4)
├── review_ingest.py                  # active-learning review-ingestion logic (imported by stage 2 + tests)
├── validate-georeferencing.py        # measures pipeline georef accuracy against known sites
├── cycle_manager.py                  # workspace cycle bookkeeping
├── training_sites_database.py        # canonical 445-site reference
├── training_sites_stats.json         # regenerated stats snapshot
├── uae_archaeological_sites_v2.json  # UAE-only detailed sites
├── config.yaml                       # pipeline config
├── requirements.txt
│
├── index.html                        # dashboard entry point
├── hajar-surveyor-dashboard.browser.jsx   # canonical dashboard
├── hajar-surveyor-dashboard.jsx           # same, ES-module form
├── uae-sites-database-explorer.jsx        # site-database explorer
│
├── hajar_training_data_collection.ipynb   # Colab all-in-one
│
├── docs/                             # annotation, dataset, operator, review docs
├── scripts/                          # verification + georeferencing utilities
├── tests/                            # pytest suite (run: `pytest tests/`)
├── ops/cycles/                       # cycle workspaces created by cycle_manager
├── legacy/                           # archived villagedetector docs (read-only)
└── archive/
    ├── dashboards-2026-05/           # 25 dead dashboard variants (do not restore — port into the canonical JSX)
    └── docs-2026-05/                 # consolidated planning docs (PROJECT_ASSESSMENT, DASHBOARD_IMPROVEMENTS, GEOREF_IMPROVEMENT_SUMMARY, DATA_ACQUISITION_PLAN)
```

## Project docs

- **[`OPENCLAW_RUNBOOK.md`](./OPENCLAW_RUNBOOK.md)** — full sequential operator guide
- **[`ROADMAP.md`](./ROADMAP.md)** — done / next / deferred work; georef plan; data-acquisition strategy
- **[`RESEARCH_NOTES.md`](./RESEARCH_NOTES.md)** — methodology and references
- **[`RUN_LOCAL_DASHBOARD.md`](./RUN_LOCAL_DASHBOARD.md)** — dashboard local-run notes
- **[`CANONICAL_HOME.md`](./CANONICAL_HOME.md)** — why this folder is the canonical project home (vs. legacy `villagedetector/`)
- Historical planning docs are archived in [`archive/docs-2026-05/`](./archive/docs-2026-05/) — see its README for what was consolidated where

## Known weak points (open work)

See [`ROADMAP.md`](./ROADMAP.md) for the full plan. In priority order:

1. **Inference geolocation precision is unverified.** Affine-transform-based georef is implemented (`georef.py`) and chip metadata flow preserves per-chip transforms — but empirical p95 error is unknown. Run `python validate-georeferencing.py --chips ./data/chips` after stage 2 to measure.
2. **Active-learning loop needs a few real cycles.** `ingest-reviews` works on fixtures; production cycles will surface annotation-quality issues.
3. **Annotation quality is the model-quality ceiling.** The bootstrap labels are a starting point, not ground truth.

## Tests

```bash
pytest tests/        # or: python hajar.py test
```

42 tests covering review ingestion (decision matrix, dashboard-export round-trip, ordering edge cases, input validation, file-writing contract). No tests for the imagery / training / inference paths yet — those need real GEE / GPU.

GitHub Actions runs three jobs on every push (`.github/workflows/ci.yml`): compile every `.py`, run `pytest`, sanity-check `georef.py` via the validator. Total runtime ~30 s.

## Collaboration

Repo is private. Specialist-only contribution until the active-learning loop has run a few real cycles.

## Citation

If you use this work, please cite it via the [`CITATION.cff`](./CITATION.cff) file (GitHub auto-generates a BibTeX/APA snippet from it once the repo is public — look for the "Cite this repository" button in the right sidebar). The author block in `CITATION.cff` is a scaffold; fill in real names / ORCIDs / affiliation before any public release or DOI minting (Zenodo).

## License

[MIT](./LICENSE) for source code. The training-sites database may warrant additional caution for cultural-heritage reasons — see the LICENSE notes section for details on coordinate disclosure, imagery provider terms, and model-weight redistribution.
