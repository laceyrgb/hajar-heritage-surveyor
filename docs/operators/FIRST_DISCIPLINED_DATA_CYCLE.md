# First Disciplined Data Cycle — Hajar Heritage Surveyor

This is the fastest sane way to run the first end-to-end loop without creating a messy pile of half-versioned outputs.

## Principle
One cycle gets one folder, one manifest, one reviewed-results file, and one reingestion output set.

Do **not** mix chips, review exports, and retraining artifacts from multiple attempts in the same ad hoc directory.

---

## 1) Initialize the cycle workspace

From the repo root:

```bash
python cycle_manager.py init \
  --cycle-id cycle-001 \
  --aoi uae_hajar \
  --notes "first controlled bootstrap cycle"
```

This creates:

- `ops/cycles/cycle-001/cycle_manifest.json`
- `ops/cycles/cycle-001/README.md`
- stage folders for imagery, chips, annotation, dataset, training, inference, review, reingestion, logs
- a `reviewed_results.template.json`

Treat `ops/cycles/cycle-001/` as the working home for this loop.

---

## 2) Acquire imagery into the cycle folder

```bash
python 01b_enhanced_imagery.py \
  --output ./ops/cycles/cycle-001/imagery \
  --aoi uae_hajar \
  --mode multitemporal \
  --sar \
  --max-tiles 50
```

### Gate
Continue only if:
- enough tiles downloaded for the target AOI
- imagery is not obviously blank, cloud-dominated, or misprojected

---

## 3) Slice, bootstrap, and prepare annotation assets

```bash
python 02_annotation_workflow.py slice \
  --tiles ./ops/cycles/cycle-001/imagery \
  --output ./ops/cycles/cycle-001/chips \
  --chip-size 512

python 02_annotation_workflow.py bootstrap \
  --chips ./ops/cycles/cycle-001/chips

python 02_annotation_workflow.py guide \
  --output ./ops/cycles/cycle-001/annotation

python 02_annotation_workflow.py labelstudio \
  --chips ./ops/cycles/cycle-001/chips \
  --output ./ops/cycles/cycle-001/annotation/labelstudio_project
```

### Gate
Before training, verify:
- bootstrap labels were visually checked on imagery
- obvious bad boxes were corrected or removed
- ambiguous positives were not treated as gold labels

---

## 4) Export the first YOLO dataset

```bash
python 02_annotation_workflow.py export-yolo \
  --chips ./ops/cycles/cycle-001/chips \
  --output ./ops/cycles/cycle-001/dataset/yolo_dataset_v1
```

Record in notes:
- approximate count of positive chips
- rough class distribution
- major confuser types seen already

---

## 5) Train the bootstrap model

```bash
python 03_model_training.py train \
  --dataset ./ops/cycles/cycle-001/dataset/yolo_dataset_v1/dataset.yaml \
  --model yolov8n \
  --epochs 50 \
  --batch 16
```

### Gate
If performance is weak:
- inspect labels first
- do not immediately chase model complexity
- annotation quality beats premature architecture churn here

---

## 6) Run inference and generate review package

```bash
python 04_inference_pipeline.py run \
  --model ./runs/detect/REPLACE_WITH_RUN/weights/best.pt \
  --tiles ./ops/cycles/cycle-001/chips \
  --output ./ops/cycles/cycle-001/inference \
  --terrain-filter \
  --cluster-distance 100
```

This should produce:
- `dashboard_data.json`
- `detections.geojson`
- `detections.kml`
- `stats.json`
- `visualizations/`

---

## 7) Review in the dashboard

If you want the fastest local path:

```bash
python3 -m http.server 8000
```

Then open the repo root in the browser and load the dashboard.

The dashboard now supports:
- loading `dashboard_data.json`
- chip preview links
- keyboard review flow
- JSON / GeoJSON / CSV export
- import of prior review state

### Review semantics
For reingestion, the useful outcomes are:
- `confirmed`
- `dismissed`
- `survey`

The reingestion CLI now also tolerates aliases like:
- `flagged` -> `survey`
- `needs_survey` -> `survey`
- `false_positive` -> `dismissed`

---

## 8) Save reviewed results into the cycle folder

Put the export here:

- `./ops/cycles/cycle-001/review/reviewed_results.json`

Do not overwrite it casually after reingestion. If you revise decisions later, save a new versioned file.

---

## 9) Reingest reviewed results

```bash
python 02_annotation_workflow.py ingest-reviews \
  --chips ./ops/cycles/cycle-001/chips \
  --reviews ./ops/cycles/cycle-001/review/reviewed_results.json \
  --output-labels ./ops/cycles/cycle-001/reingestion/review_labels \
  --survey-output ./ops/cycles/cycle-001/reingestion/review_survey_queue.json \
  --excluded-chips-output ./ops/cycles/cycle-001/reingestion/excluded_chip_ids.json
```

Semantics:
- confirmed reviewed detections become YOLO labels
- dismissed detections become hard negatives when the chip has no confirmed reviewed objects
- survey / adjudication items stay out of training and are excluded from export

---

## 10) Export the second dataset

```bash
python 02_annotation_workflow.py export-yolo \
  --chips ./ops/cycles/cycle-001/chips \
  --output ./ops/cycles/cycle-001/dataset/yolo_dataset_v2 \
  --extra-labels ./ops/cycles/cycle-001/reingestion/review_labels \
  --exclude-chips-file ./ops/cycles/cycle-001/reingestion/excluded_chip_ids.json
```

This is the first genuinely review-informed dataset.

---

## Minimum discipline rules

- one cycle folder per loop
- one immutable reviewed-results artifact per reingestion event
- no survey chips silently converted into negatives
- no training rerun without notes on what changed
- log the chosen best-model path in the cycle manifest

---

## Recommended first-cycle success criteria

A first cycle is successful if it produces all of these:
- a reproducible cycle folder
- a usable `reviewed_results.json`
- hard negatives from real analyst dismissals
- a v2 dataset excluding survey chips
- a clear basis for cycle-002
