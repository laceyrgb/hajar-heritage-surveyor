# YouTube Sources: Archaeological Remote Sensing Techniques

Research compiled for the Hajar Heritage Surveyor pipeline. All techniques extracted from video transcripts retrieved 2026-05-28.

---

## Attribution

| # | Video ID | Title | Channel/Author | URL |
|---|----------|-------|----------------|-----|
| 1 | A99pMv4CFWg | Satellite Remote Sensing for Archaeology | QGIS4Arch | https://youtube.com/watch?v=A99pMv4CFWg |
| 2 | pDuDx2tam84 | Archaeological Predictive Modeling | QGIS4Arch | https://youtube.com/watch?v=pDuDx2tam84 |
| 3 | lyhdmj6WGX8 | Satellite Remote Sensing for Archaeology (2025 Interview) | Archaeology with Flint Dibble ft. Dr. Sarah Parcak | https://youtube.com/watch?v=lyhdmj6WGX8 |
| 4 | hZiXH7r85bY | Talks at Google: Space Archaeology | Dr. Sarah Parcak | https://youtube.com/watch?v=hZiXH7r85bY |
| 5 | vAtm_rkKrlM | Spectral Indices for Land & Aquatic Applications Part 1 | NASA ARSET (Amber McCullum, Britney Bodri, Juan Torres-Perez) | https://youtube.com/watch?v=vAtm_rkKrlM |
| 6 | s89xtOSQ8Ec | Spectral Indices for Land & Aquatic Applications Part 2 | NASA ARSET (Juan Torres-Perez, Britney Bodri) | https://youtube.com/watch?v=s89xtOSQ8Ec |
| 7 | fD0_EsIbmKY | Sky-View Factor as Relief Visualization Technique | RTCL.TV (Kokalj, Zaksek, Ostir) | https://youtube.com/watch?v=fD0_EsIbmKY |
| 8 | GWuaKrS1OR0 | Openness as Visualization Technique for LiDAR | RTCL.TV (Michael Doneus) | https://youtube.com/watch?v=GWuaKrS1OR0 |
| 9 | UMlUKpLFMpk | LiDAR 5 - Relief Visualization Toolbox | (German-language tutorial) | https://youtube.com/watch?v=UMlUKpLFMpk |
| 10 | Jv8NuizbWq4 | Using GIS for Predictive Modeling | Dr. Lindsey Cochran (UGA) | https://youtube.com/watch?v=Jv8NuizbWq4 |
| 11 | 67fQ05bxhdQ | Archaeological Predictive Modeling in GRASS GIS 8 | (GRASS GIS course tutorial) | https://youtube.com/watch?v=67fQ05bxhdQ |
| 12 | 2mVDDSf8Cb4 | Random Forest ML Classification in GEE with Sentinel-2 | (GEE tutorial) | https://youtube.com/watch?v=2mVDDSf8Cb4 |

**Transcript failures:** Video #9 (UMlUKpLFMpk) had no English transcript; German auto-generated transcript was retrieved and used. All other videos succeeded.

---

## Techniques We Should Integrate

### 1. Multispectral Band Combinations for Archaeological Feature Detection

**Source:** Video #1 (QGIS4Arch), Video #3 (Parcak interview), Video #4 (Parcak Google Talk)

Three band combinations are specifically recommended for archaeological remote sensing with Sentinel-2:

- **Natural Color (Bands 4-3-2):** Baseline visualization. Archaeological features sometimes visible as tonal differences.
- **Color Infrared (Bands 8-4-3):** Vegetation appears red; heavier vegetation is more vibrant. Critical for detecting crop marks and differential vegetation growth over buried features. Archaeological walls/ditches cause moisture retention differences visible in vegetation vigor.
- **Natural with Atmospheric Removal (Bands 12-8-3):** Vegetation shows in vibrant greens. Excellent for distinguishing vegetation types and detecting subtle differences caused by subsurface archaeology.

**Pipeline integration:** Our current pipeline should generate all three composites from Sentinel-2 data and overlay NDVI transparently on them. The QGIS4Arch tutorial specifically shows that reducing brightness on composites and lowering NDVI opacity atop aerial imagery reveals archaeological features that neither shows alone.

### 2. NDVI and Multi-temporal NDVI Differencing

**Source:** Video #1 (QGIS4Arch), Video #5 (NASA ARSET Part 1)

