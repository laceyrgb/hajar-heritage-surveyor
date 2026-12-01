# Hyperspectral Professional Integration — Hajar Heritage Surveyor

> Date: 2026-05-28
> Author: research pass, laceyrgb
> Status: integration roadmap for the next pipeline iteration
> Target: production-grade hyperspectral analysis on EMIT + PRISMA + EnMAP fused with our Sentinel-2/Sentinel-1 stack

The current pipeline (`01b_enhanced_imagery.py`) extracts **four hand-picked EMIT band ratios** (clay@2210nm, carbonate@2340nm, iron@900nm, moisture@1900nm) and median-composites them across 24 scenes. This document specifies how to upgrade that to a **professional imaging-spectroscopy workflow** using the same techniques used by NASA JPL (EMIT mission), USGS (Tetracorder), DLR (EnMAP-Box), and the published archaeological hyperspectral literature.

---

## 1. Executive Summary — Top 5 Actionable Upgrades

Ranked by signal-gain-per-engineering-hour:

| # | Upgrade | Effort | Expected Gain | Priority |
|---|---|---|---|---|
| 1 | **Replace 4 band-ratios with continuum-removed absorption-depth features** computed over the full 285-band EMIT cube. Captures *depth*, *position*, and *asymmetry* of each diagnostic feature, not just intensity at one wavelength. | 1–2 days | Major — this is the single largest gap vs. industry standard. Tetracorder, ENVI MTMF, and every published hyperspectral mineral map uses continuum removal. | **P0** |
| 2 | **Ingest EMIT L2B Mineral Identification** (`EMITL2BMIN` — already operational on LP DAAC). NASA JPL already runs Tetracorder on every EMIT scene and publishes per-pixel calcite / kaolinite / illite / hematite / goethite / gypsum identifications with band depth. We can pull this product directly instead of re-deriving it badly. | 0.5 day | Major — leapfrogs five years of method development; replaces our hand-rolled indices with peer-reviewed JPL identifications. | **P0** |
| 3 | **Spectral Angle Mapper (SAM) vs USGS splib07 / ECOSTRESS lib** for site-typing. Compute per-pixel angle to lab spectra of lime-mortar, mud-brick clay, fired-brick, gypsum-plaster — emit thresholded masks into the RF as covariates. | 2–3 days | Large — gives the model an explicit "this pixel looks like ancient lime plaster" feature instead of asking it to learn 285-band patterns from 4 indices. | **P0** |
| 4 | **Linear Spectral Unmixing with VCA endmembers** to get sub-pixel fraction maps. EMIT pixels are 60 m × 60 m — a 5 m cairn or 2 m wall is sub-pixel, so abundance maps are the *only* way to detect them spectrally. | 3–4 days | Large — addresses the resolution problem head-on. Faynan archaeology paper (Savage & Levy 2011) proved SMA works for sub-pixel archaeological detection. | **P1** |
| 5 | **Switch RF cross-validation to spatial-block CV** using `blockCV`. Current implementation almost certainly inflates accuracy by 10-28% via spatial autocorrelation leakage between train/test pixels. | 0.5 day | Critical for honest evaluation — without this, our reported accuracy is overconfident and the model is overfitting site neighborhoods, not learning archaeological signatures. | **P0** |

**Bonus P1 upgrades:** ISOFIT-validated atmospheric correction, RX anomaly detector run as a separate "weird stuff" channel, spectral feature selection via mutual information, fusion with PRISMA (30 m) and EnMAP (30 m) on top of EMIT (60 m) for sharper sub-pixel work.

---

## 2. Hyperspectral Sensor Inventory — UAE Al Hajar Coverage

| Sensor | Operator | Spectral Range | Bands | GSD | UAE Coverage | Access | GEE Asset | Use for Hajar |
|---|---|---|---|---|---|---|---|---|
| **EMIT** | NASA / JPL on ISS | 381–2493 nm | 285 (~7.5 nm) | **60 m** | YES — Arabian Peninsula extensively covered; ~800 scenes used in the Nafud/Rub al-Khali provenance study | Free, no registration via earthaccess; GEE ingested | `NASA/EMIT/L2A/RFL` (L2A reflectance) + use LP DAAC for L2B mineral product | **Primary** — already in pipeline. Pull L2B mineral product too. |
| **PRISMA** | ASI (Italy) | 400–2500 nm | 240 (VNIR+SWIR) | **30 m** | Tasked acquisition only — must submit request; no systematic UAE coverage; archive variable | Free for research after registration at prisma.asi.it; commercial separate | NOT in GEE — manual L2D download | **Secondary** — request acquisitions over RAK target areas. Spatially sharper than EMIT, validated for archaeology in Aquileia, Alba Fucens. |
| **EnMAP** | DLR / GFZ (Germany) | 420–2450 nm | 224 | **30 m** | Tasked acquisition + global archive growing fast; SpectralEarth dataset covers globally | Free for research via EOWeb GeoPortal; CC license | NOT in GEE — STAC at geoservice.dlr.de | **Secondary** — best modern spaceborne hyperspectral (post-2022). EnMAP-Box QGIS plugin is industry-standard processing tool. |
| **DESIS** | DLR + Teledyne Brown on ISS | 400–1000 nm | 235 (2.55 nm) | **30 m** | Available — ISS orbit covers UAE; Teledyne commercial gating | Scientific-use free via DLR data portal; commercial through TBE | NOT in GEE | **Tertiary** — VNIR only, no SWIR clay/carbonate region — less useful for our mineral targets. Useful for vegetation stress on terraces / falaj. |
| **Hyperion** | USGS / NASA EO-1 | 400–2500 nm | 220 calibrated | 30 m | Archive 2003–2017 only — sensor decommissioned 2017 | Free via USGS EarthExplorer | NOT in GEE | **Historic archive only** — useful for change detection against modern EMIT/PRISMA. Savage & Levy 2011 Faynan study used Hyperion. |
| **GaoFen-5 / AHSI** | CNSA (China) | 380–2500 nm | 330 | 30 m | Yes (60 km swath polar orbit) | Free for registered users via CNSA portal — international access historically slow | NOT in GEE | **Optional** — most spectral bands of any operational sensor but geopolitical/access friction. |
| **HISUI** | JAXA on ISS | 400–2500 nm | 185 | 30 m | Tasked acquisition; limited public archive | METI/JSS — non-trivial | NOT in GEE | **Skip** — limited access vs. EnMAP/PRISMA. |
| **SBG (VSWIR)** | NASA decadal mission | 380–2500 nm | ~250 | 30 m | Pre-Phase A; **launch readiness 2028** | Will be free public | Future | **Plan ahead** — when launched, this becomes the gold standard. |
| **TRISHNA** | CNES / ISRO | TIR + VSWIR | TIR primary | 57 m TIR / 5 m optical | Launch 2026/2027 | Free planned | Future | **Plan ahead** — thermal complement to EMIT. |
| **AVIRIS-NG** | NASA airborne | 380–2510 nm | 425 | ~3–10 m | Limited — campaign-based, no UAE flights public | Free for past campaigns | NOT in GEE | **N/A** — no UAE coverage; mention as the methodological gold standard. |

### Recommended sensor stack for Hajar:

1. **EMIT (60 m, free, GEE)** — workhorse for spectral content, full 285 bands SWIR-rich
2. **PRISMA (30 m, free, manual)** — submit acquisition requests targeting RAK polygons for spatial sharpening
3. **EnMAP (30 m, free, manual)** — pull from SpectralEarth STAC; archive over UAE growing
4. **Sentinel-2 (10/20 m, free, GEE)** — already integrated; pansharpening anchor
5. **Sentinel-1 SAR (10 m, free, GEE)** — already integrated; subsurface penetration

