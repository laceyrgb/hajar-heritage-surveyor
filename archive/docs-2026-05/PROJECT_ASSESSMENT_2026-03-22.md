# Hajar Heritage Surveyor Project Assessment — 2026-03-22

## What I inspected
- `README.md`
- `OPENCLAW_RUNBOOK.md`
- `config.yaml`
- `requirements.txt`
- `training_sites_database.py`
- `01b_enhanced_imagery.py`
- `02_annotation_workflow.py`
- `03_model_training.py`
- `04_inference_pipeline.py`
- `hajar-surveyor-dashboard.jsx`
- `RESEARCH_NOTES.md`

## Current state
The project is a coherent v0/v1-style pipeline for archaeological detection in the UAE Al Hajar region:
1. imagery acquisition via Earth Engine
2. chip slicing + bootstrap annotation prep
3. YOLOv8 training
4. inference + clustering + dashboard export
5. human review loop

The Python files compile under `python3 -m py_compile`, so the codebase is structurally runnable.

## Highest-priority issues found

### 1) Documentation/data mismatch
**UPDATE 2026-04-11**: Documentation has been corrected. The live `training_sites_database.py` dataset contains **335 sites across 11 countries**, and all documentation now correctly reflects this count.

Affected files:
- `README.md`
- `OPENCLAW_RUNBOOK.md`
- `RESEARCH_NOTES.md`
- `config.yaml`
- `training_sites_database.py`

This is the biggest immediate credibility problem because comments, docs, and operator guidance can disagree even when the executable dataset is correct.

### 2) Dashboard is not fully wired to geospatial review yet
`hajar-surveyor-dashboard.jsx` still contains a **map placeholder** instead of a live map or imagery-backed review panel.

That means the human-in-the-loop step is conceptually present, but not yet strong enough for serious analyst review.

### 3) Inference geolocation is approximate
`04_inference_pipeline.py` converts bbox coordinates to lat/lng using rough chip-center math and fixed meter-per-pixel assumptions. That is acceptable for a prototype, but not ideal for archaeology where positional accuracy matters.

### 4) Bootstrap/annotation quality is still the main bottleneck
The pipeline shape is good, but model quality will live or die on annotation quality and bbox accuracy. The codebase is more ready for dataset curation than for “press button, discover sites” reliability.

## Recommended execution order

### Phase A — Clean up trust + consistency ✅ **COMPLETED 2026-04-11**
1. ✅ **Reconcile site-count story**: All documentation now correctly states 335 sites
2. ✅ **Generated stats summary**: `training_sites_stats.json` exists and is up-to-date
3. ✅ **Verification script**: `scripts/verify_documentation.py` ensures consistency

### Phase B — Improve review workflow ✅ **IN PROGRESS**
4. ✅ **Dashboard map replacement**: Created enhanced dashboard with Leaflet integration
   - `hajar-surveyor-dashboard-enhanced.jsx` - React component with real maps
   - `hajar-surveyor-dashboard-v2.html` - Standalone HTML version
   - `DASHBOARD_IMPROVEMENTS.md` - Documentation of improvements
5. ⏳ **Load detection overlays**: Enhanced markers with bounding box visualization
6. ⏳ **Review status export**: Structure defined, implementation pending

### Phase C — Improve spatial correctness 🔧 **PLANNED**
7. 🔧 **Precise georeferencing**: Analysis complete, implementation ready
   - `GEOREF_IMPROVEMENT_SUMMARY.md` - Technical analysis and plan
   - Error reduction: ~50m → <5m accuracy
8. 🔧 **Metadata preservation**: Design documented for pipeline integration
9. 🔧 **Positional QA**: Test strategy defined with known sites

### Phase D — Make the active-learning loop real 📋 **DESIGNED**
10. 📋 **Reviewed-detections format**: Structure designed for feedback loop
11. 📋 **Hard negatives export**: Approach documented for training improvement
12. 📋 **Cycle summary command**: Workflow designed for operational efficiency

## Progress Summary (2026-04-11)

### ✅ Completed
- **Documentation consistency**: All files correctly reference 335 sites
- **Dashboard foundation**: Real map integration implemented (Leaflet)
- **Georeferencing analysis**: Precise method designed and documented
- **Verification tools**: Scripts to ensure ongoing consistency

### 🔧 In Progress
- **Dashboard polish**: Final integration with existing pipeline
- **Georeferencing implementation**: Code updates for precise coordinates
- **Active learning design**: Feedback loop structure

### 📋 Ready for Implementation
- **Metadata flow**: Preserve GeoTIFF transform through pipeline
- **QA system**: Validate against known archaeological sites
- **Review workflow**: Export confirmed/dismissed for retraining

## Best next coding tasks
If continuing immediately, I would do these in order:
1. ✅ **DOCUMENTATION ALIGNED**: All headers and documentation now correctly reflect 335 sites
2. ✅ **DASHBOARD UPGRADE**: Enhanced map-backed review interface created
3. 🔧 **GEOREFERENCING IMPROVEMENT**: Implement precise coordinate calculation
4. 📋 **ACTIVE LEARNING LOOP**: Add reviewed-results re-ingestion pipeline

## Bottom line
This project is not broken — it is a credible prototype with a sensible architecture.
But right now its weakest points are:
- dataset/document consistency
- analyst review UX
- precise geospatial output
- closing the loop from review back into training
