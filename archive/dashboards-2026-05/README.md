---
archived_on: 2026-05-03
archived_by: cleanup/phase-1-dashboard-archive
---

# Archived dashboard variants

This folder holds 25 dashboard prototypes that accumulated at the repo root during the dashboard-iteration phase (roughly Mar–Apr 2026). They were all unreferenced from `index.html`, the runbook, and any pipeline code at the time of archival.

## Why these were archived

The active dashboard surface is:

- `index.html` (project root) → loads `hajar-surveyor-dashboard.browser.jsx`
- `hajar-surveyor-dashboard.jsx` — same component as an ES-module export, for future Vite/Next embedding

Every file in this folder is some earlier or parallel experiment toward that same component. Specifically:

- `hajar-surveyor-dashboard-{v2,pro,premium,working,enhanced}.{html,jsx,js}` — earlier iterations, including the first Leaflet integration described in `DASHBOARD_IMPROVEMENTS.md`
- `*-filter-*.html`, `dashboard-with-filter*.html`, `dashboard-filter-*.html` — filter-UI prototypes that never linked from `index.html`
- `dashboard-high-quality.{html,js}`, `dashboard-premium-final.html`, `complete-advanced-dashboard.html`, `dashboard-simple-working.html` — visual-design experiments
- `dashboard-filtering.js` — standalone filter logic split out of one of the prototypes
- `test-dashboard.html` — minimal test page

## What still lives at the root

| File | Purpose |
|---|---|
| `index.html` | Canonical entry point — `python3 -m http.server 8000` then open `http://localhost:8000/` |
| `hajar-surveyor-dashboard.browser.jsx` | Canonical dashboard component, CDN-React + Babel build |
| `hajar-surveyor-dashboard.jsx` | Same component as ES-module export, for future bundler integration |
| `uae-sites-database-explorer.jsx` | Separate site-database explorer component |

## If you need something from here

Nothing in this folder is wired into the live workflow. If a feature here turns out to be worth resurrecting, port it into `hajar-surveyor-dashboard.browser.jsx` (and mirror to the `.jsx` file). Don't restore standalone HTML pages — that's how this graveyard happened.

## Restoring a file

```bash
git mv archive/dashboards-2026-05/<file> .
```