**Citation footing for the sensor inventory:**
- EMIT L2A spec: NASA Earthdata `lpcloud-emitl2arfl-001`
- EMIT L2B Tetracorder ATBD: LP DAAC document 1659 (EMITL2B_ATBD_v1.pdf)
- PRISMA archaeology: Pepe et al. 2022 (`10.3390/land11112070`) and Pansharpening for archaeology (arxiv 2404.05447)
- EnMAP mineral mapping: Reko Diq study `S0034425724004152` (Pakistan analog to Hajar — porphyry/alteration mineralogy in arid mountains)
- SBG mission: NASA SBG decadal site (`sbg.jpl.nasa.gov`)

---

## 3. Recommended Python Tool Stack

Production-grade hyperspectral processing on Python in 2026. Install order matters because some packages have conflicting numpy pins.

```bash
# Core I/O and array math
pip install rasterio numpy xarray netCDF4 dask

# Hyperspectral-specific
pip install spectral              # SPy — base library, ENVI reader, classifiers, libraries
pip install pysptools             # endmember extraction, unmixing, target detection
pip install hy-tools              # BRDF + topographic + glint correction
pip install spyndex               # 200+ spectral indices, standardized formulas
pip install hypercoast            # interactive viz + earthaccess search for EMIT/PACE/DESIS

# Atmospheric correction
pip install isofit                # NASA JPL — operational EMIT/AVIRIS-NG AC
# OR ACOLITE: clone github.com/acolite/acolite (PRISMA / DESIS / Hyperion / EnMAP)

# Spectral libraries
pip install splib07-loader        # USGS splib07 access from Python
# ECOSTRESS comes built into spectral.EcostressDatabase

# Deep learning
pip install torch torchvision     # for DeepHyperX models, SpectralFormer
# clone github.com/nshaud/DeepHyperX for ready-made 1D/3D CNN benchmarks

# Validation
pip install scikit-learn          # base classifiers + metrics
# blockCV is R, but use sklearn GroupKFold with spatial-block group IDs

# Visualization
pip install leafmap geemap        # already in pipeline
pip install matplotlib seaborn
```

### Library-by-library rationale

**`spectral` (SPy)** — the foundational Python module for hyperspectral imagery: reads ENVI/HDF formats, provides `EcostressDatabase` and `USGSDatabase` classes for accessing spectral libraries, has `SAM`, `MatchedFilter`, `RX` detectors baked in. Yale calibration lab maintains it. https://www.spectralpython.net/

**`pysptools`** — implements N-FINDR, PPI, ATGP, VCA, NFINDR endmember extraction; UCLS/NNLS/FCLS unmixing; ACE/CEM/GLRT/MatchedFilter detection. The most comprehensive open-source unmixing/target detection toolbox. https://github.com/ninsbl/pysptools

**`hytools`** — NASA NEON AOP standard. FlexBRDF, SCS+C topographic correction. Critical if you're processing raw L1 imagery (we're not — EMIT L2A is already reflectance — so this is lower priority but mandatory if you ever go to L1).

**`spyndex`** — 200+ standardized indices including hyperspectral-specific ones (NDCI, NDII, MNF). Lets us compute spectrum-derived covariates with a one-liner instead of band-ratio expressions. Published in Nature Scientific Data 2023.

**`hypercoast`** — opengeos package by Qiusheng Wu; provides `hypercoast.search_emit` and `hypercoast.read_emit` with direct earthaccess integration. Best UI for spectral signature inspection.

**`isofit`** — NASA JPL's operational atmospheric correction; Bayesian MAP retrieval; **already the algorithm used to generate EMIT L2A products** so re-running it is redundant *unless* we want uncertainty estimates per-pixel (which we should — see §6).

**`prismatools`** — newly published 2026 (ElsevierSoftwareX/SOFTX-D-25-00809) — read/visualize/analyze PRISMA L2 products in xarray. Use this when we pull PRISMA scenes for Hajar.

**`DeepHyperX`** — PyTorch benchmark suite implementing 1D-CNN (Hu et al.), 3D-CNN (Hamida, Chen, Li, He, Luo), 1D-RNN (Mou). Plug-and-play comparison against our RF baseline.

---

## 4. Industry-Standard Processing Workflow

Below is the canonical chain from L1 radiance to per-pixel classification, with the stages we should bolt onto our existing pipeline. EMIT L2A is already atmospherically corrected so we skip stage 1 (but should validate it).

### 4.1 Stage 1 — Atmospheric correction (already done for EMIT L2A)

EMIT L2A reflectance is generated by ISOFIT (Thompson et al. 2018, 2022). It uses Bayesian Maximum A Posteriori joint retrieval of surface reflectance + water vapor + aerosols, propagating uncertainty per-pixel. The L2A product ships with a per-pixel uncertainty band — **pull it and use it as a weighting in downstream classification**.

For PRISMA / EnMAP / DESIS, we will need to run AC ourselves. The two production options:

| Tool | Best for | Notes |
|---|---|---|
| **ISOFIT** | EMIT, AVIRIS-NG, NEON AOP | NASA JPL operational. Use this for VSWIR over land. |
| **ACOLITE** | PRISMA, DESIS, EnMAP, Hyperion, HICO | Dark Spectrum Fitting (DSF). Currently the dominant water/coastal AC; works "with reasonable success" over land. ACIX-III evaluated it for PRISMA. |

```bash
# ISOFIT example for raw L1 radiance
isofit apply_oe input_rdn.hdr loc_file.hdr obs_file.hdr work_dir/
# Outputs: rfl, uncertainty, state_vector
```

```bash
# ACOLITE example for PRISMA L1
python /path/to/acolite/launch_acolite.py \
  --cli --settings=acolite_prisma.txt --inputfile=PRS_L1_STD_OFFL_*.he5
```

### 4.2 Stage 2 — Spectral smoothing and bad-band removal

EMIT has water-vapor absorption bands around 1380 nm and 1880 nm that are noisy and uninformative. Standard practice:

```python
import numpy as np
import xarray as xr

def emit_clean_bands(cube: xr.DataArray) -> xr.DataArray:
    """
    Mask the bad bands and smooth.
    cube: (bands, y, x) with wavelengths in cube.wavelengths attr.
    """
    wl = cube.wavelengths.values  # 285 wavelengths
    # Standard EMIT bad-band ranges (water vapor and OH)
    bad_ranges = [(1320, 1430), (1780, 1970), (2440, 2500)]
    mask = np.ones_like(wl, dtype=bool)
    for lo, hi in bad_ranges:
        mask &= ~((wl >= lo) & (wl <= hi))
    cube = cube.isel(bands=np.where(mask)[0])

    # Savitzky-Golay smoothing along spectral axis (3rd order, window 7)
    from scipy.signal import savgol_filter
    smoothed = savgol_filter(cube.values, window_length=7, polyorder=3, axis=0)
    return cube.copy(data=smoothed)
```

### 4.3 Stage 3 — Continuum removal (THE missing piece)

A **continuum** is a convex hull fit to the spectrum that approximates the smooth background scattering (Rayleigh + Mie + albedo). Continuum-removed reflectance = reflectance / continuum. This isolates absorption features. The depth, position, and asymmetry of each feature become diagnostic.

Mathematical formula (Clark & Roush 1984):

```
CR(λ) = R(λ) / C(λ)
depth = 1 - min(CR(λ)) over the feature window
position = argmin λ of CR(λ)
width = FWHM of (1 - CR(λ))
```

Python implementation:

```python
import numpy as np
from scipy.spatial import ConvexHull

def continuum_removal(spectrum: np.ndarray, wavelengths: np.ndarray) -> np.ndarray:
    """Compute continuum-removed spectrum using upper convex hull."""
    points = np.column_stack([wavelengths, spectrum])
    hull = ConvexHull(points)
    # Keep only the upper hull
    hull_idx = sorted(set(hull.vertices))
    upper = []
    for i in hull_idx:
        if i == 0 or i == len(wavelengths) - 1:
            upper.append(i)
            continue
        if spectrum[i] >= spectrum[i-1] and spectrum[i] >= spectrum[i+1]:
            upper.append(i)
    # Linear interpolate continuum between hull points
    continuum = np.interp(wavelengths, wavelengths[upper], spectrum[upper])
    return spectrum / continuum

def absorption_depth(cr_spectrum, wavelengths, feature_center, feature_halfwidth=50):
    """Compute depth, position, width of an absorption feature."""
    mask = np.abs(wavelengths - feature_center) <= feature_halfwidth
    if not mask.any():
        return None
    window = cr_spectrum[mask]
    wls = wavelengths[mask]
    depth = 1 - window.min()
    position = wls[window.argmin()]
    half = window <= (1 - depth/2)
    width = wls[half].max() - wls[half].min() if half.sum() > 1 else np.nan
    asymmetry = (position - wls[0]) / (wls[-1] - wls[0])
    return {'depth': depth, 'position': position, 'width': width, 'asymmetry': asymmetry}
```

