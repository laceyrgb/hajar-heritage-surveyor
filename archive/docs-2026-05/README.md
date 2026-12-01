---
archived_on: 2026-05-03
archived_by: cleanup/phase-1-dashboard-archive
---

# Archived planning docs

These four documents accumulated during the Mar–Apr 2026 planning phase. Their content has been consolidated into:

- **[`ROADMAP.md`](../../ROADMAP.md)** — current/next/deferred work, georef plan, data-acquisition strategy
- **[`OPENCLAW_RUNBOOK.md`](../../OPENCLAW_RUNBOOK.md)** — operational details (dashboard surface description merged into Stage 5)

## What's here and why it was archived

| File | Why archived | Where its content lives now |
|---|---|---|
| `PROJECT_ASSESSMENT_2026-03-22.md` | Snapshot of project state in Mar 2026 with phased roadmap. Most "next steps" are done; the rest moved to ROADMAP. | `ROADMAP.md` (Done + Next sections) |
| `DASHBOARD_IMPROVEMENTS.md` | Documented the Leaflet map integration. The integration shipped; the "what we built" detail belongs in the runbook. | `OPENCLAW_RUNBOOK.md` Stage 5 (dashboard surface description) |
| `GEOREF_IMPROVEMENT_SUMMARY.md` | Detailed plan for replacing approximate geolocation with affine-transform-based precise coords. Plan is intact, condensed into the roadmap. | `ROADMAP.md` "Precise georeferencing" section |
| `DATA_ACQUISITION_PLAN.md` | Tier-based acquisition strategy (UAE/Oman/Bahrain seed, accuracy filtering). | `ROADMAP.md` "Data acquisition strategy" section |

## When to read the originals

Mostly never — the consolidated versions are the source of truth. Read the originals only if you need:

- The longer narrative reasoning behind a plan (the consolidated forms compress motivation)
- The historical view of what the project looked like in Mar 2026
- The week-by-week timeline projection in `GEOREF_IMPROVEMENT_SUMMARY.md`

## Restoring a file

```bash
git mv archive/docs-2026-05/<file> .
```

If you find yourself wanting to do this, consider whether the consolidated version is missing something — and update *that* instead.
