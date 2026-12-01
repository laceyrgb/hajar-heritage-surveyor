# Run Hajar Heritage Surveyor locally

## Vite dashboard (current) + AI note refinement + research imagery

```bash
# 1. (optional) local tile server for the cached archive
python scripts/serve_tiles.py            # serves /tiles on :8765

# 2. (optional) Claude note-refinement proxy — enables the ♻ Refine/Rephrase button
export ANTHROPIC_API_KEY=sk-ant-...
node scripts/refine-server.mjs           # serves /api/refine-notes on :8787

# 3. the dashboard
cd web && npm run dev                     # vite proxies /tiles and /api to the above
```

**♻ Refine/Rephrase:** the notes button is **✨ Suggest** until you edit the text;
once your edits differ from the template, it becomes **♻ Refine/Rephrase**, which
sends your notes to Claude (Haiku 4.5) to rewrite them into professional prose
**without inventing facts**. Needs `refine-server.mjs` running with a key. Without
it, the button shows an inline "is refine-server running?" error and your text is
untouched.

**Research imagery layers** (Planet 3m / Airbus / Maxar) appear in the basemap bar
only when you provide credentials. Copy `web/.env.local.example` to
`web/.env.local` and fill in the keys you have access to (used within each
provider's terms).

**Historical CORONA imagery:** `python -m historical.corona_acquire` (needs free
USGS EarthExplorer M2M access — see OPENCLAW_RUNBOOK.md → CORONA section). Defaults
to the RAK/Musandam proving-ground bbox; search-only by default, `--download`
fetches the public-domain declassified scenes into `data/historical/corona/raw/`.

**Tile stretching:** past a provider's native zoom the map now upscales the
deepest real tile (up to z24) instead of showing "data not yet available", so you
can keep examining a feature even where high-res isn't cached.

## EOS (EOSDA) imagery fetch — fresh Sentinel-2 + spectral indices

Pulls a fresh, low-cloud Sentinel-2 scene into the local tile archive, then derives
the archaeological/heritage index catalog locally. Your key stays server-side.

```bash
# 1. one-time: put your EOSDA API Connect key in the repo-root .env (gitignored)
printf 'EOS_API_KEY=your-key\n' >> .env

# 2. search only — 0 render calls — verify auth + freshest scene
.venv/bin/python scripts/eos_fetch.py probe proving_ground

# 3. tiny smoke pull (~8 requests) before any large run
.venv/bin/python scripts/eos_fetch.py fetch proving_ground --zoom 12-12 --max-requests 8 --yes

# 4. full core-tier fetch (budget-capped, resume-safe; re-run to continue if capped)
.venv/bin/python scripts/eos_fetch.py fetch proving_ground

# 5. stitch a provider's tiles into a georeferenced GeoTIFF for the surveyor
.venv/bin/python scripts/stitch_tiles.py data/tile_archive/eos_truecolor 13 data/mosaics/eos_truecolor_z13.tif

# 6. serve locally (eos_* providers auto-appear) and open the dashboard
python scripts/serve_tiles.py        # :8765
cd web && npm run dev
```

Index products (NDVI/BSI/Clay/Iron/NDWI/MNDWI/NDMI/NDBI/bare-soil) are derived from
the raw band stack by `scripts/eos_indices.py` — no extra API spend. Render tiles are
8-bit stretched, so derived indices are **qualitative** (visual prospection / change
spotting), not calibrated reflectance — the quantitative path stays the Earth-Engine
L2A stack in `01b_enhanced_imagery.py` and EMIT for true hyperspectral.

## Zero-build option

From this folder:

```bash
cd /home/casey/.openclaw/workspace/hajar-heritage-surveyor
python3 -m http.server 8000
```

Open:

```text
http://localhost:8000/
```

## What loads

The dashboard will try these files in order:

- `./dashboard_data.json`
- `./data/detections/dashboard_data.json`
- `/dashboard_data.json`

If none exist, it falls back to built-in mock detections.

## For chip preview images

Serve the dashboard alongside:

- `visualizations/<chip_id>.png`
- `../chips/images/<chip_id>.png` (or adjust paths in `dashboard_data.json`)

## Notes

- This runner uses React + Babel from CDN for the fastest local demo path.
- Review state now autosaves in browser localStorage.
- You can export reviewed JSON/GeoJSON/CSV and import reviewed JSON back in.
- If you want a fully offline or production-grade setup next, wrap it in Vite or Next.
