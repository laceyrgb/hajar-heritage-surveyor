# Hard Negatives — Hajar Heritage Surveyor

## Purpose
Random unlabeled chips are not enough. We need curated negatives that teach the model what archaeology is **not**.

## Priority hard-negative buckets
1. geology confusers
   - bedding planes
   - rocky ridge textures
   - circular natural rock clusters
2. modern agriculture
   - orchards
   - irrigation rows
   - modern terracing
3. modern structures
   - compounds
   - walls
   - sheds
   - road cuts and switchbacks
4. drainage confusers
   - wadis mistaken for falaj
   - linear erosion traces
5. industrial scars
   - quarry faces
   - spoil heaps
6. imaging artifacts
   - deep shadows
   - haze
   - glint/noise

## Collection sources
- dismissed model detections
- manually sampled confuser tiles from target AOIs
- near-miss sites around known archaeology
- terrain-driven samples from ridges, wadis, quarry areas, and modern farms

## Negative reason codes
Use one of:
- `geology_confuser`
- `modern_structure`
- `modern_agriculture`
- `wadi_or_drainage`
- `quarry_or_spoil`
- `shadow_artifact`
- `image_issue`
- `near_miss`

## Training policy
- A chip with only dismissed reviewed detections and no confirmed positives can become a negative example.
- Mixed chips should preserve only the confirmed positives; do not mark the whole chip negative.
- Track why each hard negative exists so model failure modes can be analyzed later.
