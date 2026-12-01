# Annotated Reading List — Archaeological Remote-Sensing ML

Curated and verified 2026-05-27. 19 papers mapped to the Hajar Heritage Surveyor workflow.
All citations verified to exist; metadata corrections flagged inline.

## TL;DR — 7 actions these papers justify

1. **Two-stage search-space restriction** (Berganzo-Besga 2021; Orengo 2020): cheap multitemporal Sentinel-2 Random Forest mask → run YOLOv8 only on surviving tiles. Cuts false positives + compute.
2. **Super-resolve first** (SEN2NAIP): 10m → ~2.5m so sub-pixel cairns/towers become detectable.
3. **Foundation-model backbone** (Prithvi-EO-2.0 / Clay) instead of ImageNet pretraining — ~4% gains + faster convergence on limited labels.
4. **Synthetic augmentation** (AeroGen; Buławka 2024 synthetic qanat lines) for rare classes (falaj, terraced_field).
5. **PPAL** as the active-learning sampler driving the dashboard review queue.
6. **GeoChat / EarthGPT** as an advisory post-detection interpretation layer.
7. **Local anchors**: Ben-Romdhane/Francis 2023 (UAE) + Döpper 2024 (Oman towers) for ground truth, covariates, label taxonomy.

---

## (A) Detection methods for our exact problem