Then for each archaeologically diagnostic feature (kaolinite at ~2206 nm, calcite at ~2340 nm, gypsum at ~2270 nm, hematite at ~880 nm), compute four covariates instead of one band-ratio:

```python
# Per pixel:
features_to_extract = {
    'kaolinite_alOH':   {'center': 2206, 'halfwidth': 50},
    'illite_smectite':  {'center': 2200, 'halfwidth': 30},
    'calcite_CO3':      {'center': 2340, 'halfwidth': 40},
    'gypsum_OH':        {'center': 1750, 'halfwidth': 30},
    'gypsum_SO4':       {'center': 2270, 'halfwidth': 30},
    'hematite_Fe':      {'center': 880,  'halfwidth': 80},
    'goethite_Fe':      {'center': 920,  'halfwidth': 80},
    'moisture_H2O':     {'center': 1900, 'halfwidth': 50},
    'organic_charcoal': {'center': 2310, 'halfwidth': 30},
}

# Output 4 covariates (depth, position, width, asymmetry) per feature = 36 covariates
# vs. our current 4 single-wavelength ratios
```

This single change moves us from amateur band-ratio land into the territory described by:
- Clark & Roush (1984) "Reflectance spectroscopy: quantitative analysis techniques for remote sensing applications" JGR
- van der Meer (2004) "Analysis of spectral absorption features in hyperspectral imagery" IJAEO
- USGS Tetracorder system (Clark et al. 2003) — this is *exactly* what Tetracorder does internally

### 4.4 Stage 4 — Spectral library matching (SAM, SID, SFF)

We compute the angle between each pixel spectrum and a reference library spectrum.

**Spectral Angle Mapper (SAM):**

```
cos(θ) = (r · s) / (||r|| · ||s||)
```

where r = pixel reflectance vector, s = library reflectance vector. θ is invariant to illumination/topography (the major virtue over Euclidean distance).

Python (using SPy):

```python
import spectral as spy
import numpy as np

# Load the EMIT cube as ENVI or netCDF
cube = spy.open_image('emit_l2a.hdr')  # (rows, cols, 285)
img = cube.load()  # numpy array

# Load USGS splib07 spectra resampled to EMIT wavelengths
usgs = spy.USGSDatabase('usgs_splib07.db')
calcite = usgs.get_spectrum('Calcite WS272')  # returns wl, reflectance
calcite_resampled = spy.BandResampler(usgs_wl, cube.bands.centers)(calcite)

# SAM classification — outputs angle per pixel
sam_calcite = spy.spectral_angles(img, calcite_resampled[np.newaxis, :])

# Threshold (typical 0.1–0.2 rad for confident matches)
calcite_mask = sam_calcite[:, :, 0] < 0.15
```

**Spectral Information Divergence (SID)** — entropy-based; sometimes outperforms SAM on noisy data:

```python
from pysptools.distance import SID
sid_calcite = SID(img.reshape(-1, 285), calcite_resampled).reshape(img.shape[:2])
```