NDVI = (NIR - Red) / (NIR + Red). For Sentinel-2: (Band 8 - Band 4) / (Band 8 + Band 4).

Key archaeological applications:
- Values 0.2-0.5: scrub/shrub/grassland
- Values 0.6-0.9: dense vegetation
- Buried walls/decomposing organics retain moisture and increase vegetation density
- Different vegetation types may grow atop buried sites

**Multi-temporal differencing** is explicitly recommended: subtract NDVI from one season from another of the same year. Symbolize the difference as reds (deeper red = greater difference). Seasonal NDVI anomalies can reveal buried features that are only visible at certain moisture conditions.

**NDVI anomalies:** Subtract long-term monthly mean from current value. Negative anomaly = less green than normal (drought indicator; also potential indicator of disturbed soil/hard surfaces beneath).

**Pipeline integration:** We should compute NDVI for multiple dates across seasons and generate difference rasters. UAE has distinct wet/dry seasons that could reveal buried stone structures through differential vegetation response.

### 3. Enhanced Vegetation Index (EVI) and Soil-Adjusted Vegetation Index (SAVI)

**Source:** Video #5 (NASA ARSET Part 1), Video #6 (NASA ARSET Part 2)

- **EVI:** Better than NDVI for dense tropical vegetation. Uses blue band correction.
- **SAVI:** Better for sparse/arid vegetation. Accounts for soil background brightness.
- **EVI2:** Newer variant available from VIIRS products, no blue band needed.

**Pipeline integration:** SAVI is critical for UAE/Hajar mountain context where vegetation is sparse and soil dominates. NDVI alone will be noisy in arid environments; SAVI should be our primary vegetation index.

### 4. Mid-Infrared for Geological/Material Discrimination

**Source:** Video #3 (Parcak interview), Video #4 (Parcak Google Talk)

Parcak's team uses WorldView-3 satellite imagery with mid-infrared bands to discriminate different geological deposits and building materials. Near-infrared detects water/moisture differences; mid-infrared allows discrimination of geological types. At Saqqara, mid-infrared made tomb structures "really, really clear" where standard visible/NIR processing showed only hints.

**Pipeline integration:** Sentinel-2 Band 11 (SWIR-1, 1610nm) and Band 12 (SWIR-2, 2190nm) can serve similar geological discrimination roles. We should compute SWIR-based indices and false color composites using SWIR bands for detecting stone structures against surrounding geology.

### 5. Sky-View Factor (SVF)

**Source:** Video #7 (RTCL.TV - Kokalj et al.)

A novel relief visualization technique based on diffuse illumination. SVF represents the proportion of sky visible from any given point on the terrain. Unlike hillshading, SVF has no directional bias -- it eliminates the problem of features parallel to the light beam being invisible and deep shadow obscuring detail. Particularly beneficial for recognizing small-scale features from high-resolution DEMs.

**Pipeline integration:** Must implement SVF computation on our DEM data. Critical for detecting subtle cairn, wall, and terrace features in the Hajar mountains where standard hillshade fails due to steep terrain and directional bias.

### 6. Openness (Positive and Negative)

**Source:** Video #8 (RTCL.TV - Doneus)

Openness is a DTM visualization technique that does not suffer from directional bias. It provides clear distinction between relief features and surroundings, and between highest and lowest points of features. Found to be more effective than SVF and Local Relief Model (LRM) for identifying and outlining archaeological features on LiDAR-derived DTMs.

**Pipeline integration:** Implement both positive openness (highlights ridges, mounds, walls) and negative openness (highlights depressions, ditches, pits). The combination of positive and negative openness is ideal for mapping and outlining archaeological features.

### 7. Relief Visualization Toolbox (RVT) Multi-Method Approach

**Source:** Video #9 (German LiDAR tutorial)

The RVT software generates multiple visualization derivatives simultaneously from a single DEM:
- **Hillshade** (standard, single-direction)
- **Multi-directional Hillshade** (simulates sunlight from multiple directions simultaneously -- much better for archaeology than single-direction)
- **Principal Component Analysis of hillshades**
- **Sky-View Factor**
- **Local Dominance Model** (best for topographic features)
- **Slope**
- Each generates both 8-bit (visualization) and higher-precision (GIS analysis) versions

Key insight from the tutorial: **which visualization method works best must be decided feature by feature**. Built structures may be best in multi-hillshade or slope gradient; paths and forest disturbances in SVF; topographic anomalies in Local Dominance. A strategy should be developed for which methods work best under which spatial conditions.

