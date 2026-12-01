# RESEARCH NOTES — Hajar Heritage Surveyor
## Methodology References, Prior Art, and Technical Decisions

---

## 1. Core Methodology Inspiration

### Birkenfeld/Khabarova 2026 — PLOS ONE (March 18, 2026)
**"Reassessing Rujm el-Hiri: Aerial imagery and stone circles in the proto-historic Southern Levant"**

This paper, published 4 days before our pipeline was designed, is the most direct
validation of our approach. The Ben-Gurion University / Tel Aviv University team:

- Used **multi-temporal satellite imagery** from 2004-2024 (Google Earth Pro, CNES/Airbus)
- **Combined images from different sources and across years** to enhance visibility
- Discovered **28+ previously unknown stone circles** within 25km of a site studied for 50 years
- Demonstrated that seasonal vegetation, shadows, and temporal noise hide features
  that become visible when composited across multiple passes

**What we adopted:**
- Multi-temporal seasonal compositing (4 seasons × 5 years)
- Multi-source image stacking
- The fundamental thesis: satellite + AI finds what 50 years of fieldwork missed

**Citation:** Birkenfeld, M., Khabarova, O., & Eppelbaum, L.V. (2026). PLOS ONE.

### Earlier study (2024, Remote Sensing journal):
The same team published geomagnetic analysis showing Rujm el-Hiri has shifted
by tens of meters due to tectonic movement, disproving the astronomical observatory
hypothesis but revealing the surrounding landscape is filled with undocumented
circular structures, enclosures, and tumuli.

---

### Francis et al. 2023 — Saruq Al-Hadid SAR Detection (Dubai, UAE)
**"Detecting and Predicting Archaeological Sites Using Remote Sensing and Machine Learning"**

This study at Saruq Al-Hadid (already in our training database) used:
- **ALOS/PALSAR-2 L-band SAR** for subsurface penetration through dry sand
- **WorldView-3 multispectral** (0.31m panchromatic) for surface assessment
- **Machine learning** classification of SAR + optical combined features
- Successfully identified buried structures that Dubai Culture plans to excavate

**What we adopted:**
- Sentinel-1 C-band SAR as additional input channel
- VV/VH polarization ratios for surface roughness detection
- Temporal SAR variance (persistent structures vs. shifting sand)

**Limitation:** SAR penetration depends on soil moisture — works best in dry arid
conditions (ideal for our Gulf/Hajar environment).

**Citation:** Published in MDPI Geosciences, Vol. 13, Issue 6, 2023.

---

### EAMENA Project — Oxford University
**"Endangered Archaeology in the Middle East and North Africa"**

The EAMENA project has documented 200,000+ archaeological sites across MENA using
remote sensing. Their Machine Learning Automated Change Detection (MLACD) tool:
- Built in **Google Earth Engine** (JavaScript)
- Uses **Sentinel-2 temporal classification** to detect land changes threatening sites
- **Open source**: https://github.com/eamena-project/EAMENA-MLACD
- Processes sequential satellite images to create land classification maps

**What we adopted:**
- GEE as primary compute platform
- Sentinel-2 temporal stacking approach
- The concept of automated site monitoring (not just detection)

**Citation:** Published in Journal of Computer Applications in Archaeology, 2024.

---

### Berganzo-Besga et al. 2021 — 10,527 Tumuli Detection
**"Hybrid MSRM-Based Deep Learning and Multitemporal Sentinel 2-Based Machine Learning Algorithm"**

Detected ~10,000 burial mounds across 30,000 km² in Iberia from a small training set.
- Combined **random forest** on multi-temporal Sentinel-2 for terrain classification
- **Deep learning (CNN)** on LiDAR for mound detection
- Detection rate: **89.5%**, precision: **0.97**
- Proved that modest seed data scales to massive discovery

**What we adopted:**
- Confidence that our 445-site database is sufficient for bootstrap training
- Multi-temporal Sentinel-2 as primary data source
- Active learning loop: train → infer → review → retrain

**Citation:** Remote Sensing, 2021, 13, 4181.

---

### Mesopotamia CORONA Imagery Study (2024-2025)
**"AI-ming backwards: Vanishing archaeological landscapes in Mesopotamia"**

Re-trained a CNN on 1960s CORONA satellite imagery to find sites destroyed by modern development.
- IoU values surpassed **85%**
- General accuracy reached **90%**
- Identified **4 new sites** confirmed through field verification

**What we could adopt (future):**
- CORONA historical imagery as additional training data (shows sites before destruction)
- Retrain on multi-era imagery for temporal depth

### CORONA coverage of the RAK/Musandam proving ground — evidence (2026-05-29)

The historical-imagery foundation (sub-project 0) hinges on CORONA frames
actually covering our AOI. Evidence that they do, pending the authoritative
USGS M2M scene-search:
- **Peer-reviewed CORONA use in the eastern UAE Hajar.** "Potential of CORONA
  Satellite Imagery for 3D Reconstruction of Archaeological Landscapes"
  (Remote Sensing, 2021) applied CORONA stereo DEM reconstruction at **Khatm Al
  Melaha, Kalba** (Sharjah east coast, ~25.0°N 56.4°E) — immediately SE of, and
  effectively contiguous with, the proving-ground bbox (W56.0/E56.3/S25.1/
  N25.7). If CORONA resolves Kalba it resolves our AOI.
