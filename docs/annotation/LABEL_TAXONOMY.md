# Label Taxonomy — Hajar Heritage Surveyor

## Train classes
These are the current model classes.

| id | class_name | intent |
|---|---|---|
| 0 | stone_settlement | settlement ruins, village remains, structural habitation clusters |
| 1 | terraced_field | archaeological / historic terraced agriculture blocks |
| 2 | falaj_channel | visible irrigation/falaj corridors and associated linear traces |
| 3 | burial_cairn | cairns, tomb clusters, mound fields |
| 4 | watchtower | small defensive towers, forts, lookout structures |
| 5 | rock_art_site | contextual rocky zones associated with likely rock-art sites |

## Review-only tags
These tags are for review/triage and should not automatically become detector classes.

- `uncertain`
- `modern_structure`
- `modern_agriculture`
- `geology_confuser`
- `wadi_or_drainage`
- `quarry_or_spoil`
- `shadow_artifact`
- `cloud_haze_image_issue`
- `survey_candidate`
- `needs_adjudication`

## Optional attributes
Use these in manifests/review logs when available.

- `visibility_expected_at_10m`: `high | medium | low`
- `source_confidence`: `exact | high | moderate | low`
- `review_status`: `raw | reconciled | imagery_verified | gold`
- `trainability`: `train | holdout | review_only | survey_only`

## Class notes
- Keep the detector at 6 classes for now.
- Prefer review tags over adding extra train classes too early.
- `rock_art_site` should remain conservative until imagery evidence improves.
- Some future versions may split the model into task-specific detectors (terraces, cairns, settlement complexes, etc.).
