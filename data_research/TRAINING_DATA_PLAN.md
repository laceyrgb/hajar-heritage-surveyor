# Training Data Acquisition Plan

Status: **research in progress** — OSM extraction complete, web research agents pending.

## Current State

### Existing training database: 335 sites
- 74 inside UAE Hajar AOI
- 6 categories: stone_settlement (124), watchtower (81), burial_cairn (53), falaj_channel (32), terraced_field (29), rock_art_site (16)
- Sources: UNESCO, SAA, RAK, published research, Archiqoo, MissionsOffroad GPS
- Accuracy: mix of exact/high/moderate/low

### OSM extraction: 38 NEW sites found
- 14 inside Hajar AOI (not in training DB)
- Notable finds: Hiblat ruins, Mezdiya ruins, Old Asimah, Al Bithnah Fort, Masafi Fort, Hayl Fort
- Numbered survey sites (Site 3, 5, 6, 7, 8, 10, 11, 24, 26, 28, 31) — likely from a formal RAK archaeological survey
- Data saved: `data_research/osm_new_sites.json`

## Priority Data Sources to Pursue

### Tier 1 — High confidence, likely accessible

1. **EAMENA Database** (eamena.org)
   - Oxford project, 200k+ MENA sites
   - Has GIS export capability
   - Registration required but open to researchers
   - **Action**: Register, query UAE+Oman Hajar region, export GeoJSON

2. **Berganzo-Besga 2021 tumuli dataset**
   - Detected 10,527 tumuli in Saudi Arabia from small training set
   - Paper likely has supplementary data on Zenodo/GitHub
   - **Action**: Search for dataset, even if Saudi — tumuli are morphologically similar to UAE burial cairns

3. **Bahrain Dilmun Burial Mounds** (UNESCO)
   - 11,774 burial mounds — largest prehistoric cemetery in the world
   - UNESCO WH site = GIS data likely available
   - Perfect for burial_cairn class training
   - **Action**: Check UNESCO WH Centre for GIS downloads

4. **Oman Ministry of Heritage GIS**
   - Bat/Al-Ayn UNESCO site has published coordinates
   - Al Aflaj irrigation systems (UNESCO) — perfect falaj_channel training
   - **Action**: Check if ministry publishes GIS data

5. **OSM new sites** (already extracted)
   - 38 sites ready to add to training DB
   - **Action**: Add to `training_sites_database.py` after manual verification

### Tier 2 — May require requests or deeper searching

6. **DAI (German Archaeological Institute) Oman data**
   - Schmidt & Döpper 2014 — Bat/Al-Ayn excavations
   - German teams tend to publish detailed site plans
   - **Action**: Check DAI IDAI.world portal for Oman datasets

7. **MEGA-Jordan database**
   - Comprehensive archaeological sites database for Jordan
   - Some overlap in site types (watchtowers, cairns)
   - **Action**: Check if publicly queryable, request access if not

8. **Archiqoo Registry**
   - Currently cited as source (94 UAE + 60+ Oman)
   - Unclear if more data available beyond what's in training DB
   - **Action**: Revisit source, check for updates

### Tier 3 — Published ML datasets (transfer learning candidates)

9. **xView / DOTA satellite imagery datasets**
   - Large labeled aerial imagery (buildings, vehicles)
   - Not archaeology-specific but useful for transfer learning baseline
   - Available on Kaggle/GitHub

10. **Archaeological datasets on Zenodo**
    - Search: "archaeological site detection satellite"
    - Several papers publish labeled chips alongside their publications

## Imagery Resolution Strategy

Sentinel-2 at 10m resolution can detect:
- **Clearly**: stone settlements (>50m), terraced fields, falaj corridors, burial cairn clusters
- **Marginally**: individual watchtowers (<20m), single cairns
- **Cannot**: rock art (too small)

For better resolution (free options):
- **Google Earth Engine**: Landsat (30m, worse) or commercial via GEE partners
- **Planet NICFI**: 4.7m basemaps, free for tropical research (may not cover UAE)
- **Copernicus VHR (Airbus)**: Via EU Data Space, 1.5m, may require application
- **OpenAerialMap**: Crowd-sourced aerial, spotty coverage
- **ESRI Wayback Imagery**: Historical satellite via ArcGIS, freely viewable

## Next Steps

1. Add 38 OSM sites to training DB (verify coords first)
2. Register for EAMENA, pull UAE/Oman sites
3. Search Zenodo for Berganzo-Besga tumuli dataset
4. Check UNESCO WH Centre for Bahrain burial mounds GIS
5. Fix GEE project registration, run Stage 1 imagery pull
6. Run first bootstrap training cycle with enriched DB
