# Contributing to Hajar Heritage Surveyor

The pipeline only gets better with more eyes on the candidates. There are three
ways to contribute, ordered from lowest effort to highest impact.

## 1. Review candidate detections (lowest effort)

The dashboard lets you review AI-generated candidates and label them as
confirmed sites, false positives, or sites worth field-checking. Your reviews
become the training data for the next model retrain.

**How to contribute reviews:**

1. **Open the dashboard:** https://laceyrgb.github.io/hajar-heritage-surveyor/
2. **Pick a dataset** — Mountain (`?dataset=mountain`) or Submerged (`?dataset=submerged`)
3. **Review each candidate.** Cross-check between the available basemaps
   (Esri, Google, Yandex, Wayback 2019/2023, Hillshade, etc.) — different
   capture dates and shadow angles reveal different features.
4. **Use the tools:**
   - 📏 **Measure** distances between pin and visible feature
   - 🎯 **Refine pin** by dragging it onto the actual structure before confirming
   - ⬡ **Polygons** show the model's extent estimate — toggle on/off
   - 📍 **Add pin** to log sites the AI missed
   - ✨ **Suggest** auto-generates draft notes from the metadata you can edit
5. **Click ↓ DOWNLOAD** when finished (or partially finished)
6. **Submit your reviews:** [open an issue](https://github.com/laceyrgb/hajar-heritage-surveyor/issues/new?template=submit-review.yml)
   and drag the JSON file in

### What makes a good review

- **Don't confirm a pin if it's off the feature.** Either drag it onto the
  structure first using 🎯 Refine pin, or dismiss it. Confirming an off-target
  pin teaches the model that empty ground = archaeology.
- **Use multiple basemaps.** A real archaeological feature should be visible
  in at least 2 sources. If it only appears in one, it might be a shadow artifact.
- **Label feature type when obvious.** Settlement / Terrace / Falaj / Cairn /
  Tower — these go into the next training cycle as category-specific labels.
- **Notes are optional but valuable.** Even one-line observations like "clearly
  rectangular, walls visible" or "modern road cut" help triage future cycles.

## 2. Submit known archaeological sites

If you know of a documented site that isn't in the training database, add it.
These become positive labels for the model.

[Submit a site](https://github.com/laceyrgb/hajar-heritage-surveyor/issues/new?template=new-known-site.yml)

Required: name, lat/lng, category, source/reference. Bulk submissions are
welcome as CSV attachments.

## 3. Code contributions

Standard GitHub fork → branch → PR workflow.

**High-value areas to contribute:**

- **Model improvements**: better spectral indices, RF tuning, additional
  covariates from the research docs in `data_research/`
- **New tile providers**: free imagery sources for basemap diversity
- **Polygon extraction**: better shape descriptors, finer-resolution
  boundaries from 10m Sentinel-2 instead of 60m RF surface
- **Network overlays**: walkway/visibility/least-cost-path analysis between
  confirmed sites
- **Mobile-friendly review UI**

**Setup:**

```bash
git clone https://github.com/laceyrgb/hajar-heritage-surveyor.git
cd hajar-heritage-surveyor
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Earth Engine — sign up at https://earthengine.google.com/
earthengine authenticate

# Dashboard
cd web && npm install && npm run dev
```

**Run the existing tests:**

```bash
pytest tests/
```

## What gets merged

Reviews are aggregated and merged into the training set roughly weekly,
followed by a model retrain. Contributors are credited in the cycle manifest
(`ops/cycles/cycle-NNN/cycle_manifest.json`) and in release notes.

Code contributions are reviewed against the project's two-stage RF→YOLO
architecture (see `docs/superpowers/specs/`) — fit the design or propose
a spec amendment.

## License

The project is MIT-licensed. By contributing reviews, sites, or code, you
agree that your contributions can be redistributed under the same license.

## Questions

Open a discussion or ping `@laceyrgb` on an issue.