**Pipeline integration:** We should implement an automated multi-visualization pipeline that generates all RVT outputs simultaneously and presents them as switchable layers. This lets analysts compare techniques per-feature rather than committing to one.

### 8. Machine Learning Land Cover Classification (Random Forest)

**Source:** Video #12 (GEE Random Forest tutorial)

Complete workflow for supervised land cover classification using Random Forest in Google Earth Engine:
1. Create training polygons for each land cover class (minimum 10-12 per class for small areas, 20-30 for larger)
2. Use false-color composite (B8-B4-B3) for easier visual interpretation during training
3. Merge all training features into single collection
4. Split 80% training / 20% validation using random column
5. Sample training regions from satellite image
6. Apply ee.Classifier.smileRandomForest
7. Classify the full image
8. Evaluate with confusion matrix and overall accuracy
9. Extract variable importance to understand which bands drive classification

Variable importance analysis showed Band 1, Band 11, Band 4, and Band 8 as most important for land cover classification.

**Pipeline integration:** We should implement Random Forest classification to distinguish archaeological vs. natural features. Training data from known sites can be used to classify the landscape. The variable importance analysis helps us understand which spectral bands are most diagnostic.

### 9. Archaeological Predictive Modeling (Inductive/GIS-Based)

**Source:** Video #2 (QGIS4Arch), Video #10 (Dr. Cochran), Video #11 (GRASS GIS)

**Inductive approach (data-driven):**
- Buffer known sites and water features at multiple distances (100m, 300m)
- Classify soils by drainage quality (well-drained vs. poorly-drained)
- Intersect buffers with soil classifications to create probability zones
- Use symmetrical difference to carve out high/moderate/low probability areas

**Deductive approach (theory-driven, more advanced):**
- Maximum Entropy (MaxEnt) -- borrowed from ecological niche modeling
- Random Forest regression
- Bayesian statistics with informative priors
- Fuzzy logic / fuzzification -- dissolves hard boundaries into probability gradients
- Circuitscape energy-flow modeling for movement corridors

**Key statistical workflow (GRASS GIS tutorial):**
1. Query environmental values at known site locations (v.what.rast)
2. Export to spreadsheet, create histograms per variable
3. Identify natural cutoffs using mean +/- 1 standard deviation
4. Create binary maps using map algebra (boolean if/then)
5. Combine binary maps as weighted average
6. Test against held-out validation sites
7. Iterate: adjust weights, add/remove variables

**Environmental covariates used in the GRASS GIS tutorial:**
- Total visibility (viewshed analysis)
- Aspect (direction slope faces)
- Slope (degrees)
- Precipitation (paleoclimate reconstruction at 2kyr intervals)
- Distance to water (walking cost in seconds from streams)

**Pipeline integration:** We should build an automated predictive model using our known UAE archaeological sites as training data, computing probability surfaces from terrain, water proximity, geology, and spectral indices.

### 10. Citizen Science and Crowdsourced Site Detection

**Source:** Video #4 (Parcak Google Talk)

GlobalXplorer platform: 88,000+ users from 120 countries looked at millions of satellite images. In Peru, the crowd found 29,000 anthropogenic features, of which 800+ were confirmed as major archaeological sites. Crowd accuracy rate: ~85%, not much worse than professional remote sensing experts. A minimum of 6 people must agree on a single image tile before it gets flagged.

Machine learning component being added to prioritize which tiles the crowd should examine.

**Pipeline integration:** Our detection pipeline outputs could be validated through a crowdsourcing step where local heritage volunteers review flagged areas.

---

## Spectral Indices Catalog

### Vegetation Indices

| Index | Formula | Sentinel-2 Bands | Use Case | Source |
|-------|---------|-------------------|----------|--------|
| **NDVI** | (NIR - Red) / (NIR + Red) | (B8 - B4) / (B8 + B4) | Vegetation health, crop marks over buried archaeology, seasonal monitoring | Videos #1, #5 |
| **EVI** | 2.5 * (NIR - Red) / (NIR + 6*Red - 7.5*Blue + 1) | Uses B8, B4, B2 | Dense vegetation areas, reduces atmospheric/soil effects | Video #5 |
| **EVI2** | 2.5 * (NIR - Red) / (NIR + 2.4*Red + 1) | B8, B4 | Like EVI but no blue band needed; available from VIIRS | Video #5 |
| **SAVI** | ((NIR - Red) / (NIR + Red + L)) * (1 + L) | B8, B4 (L=0.5 typical) | Sparse/arid vegetation; reduces soil background noise | Video #5 |

