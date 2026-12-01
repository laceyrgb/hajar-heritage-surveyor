# Data QA Checklist — Hajar Heritage Surveyor

Run this before exporting or training a dataset version.

- [ ] No duplicate labels on the same object
- [ ] No positive chips with empty intended label files
- [ ] No source tile split across train/val/test
- [ ] No obvious site-cluster leakage across splits
- [ ] Class distribution reviewed for severe imbalance
- [ ] Bootstrap vs manual vs review-derived label proportions recorded
- [ ] Hard-negative coverage exists for the main confuser types
- [ ] Bounding boxes look sane for each class scale
- [ ] Chip metadata includes CRS, transform, and explicit bounds (not center-only)
- [ ] Bootstrap labels land inside chip footprints when spot-checked in QGIS or the dashboard
- [ ] Detection exports report transform-based georeferencing coverage vs fallback approximations
- [ ] Low-confidence labels quarantined or explicitly tagged
- [ ] Dataset manifest and split assignments generated
- [ ] Review log exported with decisions and notes