- CORONA KH-4B provides "nearly global" Middle-East coverage with ~2 m features
  in ideal conditions (CAST/CORONA Atlas); the Gulf and Oman peninsula fall in
  the same swaths.
- **Bonus cross-link:** Khatm Al Melaha is itself one of the largest UAE rock-art
  sites (175+ engraved stones, ~400 motifs) → a natural record for the URAD
  rock-art hub in the broader program.

**Still to confirm empirically (needs free USGS creds):** exact frames, missions,
dates, and cloud/quality over the bbox come from a 1-command search-only run:
`python -m historical.corona_acquire` (defaults to the proving-ground bbox).
Exact frame IDs weren't extractable from the literature (academia.edu/ResearchGate
gated); the M2M search is the authoritative source anyway.

---

## 2. Technical Architecture Decisions

### Why YOLOv8 (not Faster R-CNN, SSD, or DETR)?
- **Speed:** Real-time inference on large tile datasets
- **Transfer learning:** COCO-pretrained weights transfer well to stone structures
- **Augmentation built-in:** Native mosaic, mixup, rotation support
- **Active community:** Ultralytics maintained, well-documented
- **Size variants:** n/s/m/l/x for different hardware constraints

### Why 512×512 chips (not 256 or 1024)?
- At 10m Sentinel-2 resolution, 512px = 5.12km coverage per chip
- Large enough to capture settlement clusters and terrace systems
- Small enough for reasonable batch sizes on consumer GPUs
- YOLOv8 upscales to 640px internally — 512 is optimal input

### Why multi-temporal compositing over single-date imagery?
The Birkenfeld study proved this definitively. Archaeological features are:
- Partially obscured by vegetation in one season, visible in another
- Shadow-dependent (low sun angle reveals wall heights)
- Moisture-dependent (wet season reveals old water channels)
- Noise-variable (single images have transient artifacts)

Compositing across 5 years of 4 seasonal windows produces ~20 source images per
pixel, making persistent archaeological signatures statistically robust.

### Why include SAR?
SAR is the only satellite technology that can detect buried structures. In arid
Gulf environments with dry sandy soil, C-band radar penetrates 1-2m of overburden.
This is critical for:
- Falaj channels (often partially or fully buried)
- Settlement foundations under sand/alluvium
- Buried tombs and cairns

---

## 3. Training Data Strategy

### Phase 1: Bootstrap (current — 445 sites)
- Regional seed dataset (v3.0) + subsequent expansion (v3.1-v3.2)
- Human-surveyed Google Earth sites (laceyrgb, 2026 — RAK/Musandam foothills, 63 pins)
- Approximate bounding boxes from published coordinates
- Human annotation needed to refine and expand

### Phase 2: Active Learning (target — 1000+ annotations)
- Run bootstrap model on full Hajar AOI
- Sort detections by confidence (0.4-0.7 = most informative)
- Human review of medium-confidence detections
- Add confirmed true/false positives to training set
- Retrain with expanded dataset
- Repeat 3-5 cycles

### Phase 3: Cross-Regional Transfer
- Train on combined UAE+Oman+Saudi+Bahrain+Yemen data
- Test on held-out UAE tiles
- The Berganzo-Besga study proved small training sets generalize well

### Why include distant sites (Jordan, Israel, Yemen)?
Feature transfer. The model needs to learn generalized representations of:
- Stone-on-stone construction (circular cairns look similar globally)
- Terraced slope geometry (Yemen terraces = Hajar terraces)
- Linear channel features (qanats in Iraq = falaj in Oman)
- Fortification patterns (Crusader castles share wall geometry with Gulf forts)

The more diverse the training data, the better the model generalizes to unseen
sites in the Hajar Mountains.

---

## 4. Key Open Questions

1. **Resolution gap:** Sentinel-2 (10m) may miss small structures (<10m).
   Solution: Use Sentinel-2 for initial detection, then acquire Maxar/Planet
   imagery for high-confidence zones.

2. **Geological mimicry:** Natural basalt formations in the Hajar can resemble
   stone construction. Solution: Multi-band indices (BSI, Clay, Iron) help
   distinguish worked stone from natural geology. The terrain filter (TPI, TRI)
   also helps.

3. **Modern vs. ancient structures:** The model might detect modern stone walls
   and buildings. Solution: SAR temporal variance (modern structures change,
   ancient don't) and the multi-temporal seasonal stack help differentiate.

4. **Ground truth verification:** Satellite detection is hypothesis-generating,
   not confirmatory. Every detection needs eventual field verification.
   The dashboard's "FLAG FOR SURVEY" status exists for this purpose.

---

## 5. Related Projects & Contacts

- **EAMENA Project** (Oxford): https://eamena.org — 200k+ MENA sites database
- **Archiqoo Registry**: https://archiqoo.com — 94 UAE + 60+ Oman sites
- **Sharjah Archaeology Authority**: https://saa.shj.ae — Primary UAE Hajar partner
- **RAK Antiquities & Museums**: Shimal, Dhayah, Julfar documentation
- **Saudi Heritage Commission**: AlUla, Hegra, Hail rock art
- **Oman Ministry of Heritage**: Bat/Al-Ayn, Bahla, Aflaj systems
- **Ben-Gurion University** (Birkenfeld): Golan remote sensing methodology
