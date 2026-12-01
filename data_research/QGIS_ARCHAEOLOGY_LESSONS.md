# QGIS for Archaeology Series — Actionable Gap Analysis

**Source:** "QGIS for Archaeology" YouTube tutorial series (6 videos analyzed)
**Date analyzed:** 2026-05-28
**Purpose:** Identify techniques, data sources, and methodologies from the series that our Hajar Heritage Surveyor pipeline does not currently implement, and assess which gaps are worth closing.

---

## Videos Analyzed

| # | Video ID | Title | Key Focus |
|---|----------|-------|-----------|
| 1 | A99pMv4CFWg | Satellite remote sensing for archaeology | Multispectral band combos, SCP plugin, NDVI |
| 2 | pDuDx2tam84 | Predictive modeling | Multi-criteria probability model for site location |
| 3 | pt1gFXON7W4 | Visibility analysis | Viewshed (single + cumulative) from DEM |
| 4 | AzNhxb25Kvw | Working with raster data | DEM download, hillshade, slope, contours |
| 5 | eWo-CuTzlyw | LiDAR to DEM with CloudCompare | LAS/LAZ point cloud → DEM/DSM, classification filtering |
| 6 | O2YwIUcR46w | Georeferencing historical maps | GCPs, coordinate transform, digitizing features |

---

## Current Pipeline Capabilities (baseline)

Our pipeline uses:
- Sentinel-2 L2A (10 bands: B2-B4, B8, B11, B12 + seasonal composites)
- Sentinel-1 SAR (VV/VH polarization, temporal variance)
- SRTM DEM (elevation, slope, flow accumulation as terrain habitability filter)
- EMIT hyperspectral (mineralogy: clay, carbonate, iron oxide)
- Random Forest classifier in Google Earth Engine
- Spectral indices: NDVI, BSI, Clay, Iron, NDWI
- Terrain filters: slope threshold, TPI, TRI, flow accumulation
- YOLOv8 object detection on image chips
- Leaflet review dashboard with human-in-the-loop annotation

---

## GAP ANALYSIS — Actionable Findings

### GAP 1: Differential NDVI (Multi-Temporal Subtraction)
**Source:** Video 1 (A99pMv4CFWg)
**What they teach:** Calculate NDVI from two different seasons/years, then subtract one from the other. Symbolize the difference as a red ramp where deeper red = greater vegetation change. Archaeological features create persistent NDVI anomalies that become visible when background seasonal variation is subtracted out.

**Our current state:** We compute NDVI per seasonal composite and include it as an RF input feature, but we do NOT compute inter-seasonal NDVI difference maps or inter-annual NDVI difference maps as explicit feature channels.

**Action:**
- Add `NDVI_summer - NDVI_winter` as a new feature band in the GEE composite (captures irrigation/moisture anomalies around falaj channels and terraces)
- Add `NDVI_year_N - NDVI_year_N-1` for temporal persistence detection (persistent structures vs. seasonal farming)
- Cost: ~10 lines of GEE code in `01b_enhanced_imagery.py`
- **Priority: HIGH** — directly relevant to falaj and terrace detection

---

### GAP 2: Color Infrared Band Combination (B8-B4-B3 false color)
**Source:** Video 1 (A99pMv4CFWg)
**What they teach:** Three key band combinations for archaeological analysis:
1. **Natural color** (B4-B3-B2) — baseline visual
2. **Color infrared** (B8-B4-B3) — vegetation pops red, different vegetation types distinguishable, critical for crop marks and buried-feature vegetation anomalies
3. **Natural with atmospheric removal** (B12-B8-B3) — vegetation in vibrant green, geological features enhanced

**Our current state:** We use the individual bands as RF inputs and compute spectral indices, but we do NOT generate explicit false-color composites for visual inspection or as additional model features. The YOLOv8 chip generation likely uses natural color or arbitrary band combos.

**Action:**
- Generate CIR composite (B8-B4-B3) chips alongside RGB for YOLOv8 training — CIR is the standard archaeological remote sensing view
- Add B12-B8-B3 (atmospheric removal) composite as an alternative chip type for enhanced geological contrast
- Consider 6-channel input to YOLOv8 (RGB + CIR) or train separate models on each
- **Priority: MEDIUM** — the RF classifier already uses individual bands, but YOLOv8 visual detection would benefit from CIR chips

