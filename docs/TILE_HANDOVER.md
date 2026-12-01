# Map Tile Handover

**Last updated:** 2026-05-28
**Project:** Hajar Heritage Surveyor — `/Users/colto/Projects/hajar-heritage-surveyor/`
**Purpose:** Complete state of map tile assets for agent handoff.

---

## TL;DR

- **7.8 GB local tile archive** at `data/tile_archive/` — 4 providers, z13-z20, covering the RAK survey AOI. **Gitignored** (too large for the repo).
- **A local tile server** (`scripts/serve_tiles.py`) serves the archive on `http://localhost:8765`, proxied into the Vite dashboard at `/tiles/...`.
- **18 basemaps** wired into the dashboard (`web/src/App.tsx`) — mix of live-fetched providers and the local cache.
- **Google z20-21 high-res download in progress** (~430MB) — targeted at 435 points of interest.

---

## 1. Local tile archive — `data/tile_archive/`

Standard XYZ directory structure: `{provider}/{z}/{x}/{y}.jpg`

| Provider | Dir | Tiles | Size | Zoom levels | Notes |
|----------|-----|-------|------|-------------|-------|
| **Esri World Imagery** | `esri/` | 182,090 | 2.1 GB | z13-19 | Full AOI coverage; native detail tops out ~z18 |
| **Bing Aerial** | `bing/` | 182,090 | 2.3 GB | z13-19 | Full AOI; different capture dates than Esri |
| **Google Satellite** | `google_sat/` | 145,924 | 2.4 GB | z13-20 (z21 in progress) | **Highest native res** — real imagery to z21 here |
| **Esri Clarity (HR)** | `esri_clarity/` | 73,842 | 1.0 GB | z13-19 | Partial high-res; no coverage in some spots |

**Total: ~584,000 tiles, 7.8 GB.**

**AOI bounds of the archive** (`ARCHIVE_BOUNDS` in `web/src/App.tsx`):
```
west: 56.0, east: 56.4, south: 25.8, north: 26.2
```
(~50 × 56 km, RAK Al Hajar foothills.)

### Resolution reality per provider (probed at 25.9N, 56.2E)

| Provider | Native max zoom | ~Resolution | Above that = |
|----------|-----------------|-------------|--------------|
| Google | **z21** | ~0.067 m/px | still real detail |
| Bing | z19 | ~0.3 m/px | blank tiles |
| Esri | z18 | ~0.6 m/px | upscaled blur |
| Esri Clarity | varies | high where present | no coverage in spots |

**Conclusion:** Google is the only free provider with genuine sub-0.1m imagery over this AOI. That's why the high-res top-up targets Google.

---

## 2. High-res top-up (in progress)

**Script:** `scripts/archive_highres.py`
**Target:** Google Satellite **z20 + z21** in a 7×7 tile window (~210 m radius) around **435 points of interest** = all candidates (mountain + submerged + rf_candidates) + all confirmed/flagged reviewed sites.

- **Size:** ~36,757 tiles, ~431 MB
- **Destination:** extends `data/tile_archive/google_sat/` (z20, z21 subdirs)
- **Status as of handoff:** z20 downloading (~2,000/17,391 done). z21 follows.
- **Resume-safe:** re-run `python scripts/archive_highres.py` to continue; it skips cached tiles.
- **Check progress:** `python scripts/archive_highres.py status`

---

## 3. Tile server — serving the archive

**Script:** `scripts/serve_tiles.py` (Python stdlib HTTP server, port 8765)

- Serves `data/tile_archive/{provider}/{z}/{x}/{y}.jpg`
- CORS enabled, handles OPTIONS preflight
- **Start it:** `python scripts/serve_tiles.py` (runs in foreground; background it for review sessions)
- **URL pattern:** `http://localhost:8765/{provider}/{z}/{x}/{y}.jpg`
  e.g. `http://localhost:8765/google_sat/20/...`

**Vite proxy** (`web/vite.config.ts`): the dashboard requests `/tiles/...` which Vite rewrites to `localhost:8765`. This makes the cache same-origin so there are no CORS issues in the browser. The proxy is dev-only — a production/GitHub Pages build can't reach the local cache.

---

## 4. Dashboard basemaps — `web/src/App.tsx`

All basemaps live in the `BASEMAPS` object (top of the file). Each has `url`, `category`, `maxZoom`, optional `minZoom`/`bounds`. The `BasemapSwitcher` component greys out options unavailable at the current zoom or outside their bounds.