**Library to use:** USGS splib07a is the gold standard (zip at https://www.sciencebase.gov/catalog/item/5807a2a2e4b0841e59e3a18d). For our use case the key files are:
- `splib07a_Calcite_WS272.txt` — limestone/mortar/plaster
- `splib07a_Kaolinite_KGa-1.txt` — Hajar clay
- `splib07a_Illite_GDS4.txt` — fired-clay brick
- `splib07a_Gypsum_HS333.txt` — gypsum plaster
- `splib07a_Hematite_GDS27.txt` — iron-rich oxidized soil
- `splib07a_Goethite_WS222.txt` — wadi iron deposits

**ECOSTRESS library** complements with man-made materials (concrete, fired brick, asphalt). Access via `spy.EcostressDatabase`.

### 4.5 Stage 5 — Endmember extraction + Linear Spectral Unmixing

EMIT pixels are 60 m — a 2 m wall, 4 m cairn, or 5 m falaj channel is sub-pixel. Linear Spectral Unmixing answers "what fraction of this pixel is calcite plaster vs. wadi-floor sand vs. shadowed rock?"

```python
import pysptools.eea as eea
import pysptools.abundance_maps as amap

# Reshape cube to (n_pixels, n_bands)
X = img.reshape(-1, n_bands)

# Estimate intrinsic dimension (Harsanyi-Farrand-Chang virtual dim)
from pysptools.noise import HfcVd
n_endmembers = HfcVd(X).count_endmembers(p_fa=1e-5)  # typically 6–10 for natural scenes

# Vertex Component Analysis (Nascimento & Bioucas-Dias 2005)
endmembers, idx = eea.VCA().extract(X.T, n_endmembers, snr_input=30)

# Or N-FINDR (Winter 1999) — slower but reference implementation
# endmembers, idx = eea.NFINDR().extract(X.T, n_endmembers, maxit=10)

# Fully Constrained Least Squares unmixing
fcls = amap.FCLS()
abundances = fcls.map(X.T[None, :, :], endmembers)  # (1, n_endmembers, n_pixels)
abundance_maps = abundances.reshape(n_endmembers, rows, cols)
```

After extraction, we manually label each endmember against the spectral libraries via SAM:

```python
labels = []
for em in endmembers:
    angles = []
    for name, lib_spec in candidate_library.items():
        cosang = np.dot(em, lib_spec) / (np.linalg.norm(em)*np.linalg.norm(lib_spec))
        angles.append((name, np.arccos(np.clip(cosang, -1, 1))))
    labels.append(min(angles, key=lambda x: x[1])[0])
```

The fractional abundance map for each labeled endmember (e.g., "calcite_plaster_fraction") becomes a covariate for the RF model.

Citation: Savage, S.H., Levy, T.E. & Jones, I.W. (2012). *J. Archaeol. Sci.* 39(2): 407–420 — Faynan copper mining; used PCA + SAM + Spectral Mixture Analysis with Hyperion 196-band data. *This is the direct methodological precedent for what we want to do in Hajar.*

### 4.6 Stage 6 — Target detection (CEM, ACE, Matched Filter, RX)

When we have a specific target spectrum (e.g., "lime-mortar-plaster from Wadi Suq period Hajar burials"), classical target detectors are more powerful than RF because they exploit covariance structure directly.

```python
import pysptools.detection as det

# Matched Filter (Manolakis-style)
mf = det.MatchedFilter(target_spectrum=lime_mortar_spectrum)
mf_score = mf.detect(X.T).reshape(rows, cols)

# Constrained Energy Minimization (Harsanyi & Chang)
cem = det.CEM(target_spectrum=lime_mortar_spectrum)
cem_score = cem.detect(X.T).reshape(rows, cols)

# Adaptive Coherence Estimator (Kraut & Scharf 2001)
ace = det.ACE(target_spectrum=lime_mortar_spectrum)
ace_score = ace.detect(X.T).reshape(rows, cols)
```

These output one scalar per pixel that we can threshold or feed to RF.

### 4.7 Stage 7 — Anomaly detection (RX)

The Reed-Xiaoli detector finds pixels that differ from the local background covariance — useful for the "weird stuff" channel, which catches anomalies *we didn't think to look for*.

```python
from spectral import calc_stats, rx

# Global RX — Mahalanobis distance per pixel
stats = calc_stats(img)
rx_global = rx(img, background=stats)

# Local RX with sliding window (better at suppressing geological background)
rx_local = rx(img, window=(15, 5))  # inner 5x5, outer 15x15
```

The RX output is a Mahalanobis distance map — high values are anomalous pixels. Threshold via ROC against ground-truth sites if available, or use the 99th-percentile as a candidate-site indicator.

### 4.8 Stage 8 — Classification with proper validation

Random Forest gains very little from 285 raw bands (high redundancy, low samples-per-feature). The proper pre-step is **spectral feature selection**:

```python
from sklearn.feature_selection import mutual_info_classif

# X: (n_samples, 285 bands), y: site/non-site labels
mi = mutual_info_classif(X, y)
top_k = np.argsort(mi)[-30:]  # keep top-30 most informative bands
```

Or recursive feature elimination:

```python
from sklearn.feature_selection import RFECV
from sklearn.ensemble import RandomForestClassifier
selector = RFECV(RandomForestClassifier(n_estimators=200, n_jobs=-1),
                 step=5, cv=block_cv, scoring='balanced_accuracy')
selector.fit(X, y)
```

**Spatial-block cross-validation** (the upgrade with the biggest honesty payoff):

```python
import numpy as np
from sklearn.model_selection import GroupKFold

# Assign each sample to a spatial block (e.g., 5 km tiles)
def spatial_blocks(lats, lons, block_size_deg=0.05):
    bx = (lons // block_size_deg).astype(int)
    by = (lats // block_size_deg).astype(int)
    return bx * 10000 + by

groups = spatial_blocks(sample_lats, sample_lons, block_size_deg=0.05)
cv = GroupKFold(n_splits=5)
scores = []
for tr, te in cv.split(X, y, groups):
    rf = RandomForestClassifier(n_estimators=500).fit(X[tr], y[tr])
    scores.append(rf.score(X[te], y[te]))
```

This matches the recommendations in Ploton et al. (2020) and Roberts et al. (2017) — random k-fold inflates spatial-RS classification accuracy by up to 28%.

### 4.9 Stage 9 — Deep learning (optional, after validating Stages 1–8)

For Phase 2 (after RF baseline is solid):

```python
# Use github.com/nshaud/DeepHyperX
# python main.py --model hamida --dataset Hajar --training_sample 0.6 \
#   --cuda 0 --epoch 100 --batch_size 64

# Or SpectralFormer (Hong et al., IEEE TGRS 2022, code at github.com/danfenghong/IEEE_TGRS_SpectralFormer)
```

Empirical guideline from the Transformers-Meet-Hyperspectral survey (2025): **3D-CNN beats 1D-CNN by ~3 percentage points; SpectralFormer beats 3D-CNN by another ~2 points but requires 10× more training data.** With our likely <1000 ground-truth pixels, stick to 1D-CNN or Hamida-style 3D-CNN.

---

## 5. Archaeological Spectral Signatures Catalog

Diagnostic features by wavelength position (all in nm; values from Clark et al. 2007 USGS Open-File Report, Hunt 1977, and the USGS splib07 reference data):

| Material | Diagnostic feature | Center (nm) | Halfwidth | Origin | Archaeological relevance |
|---|---|---|---|---|---|
| **Calcite (CaCO3)** | CO3 overtone | **2340** | 30 | C-O bend overtone | **Limestone walls, lime mortar, plaster, burial cairns (Hafit/Umm an-Nar tombs are limestone-built)** |
| **Calcite** | CO3 secondary | 2160 | 30 | C-O combination | confirms calcite vs. dolomite |
| **Dolomite (CaMg(CO3)2)** | CO3 | **2320** | 30 | shifts shorter than calcite | distinguishes building stone provenance |
| **Kaolinite (Al-OH clay)** | Al-OH doublet | **2160, 2206** | 20 | Al-OH stretch+bend | **Mud-brick, daub, soil from prolonged occupation** |
| **Illite / Muscovite** | Al-OH | **2200** | 30 | shifts vs kaolinite | **Fired-clay pottery sherds in surface scatter** |
| **Smectite / Montmorillonite** | Al-OH + H2O | 2200, 1900 | broad | clay swelling | **Floors, wattle-and-daub** |
| **Gypsum (CaSO4·2H2O)** | OH first overtone | **1750** | 25 | water of crystallization | **Plaster walls, decorative finishes, falaj linings in some periods** |
| **Gypsum** | SO4 combination | **2215, 2270** | 20 | S-O bending | confirms gypsum vs. anhydrite |
| **Quartz (SiO2)** | Si-O (very weak in VSWIR) | none in 400–2500 | — | mostly featureless | **Wadi sand background — needs to be unmixed out** |
| **Hematite (α-Fe2O3)** | Fe electronic | **535, 880** | 100 | Fe3+ d-d transition | **Oxidized iron-rich soils, slag heaps** |
| **Goethite (α-FeOOH)** | Fe electronic | **480, 920** | 100 | shifts longer than hematite | **Weathered iron deposits — Wadi Faynan analog** |
| **Jarosite (KFe3(SO4)2(OH)6)** | OH | 1465, 2270 | 30 | hydrated Fe sulfate | **Acid mine drainage from ancient smelting** |
| **Organic carbon / charcoal** | C-H stretch combination | **2310, 2350** | 30 | weak features in topsoil | **Hearths, midden zones, ash layers** |
| **Bound water** | H2O combinations | **1400, 1900** | 50 | O-H stretch overtone | **Moisture retention in subsurface features (crop marks)** |
| **Cellulose / vegetation** | NDVI red-edge | **710–740 step** | — | chlorophyll | **Crop-mark seasonality (already in S-2 pipeline)** |
| **Phosphate (apatite)** | weak P-O | 2400 | broad | very subtle | **Anthropogenic soil enrichment — Thabeng et al. 2019 (J. Spectrosc.) showed VIS-NIR can discriminate** |

### Hajar-specific signature recipes

For each archaeological target class in Hajar:

**Settlements (mud-brick + pottery scatter)**:
- Elevated kaolinite/illite 2200 nm doublet
- Possible weak charcoal 2310 nm (occupation hearth ash)
- Possible weak organic 1700 nm
- Suppressed hematite/goethite vs. surroundings (since occupied surfaces don't oxidize as freely)

**Terraces (built up dry-stone)**:
- Elevated calcite 2340 nm if limestone-built (most Hajar terraces are)
- Reduced vegetation signature in summer (stone-faced)
- Elevated NDVI seasonally on the terraced soil (moisture retention)

**Falaj channels (subterranean qanats)**:
- Surface signature near shafts: elevated calcite + moisture 1900 nm
- Vegetation linear lineament (NDVI temporal variance — already captured)
- Possible gypsum 2270 nm if mineralized water deposits at shaft mouths

**Cairns (stone piles)**:
- Pure calcite if limestone — strong 2340 nm
- Or pure dolomite — shifted 2320 nm
- Sub-pixel at EMIT resolution — unmixing essential

**Watchtowers (mortared stone)**:
- Calcite **AND** kaolinite (mortar) in same pixel — spectral mixture
- Often gypsum if Wadi Suq / Hafit-period plaster used
- Strong contrast at base (rubble fan around tower)

---

## 6. Code Examples for Integration with Our Pipeline

### 6.1 Augmenting `01b_enhanced_imagery.py` with EMIT L2B mineral product

NASA already runs Tetracorder operationally and publishes the result as `EMITL2BMIN`. Pull this instead of (or alongside) re-deriving minerals.

```python
# Add to 01b_enhanced_imagery.py

def get_emit_l2b_mineralogy(aoi_geom, year_start=2022, year_end=2026):
    """
    Pull NASA EMIT L2B mineral identification + band depth.
    Note: As of 2026, L2B is on LP DAAC but NOT in GEE.
    For GEE-only workflows we re-derive from L2A. For full power use earthaccess.
    """
    import earthaccess

    earthaccess.login()
    results = earthaccess.search_data(
        short_name="EMITL2BMIN",
        bounding_box=(aoi_geom.bounds.west, aoi_geom.bounds.south,
                      aoi_geom.bounds.east, aoi_geom.bounds.north),
        temporal=(f"{year_start}-01-01", f"{year_end}-12-31"),
    )
    files = earthaccess.download(results, "./data/emit_l2b")
    return files  # netCDF files with bands: group_1_mineral_id, group_1_band_depth, ...

# Then in build_full_stack, after pulling L2A, also pull L2B and overlay
```

The L2B file contains, per pixel: `group_1_mineral_id`, `group_1_band_depth`, `group_2_mineral_id`, `group_2_band_depth`, plus uncertainties. Group 1 covers the 1.0 μm region (iron oxides) and Group 2 covers the 2.0–2.5 μm region (clays, carbonates, sulfates).

### 6.2 Replacing 4 band-ratios with full continuum-removed feature vector

```python
# scripts/hyperspectral_features.py — NEW FILE

"""
Extract industry-grade absorption-feature vectors from EMIT L2A reflectance.
Replaces the 4 hand-picked band-ratios in 01b_enhanced_imagery.py.
"""
import ee
import numpy as np


# Map archaeological-target absorption features to EMIT wavelength windows
HAJAR_ABS_FEATURES = {
    "kaolinite_2206": (2156, 2256),
    "illite_2200":    (2170, 2230),
    "calcite_2340":   (2300, 2380),
    "dolomite_2320":  (2290, 2360),
    "gypsum_1750":    (1720, 1780),
    "gypsum_2270":    (2240, 2300),
    "hematite_880":   (820, 940),
    "goethite_920":   (860, 980),
    "moisture_1900":  (1850, 1950),
    "organic_2310":   (2280, 2340),
}


def emit_continuum_removed_depth(emit_image: "ee.Image", lo_nm: float, hi_nm: float) -> "ee.Image":
    """
    Compute continuum-removed absorption depth in a wavelength window for an EMIT image.
    Approximation: linear continuum between window edges, then 1 - min(R/C) inside.

    Returns ee.Image with one band 'depth' in [0, 1].
    """
    # EMIT bands are named 'reflectance' with wavelengths stored in the band metadata.
    # In GEE the asset is NASA/EMIT/L2A/RFL with bands B_1..B_285 each tagged wl.
    # We approximate by selecting bands whose center wavelength is closest to lo_nm, hi_nm, and middle.
    band_names = emit_image.bandNames().getInfo()
    # In practice: pre-compute the band index -> wavelength map from the asset metadata.
    # For brevity, assume helper get_band_for_wl exists.
    lo_band = get_band_for_wl(lo_nm)
    hi_band = get_band_for_wl(hi_nm)
    mid_nm = (lo_nm + hi_nm) / 2
    mid_band = get_band_for_wl(mid_nm)

    r_lo = emit_image.select(lo_band)
    r_hi = emit_image.select(hi_band)
    r_mid = emit_image.select(mid_band)

    # Linear continuum at mid wavelength
    fraction = (mid_nm - lo_nm) / (hi_nm - lo_nm)
    continuum_mid = r_lo.add(r_hi.subtract(r_lo).multiply(fraction))

    # Depth = 1 - R_mid / C_mid  (relative depth)
    cr = r_mid.divide(continuum_mid)
    depth = ee.Image(1).subtract(cr).rename("depth").max(0).min(1)
    return depth


def add_hajar_absorption_features(emit_image: "ee.Image") -> "ee.Image":
    """Add 10 continuum-removed absorption depth bands to an EMIT image."""
    out = emit_image
    for name, (lo, hi) in HAJAR_ABS_FEATURES.items():
        depth = emit_continuum_removed_depth(emit_image, lo, hi).rename(f"abs_{name}")
        out = out.addBands(depth)
    return out
```

For full per-pixel feature extraction (depth + position + width + asymmetry), do it locally on downloaded netCDF instead of in GEE — the convex hull computation is awkward in GEE's expression language.

### 6.3 SAM against USGS spectral library — local processing

```python
# scripts/sam_classifier.py — NEW FILE

import numpy as np
import xarray as xr
import spectral as spy
from splib07_loader import Splib07
from scipy.interpolate import interp1d


HAJAR_TARGET_MINERALS = [
    "calcite_WS272",
    "kaolinite_KGa-1",
    "illite_GDS4",
    "gypsum_HS333",
    "hematite_GDS27",
    "goethite_WS222",
    "montmorillonite_SWy-1",
]


def resample_library_to_emit(lib_wl_nm, lib_refl, emit_wl_nm):
    """Resample a USGS library spectrum to EMIT band centers."""
    f = interp1d(lib_wl_nm, lib_refl, kind="linear", bounds_error=False, fill_value=np.nan)
    return f(emit_wl_nm)


def sam_classify(emit_cube_path: str, output_path: str):
    """Run SAM against USGS splib07 mineral library, output multi-band raster of angles."""
    ds = xr.open_dataset(emit_cube_path)
    refl = ds["reflectance"].values  # (bands, y, x)
    wl = ds["wavelengths"].values   # (bands,)

    # Mask noisy bands
    mask = ~(((wl >= 1320) & (wl <= 1430)) |
             ((wl >= 1780) & (wl <= 1970)))
    refl = refl[mask]
    wl = wl[mask]

    # Reshape to (n_pixels, n_bands)
    nb, ny, nx = refl.shape
    X = refl.reshape(nb, -1).T  # (n_pixels, n_bands)

    # Load library
    lib = Splib07("./data/usgs_splib07/")
    angles_stack = []
    for target in HAJAR_TARGET_MINERALS:
        ts = lib.get_spectrum(target)
        ts_resamp = resample_library_to_emit(ts.wl_nm, ts.reflectance, wl)
        valid = ~np.isnan(ts_resamp)
        ts_norm = ts_resamp[valid] / np.linalg.norm(ts_resamp[valid])
        X_norm = X[:, valid] / np.linalg.norm(X[:, valid], axis=1, keepdims=True)
        cosang = X_norm @ ts_norm
        ang = np.arccos(np.clip(cosang, -1, 1))
        angles_stack.append(ang.reshape(ny, nx))

    out = np.stack(angles_stack, axis=0)
    # Save as GeoTIFF (preserving CRS/transform from ds)
    import rasterio
    with rasterio.open(output_path, "w",
                       driver="GTiff", height=ny, width=nx,
                       count=len(HAJAR_TARGET_MINERALS),
                       dtype="float32",
                       crs=ds.crs, transform=ds.transform) as dst:
        for i, name in enumerate(HAJAR_TARGET_MINERALS):
            dst.write(out[i].astype("float32"), i + 1)
            dst.set_band_description(i + 1, f"SAM_{name}")
```

### 6.4 Endmember extraction + abundance maps with VCA

```python
# scripts/spectral_unmixing.py — NEW FILE

import numpy as np
import xarray as xr
import pysptools.eea as eea
import pysptools.abundance_maps as amap
import pysptools.noise as noise


def unmix_emit_scene(emit_cube_path: str, output_path: str, n_endmembers: int = None):
    """Run VCA + FCLS unmixing on an EMIT cube."""
    ds = xr.open_dataset(emit_cube_path)
    refl = ds["reflectance"].values  # (bands, y, x)
    nb, ny, nx = refl.shape
    X = refl.reshape(nb, -1)  # (bands, n_pixels)

    # Mask invalid pixels (any NaN)
    valid = ~np.isnan(X).any(axis=0)
    X_valid = X[:, valid]

    # Estimate intrinsic dimension if not provided
    if n_endmembers is None:
        hfc = noise.HfcVd()
        n_endmembers = hfc.count_endmembers(X_valid.T, p_fa=1e-5)
        n_endmembers = max(4, min(n_endmembers, 12))
        print(f"Estimated {n_endmembers} endmembers")

    # VCA
    vca = eea.VCA()
    endmembers, indices, snr = vca.extract(X_valid, n_endmembers, snr_input=30)

    # FCLS — Fully Constrained Least Squares (sum-to-one + non-negative)
    fcls = amap.FCLS()
    abundance = fcls.map(X_valid.T[np.newaxis, :, :], endmembers)
    # abundance shape: (1, n_endmembers, n_valid_pixels)

    # Reconstitute full image
    full = np.zeros((n_endmembers, ny * nx), dtype="float32")
    full[:, valid] = abundance[0]
    full = full.reshape(n_endmembers, ny, nx)

    # Save endmembers + abundance map
    np.savez(output_path.replace(".tif", "_endmembers.npz"),
             endmembers=endmembers, indices=indices, snr=snr,
             wavelengths=ds["wavelengths"].values)

    import rasterio
    with rasterio.open(output_path, "w",
                       driver="GTiff", height=ny, width=nx,
                       count=n_endmembers, dtype="float32",
                       crs=ds.crs, transform=ds.transform) as dst:
        for i in range(n_endmembers):
            dst.write(full[i], i + 1)
            dst.set_band_description(i + 1, f"abundance_em_{i}")
```

### 6.5 RX anomaly detector — "weird stuff" channel

```python
# scripts/rx_anomaly.py — NEW FILE

import numpy as np
import xarray as xr
import spectral as spy


def rx_anomaly_map(emit_cube_path: str, output_path: str,
                   local_window: tuple = (15, 5)):
    """
    Reed-Xiaoli anomaly detector — Mahalanobis distance per pixel.
    Outputs a single-band float32 raster of RX scores.
    """
    ds = xr.open_dataset(emit_cube_path)
    refl = ds["reflectance"].values  # (bands, y, x)
    cube = refl.transpose(1, 2, 0)  # spectral expects (y, x, bands)

    # Mask noisy bands first
    wl = ds["wavelengths"].values
    mask = ~(((wl >= 1320) & (wl <= 1430)) |
             ((wl >= 1780) & (wl <= 1970)))
    cube = cube[:, :, mask]

    rx_local = spy.rx(cube, window=local_window)

    import rasterio
    ny, nx = rx_local.shape
    with rasterio.open(output_path, "w", driver="GTiff",
                       height=ny, width=nx, count=1,
                       dtype="float32",
                       crs=ds.crs, transform=ds.transform) as dst:
        dst.write(rx_local.astype("float32"), 1)
        dst.set_band_description(1, "RX_local_anomaly")
```

### 6.6 Spatial-block cross-validation patch for `03_model_training.py`

```python
# In 03_model_training.py — replace the existing CV with spatial blocking

from sklearn.model_selection import GroupKFold
from sklearn.metrics import balanced_accuracy_score, f1_score
import numpy as np


def make_spatial_blocks(lats, lons, block_size_deg=0.05):
    """Assign each sample to a spatial-block group ID."""
    bx = np.floor(lons / block_size_deg).astype(np.int64)
    by = np.floor(lats / block_size_deg).astype(np.int64)
    return bx * 1_000_000 + by


def block_cv_score(model, X, y, lats, lons, block_size_deg=0.05, n_splits=5):
    groups = make_spatial_blocks(lats, lons, block_size_deg)
    cv = GroupKFold(n_splits=n_splits)
    scores = []
    for fold, (tr, te) in enumerate(cv.split(X, y, groups)):
        # Refuse to use models that were trained with the test groups in sight
        assert set(groups[tr]).isdisjoint(set(groups[te]))
        m = model.__class__(**model.get_params())
        m.fit(X[tr], y[tr])
        p = m.predict(X[te])
        ba = balanced_accuracy_score(y[te], p)
        f1 = f1_score(y[te], p, average="weighted")
        scores.append({"fold": fold, "balanced_acc": ba, "f1": f1,
                       "n_train": tr.size, "n_test": te.size})
    return scores
```

### 6.7 Glue layer — full feature pack for the RF model

```python
# scripts/build_hyperspectral_covariates.py — NEW FILE
# Glue together the 36+ continuum features + SAM angles + abundance maps + RX
# into a single multi-band raster aligned to the Sentinel-2 grid.

def build_hyperspectral_covariates(emit_cube_path, output_path,
                                     spectral_library_path,
                                     align_to_s2_grid=True):
    """
    Output bands:
      abs_<feature>_depth        x 10
      abs_<feature>_position     x 10
      abs_<feature>_width        x 10
      abs_<feature>_asymmetry    x 10
      SAM_<mineral>              x 7
      abundance_em<i>            x ~8
      RX_local                   x 1
    Total: ~56 covariates from one EMIT scene.
    """
    # ... pseudo code; orchestrate the above modules
    pass
```

---

## 7. Validation and Reporting Best Practices

### 7.1 Mandatory things to report in any hyperspectral archaeology paper / pipeline doc

From a survey of the field (Lasaponara & Masini 2019 review, Doneus et al. 2014, Casana 2014, EAMENA standards):

| Item | Method | Why it matters |
|---|---|---|
| **Spatial CV scheme** | Spatial-block k-fold OR Leave-One-Site-Out | Random CV inflates accuracy 10–28% on RS classification |
| **Per-class precision / recall / F1** | Not just overall accuracy | Site-class imbalance (e.g., 1% cairns) makes accuracy useless |
| **Confusion matrix on held-out spatial fold** | sklearn confusion_matrix on the test set, NOT cross-fold pooled | Spatial folds may have different class distributions |
| **Uncertainty propagation** | Use EMIT L2A per-pixel uncertainty as weights in classifier | Pixels in shadow / over water have low SNR |
| **Endmember spectra published** | Always include the actual reflectance vectors you used | Replication |
| **Library spectra source + resampling method** | "USGS splib07a Calcite WS272 resampled to EMIT band centers by linear interpolation" | Different libraries / resampling give different SAM results |
| **Atmospheric correction validation** | Compare retrieved reflectance against in-situ ASD spectrometer measurements if available, or cross-sensor (EMIT vs PRISMA at same date) | Without this, the absolute reflectance is unreliable |
| **Spatial resolution acknowledgment** | State clearly: "EMIT 60 m means features <60 m are sub-pixel and detected only via SMA" | Sets reader expectations |
| **Sensor cross-calibration** | When fusing EMIT + Sentinel-2, document the resampling method and any radiometric offset | Common pitfall |
| **AOI definition + scene IDs** | All EMIT scene IDs used, all dates | Reproducibility |
| **Field validation rate** | Ground-truth verification of N% of detections | Without this it's a hypothesis, not a discovery |

### 7.2 Recommended folder structure for reproducible outputs

```
runs/<timestamp>/
  ├─ config.yaml                  # exact parameters
  ├─ emit_scenes.csv              # scene IDs + dates + AOIs
  ├─ usgs_library_used.csv        # library spectra + checksums
  ├─ continuum_features.tif       # 40-band continuum-removed feature stack
  ├─ sam_angles.tif               # 7-band SAM result
  ├─ abundance_maps.tif           # 8-band unmixing result
  ├─ rx_anomaly.tif               # 1-band RX
  ├─ rf_predictions.tif           # final probability map
  ├─ rf_predictions_thresholded.shp  # vector candidate sites
  ├─ cv_results.json              # spatial-block CV scores per fold
  ├─ confusion_matrix.png
  ├─ feature_importance.csv       # RF mean decrease impurity
  └─ uncertainty.tif              # propagated EMIT L2A uncertainty
```

### 7.3 Pitfalls to avoid

1. **Hand-picking wavelengths without continuum removal** — what we do today; gives unstable results across illumination/topography.
2. **Random k-fold CV with spatially adjacent training/test pixels** — inflates accuracy 10–28%.
3. **Using Euclidean distance against library spectra** — illumination-dependent; SAM is invariant by construction.
4. **Median composite over scenes from different seasons** — atmospheric water vapor and BRDF differ; should composite by date-window AND screen by AOT.
5. **Ignoring EMIT bad bands at 1380/1880 nm** — they contaminate downstream PCA / VCA.
6. **Reporting only overall accuracy on a strongly imbalanced site/non-site classification** — F1 per class and PR curves are mandatory.
7. **Mixing UAE pixel labels with Saudi/Iran/Israel labels without geological-context split** — different soil parent materials = different continuum baselines = transfer learning, not validation.
8. **Forgetting that EMIT pixels are 60 m** — most Hajar features are sub-pixel; abundance maps are essential, not optional.

---

## 8. Recommended Next Development Steps (Priority Order)

These are sequenced so each step is independently shippable and the most valuable upgrades land first.

### Phase A — Foundation (Week 1)
1. **A1. Add spatial-block CV to `03_model_training.py`** — 0.5 day. Gives honest accuracy numbers immediately. *Code in §6.6.*
2. **A2. Switch from GEE 4-band-ratio extraction to local netCDF download** of the full EMIT cube for our AOI. Set up earthaccess + download EMIT L2A scenes covering RAK polygon to `data/emit/`. — 1 day.
3. **A3. Implement continuum removal + 4 features per absorption** (`scripts/hyperspectral_features.py` in §6.2). Test against known cairn / falaj sites in the labeled DB. — 1 day.
4. **A4. Pull NASA EMIT L2B mineral product** — already exists; just download and rasterize alongside our covariates. — 0.5 day.

### Phase B — Spectral library matching (Week 2)
5. **B1. Download USGS splib07a** — 0.5 day. Set up `splib07-loader`.
6. **B2. Implement SAM classifier against the 7-mineral target list** (§6.3). — 1 day.
7. **B3. Add SAM angle bands to the RF covariate stack**. Retrain. — 0.5 day.
8. **B4. Compare RF balanced accuracy old vs. new (continuum + SAM)** with proper spatial-block CV. Document the delta. — 0.5 day.

### Phase C — Spectral unmixing (Week 3)
9. **C1. Estimate intrinsic dimension on a representative Hajar EMIT scene** (HFC virtual dimensionality). — 0.5 day.
10. **C2. Run VCA endmember extraction + FCLS unmixing** (§6.4). — 1 day.
11. **C3. Manually label endmembers** against the library. Build a small spreadsheet of `endmember_idx → mineral_name → reasonable_label`. — 0.5 day.
12. **C4. Add abundance maps as RF covariates**. — 0.5 day.

### Phase D — Anomaly detector channel (Week 3, parallel)
13. **D1. Run RX anomaly detector on each EMIT scene** (§6.5). — 0.5 day.
14. **D2. Threshold RX at 99.5 percentile to produce "weird stuff" candidate point layer**. Hand-validate top 50 anomalies visually against high-res imagery. — 1 day.

### Phase E — Cross-sensor fusion (Week 4)
15. **E1. Request 2–3 PRISMA acquisitions over the RAK target box** via the ASI portal. — 0.5 day.
16. **E2. Pull EnMAP L2A archive scenes for the same AOI** (SpectralEarth STAC). — 0.5 day.
17. **E3. ACOLITE atmospheric correction validation** by comparing EMIT, PRISMA, EnMAP reflectance at overlapping pixels at near-coincident dates. — 1 day.
18. **E4. Pansharpening: use PRISMA 30 m hyperspectral + Sentinel-2 10 m multispectral** to produce 10 m pseudo-hyperspectral. *Method: Pepe et al. 2022 / arxiv 2404.05447.* — 2 days.

### Phase F — Deep learning baseline (Week 5+)
19. **F1. Clone `DeepHyperX`**, prepare Hajar-formatted ENVI dataset. — 1 day.
20. **F2. Run 1D-CNN (Hu) + 3D-CNN (Hamida) as RF benchmarks**. — 2 days.
21. **F3. If labelled data >5000 pixels, try SpectralFormer**. — 2 days.

### Phase G — Documentation and reporting
22. **G1. Build a per-class confusion matrix and PR curve plot for the v2 model** — 0.5 day.
23. **G2. Write up the methodology in `docs/HYPERSPECTRAL_METHODOLOGY.md`** with all citations. — 1 day.
24. **G3. Publish endmembers + library used + cv-results.json** in `runs/<timestamp>/` so the experiment is reproducible. Tie to a git tag. — 0.5 day.

**Estimated total: ~3 weeks of focused work to take the pipeline from amateur hyperspectral to publication-quality.**

---

## 9. Key Citations and Reading List

### Foundational hyperspectral methodology

- Clark, R.N. & Roush, T.L. (1984). *Reflectance spectroscopy: quantitative analysis techniques for remote sensing applications*. J. Geophys. Res. 89(B7): 6329–6340. — The continuum-removal paper.
- Clark, R.N. et al. (2003). *Imaging spectroscopy: Earth and planetary remote sensing with the USGS Tetracorder and expert systems*. J. Geophys. Res. 108(E12). — Tetracorder algorithm.
- Kruse, F.A. et al. (1993). *The Spectral Image Processing System (SIPS) — Interactive visualization and analysis of imaging spectrometer data*. RSE 44: 145–163. — SAM origin paper.
- Nascimento, J.M.P. & Bioucas-Dias, J.M. (2005). *Vertex Component Analysis: A fast algorithm to unmix hyperspectral data*. IEEE TGRS 43(4): 898–910. — VCA.
- Winter, M.E. (1999). *N-FINDR: an algorithm for fast autonomous spectral endmember determination in hyperspectral data*. SPIE 3753. — N-FINDR.
- Reed, I.S. & Yu, X. (1990). *Adaptive multiple-band CFAR detection of an optical pattern with unknown spectral distribution*. IEEE TASSP 38(10). — RX detector.
- Manolakis, D. & Shaw, G. (2002). *Detection algorithms for hyperspectral imaging applications*. IEEE SP Mag. 19(1): 29–43. — MF/CEM/ACE review.

### EMIT and SBG

- Thompson, D.R. et al. (2018). *Optimal estimation for imaging spectrometer atmospheric correction*. RSE 216: 355–373. — ISOFIT.
- Green, R.O. et al. (2020). *The Earth Surface Mineral Dust Source Investigation*. AIAA SciTech. — EMIT mission paper.
- Thompson, D.R. et al. (2024). *On-orbit calibration and performance of the EMIT imaging spectrometer*. RSE 303: 113985.
- LP DAAC (2023). *EMIT L2B Algorithm: Mineral Detection and Related Products ATBD v1*.

### Hyperspectral archaeology (the directly applicable literature)

- Savage, S.H., Levy, T.E. & Jones, I.W. (2012). *Prospects and problems in the use of hyperspectral imagery for archaeological remote sensing: a case study from the Faynan copper mining district, Jordan*. J. Archaeol. Sci. 39(2): 407–420. — **Closest precedent for our work.**
- Pepe, M. et al. (2022). *Hyperspectral PRISMA and Sentinel-2 preliminary assessment comparison in Alba Fucens and Sinuessa archaeological sites (Italy)*. Land 11(11): 2070. `10.3390/land11112070`
- Iaconne, F. et al. (2024). *Pansharpening of PRISMA Products for Archaeological Prospection*. IEEE IGARSS / arxiv 2404.05447.
- Thabeng, O.L. et al. (2019). *Spectral discrimination of archaeological sites previously occupied by farming communities using in-situ hyperspectral data*. J. Spectrosc. 2019: 5158465. — Soil-chemistry/spectral linking.
- Doneus, M. et al. (2014). *Airborne laser bathymetry — detecting and recording submerged archaeological sites from the air*. JAS 41: 581–595. — methodological standard.
- Lasaponara, R. & Masini, N. (2019). *Airborne and spaceborne remote sensing for archaeological and cultural heritage applications: A review of the century (1907–2017)*. RSE 232. — Field review.

### Saruq Al-Hadid / Khalifa University (the UAE-specific work)

- Francis, D. et al. (2023). *Detecting and Predicting Archaeological Sites Using Remote Sensing and Machine Learning — Application to the Saruq Al-Hadid Site, Dubai, UAE*. Geosciences 13(6): 179. `10.3390/geosciences13060179`
- Francis, D. et al. (2025). *Uncovering Archaeological Treasures at Saruq al-Hadid, UAE: Insights From GPR and Magnetic Data*. Archaeological Prospection.

### Validation and cross-validation

- Ploton, P. et al. (2020). *Spatial validation reveals poor predictive performance of large-scale ecological mapping models*. Nature Comm. 11: 4540.
- Roberts, D.R. et al. (2017). *Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure*. Ecography 40(8): 913–929.
- Valavi, R. et al. (2019). *blockCV: An R package for generating spatially or environmentally separated folds for k-fold cross-validation of species distribution models*. Methods in Ecol. & Evol.
- Karasiak, N. et al. (2022). *Spatial dependence between training and test sets: another pitfall of classification accuracy assessment in remote sensing*. Mach. Learn. 111: 2715–2740.

### Software / repositories

- `spectral` (SPy): https://www.spectralpython.net/ — base hyperspectral library.
- `pysptools`: https://github.com/ninsbl/pysptools — endmember / unmixing / target detection.
- `hytools`: https://github.com/EnSpec/hytools — BRDF/topographic correction.
- `spyndex`: https://github.com/awesome-spectral-indices/spyndex — standardized spectral indices.
- `hypercoast`: https://github.com/opengeos/HyperCoast — interactive EMIT viz + earthaccess.
- `isofit`: https://github.com/isofit/isofit — NASA atmospheric correction.
- `acolite`: https://github.com/acolite/acolite — PRISMA/DESIS/EnMAP atmospheric correction.
- `DeepHyperX`: https://github.com/nshaud/DeepHyperX — 1D/3D CNN + Transformer benchmarks.
- `prismatools`: https://github.com/ElsevierSoftwareX/SOFTX-D-25-00809 — PRISMA processing.
- `splib07-loader`: https://github.com/brianschubert/splib07-loader — USGS library access.
- `EnMAP-Box`: https://github.com/EnMAP-Box/enmap-box — QGIS plugin (spectral library editor, classification).
- `BzGEO/hyperspectral_toolkit`: https://github.com/BzGEO/hyperspectral_toolkit — GEE-native EMIT/AVIRIS/PACE tools.
- `nasa/EMIT-Data-Resources`: https://github.com/nasa/EMIT-Data-Resources — official EMIT tutorials.
- `PSI-edu/spectroscopy-tetracorder`: https://github.com/PSI-edu/spectroscopy-tetracorder — Tetracorder source.

---

## 10. What "Professional" Looks Like (vs. our current amateur baseline)

| Dimension | Amateur (us today) | Professional (target state) |
|---|---|---|
| Number of spectral features used | 4 hand-picked single-wavelength ratios | 36–56 continuum-removed features (depth + position + width + asymmetry) per diagnostic absorption + SAM angles to library + abundance fractions + RX score |
| Atmospheric correction | Trust EMIT L2A default | Validate L2A vs. cross-sensor; use L2A uncertainty band as classifier weight |
| Library matching | None | SAM vs USGS splib07a + ECOSTRESS, with proper resampling |
| Sub-pixel handling | None — 60 m pixels treated as opaque | Linear Spectral Unmixing with VCA/N-FINDR; abundance fractions as features |
| Endmember selection | None | HFC virtual dimensionality estimation, VCA extraction, library-labeled |
| Anomaly detection | None | RX local detector — separate "weird stuff" channel |
| Cross-validation | Random k-fold (inflated) | Spatial-block CV with `GroupKFold` |
| Feature selection | All bands shoved into RF | Mutual information or RFECV pre-selection |
| Uncertainty | None reported | Per-pixel uncertainty propagated, confidence intervals on accuracy |
| Library citation | None | Every reference spectrum cited by USGS ID, version, resampling method |
| Sensor fusion | EMIT + S-2 with naive overlay | Bandwise-aware fusion; pansharpening; AC harmonization |
| Deep learning | None | 1D/3D-CNN baseline before claiming RF is optimal |
| Field validation | TBD | Documented ground-truth rate per class with confusion matrix |
| Reproducibility | Code committed | Code + library spectra + endmembers + scene IDs + config.yaml all tagged in a `runs/` artifact |

The single most impactful action in this whole document: **stop using 4 hand-picked band-ratios. Use continuum-removed absorption-depth features + SAM-to-USGS-library + VCA-unmixed abundance maps. That moves us from "GIS undergraduate term project" to "publishable in J. Archaeol. Sci."**

---

## Sources (canonical links used for this research)

- [EMIT L2A on Google Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/NASA_EMIT_L2A_RFL)
- [EMIT L2A surface reflectance product on LP DAAC](https://www.earthdata.nasa.gov/data/catalog/lpcloud-emitl2arfl-001)
- [EMIT L2B mineral identification product](https://www.earthdata.nasa.gov/data/catalog/lpcloud-emitl2bmin-001)
- [EMIT spectral bands documentation](https://www.earthdata.nasa.gov/data/instruments/emit-imaging-spectrometer/spectral-bands)
- [BzGEO Hyperspectral Toolkit for GEE](https://github.com/BzGEO/hyperspectral_toolkit)
- [EnMAP mission and data access](https://www.enmap.org/data_access/)
- [EnMAP-Box QGIS plugin](https://github.com/EnMAP-Box/enmap-box)
- [PRISMA archaeology study (Land)](https://doi.org/10.3390/land11112070)
- [PRISMA pansharpening for archaeology](https://arxiv.org/pdf/2404.05447)
- [DESIS data access (DLR)](https://www.dlr.de/en/eoc/research-transfer/projects-missions/desis/data-access)
- [ISOFIT atmospheric correction repository](https://github.com/isofit/isofit)
- [ACOLITE atmospheric correction repository](https://github.com/acolite/acolite)
- [Spectral Python (SPy) library](https://www.spectralpython.net/)
- [pysptools endmember extraction / unmixing](https://github.com/ninsbl/pysptools)
- [hytools BRDF / topographic correction](https://github.com/EnSpec/hytools)
- [spyndex spectral indices](https://github.com/awesome-spectral-indices/spyndex)
- [HyperCoast interactive viz](https://github.com/opengeos/HyperCoast)
- [DeepHyperX deep learning toolbox](https://github.com/nshaud/DeepHyperX)
- [USGS Spectral Library Version 7](https://www.usgs.gov/data/usgs-spectral-library-version-7-data)
- [splib07-loader Python tool](https://github.com/brianschubert/splib07-loader)
- [USGS spectral library on EMIT (JPL)](https://earth.jpl.nasa.gov/emit/news/6/usgs-spectral-library/)
- [Tetracorder source code](https://github.com/PSI-edu/spectroscopy-tetracorder)
- [Khalifa University Saruq Al-Hadid research](https://www.ku.ac.ae/khalifa-university-researchers-validate-potential-discoveries-of-ancient-civilization-at-saruq-al-hadid-and-al-ain-archaeological-sites)
- [Saruq Al-Hadid Geosciences paper](https://www.mdpi.com/2076-3263/13/6/179)
- [Faynan hyperspectral archaeology — Savage & Levy 2011](https://www.sciencedirect.com/science/article/abs/pii/S0305440311003554)
- [EMIT and Arabian Peninsula provenance study](https://www.researchgate.net/publication/387705525)
- [Reko Diq EnMAP alteration mineral mapping](https://www.sciencedirect.com/science/article/pii/S0034425724004152)
- [HySUPP hyperspectral unmixing review](https://arxiv.org/html/2308.09375v3)
- [Thabeng et al. archaeological soil spectroscopy](https://onlinelibrary.wiley.com/doi/10.1155/2019/5158465)
- [Spatial cross-validation methodology (Frontiers)](https://www.frontiersin.org/journals/remote-sensing/articles/10.3389/frsen.2025.1531097/full)
- [blockCV package](https://github.com/rvalavi/blockCV)
- [Karasiak spatial dependence in RS classification](https://link.springer.com/article/10.1007/s10994-021-05972-1)
- [SBG mission overview](https://sbg.jpl.nasa.gov/)
- [NASA EMIT-Data-Resources](https://github.com/nasa/EMIT-Data-Resources)
- [prismatools PRISMA processing package](https://github.com/ElsevierSoftwareX/SOFTX-D-25-00809)
- [SpectralFormer transformer for HSI classification](https://arxiv.org/html/2506.08596v1)

