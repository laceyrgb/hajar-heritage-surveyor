# Data Acquisition Plan — Hajar Heritage Surveyor

## Strategy
Do not collect random archaeology records. Prioritize data that improves label quality and trainability.

## Phase 1 — Immediate usable data
### 1. Tier 1 seed set from current database
Create a first seed set using only:
- UAE, Oman, Bahrain
- `accuracy = exact | high`
- categories that are meaningfully visible at Sentinel scale

### 2. Prioritize trainable classes
Best immediate classes:
- stone_settlement
- terraced_field
- burial_cairn (cluster-rich / larger examples first)
- falaj_channel as corridor/context labels

Use caution with:
- watchtower
- rock_art_site

## Phase 2 — Official source enrichment
Collect authoritative records from:
- UNESCO / Tentative List sources
- UAE heritage authorities
- Oman heritage authorities
- Bahrain heritage authority

Use OSM as a candidate-mining layer, not a gold label source.

## Phase 3 — Reviewed gold subset
Build a small reviewed gold subset by manually verifying extents/boxes for the best sites.
A small precise set is more valuable than a huge noisy set.

## Tiering policy
- `gold`: imagery-verified, high-confidence, review-complete
- `silver`: strong source + plausible imagery match
- `bronze`: candidate only, not for primary training

## Immediate next artifacts to create
- `data/site_ingestion_manifest_template.csv`
- `data/tier1_seed_selection.csv`
- `data/source_registry.csv`
- `data/hard_negative_sampling_plan.csv`