### Terrain/Burn Indices

| Index | Formula | Sentinel-2 Bands | Use Case | Source |
|-------|---------|-------------------|----------|--------|
| **NBR** | (NIR - SWIR2) / (NIR + SWIR2) | (B8 - B12) / (B8 + B12) | Burned area mapping; also useful for detecting cleared/disturbed ground | Video #5 |

### Aquatic/Water Quality Indices

| Index | Formula | Bands | Use Case | Source |
|-------|---------|-------|----------|--------|
| **NDTI** | (Red - Green) / (Red + Green) | B4, B3 for S2 | Turbidity assessment in inland water bodies | Video #6 |
| **NDCI** | (RedEdge1 - Red) / (RedEdge1 + Red) | (B5 - B4) / (B5 + B4) for S2 | Chlorophyll concentration in turbid/productive waters | Video #6 |
| **NDAVI** | (NIR - Blue) / (NIR + Blue) | (B8 - B2) / (B8 + B2) | Submerged aquatic vegetation detection in shallow clear waters | Video #6 |
| **FAI** | R_NIR - [R_Red + (R_SWIR - R_Red) * (lambda_NIR - lambda_Red)/(lambda_SWIR - lambda_Red)] | Red, NIR, SWIR | Floating algae detection (sargassum, kelp) | Video #6 |

### Key Band Assignments

**Sentinel-2:**
- B2: Blue (490nm) -- 10m resolution
- B3: Green (560nm) -- 10m resolution
- B4: Red (665nm) -- 10m resolution
- B5: Red Edge 1 (705nm) -- 20m resolution
- B6: Red Edge 2 (740nm) -- 20m resolution
- B7: Red Edge 3 (783nm) -- 20m resolution
- B8: NIR (842nm) -- 10m resolution
- B8A: NIR narrow (865nm) -- 20m resolution
- B11: SWIR-1 (1610nm) -- 20m resolution
- B12: SWIR-2 (2190nm) -- 20m resolution

**Landsat 8/9 equivalents:**
- B2: Blue, B3: Green, B4: Red, B5: NIR, B6: SWIR-1, B7: SWIR-2
- NDVI = (B5 - B4) / (B5 + B4)

---

## Environmental Covariates for Predictive Modeling

