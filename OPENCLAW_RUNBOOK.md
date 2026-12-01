# OPENCLAW OPERATOR RUNBOOK
## Hajar Heritage Surveyor — Autonomous Pipeline Execution
## Project Codename: HAJAR-HER

---

## Mission Brief

Survey and map candidate archaeological features across the UAE Al Hajar
Mountains using ML-powered satellite imagery analysis. Human-in-the-loop review
for all detections before export.

**Operator Role:** Execute pipeline stages sequentially. Flag blockers. Route
human review tasks to Casey via WhatsApp/email.

**Contact:** Casey — madhurdharti@gmail.com / +977 982-8477430

---

## Pre-Flight Checklist

```
[ ] Google Earth Engine account authenticated (earthengine authenticate)
[ ] Python 3.10+ with pip
[ ] requirements.txt installed (pip install -r requirements.txt --break-system-packages)
[ ] GPU available for training (check: python -c "import torch; print(torch.cuda.is_available())")
[ ] .env file created from .env.example with API keys filled
[ ] Google Drive mounted (for Colab) or local storage >50GB free
[ ] config.yaml reviewed — no changes needed for default UAE Hajar run
```

---

## Pipeline Execution — Sequential Stages

### STAGE 0: Setup
```bash
# Clone/copy all project files to working directory
# Initialize a disciplined cycle workspace first
python cycle_manager.py init --cycle-id cycle-001 --aoi uae_hajar --notes "first controlled bootstrap cycle"

# Regenerate and verify database stats
python generate_training_sites_stats.py
python training_sites_database.py
# Expected output should match training_sites_stats.json
```

**Decision gate:** If the total from `training_sites_database.py` does not match `training_sites_stats.json`, STOP and reconcile the database before continuing. If total sites < 300, also STOP; the database may be corrupted or incomplete.

---

### STAGE 1: Imagery Acquisition

**Option A: Google Colab (recommended for first run)**
```
1. Upload hajar_training_data_collection.ipynb to Google Colab
2. Execute all cells sequentially
3. Output goes to Google Drive: hajar_heritage_detector/
4. ~30 minutes for priority tiles, ~2 hours for full AOI
```

**Option B: Local / Cloud VM**
```bash
# Enhanced multi-temporal with SAR (recommended)
python 01b_enhanced_imagery.py \
  --output ./data/tiles \
  --aoi uae_hajar \
  --mode multitemporal \
  --sar \
  --max-tiles 50

# Verify: check ./data/tiles/metadata.json exists
# Verify: at least 30 .tif files in ./data/tiles/
```

**Decision gate:** If <20 tiles downloaded, check GEE auth and network.
Common failure: GEE quota exceeded — wait 24h or use batch export to Drive.

**Estimated time:** 15-45 minutes depending on tile count and network.

---

### STAGE 2: Annotation & Dataset Prep

```bash
# Step 2a: Slice tiles into training chips
python 02_annotation_workflow.py slice \
  --tiles ./data/tiles \
  --output ./data/chips \
  --chip-size 512

# Step 2b: Bootstrap labels from the regional training-site database (currently 445 sites)
python 02_annotation_workflow.py bootstrap --chips ./data/chips

# Step 2c: Export YOLO dataset
python 02_annotation_workflow.py export-yolo \
  --chips ./data/chips \
  --output ./data/yolo_dataset

# Step 2d: Generate annotation guide + Label Studio project
python 02_annotation_workflow.py guide --output ./data/chips
python 02_annotation_workflow.py labelstudio \
  --chips ./data/chips \
  --output ./data/labelstudio_project
```

**Decision gate:** Verify dataset.yaml exists in ./data/yolo_dataset/
Verify at least 50 annotated chips (positive examples) in train/labels/

**HUMAN TASK:** Route to Casey:
- "Label Studio project ready at ./data/labelstudio_project/tasks.json"
- "Please review bootstrap annotations and add new labels"
- "Target: 200-300 total annotated chips before first training run"
- **Priority:** High — this is the bottleneck for model quality

---

### STAGE 3: Model Training

**Phase 1 — Bootstrap (first run, nano model)**
```bash
python 03_model_training.py train \
  --dataset ./data/yolo_dataset/dataset.yaml \
  --model yolov8n \
  --epochs 50 \
  --batch 16
```
**Expected:** mAP@0.5 of 0.3-0.5. This is rough but validates the pipeline.

**Phase 2 — Production (after human annotation refinement)**
```bash
python 03_model_training.py train \
  --dataset ./data/yolo_dataset/dataset.yaml \
  --model yolov8m \
  --epochs 120 \
  --batch 8
```
**Expected:** mAP@0.5 of 0.5-0.7.