---

### GAP 3: Predictive Probability Modeling (GIS Overlay Approach)
**Source:** Video 2 (pDuDx2tam84)
**What they teach:** A multi-criteria predictive model using overlay analysis:
1. Buffer known cultural sites (100m, 300m)
2. Buffer water features (100m, 300m) — both water bodies and flow lines
3. Classify soils by drainage quality (well-drained vs. poorly-drained)
4. Clip well-drained soils to water proximity buffers
5. Merge with cultural-site buffers
6. Generate HIGH / MODERATE / LOW probability zones using symmetric difference
7. Known sites + well-drained soil + near water = HIGH
8. Wider buffers / poor soil + near water = MODERATE
9. Everything else = LOW

**Our current state:** We use a Random Forest classifier trained on spectral + terrain features, plus a binary terrain habitability filter (slope + flow). We do NOT have an explicit GIS-based predictive probability model that incorporates:
- Proximity to known archaeological sites (spatial autocorrelation)
- Soil drainage classification
- Multi-ring water proximity buffers
- Cultural feature density weighting

**Action:**
- Create a GEE-based "archaeological probability surface" using:
  - Distance to known sites (from our 445-site database) — exponential decay kernel
  - Distance to water features (wadi flowlines from OSM or HydroSHEDS)
  - Soil data (FAO SoilGrids or ISRIC — drainage class available globally)
  - Slope/aspect from SRTM
- Use this probability surface as an ADDITIONAL feature channel for the RF classifier
- Also use it as a post-classification confidence modifier (detection in HIGH zone = boosted confidence)
- This is effectively "spatial prior" injection into the ML pipeline
- **Priority: HIGH** — this is the single biggest methodological gap. Our model treats each pixel independently; adding spatial priors from known site proximity and environmental suitability would dramatically reduce false positives.

---

### GAP 4: Viewshed / Intervisibility Analysis
**Source:** Videos 3 (pt1gFXON7W4) and 5 (eWo-CuTzlyw)
**What they teach:**
- **Single-point viewshed:** Binary visibility raster from one observation point
- **Cumulative viewshed:** Multi-point analysis showing how many observer points see each area
- **Earth curvature correction** for large-area viewsheds
- **DSM vs. DEM viewsheds:** DSM (with vegetation/structures) gives realistic current visibility; DEM (bare earth) models ancient landscape visibility
- **Observer height parameter:** Adjusts for structure height (e.g., 5m for fort walls)
- Applied to defensive site networks (forts on Nevis)

**Our current state:** We have NO viewshed analysis. Our watchtower class is detected purely from spectral/morphological features. We do not model whether detected watchtowers form a coherent defensive line-of-sight network.

**Action:**
- **Stage 4 (Pattern Discovery) enhancement:** For all detected watchtower candidates, compute pairwise viewshed analysis using SRTM DEM in GEE
- Compute cumulative viewshed from known watchtower/fort locations to identify areas under visual control
- Use viewshed coverage as a validation signal: a "watchtower" detection that cannot see other known watchtowers is less likely to be real
- Identify "viewshed gaps" in defensive networks as high-priority search areas for undiscovered watchtowers
- GEE has `ee.Terrain.viewshed()` — can be done without leaving the platform
- **Priority: HIGH for watchtower validation, MEDIUM for general pipeline**

---

### GAP 5: Hillshade + DEM Overlay Compositing
**Source:** Videos 4 (AzNhxb25Kvw) and 5 (eWo-CuTzlyw)
**What they teach:** Duplicate the DEM layer, render one as hillshade (simulated sun angle), overlay the colored DEM at 50-80% transparency on top. This dramatically enhances terrain feature visibility — walls, terraces, channels, and cairns become visible that are invisible in either layer alone.

**Our current state:** We use SRTM for slope/aspect/flow as RF features, but we do NOT generate hillshade composites for visual inspection or chip generation.