Compiled from all predictive modeling videos (#2, #10, #11). Every variable mentioned:

### Terrain-Derived (from DEM)
- **Elevation** (raw DEM values)
- **Slope** (degrees) -- most models use < 10 degrees as settlement threshold
- **Aspect** (cardinal direction of slope face) -- south-facing preferred in many cultures
- **Viewshed / Total Visibility** (number of points visible from each location) -- critical for defensive/tower sites
- **Curvature** (convexity/concavity of terrain)
- **Topographic Position Index** (ridge vs. valley vs. flat)
- **Local Dominance** (topographic prominence in local context)

### Hydrology-Derived
- **Distance to water** (Euclidean or walking-cost from streams/rivers/springs)
- **Buffer zones around water features** (100m, 300m concentric rings)
- **Watershed boundaries**
- **Stream order** (Strahler classification)
- **Drainage density**

### Soils
- **Soil drainage classification** (well-drained, moderately well-drained, poorly drained, excessively drained)
- **Soil type / geological substrate**
- **Soil fertility indicators**

### Geology
- **Geological formation type** (limestone, sandstone, alluvial, etc.)
- **Geological fracturing** (from SAR data)
- **Material composition** (distinguishable via SWIR bands)

### Vegetation/Land Cover
- **NDVI values** (both current and multi-temporal)
- **Vegetation type classification**
- **Land cover class** (from supervised classification)

### Climate/Paleoclimate
- **Precipitation** (modern and reconstructed paleoclimate)
- **Temperature** (modern and reconstructed)
- **Paleoenvironmental reconstructions** (ice core data, AMS radiocarbon-calibrated)

### Cultural/Movement
- **Tobler walking formula** (estimates travel time given slope and load weight)
- **Least-cost path analysis** (optimal routes between points)
- **Circuitscape energy-flow modeling** (movement corridors through landscape)
- **Trade network proximity**
- **Distance to known sites** (spatial autocorrelation)
- **Survey bias correction** (accounting for uneven survey coverage)

---

## Visualization Methods

### Standard Hillshade
Single directional light source illumination of DEM. Has two critical weaknesses: (1) features parallel to light beam become invisible, (2) deep shadows obscure detail in steep terrain. Still useful as a baseline.

### Multi-Directional Hillshade
Simulates sunlight from multiple directions simultaneously. Greatly reduces directional bias. Areas in shadow from one direction are illuminated from another. "Usually quite excellent" for archaeology per the RVT tutorial.

### Sky-View Factor (SVF)
Measures proportion of visible sky hemisphere from each point. Eliminates directional bias entirely. Excellent for paths, forest disturbances, and linear features. Poor for detecting large built structures like forts. (Video #7)

### Openness (Positive and Negative)
- **Positive openness:** Highlights convex features (walls, mounds, ridges). High values = exposed/elevated.
- **Negative openness:** Highlights concave features (ditches, pits, depressions). High values = enclosed/depressed.
- No directional bias. More effective than SVF and Local Relief Model for identifying/outlining archaeological features. (Video #8)

### Local Relief Model (LRM)
Removes large-scale terrain trends to emphasize small local features. Useful but found less effective than openness for archaeological feature identification.

### Local Dominance
Measures topographic prominence within local context. Best for identifying topographic anomalies and landscape-scale features. (Video #9)

### Principal Component Analysis (PCA) of Multiple Hillshades
Generates PCA from hillshades at different azimuths. Good for fine structures but may wash out larger features. (Video #9)

### Slope Gradient
Simple slope calculation. Good for detecting terrace walls, platform edges, and other sharp breaks in slope. (Video #9)

### NDVI Overlay on Band Composites
Placing NDVI layer at reduced opacity over natural color or aerial imagery. Draws out features that neither dataset shows independently. Explicitly recommended in Video #1 for archaeological survey.

### Multi-Temporal False Color Animation
Comparing band composites or indices across dates to visualize seasonal change. Useful for identifying features that only appear under specific moisture/vegetation conditions.

---

## Data Sources Referenced

### Free Satellite Imagery
- **NASA Earthdata Search** (earthdata.nasa.gov) -- Landsat, MODIS, VIIRS; 15-30m resolution; free
- **Copernicus Open Access Hub** -- Sentinel-2 data; 10m resolution; free
- **USGS Earth Explorer** (earthexplorer.usgs.gov) -- Landsat archive back to 1970s; free
- **Google Earth Engine** (code.earthengine.google.com) -- Cloud processing platform with Landsat, Sentinel-2, MODIS, VIIRS catalogs; free for research
- **Maxar Technologies / DigitalGlobe** -- Very high resolution (0.5m); commercial but sometimes available through partnerships; ~$200-300/image

### NDVI Products (Pre-Computed)
- **MODIS/Terra 16-day NDVI** (MOD13Q1) -- 250m, global, every 16 days; from LP DAAC
- **VIIRS NDVI** -- 500m, global, 16-day composite; similar to MODIS
- **Landsat NDVI** -- Available on request from USGS EROS Center
- **VIP (Vegetation Index and Phenology)** -- 30-year global NDVI/EVI dataset from AVHRR+MODIS; University of Arizona collaboration
- **AppEEARS** (appeears.earthdatacloud.nasa.gov) -- Analysis-ready NASA data products with built-in visualization

### Elevation/Terrain Data
- **SRTM (Shuttle Radar Topography Mission)** -- ~30m global DEM
- **NED (National Elevation Dataset)** -- US-specific, various resolutions
- **State/country-specific LiDAR** -- Varies by jurisdiction; some states have 1-3m resolution statewide

### Soils Data
- **NRCS Web Soil Survey** (websoilsurvey.nrcs.usda.gov) -- US soils with drainage classification
- **Geospatial Data Gateway** -- USDA soils and environmental data

### Hydrology Data
- **National Hydrography Dataset (NHD)** -- US flowlines and water bodies; geodatabase format
- **HydroSHEDS** -- Global hydrological data derived from SRTM

### Geology
- **National Geologic Map Database** (ngmdb.usgs.gov) -- US geological maps with interpretation guides

### GIS Software
- **QGIS** -- Free, open source. Semi-Automatic Classification Plugin (SCP) for satellite data download/processing
- **GRASS GIS** -- Free, open source. Strong raster analysis and map algebra
- **Google Earth Engine** -- Cloud-based, JavaScript/Python. Free for research
- **R** -- Free, statistical computing with spatial packages
- **Relief Visualization Toolbox (RVT)** -- Free, standalone tool for DEM visualization derivatives

### Archaeological Platforms
- **GlobalXplorer** (globalxplorer.org) -- Crowdsourced satellite imagery analysis for archaeology

---

## Gaps in Our Current Pipeline

Based on techniques taught across all 12 videos, the following specific capabilities are missing or underutilized in the Hajar Heritage Surveyor:

### 1. Multi-temporal NDVI Differencing
We currently compute single-date indices. We should compute NDVI across multiple dates (wet season vs. dry season minimum) and generate difference rasters. Buried stone structures in the Hajar mountains will cause different vegetation responses between wet and dry periods.

### 2. SAVI Instead of (or alongside) NDVI
In arid/semi-arid UAE conditions with sparse vegetation and bright soil, NDVI is noisy and unreliable. SAVI with an L factor of 0.5 should be our primary vegetation index. This was not mentioned in our current pipeline documentation.

### 3. SWIR-Based Geological Discrimination
We are not using Sentinel-2 SWIR bands (B11, B12) for geological/material discrimination. Parcak's work shows mid-infrared is critical for detecting building materials against geological background. We should generate SWIR false-color composites and compute indices like (B11-B12)/(B11+B12) for lithological mapping.

### 4. Sky-View Factor and Openness
Our terrain visualization relies on standard hillshade, which has known directional bias. We must implement SVF and positive/negative openness as primary terrain visualization methods. Openness is explicitly shown to outperform SVF and LRM for archaeological feature detection.

### 5. Multi-Directional Hillshade
Even before implementing SVF/openness, multi-directional hillshade is a quick improvement over single-direction hillshade. Should be generated automatically alongside standard hillshade.

### 6. Local Dominance Model
Not currently computed. Useful for identifying topographic anomalies that could indicate artificial mounds, platforms, or other archaeological earthworks.

### 7. Automated Predictive Model
We have no probability surface generation. Using known UAE archaeological sites as training data with terrain covariates (slope, aspect, distance to water, viewshed, geology) we should generate a site probability raster for the survey area. The GRASS GIS tutorial provides a complete methodology: query values at known sites, identify statistical thresholds, create binary maps, combine as weighted average, validate against held-out test set.

### 8. Random Forest Classification
We are not using machine learning for land cover or feature classification. The GEE tutorial provides a complete workflow for Random Forest classification on Sentinel-2. We should train a classifier on known archaeological vs. non-archaeological sites using all 12 Sentinel-2 bands.

### 9. Fuzzy Logic for Boundary Handling
Our probability thresholds are hard boundaries. Dr. Cochran's lecture specifically recommends fuzzy inferential systems (fuzzification) to dissolve binary boundaries into probability gradients. This would improve the realism of our predictive surfaces.

### 10. Tobler Walking Cost Analysis
Distance-to-water should be computed as walking cost (accounting for slope) rather than Euclidean distance. The Tobler hiking function estimates travel time given slope and load weight, producing more archaeologically meaningful proximity measures.

### 11. False Color Composite Library
We should automatically generate and cache the three standard archaeological composites (Natural Color B4-3-2, Color Infrared B8-4-3, Natural+Atmospheric Removal B12-8-3) for every Sentinel-2 tile we process, plus NDVI at reduced opacity overlaid on each.

### 12. Band Combination for Training Data Interpretation
For any manual training polygon creation, false-color composite (B8-B4-B3) should be the default view rather than true color. The GEE tutorial emphasizes that vegetation and water features are far more distinguishable in false color, making training data creation more accurate.

### 13. Cloud Masking Pipeline
Both the NASA ARSET and GEE tutorials emphasize sensor-specific cloud masking as a prerequisite. Sentinel-2 uses QA60 band; Landsat uses QA_PIXEL band. Our pipeline needs robust cloud masking before computing any indices.

### 14. Validation Framework
Every predictive model source emphasizes the need for rigorous validation: 70-80% training / 20-30% testing split, confusion matrices, overall accuracy reporting, and iterative refinement. We need a formal validation protocol rather than visual spot-checking.
