# Training Strategy — Hajar Heritage Surveyor

Based on QC of 359 training sites and review of archaeological ML literature.

## QC Findings

| Category | Total | AOI | Sentinel-2 Viability | Action |
|---|---|---|---|---|
| stone_settlement | 135 | 38 | HIGH — avg 241m, strong visual | Primary class |
| watchtower | 89 | 23 | MEDIUM-HIGH — sub-pixel but context detectable | Keep, contextual |
| burial_cairn | 58 | 11 | HIGH — cluster patterns compensate | Keep |
| falaj_channel | 32 | 6 | MEDIUM — linear spectral anomaly | Augment heavily |
| terraced_field | 29 | 7 | MEDIUM — parallel lines on slopes | Augment heavily |
| rock_art_site | 16 | 4 | LOW — invisible at 10m | Reclassify or drop |

**Data quality**: 51% exact+high accuracy, 48% moderate, 1% low. No critical coordinate errors.

## Phase 1: Bootstrap Model (cycle-001)

### Category Strategy
- **5 classes** (drop rock_art_site from detection, keep in DB as "survey candidate zone")
- Remap: 0=stone_settlement, 1=terraced_field, 2=falaj_channel, 3=burial_cairn, 4=watchtower

### Model Configuration
```yaml
model: yolov8n.pt          # Nano for fast iteration (~15 min on M5 MPS)
epochs: 80                 # Enough for convergence on small dataset
batch: 16
imgsz: 640                 # Upscale from 512px chips
patience: 20               # Early stopping
optimizer: AdamW
lr0: 0.001
```

### Augmentation (satellite-specific)
```yaml
degrees: 180               # Full rotation — nadir imagery is rotation-invariant
flipud: 0.5               # Vertical flip OK for nadir
fliplr: 0.5               # Horizontal flip OK
mosaic: 1.0               # Maximum mosaic — critical for small datasets
mixup: 0.15               # Moderate mixup
copy_paste: 0.3            # Copy-paste augmentation for rare classes
hsv_h: 0.01               # Low hue shift — spectral info matters
hsv_s: 0.4                # Moderate saturation — seasonal variation
hsv_v: 0.4                # Moderate brightness — shadow variation
scale: 0.5                # Moderate scale aug — features vary in size
translate: 0.2             # Moderate translation
perspective: 0.0           # OFF — satellite is nadir, no perspective
shear: 0.0                # OFF — distorts spatial relationships
```

### Class Weighting
To counter imbalance (stone_settlement has 4.7x more examples than terraced_field):
```python
# In YOLOv8, use cls_pw (class positive weight)
# Higher weight = more penalty for missing rare classes
class_weights = {
    'stone_settlement': 1.0,    # baseline
    'terraced_field': 3.5,      # 135/29 ≈ 4.7x underrepresented
    'falaj_channel': 3.0,       # 135/32 ≈ 4.2x
    'burial_cairn': 1.8,        # 135/58 ≈ 2.3x
    'watchtower': 1.2,          # 135/89 ≈ 1.5x
}
```

### Training Set Construction
1. **All 359 sites** used for bootstrap labels (not just AOI)
2. Chips from AOI imagery labeled via coordinate matching
3. Sites outside AOI: labeled when they fall within expansion zone imagery
4. Negative samples: 2:1 ratio (2 empty chips per positive chip)
5. Hard negatives: modern buildings, road intersections, quarries, farms

## Phase 2: Active Learning (cycles 002-005)

### Cycle Protocol
1. Run inference on full AOI imagery
2. Export top-K uncertain detections to dashboard
3. Human review: confirm / dismiss / flag for survey
4. Ingest reviews → new training labels
5. Retrain with expanded dataset
6. Repeat

### Expected Progression
- Cycle 1 (bootstrap): mAP ~0.15-0.30 (noisy, many false positives)
- Cycle 2 (first review): mAP ~0.35-0.50 (hard negatives clean up FPs)
- Cycle 3: mAP ~0.50-0.65 (rare class improvements)
- Cycle 4-5: mAP ~0.60-0.75 (convergence)

### Hard Negative Mining
After each cycle, specifically label:
- Geological formations that resemble settlements (jointed rock, natural terracing)
- Modern agriculture that resembles ancient terraces
- Wadi channels that resemble falaj
- Communication towers that resemble watchtowers
- Road intersections that trigger settlement detections

## Phase 3: AI-Enhanced Analysis Pipeline

Once the model produces real detections, feed them through a multi-stage AI analysis:

### Stage 1: Visual Analysis (Multimodal LLM)
For each confirmed/flagged detection, send the chip image + metadata to Claude/GPT-4V:
```
Prompt: "Analyze this 512x512 satellite chip from the UAE Al Hajar Mountains
(Sentinel-2, 10m resolution). The ML model detected a [category] at
[lat,lng], elevation [x]m, confidence [y]%.

Assess: (1) Does the visual pattern support the classification?
(2) What archaeological period might this represent?
(3) What additional features are visible in the surrounding context?
(4) Recommend field verification priority (1-5)."
```

### Stage 2: Cross-Reference Enrichment
For each detection, automatically:
- Query EAMENA database for nearby known sites
- Check UNESCO tentative lists for proximity
- Search academic literature (Google Scholar API) for the region
- Cross-reference with historical maps (if available)
- Generate a "context score" based on proximity to water, elevation, trade routes

### Stage 3: Site Documentation Generation
For confirmed sites, auto-generate:
- **Site card**: standardized archaeological record (coordinates, category, period hypothesis, visual description, nearest known sites, recommended survey type)
- **GIS package**: GeoJSON + KML + georeferenced chip image
- **Research brief**: 500-word summary citing relevant literature and comparable sites
- **Survey recommendation**: access difficulty, equipment needed, best season

### Stage 4: Pattern Discovery
Aggregate all detections to discover:
- Settlement distribution patterns (clustering, spacing, elevation preferences)
- Defensive network topology (watchtower line-of-sight analysis)
- Agricultural system mapping (terrace-to-falaj connectivity)
- Temporal period estimation from spatial patterns
- Trade route hypothesis generation (settlement chains along wadis)

## Technical Notes

### Why Sentinel-2 Works (and When It Doesn't)
- 10m resolution = 1 pixel covers 100m². A 50m settlement is 5x5 pixels — detectable.
- Multi-temporal compositing reveals persistent features vs. seasonal changes
- SAR (Sentinel-1) penetrates shallow sand/soil, revealing buried structures
- LIMITATION: Individual watchtowers (<20m) and rock art are below detection threshold
- ENHANCEMENT: Use 20m bands (SWIR) for material discrimination (stone vs. soil vs. vegetation)

### Apple M5 MPS Training Notes
- YOLOv8n: ~15 min for 80 epochs on ~200 chips
- YOLOv8m: ~2 hours for 120 epochs
- MPS supports mixed precision (amp=True) — use it
- Batch size 16 is optimal for M5 unified memory
- Set `device='mps'` explicitly if auto-detection fails