**Action:**
- Generate hillshade from SRTM DEM at multiple sun angles (azimuth 315 + 45 for cross-illumination)
- Use as base layer in Leaflet dashboard for human review (hillshade under detection markers)
- Generate hillshade chips for YOLOv8 as an additional detection channel (terraces and walls show strong relief in hillshade)
- Multi-directional hillshade (4 angles averaged) reveals features regardless of orientation
- GEE: `ee.Terrain.hillshade(dem, azimuth, elevation)` — trivial to add
- **Priority: HIGH for dashboard UX, MEDIUM for model training**

---

### GAP 6: Contour Line Generation and Analysis
**Source:** Video 4 (AzNhxb25Kvw)
**What they teach:** Generate contour lines from DEM at specified intervals (5m shown). Use contour density and pattern as indicators of terrain features — terraced slopes show characteristic regular contour spacing.

**Our current state:** No contour analysis. We use slope as a continuous raster but do not extract discrete contour features.

**Action:**
- Not directly useful for the ML pipeline (slope raster is more information-rich than contours)
- BUT: contour lines at 5m intervals overlaid on the Leaflet dashboard would significantly help human reviewers interpret terrain context around detections
- **Priority: LOW for model, MEDIUM for dashboard**

---

### GAP 7: LiDAR / High-Resolution DEM Processing
**Source:** Video 5 (eWo-CuTzlyw)
**What they teach:**
- Download LiDAR from NOAA Data Access Viewer (US coastal areas)
- Process LAS/LAZ point clouds in CloudCompare
- Filter by classification (class 2 = ground → DEM, all classes → DSM)
- Rasterize at 0.5m resolution
- DSM vs. DEM choice depends on research question (ancient landscape = DEM, modern impact = DSM)
- LAS tools for reprojection of compressed LAZ files

**Our current state:** We use SRTM (30m resolution). No LiDAR data incorporated.

**Action:**
- **Data availability check needed:** Does any LiDAR coverage exist for the UAE Al Hajar region? Sources to check:
  - UAE Federal Geographic Authority (نم)
  - Sharjah Archaeology Authority
  - NCEMA (National Center for Emergency Management) — may have post-flood survey data
  - OpenTopography.org global LiDAR catalog
  - Commercial: Fugro/Riegl surveys for infrastructure projects in the area
- If LiDAR exists even for small areas, a 0.5m DEM would allow sub-pixel feature detection (individual walls, cairn stones, falaj channel walls)
- Process in CloudCompare per this tutorial's workflow, then use as ground truth for validating Sentinel-2 detections
- **Priority: HIGH value if data exists, but availability is the bottleneck**

---

### GAP 8: Georeferencing Historical Maps and Aerial Photos
**Source:** Video 6 (O2YwIUcR46w)
**What they teach:**
- Georeference scanned maps using embedded coordinates (GCPs on map grid intersections)
- Georeference historical aerial photos using landmark matching (road intersections, buildings that persist)
- Use PLSS or other cadastral systems for additional reference
- Digitize features from georeferenced maps (create vector shapefiles of historical features)

**Our current state:** No historical map/photo integration. Our training data comes from published coordinates, OSM, and manual Google Earth survey.

**Action:**
- **Sources to acquire:**
  - British Survey maps of Trucial States (1950s-1960s, available from UK National Archives / Bodleian Library)
  - RAF aerial photography of the Gulf (1940s-1960s, IWM/TNA)
  - CORONA declassified satellite imagery (1960s-1970s, USGS EarthExplorer)
  - Thesiger expedition maps (Wilfred Thesiger archive, Pitt Rivers Museum)
  - Early Sharjah/RAK archaeological survey maps (de Cardi, Potts publications)
- Georeference these using GCPs matched to modern landmarks (forts, mountain peaks, wadi confluences)
- Digitize any marked archaeological sites, tracks, settlements, water features
- Add digitized historical features to training database as additional known-site locations
- Compare historical aerial imagery to modern composites for change detection (sites visible in 1960s may be buried/destroyed now)
- **Priority: MEDIUM-HIGH** — historical maps are high-value training data but acquisition requires archival research

---