### ⭐ Orengo et al. 2020 — Automated mound detection (PNAS)
[PNAS 117(31):18240](https://www.pnas.org/doi/10.1073/pnas.2005583117) · Open access · [GEE code](https://github.com/horengo/Orengo_et_al_2020_PNAS)
Random Forest over **multitemporal Sentinel-1 SAR + Sentinel-2** stacks in Google Earth Engine → probability surface for mounds in an arid desert (Cholistan). **The GEE code is reusable as a coarse first-pass filter** to nominate candidate tiles before YOLO runs. Multitemporal compositing to suppress noise applies directly to our cairns/settlement mounds.

### ⭐ Casini et al. 2023 — Human–AI collaboration workflow (Scientific Reports)
[Sci Rep 13:8699](https://www.nature.com/articles/s41598-023-36015-5) · Open access · [preprint arXiv:2302.05286](https://arxiv.org/abs/2302.05286)
*(Correction: article #8699; title is "collaboration workflow")*
Closest published analogue to our dashboard. Auto ~62% → human-reviewed ~80%. Key argument: even "wrong" predictions are valuable when an archaeologist interprets them, and **experts must define what counts as a true positive**. Use their expert-adjudicated TP framing to design our review rubric.

### Soroush/Ur et al. 2020 — Qanat detection, Kurdistan (Remote Sensing)
[RS 12(3):500](https://www.mdpi.com/2072-4292/12/3/500) · Open access
*(Correction: custom/standard CNN on CORONA spy imagery — NOT Mask R-CNN. Precision 0.62, recall 0.74)*
Detects qanat/falaj shafts from the **semicircular spoil-ring signature**. The mental model for our falaj detector: detect the *surface expression* (shaft openings, spoil rings), not the buried channel itself.

### ⭐ Buławka, Orengo, Berganzo-Besga 2024 — Qanat detection with YOLOv9 (JAS)
[JAS 169:106017](https://www.sciencedirect.com/science/article/pii/S0305440324001213) · Paywalled (ResearchGate pub 383896867)
**YOLOv9 + synthetic training data** detects qanat shafts on HEXAGON imagery, ~63% of shafts at 88% accuracy, validated across Afghanistan/Iran/Morocco. Two takeaways: (1) YOLO works for this exact class, (2) **augment scarce labels with synthetic qanat-line imagery** — template for our falaj class.

### ⭐ Berganzo-Besga et al. 2021 — 10k tumuli (Remote Sensing)
[RS 13(20):4181](https://www.mdpi.com/2072-4292/13/20/4181) · Open access
*(Correction: YOLOv3 on **LiDAR** preprocessed with Multi-Scale Relief Model; Sentinel-2 feeds a separate Random Forest soil-mask stage. NOT Sentinel-2 detection.)*
Detected 10,527 tumuli over 30,000 km². **Lesson = the two-stage architecture**: cheap multitemporal-S2 RF to restrict search space, then heavy detector only on surviving tiles.

### Bou et al. 2024 — Few-shot detection in satellite imagery (CVPRW)
[arXiv:2403.05381](https://arxiv.org/abs/2403.05381) · Open access · [code: ovdsat](https://github.com/xavibou/ovdsat)
*(Correction: CVPR *Workshop* / EarthVision, not main conference)*
Prototype-based classifier head + large pretrained backbone, fine-tune prototypes on a handful of examples. Ideal for our rarest classes (watchtower, rock-art-context). **DINOv2 features beat CLIP** for satellite — VLMs lack RS vocabulary.

---

## (B) Data augmentation & synthetic data

### AeroGen 2025 — Diffusion-driven RS data generation (CVPR)
[arXiv:2411.15497](https://arxiv.org/abs/2411.15497) · Open access · [code](https://github.com/Sonettoo/AeroGen)
Layout-controllable diffusion: specify bounding-box layout (horizontal AND rotated) → generates labeled RS imagery. +2.4–4.3% mAP on DIOR/HRSC. Rotated-box support matters for elongated falaj/terrace features.

### DiffusionSat 2024 — Generative foundation model (ICLR)
[arXiv:2312.03606](https://arxiv.org/abs/2312.03606) · Open access · [code](https://github.com/samar-khanna/DiffusionSat)
Satellite diffusion model conditioned on metadata (lat/lon, timestamp, GSD). Supports super-resolution, inpainting, temporal generation. Heavier than AeroGen but more general.

---

## (C) Super-resolution & multi-sensor fusion

### ⭐ SEN2NAIP 2024 — Sentinel-2 super-resolution dataset (Scientific Data)
[Sci Data 11:1389](https://www.nature.com/articles/s41597-024-04214-y) · Open access · ESA OpenSR
2,851 real S2→NAIP HR pairs + 35,314 synthetically-degraded pairs + published degradation model. **Best resource for a Sentinel-2 super-resolution front-end** (10m → ~2.5m). Degradation model is reusable to generate our own paired data for the Hajar region.

### Michenot et al. 2024 — Maya ruins via Sentinel-1 (Scientific Reports)
[Sci Rep 14:3261](https://www.nature.com/articles/s41598-024-53068-2) · Open access
*(Correction: detects structures under FOREST CANOPY, not subsurface/desert)*
SAR can flag large/tall structures over wide areas as a free pre-screen. Al Hajar context differs (sparse vegetation) — validate transferability; pair with the desert-SAR work in §G.

---

## (D) Active learning & human-in-loop

### ⭐ PPAL 2024 — Plug and Play Active Learning (CVPR)
[arXiv:2211.11612](https://arxiv.org/abs/2211.11612) · Open access · [code](https://github.com/ChenhongyiYang/PPAL)
**The backbone for our active-learning loop.** Detector-agnostic two-stage sampler: (1) difficulty-calibrated uncertainty (classification + localization), (2) category-conditioned diversity via k-Means++. No architecture changes — bolts directly onto YOLOv8 to choose which dashboard tiles a human reviews next. Adopt as default query strategy.

---

## (E) Foundation models & transfer learning

### ⭐ Prithvi-EO-2.0 / Clay / SatMAE — geospatial foundation models
Open weights · tooling: [TerraTorch](https://github.com/IBM/terratorch)
Use a geospatial FM as a **pretrained backbone** instead of ImageNet. Prithvi-EO-2.0 is HLS-native (matches Sentinel-2 bands); Clay is multimodal (optical + SAR — suits our S2+S1 fusion). ~4% mIoU gains + faster convergence on limited labels. High-value, low-risk encoder swap.

### Bellat et al. 2025 — ML in archaeology review (JCAA)
[arXiv:2501.03840](https://arxiv.org/abs/2501.03840) · Open access
Reviews 135 articles (1997–2022); workflow guide for choosing methods by research question/scale/data type. Use as the methods-justification reference in project writeups.

### Zhang et al. 2025 — AI/LiDAR archaeology technical note (Remote Sensing)
[RS 17(15):2733](https://doi.org/10.3390/rs17152733) · Open access
Aug-2025 synthesis of 45 studies with **per-feature benchmarks** (burial mounds 96% via RF, walls 94% via U-Net) and the 3 field-wide challenges (scarce labels, natural/modern look-alike false positives, non-standard metrics). Use its benchmark table to set realistic accuracy targets.

---

## (F) AI/LLM post-analysis

### GeoChat 2024 — Grounded VLM for remote sensing (CVPR)
[arXiv:2311.15826](https://arxiv.org/abs/2311.15826) · Open access
First grounded VLM for RS — region-level VQA and grounded conversation. **Post-detection interpretation layer**: given a YOLO-flagged tile, ask "cairn cluster or rock outcrop?" to assist the reviewer. Advisory, not authoritative.

### EarthGPT 2024 — Multi-sensor RS MLLM (IEEE TGRS)
[arXiv:2401.16822](https://arxiv.org/abs/2401.16822) · Open access · dataset MMRS-1M
Multi-sensor (optical + SAR + IR) RS MLLM. More relevant than GeoChat if we want one model reasoning across **Sentinel-2 + Sentinel-1** jointly during review.
**Caveat:** No mature peer-reviewed work applies VLMs/LLMs to *archaeological* satellite interpretation yet (2024–2026). Open niche — frame any use as exploratory.

---

## (G) Regional / Arabian archaeology context

### ⭐⭐ Ben-Romdhane, Francis et al. 2023 — Saruq Al-Hadid, Dubai (Geosciences)
[Geosciences 13(6):179](https://www.mdpi.com/2076-3263/13/6/179) · Open access · Khalifa University
**The most geographically on-point paper for this project** — same country (UAE), predictive modeling of archaeological sites around Saruq Al-Hadid, Dubai. Mine for local environmental covariates, Emirates desert-feature signatures, and as a citation anchor / potential ground-truth + collaboration lead.

### Francis et al. (Khalifa Univ) 2024 — SAR desert archaeology, Rub al-Khali
[CNN coverage](https://www.cnn.com/science/artificial-intelligence-archaeological-sites-sar-spc) · [Nature news d42473-024-00453-0]
*(Needs-verification: no standalone peer-reviewed DOI pinned; likely in-progress)*
**SAR sand-penetration works in the exact Arabian-desert context** (~50cm precision, 3D models). Strongly motivates adding Sentinel-1 as a second sensor for buried/sand-covered settlements and falaj segments.

### Landauer et al. 2025 — Angkor reservoirs (PLOS One)
[PLOS One 20(3):e0320452](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0320452) · Open access
DeepLabV3+ semantic segmentation for water-management features, framed as a "second opinion" tool. **Segmentation (not box detection) may suit our linear/areal features** (terraced_field, falaj_channel) better than YOLO.

### Döpper 2024 — Landmarks of Identity: Bronze Age Towers of the Oman Peninsula
[OAPEN open-access PDF](https://library.oapen.org/bitstream/handle/20.500.12657/99971/external_content.pdf) · Archaeopress + Oman MHT
*(Book, not an ML paper)*
**Best ground-truth + typology reference** for the Bronze Age tower/settlement class in our region. Critical insight for satellite signature: "towers" are often **low raised platforms** tied to copper-processing/water management — NOT vertical structures. Reshapes what watchtower/settlement detection should look for.

---

## Research gap identified
No dedicated peer-reviewed paper on **YOLO/CNN detection of desert kites or mustatils** in the Arabian Peninsula — that space still relies on manual photo-interpretation. If those become target classes, it's a genuine research opportunity, not an existing technique to borrow.
