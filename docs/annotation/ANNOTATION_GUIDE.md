# Annotation Guide — Hajar Heritage Surveyor

## Purpose
Use this guide when drawing training labels for Hajar-region archaeological detection. The goal is consistency, not over-interpretation.

## Core rule
Only annotate what is plausibly visible in the imagery being used for training.

If a site is archaeologically real but not visually defensible in Sentinel-scale imagery, do **not** force a box.

## Training classes
1. `stone_settlement`
2. `terraced_field`
3. `falaj_channel`
4. `burial_cairn`
5. `watchtower`
6. `rock_art_site`

## General box policy
- Draw the smallest box that contains the visible archaeological feature.
- Do not include large amounts of surrounding empty terrain unless context is essential.
- For clusters, use **one cluster box** when objects are not individually separable at the imagery scale.
- Use **multiple boxes** only when the members are visually distinct and separable.
- If uncertain between archaeology and natural/modern structure, mark for review instead of confidently labeling.

## Per-class guidance

### 1) Stone settlement
Annotate when you can see:
- rectilinear foundations
- clustered ruins
- coherent settlement footprint
- repeated wall-like edges or enclosure geometry

Do not annotate when it is only:
- a modern farm compound
- a single random stone patch
- terrain shadow that mimics walls

### 2) Terraced field
Annotate when you can see:
- repeated stepped slope structure
- parallel or contour-following terrace bands
- a coherent terrace block

Do not annotate:
- ordinary slope texture
- agricultural rows on flat land
- geology that only loosely resembles terracing

### 3) Falaj channel
Annotate when you can see:
- linear irrigation trace
- repeated shaft pattern
- persistent narrow corridor associated with settlement/agriculture

At Sentinel scale, prioritize **corridor/context boxes** over pretending you can see every narrow segment precisely.

### 4) Burial cairn
Annotate when you can see:
- circular/oval mound
- repeated cairn field pattern
- clustered tomb forms on ridges or hilltops

If individual cairns are too small, box the **cairn field/cluster**, not imaginary precise individual objects.

### 5) Watchtower
Annotate only when the structure is visually defensible:
- isolated prominent tower/fortified node
- hilltop defensive feature
- coherent small defensive footprint

Do not over-label tiny ambiguous points. At 10 m imagery many watchtowers will be weak targets.

### 6) Rock art site
Use conservatively.
Only annotate where the surrounding satellite-visible context strongly supports a candidate rocky context area.
This class should usually be treated as a **survey-candidate/context class**, not a high-confidence object class.

## Exclusions
Do **not** label these as archaeology unless there is strong evidence:
- modern compounds
- paved roads / switchbacks
- quarry scars
- wadi cuts mistaken for falaj
- geology / bedding planes mistaken for terraces
- isolated rocks mistaken for cairns/towers
- shadow-only artifacts
- cloud/haze/image glitches

## Confidence rubric
- **High** — clearly visible, morphology fits, little ambiguity
- **Medium** — plausible, but some ambiguity remains
- **Low** — weak visual evidence; better kept out of gold labels

## Recommended policy
- Gold labels: High only
- Silver labels: Medium
- Low-confidence labels: review queue, not primary training set

## Review notes to capture
For each disputed or non-obvious label, note:
- why it looks archaeological
- what the main confuser is
- whether it should be train / hold / survey-only