### GAP 9: ASTER DEM as Alternative/Complement to SRTM
**Source:** Video 3 (pt1gFXON7W4)
**What they teach:** ASTER Global DEM (NetCDF v003) freely available from NASA EarthData. ~30m resolution, global coverage. Used for viewshed analysis.

**Our current state:** We use SRTM 30m exclusively for terrain analysis.

**Action:**
- ASTER GDEM v3 is available in GEE as `NASA/ASTER_GDEMv003`
- Compare SRTM vs. ASTER for our AOI — they have different error characteristics:
  - SRTM: radar-derived, better in flat/moderate terrain, can have voids in steep mountains
  - ASTER: stereo-photogrammetric, sometimes better in rugged terrain, noisier overall
- Use the average or max of both to fill voids in steep Hajar gorges
- Copernicus DEM (GLO-30) is a third option, often superior to both
- **Priority: LOW** — marginal improvement over SRTM, but worth a comparison test

---

### GAP 10: Semi-Automatic Classification Plugin (SCP) Workflow
**Source:** Video 1 (A99pMv4CFWg)
**What they teach:** SCP plugin in QGIS for supervised land cover classification: ROI training, maximum likelihood / minimum distance classifiers, spectral signature plots, classification reports.

**Our current state:** We use Random Forest in GEE (more powerful) and YOLOv8 for object detection. SCP's supervised classification is methodologically weaker than our approach.

**Action:** None needed. Our GEE Random Forest + YOLOv8 pipeline is more capable than SCP's classifiers. SCP is useful for quick desktop exploration but does not add to our production pipeline.
- **Priority: NONE** — already superseded

---

### GAP 11: Soil Drainage Classification as Feature
**Source:** Video 2 (pDuDx2tam84)
**What they teach:** Download soil data from Web Soil Survey (USDA), classify by drainage quality, use drainage as a predictor of settlement suitability (well-drained soils preferred by ancient settlements).

**Our current state:** No soil data in pipeline.

**Action:**
- Add soil drainage data from global sources:
  - **ISRIC SoilGrids** (250m resolution, global): drainage class, clay content, soil type
  - **FAO Harmonized World Soil Database**: available in GEE
  - **OpenLandMap**: soil properties at 250m
- In GEE: `OpenLandMap/SOL/SOL_TEXTURE-CLASS_USDA-TT_M/v02` provides texture class
- Soil drainage is a strong archaeological predictor — ancient settlements avoided waterlogged or excessively rocky ground
- Add as feature channel to RF classifier
- **Priority: MEDIUM** — useful but 250m resolution is coarse relative to our 10m Sentinel-2 data

---

## IMPLEMENTATION PRIORITY MATRIX

| Priority | Gap | Effort | Expected Impact |
|----------|-----|--------|-----------------|
| **P0** | GAP 3: Predictive probability model (spatial priors) | Medium | Very High — reduces FPs dramatically |
| **P0** | GAP 1: Differential NDVI (inter-season/inter-year) | Low | High — new feature channel for falaj/terraces |
| **P0** | GAP 4: Viewshed analysis for watchtower validation | Medium | High — validates entire site class |
| **P1** | GAP 5: Hillshade composites (dashboard + chips) | Low | High for UX, medium for model |
| **P1** | GAP 8: Historical map georeferencing | High | High — new training data source |
| **P1** | GAP 2: CIR false-color chips for YOLOv8 | Low | Medium |
| **P2** | GAP 7: LiDAR data investigation | Variable | Very high if data exists |
| **P2** | GAP 11: Soil drainage feature | Low | Medium |
| **P2** | GAP 6: Contour lines in dashboard | Low | Medium for review UX |
| **P3** | GAP 9: ASTER DEM comparison | Low | Low |
| **Skip** | GAP 10: SCP classification | N/A | None — already superseded |

---

## QUICK WINS (< 1 hour each, high value)

1. **Differential NDVI** — Add `NDVI_summer - NDVI_winter` band to GEE composite (~10 lines)
2. **Hillshade layer** — Add `ee.Terrain.hillshade()` to dashboard tile server (~15 lines)
3. **CIR chips** — Generate B8-B4-B3 composites alongside RGB in chip export
4. **Distance-to-water feature** — Compute distance to nearest wadi from HydroSHEDS in GEE (~20 lines)
5. **Distance-to-known-sites feature** — Compute distance from each pixel to nearest site in our 445-site DB (~15 lines)

