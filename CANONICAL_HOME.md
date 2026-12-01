# Canonical Project Home

`hajar-heritage-surveyor/` is the canonical home for this project.

## Why this file exists
There was a parallel legacy folder named `villagedetector/` containing an older, documentation-heavy version of the same project framing. That duplication made it too easy to edit the wrong tree or assume the project still had two active homes.

## Current rule
Use **only** `hajar-heritage-surveyor/` for:
- code
- docs
- dashboards
- data manifests
- review workflows
- future cleanup and development

## What happened to `villagedetector`
The legacy folder was intentionally reduced to a lightweight redirect with migration notes.
Anything still worth keeping should live here under the canonical project.

## Migration notes
- Active executable pipeline was already in `hajar-heritage-surveyor/`.
- `villagedetector/` mainly contained earlier duplicate docs.
- The one clearly useful unique artifact preserved from that folder was the review adjudication template, now copied into:
  - `docs/review/ADJUDICATION_TEMPLATE.md`
- The older duplicate doc tree was archived inside the canonical project for reference at:
  - `legacy/villagedetector-docs-archive-2026-03-22/`

## Practical handoff
If you are unsure which folder to open, it is `hajar-heritage-surveyor/`.