**Decision gate:** If mAP@0.5 < 0.2 after Phase 1, annotation quality is likely
the issue. Check for misaligned bounding boxes in bootstrap labels.

**Estimated time:** Phase 1: 1-2 hours (GPU). Phase 2: 4-8 hours (GPU).

---

### STAGE 4: Inference & Detection

```bash
python 04_inference_pipeline.py run \
  --model ./runs/detect/hajar_heritage_*/weights/best.pt \
  --tiles ./data/chips/images \
  --output ./data/detections \
  --terrain-filter \
  --cluster-distance 100
```

**Outputs:**
- `detections.geojson` — For QGIS/GIS
- `dashboard_data.json` — For React review dashboard
- `detections.kml` — For Google Earth Pro
- `stats.json` — Summary statistics
- `visualizations/` — Annotated chip images

---

### STAGE 5: Human Review

**Route to Casey:**
- "Detection pipeline complete. [N] candidate sites found."
- Attach: stats.json summary
- Attach: detections.kml (for Google Earth viewing)
- "Dashboard data ready — serve `dashboard_data.json` beside `visualizations/` and `chips/images/` for analyst review"

**Casey reviews in dashboard:**
- CONFIRM → site added to reviewed training set
- DISMISS → false positive, becomes hard negative
- FLAG FOR SURVEY → hold out from training; keep in survey queue

**Dashboard export artifact:**
- Export `reviewed_results.json`
- Required per-detection fields: `detection_id`, `chip_id`, `category`, `final_category`, `bbox_pixels`, `decision`, `reviewed_at`, `notes`

**Dashboard surface (canonical).**
- Entry point: `index.html` (CDN React + Babel) → `hajar-surveyor-dashboard.browser.jsx`
- Map: Leaflet, OSM base + Esri World Imagery overlay (70% opacity), WGS84
- Markers: category icons (🏘️ settlement, 🌾 field, 💧 falaj, etc.), border color = status (orange = pending, green = confirmed, red = dismissed), size scales with confidence
- Selected detection: bbox polygon overlay
- State: localStorage key `hajar-surveyor.review-state.v1` autosaves continuously
- Data load order: `./dashboard_data.json` → `./data/detections/dashboard_data.json` → `/dashboard_data.json` → built-in mock
- Detection schema requires: `lat`, `lng`, `bbox_lnglat` (optional), `category`, `status`, `confidence`, `region`, `elevation_m`, `area_sq_m`
- Quick-run: `python3 -m http.server 8000` → http://localhost:8000/

For chip preview images, serve dashboard alongside `visualizations/<chip_id>.png` and/or `../chips/images/<chip_id>.png` (or adjust paths in `dashboard_data.json`).

---

### STAGE 6: Active Learning Loop (repeat)

After Casey's review:
```bash
# 1. Convert reviewed detections into YOLO labels + survey holdouts
python3 02_annotation_workflow.py ingest-reviews \
  --chips ./data/chips \
  --reviews ./data/detections/reviewed_results.json \
  --output-labels ./data/chips/review_labels \
  --excluded-chips-output ./data/detections/excluded_chip_ids.json

# Outputs:
#   ./data/chips/review_labels/        → confirmed boxes + dismissed hard negatives
#   ./data/detections/review_survey_queue.json
#   ./data/detections/excluded_chip_ids.json

# 2. Re-export YOLO dataset, merging reviewed labels and excluding survey chips
python3 02_annotation_workflow.py export-yolo \
  --chips ./data/chips \
  --output ./data/yolo_dataset_v2 \
  --extra-labels ./data/chips/review_labels \
  --exclude-chips-file ./data/detections/excluded_chip_ids.json

# 3. Retrain with expanded data
python3 03_model_training.py train \
  --dataset ./data/yolo_dataset_v2/dataset.yaml \
  --model yolov8m \
  --epochs 120

# 4. Re-run inference
# 5. Route new detections for review
```

**Verified semantics (tested on fixture):**
- `confirmed` → YOLO bbox label written for that chip
- `dismissed` → empty label file written as hard negative if no confirmed reviewed boxes exist on that chip
- `survey` / `flagged` / `needs_survey` → exported to survey queue and excluded from training export entirely
- `needs_adjudication` → held out from training alongside survey items

**Target:** 3-5 active learning cycles. Each should improve mAP by 5-15%.

---

## Error Handling

| Error | Likely Cause | Fix |
|-------|-------------|-----|
| GEE auth fails | Token expired | `earthengine authenticate` |
| GEE quota exceeded | Too many tile downloads | Wait 24h or use Drive export |
| CUDA out of memory | Batch size too large | Reduce `--batch` to 4 or 8 |
| No detections found | Confidence too high | Lower `--min-confidence` to 0.2 |
| All detections false positive | Training data quality | More human annotation needed |
| SAR bands missing | No Sentinel-1 coverage | Run without `--sar` flag |