---

## METHODOLOGY NOTE: Predictive Modeling vs. ML Classification

The series teaches a **deterministic GIS overlay** approach to predictive modeling (intersect buffers, clip by soil type, union results). This is the traditional CRM/compliance approach used in US archaeology since the 1980s.

Our pipeline uses **probabilistic ML classification** (Random Forest + YOLOv8), which is more powerful but operates differently:
- RF learns feature importance from data rather than from hardcoded assumptions
- RF can discover non-obvious correlations (e.g., specific SWIR signatures associated with ancient stone)
- BUT RF treats each pixel independently — it has no concept of spatial context

**The synthesis** is to use the traditional predictive model outputs (probability surfaces) as ADDITIONAL FEATURES fed into the RF classifier. This gives the ML model access to human archaeological knowledge (settlements near water, on well-drained soil, near other sites) encoded as continuous spatial variables rather than binary overlay zones.

This hybrid approach — domain-knowledge priors as ML features — is the single highest-value insight from this video series for our pipeline.

---

## DATA SOURCES REFERENCED IN SERIES

| Source | URL | Data Type | Relevance |
|--------|-----|-----------|-----------|
| NASA EarthData (ASTER DEM) | earthdata.nasa.gov | 30m DEM (global) | Alternative to SRTM |
| USGS National Map | apps.nationalmap.gov | 1/9 arcsec DEM, LiDAR (US only) | Not applicable to UAE |
| NOAA Data Access Viewer | coast.noaa.gov/dataviewer | LiDAR point clouds (US coastal) | Not applicable to UAE |
| SRTM tiles | dwtkns.com/srtm30m (or GEE) | 30m DEM (global) | Already in pipeline |
| National Hydrography Dataset | nhd.usgs.gov | Water features (US only) | Use HydroSHEDS for global equivalent |
| Web Soil Survey (USDA) | websoilsurvey.nrcs.usda.gov | Soils (US only) | Use ISRIC SoilGrids for global |
| Sentinel-2 via SCP | scihub.copernicus.eu | 10m multispectral | Already in pipeline via GEE |
| OpenTopography | opentopography.org | LiDAR catalog (global) | Check for UAE coverage |

---

## APPENDIX: Band Combination Reference

### Sentinel-2 Archaeological Band Combinations
| Name | Bands (R-G-B) | Archaeological Use |
|------|--------------|-------------------|
| Natural Color | B4-B3-B2 | Baseline visual inspection |
| Color Infrared (CIR) | B8-B4-B3 | Vegetation anomalies, crop marks, buried features |
| Natural + Atmo Removal | B12-B8-B3 | Enhanced geology, vivid vegetation |
| SWIR Composite | B12-B11-B4 | Material discrimination (stone vs. soil) |
| Geology | B12-B11-B2 | Lithological mapping |

### Equivalent Landsat 8 Bands (for reference)
| Sentinel-2 | Landsat 8 | Wavelength |
|-------------|-----------|------------|
| B2 (Blue) | B2 | 490nm |
| B3 (Green) | B3 | 560nm |
| B4 (Red) | B4 | 665nm |
| B8 (NIR) | B5 | 842nm |
| B11 (SWIR1) | B6 | 1610nm |
| B12 (SWIR2) | B7 | 2190nm |

### NDVI Formula
```
NDVI = (B8 - B4) / (B8 + B4)
```
- Values: -1 to +1
- 0.0-0.2: Barren/bare soil
- 0.2-0.5: Scrub/shrub/grassland
- 0.6-0.9: Dense vegetation
- Archaeological anomaly detection: look for NDVI departures from surrounding terrain

### Differential NDVI (NEW — to implement)
```
dNDVI_seasonal = NDVI_summer - NDVI_winter
dNDVI_annual = NDVI_year_N - NDVI_year_N-1
```
- Persistent positive dNDVI: possible irrigation feature (falaj)
- Persistent negative dNDVI: possible buried structure affecting drainage
- Zero dNDVI despite seasonal surroundings: possible exposed rock/stone construction