### Live-fetched (need internet, no local storage)
| Key | Name | Category | Notes |
|-----|------|----------|-------|
| `esri_imagery` | Esri | satellite | |
| `esri_clarity` | Esri HR | satellite | |
| `google_sat` | Google | satellite | live, to z20 |
| `google_hybrid` | Google Hybrid | satellite | sat + labels |
| `maptiler_sat` | MapTiler | satellite | free tier; key via `VITE_MAPTILER_KEY` env |
| `esri_wayback_2019` | Wayback '19 | historical | dated archive layer |
| `esri_wayback_2023` | Wayback '23 | historical | dated archive layer |
| `osm_topo` | OpenTopo | topo | maxZoom 17 |
| `esri_topo` | Topo | topo | shaded relief |
| `esri_hillshade` | Hillshade | topo | maxZoom 16; reveals earthworks |
| `esri_streets` | Streets | topo | modern roads/towns (rule out modern features) |

### UAV (OpenAerialMap — live, tiny footprints, CC BY 4.0)
| Key | Name | GSD | Bounds |
|-----|------|-----|--------|
| `oam_al_ghail` | OAM Al Ghail 5cm | 5 cm | 56.1-56.1E, 25.4-25.4N (**in AOI, RAK foothills**) |
| `oam_rak_villa` | OAM RAK Villa | 5 cm | 55.5-55.5E, 25.1-25.1N |
| `oam_cedre` | OAM Cedre 5cm | 5 cm | 55.4-55.4E, 25.1-25.1N |
| `oam_al_wagan` | OAM Al Wagan 2cm | 2 cm | 55.3-55.4E, 23.6-23.6N (Liwa, outside AOI) |

### Local archive (served from disk via tile server)
| Key | Name | URL | Coverage |
|-----|------|-----|----------|
| `local_esri` | Cached Esri | `/tiles/esri/{z}/{x}/{y}.jpg` | z13-19, AOI |
| `local_google` | Cached Google HR | `/tiles/google_sat/{z}/{x}/{y}.jpg` | z13-21, AOI (z20-21 at sites) |
| `local_clarity` | Cached HR | `/tiles/esri_clarity/{z}/{x}/{y}.jpg` | z13-19, AOI |

> Bing is archived on disk but **not** wired as a dashboard basemap (add a `local_bing` entry pointing at `/tiles/bing/...` if needed).

### REMOVED
- **Yandex** — deleted. Used EPSG:3395 (elliptical mercator), incompatible with Leaflet's EPSG:3857; caused a latitude-dependent vertical offset. Replaced by `esri_streets`.

---

## 5. Scripts that manage tiles

| Script | Does |
|--------|------|
| `scripts/archive_tiles.py` | Original archiver (threaded, multi-provider, z-range). |
| `scripts/archive_tiles_fast.py` | Async archiver — all providers in parallel, ~200-500 tiles/s. Used to build the bulk archive. |
| `scripts/archive_highres.py` | **Current** — targeted Google z20-21 at points of interest. |
| `scripts/serve_tiles.py` | Local HTTP tile server (port 8765). |

Commands:
```bash
# Status of the bulk archive
python scripts/archive_tiles_fast.py status

# Status of the high-res Google top-up
python scripts/archive_highres.py status

# Resume / extend high-res
python scripts/archive_highres.py --zoom 20 21 --radius 3

# Serve tiles locally
python scripts/serve_tiles.py        # port 8765
```

---

## 6. Git status

- **`.gitignore` excludes `data/`** (line 8) and `data/tile_archive/` (line 68) — the 7.8 GB archive is **NOT in the repo** by design.
- To rebuild the archive on a fresh checkout: run `archive_tiles_fast.py` (bulk z13-18) then `archive_highres.py` (Google z20-21 top-up). Needs internet; no API keys for Esri/Google/Bing.
- The dashboard code, basemap config, and all scripts ARE committed.

---

## 7. Gaps / next steps for the receiving agent

1. **High-res download may still be running** — check `python scripts/archive_highres.py status`; resume if interrupted.
2. **Bing not exposed as a dashboard basemap** — easy add if a second archived source is wanted in the UI.
3. **Submerged AOI not in the archive** — `ARCHIVE_BOUNDS` covers the mountain AOI only. The offshore shelf candidates (`candidates_submerged.json`, ~25.5-26.2N, 55.5-56.4E) rely on live providers. Extend the archive bounds + re-run archivers to cache those.
4. **Production deploy can't use the local cache** — GitHub Pages build only has live providers. If offline review is needed off-machine, host the tile cache somewhere (S3/Cloudflare R2) and point `local_*` URLs there.
5. **MapTiler uses a shared demo key** — for sustained use, register a free key and set `VITE_MAPTILER_KEY`.
6. **Higher-res paths not yet pursued** (see `data_research/HIGH_RES_IMAGERY_OPTIONS.md`): Airbus OneAtlas €500 trial (30cm Pléiades-Neo), Khalifa University partnership, Sentinel Hub research grant.