---

## File Manifest

```
hajar-heritage-surveyor/
├── README.md                          # Project overview
├── RESEARCH_NOTES.md                  # Methodology & references
├── OPENCLAW_RUNBOOK.md                # THIS FILE — operator guide
├── config.yaml                        # Pipeline configuration
├── requirements.txt                   # Python dependencies
├── .env.example                       # API key template
│
├── training_sites_database.py         # Canonical regional training-sites database
├── generate_training_sites_stats.py   # Regenerates training_sites_stats.json
├── training_sites_stats.json          # Machine-generated totals / breakdowns
├── uae_archaeological_sites_v2.json   # UAE-only detailed JSON
│
├── 01_imagery_acquisition.py          # Original simple acquisition
├── 01b_enhanced_imagery.py            # Enhanced: multi-temporal + SAR
├── 02_annotation_workflow.py          # Slicing, labeling, YOLO export
├── 03_model_training.py               # YOLOv8 training & evaluation
├── 04_inference_pipeline.py           # Inference, clustering, export
│
├── hajar_training_data_collection.ipynb  # Google Colab all-in-one
├── hajar-surveyor-dashboard.jsx          # Human review dashboard (React)
├── uae-sites-database-explorer.jsx       # Interactive site map (React)
│
└── data/                              # Created during execution
    ├── tiles/                         # Satellite imagery
    ├── chips/                         # Training image chips
    ├── yolo_dataset/                  # YOLO-format training data
    ├── detections/                    # Inference results
    └── labelstudio_project/           # Annotation import files
```

---

## Escalation Protocol

1. **Pipeline blocker** → Post in OpenClaw #hajar-heritage channel
2. **Model performance issue** → Attach training curves (runs/detect/*/results.png)
3. **New site discovery (high confidence)** → Immediate notify to Casey
4. **Heritage authority contact needed** → Route through Casey (not autonomous)
5. **Budget/compute decision** → Route to Casey with cost estimate

---

## CORONA historical-imagery foundation (sub-project 0)

Satellite/archival only — no drones (regional conflict). Proving ground =
RAK/Musandam (`config.yaml` → `aoi.proving_ground`).

1. **Credentials (one-time, free).** Register at https://ers.cr.usgs.gov/register,
   request M2M access at https://ers.cr.usgs.gov/profile/access (~1 day), generate
   an application token, then:
   `export USGS_USERNAME=... USGS_TOKEN=...`
2. **Acquire (search, then download).** The bare command defaults to the
   **eastern Hajar concerned area** (`config.yaml` → `aoi.concerned_area`):
   `python -m historical.corona_acquire`            # catalogue concerned area → source_registry.json
   `python -m historical.corona_acquire --download` # fetch products into data/historical/corona/raw/
   If M2M ordering requires scan-on-demand, use the EarthExplorer UI as the manual
   fallback and drop frames into `data/historical/corona/raw/`.
   **Isolated Musandam interior** (the RF5 "mountain" candidates, north of the
   default proving ground — `config.yaml` → `aoi.musandam_mountain`):
   `python -m historical.corona_acquire --bbox 56.0 25.8 56.4 26.2`
   `python -m historical.corona_acquire --bbox 56.0 25.8 56.4 26.2 --download`
   **Whole UAE** (exhaustive country-wide sweep — `config.yaml` → `aoi.uae_full`).
   `search` pages through every hit; heed any `--max-results ceiling` warning:
   `python -m historical.corona_acquire --bbox 51.0 22.5 56.5 26.2`
   `python -m historical.corona_acquire --bbox 51.0 22.5 56.5 26.2 --download`
3. **Extract** product archives (`.tgz`) so the NITF/TIFF frames sit in `raw/`.
4. **Georeference → UTM 40N:**
   `python -m historical.corona_georef`             # raw/ → geotiff/, tagged; no-RPC frames skipped
5. **Chip (reuses the Sentinel chipper):**
   `python 02_annotation_workflow.py slice --tiles data/historical/corona/geotiff \
       --output data/historical/corona/chips --min-valid 0.5`
6. **Guard + self-consistency:**
   `python -c "from historical.chip_guard import assert_all_chips_have_transform as a; \
       print(a('data/historical/corona/chips/chips_metadata.json'))"`
   `python validate-georeferencing.py --chips data/historical/corona/chips`
7. **Done gate (manual, load-bearing).** Overlay several georeferenced frames on the
   modern basemap / the 26 RAK ground-truth sites and measure positional offset at
   known features. **Target p95 ≤ 25 m.** This — not the self-consistency check — is
   the real acceptance test (the validator's round-trip only proves transform
   invertibility, not world alignment).
