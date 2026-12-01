import { useEffect, useMemo, useRef, useState, useCallback } from 'react'
import { MapContainer, TileLayer, Marker, Popup, GeoJSON, useMap } from 'react-leaflet'
import L from 'leaflet'
import type { Detection, Tier } from './types'
import { STORAGE_KEY, CATEGORY_CONFIG, STATUS_CONFIG, DECISION_REASON_OPTIONS } from './config'
import 'leaflet/dist/leaflet.css'
import 'leaflet.markercluster/dist/MarkerCluster.css'
import 'leaflet.markercluster/dist/MarkerCluster.Default.css'
import 'leaflet.markercluster'

const BASE = import.meta.env.BASE_URL

// Archive bounds — where local cache has coverage
const ARCHIVE_BOUNDS = { west: 56.0, east: 56.4, south: 25.8, north: 26.2 }

interface BasemapDef {
  name: string
  url: string
  attribution: string
  maxZoom?: number
  minZoom?: number
  bounds?: { west: number; east: number; south: number; north: number }
  category: 'satellite' | 'historical' | 'topo' | 'archive' | 'uav'
}

// A basemap's `maxZoom` is the deepest zoom the provider has NATIVE tiles for.
// We let the map zoom past that up to UPSCALE_MAX — Leaflet stretches the last
// real tile (lower res) instead of requesting missing tiles, so reviewers can
// keep examining a feature even where high-res isn't available.
const UPSCALE_MAX = 24

// Commercial research/education imagery — only appear when you supply credentials
// (research-program keys, used within each provider's terms). Set in web/.env.local:
//   VITE_PLANET_KEY=...            (Planet Education & Research — 3m basemaps)
//   VITE_PLANET_MOSAIC=...         (a mosaic name your account can access)
//   VITE_AIRBUS_TILE_URL=https://.../{z}/{y}/{x}...   (OneAtlas WMTS tile template, incl. token)
//   VITE_MAXAR_TILE_URL=https://.../{z}/{x}/{y}...    (SecureWatch streaming template, incl. token)
const PLANET_KEY = import.meta.env.VITE_PLANET_KEY
const PLANET_MOSAIC = import.meta.env.VITE_PLANET_MOSAIC || 'global_monthly_2024_05_mosaic'
const AIRBUS_TILE_URL = import.meta.env.VITE_AIRBUS_TILE_URL
const MAXAR_TILE_URL = import.meta.env.VITE_MAXAR_TILE_URL

const BASEMAPS: Record<string, BasemapDef> = {
  ...(PLANET_KEY ? {
    planet_basemap: {
      name: 'Planet 3m',
      url: `https://tiles.planet.com/basemaps/v1/planet-tiles/${PLANET_MOSAIC}/gmap/{z}/{x}/{y}.png?api_key=${PLANET_KEY}`,
      attribution: 'Imagery &copy; Planet Labs PBC (Education & Research)',
      maxZoom: 18,
      category: 'satellite' as const,
    },
  } : {}),
  ...(AIRBUS_TILE_URL ? {
    airbus_oneatlas: {
      name: 'Airbus VHR',
      url: AIRBUS_TILE_URL,
      attribution: 'Imagery &copy; Airbus (OneAtlas)',
      maxZoom: 20,
      category: 'satellite' as const,
    },
  } : {}),
  ...(MAXAR_TILE_URL ? {
    maxar_securewatch: {
      name: 'Maxar VHR',
      url: MAXAR_TILE_URL,
      attribution: 'Imagery &copy; Maxar (SecureWatch)',
      maxZoom: 20,
      category: 'satellite' as const,
    },
  } : {}),
  esri_imagery: {
    name: 'Esri',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
    maxZoom: 19,
    category: 'satellite',
  },
  esri_clarity: {
    // Clarity is Esri's enhanced-res mosaic for PRIORITY (mostly populated) areas.
    // Verified 2026-05-29: returns blank tiles over the remote Hajar/Musandam
    // interior at all zooms — only useful over towns/coast. Labeled to avoid the
    // false impression it's the high-res option for isolated terrain (it isn't;
    // use Google or Esri World Imagery there).
    name: 'Clarity (urban)',
    url: 'https://clarity.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri Clarity — sparse: populated areas only',
    maxZoom: 19,
    category: 'satellite',
  },
  google_sat: {
    name: 'Google',
    url: 'https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}',
    attribution: 'Imagery &copy; Google',
    maxZoom: 20,
    category: 'satellite',
  },
  google_hybrid: {
    name: 'Google Hybrid',
    url: 'https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
    attribution: 'Imagery &copy; Google',
    maxZoom: 20,
    category: 'satellite',
  },
  bing_aerial: {
    // No API key (legacy quadkey tile endpoint). Verified 2026-05-29: real
    // imagery to ~z19 over the Musandam interior — lower native res than Google
    // (z21) but typically a DIFFERENT capture date, so it's a valuable second
    // high-res look for multi-temporal confirmation (sun angle / season / crop).
    name: 'Bing',
    url: 'https://ecn.t0.tiles.virtualearth.net/tiles/a{q}.jpeg?g=1',
    attribution: 'Imagery &copy; Microsoft Bing Maps',
    maxZoom: 19,
    category: 'satellite',
  },
  // Yandex removed (EPSG:3395 projection incompatible with Leaflet's EPSG:3857).
  // Replaced with Esri World Street Map — shows modern roads/towns so you can
  // rule out modern features when interpreting candidates.
  esri_streets: {
    name: 'Streets',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Esri Streets',
    maxZoom: 19,
    category: 'topo',
  },
  // MapTiler satellite (z20). The public demo key now returns 403, so this layer
  // only appears when you supply your own free key (VITE_MAPTILER_KEY) — a broken
  // 403 layer is worse than no layer. Free tier = 100k tiles/mo, no card.
  ...(import.meta.env.VITE_MAPTILER_KEY ? {
    maptiler_sat: {
      name: 'MapTiler',
      url: `https://api.maptiler.com/maps/satellite/{z}/{x}/{y}.jpg?key=${import.meta.env.VITE_MAPTILER_KEY}`,
      attribution: '&copy; MapTiler',
      maxZoom: 20,
      category: 'satellite' as const,
    },
  } : {}),
  oam_al_ghail: {
    name: 'OAM Al Ghail 5cm',
    url: 'https://tiles.openaerialmap.org/6202466c7b3a50000743047a/0/6202466c7b3a50000743047b/{z}/{x}/{y}',
    attribution: 'OpenAerialMap CC BY 4.0 — Al Ghail RAK 2021',
    minZoom: 16, maxZoom: 22,
    bounds: { west: 56.1, east: 56.1, south: 25.4, north: 25.4 },
    category: 'uav',
  },
  oam_rak_villa: {
    name: 'OAM RAK Villa',
    url: 'https://tiles.openaerialmap.org/5c1dbf628211cc00060769be/0/5c1dbf628211cc00060769bf/{z}/{x}/{y}',
    attribution: 'OpenAerialMap CC BY 4.0 — RAK 2018',
    minZoom: 16, maxZoom: 22,
    bounds: { west: 55.5, east: 55.5, south: 25.1, north: 25.1 },
    category: 'uav',
  },
  oam_cedre: {
    name: 'OAM Cedre 5cm',
    url: 'https://tiles.openaerialmap.org/5fff0f65c46165000547372b/0/5fff0f65c46165000547372c/{z}/{x}/{y}',
    attribution: 'OpenAerialMap CC BY 4.0 — Cedre Villas 2021',
    minZoom: 16, maxZoom: 22,
    bounds: { west: 55.4, east: 55.4, south: 25.1, north: 25.1 },
    category: 'uav',
  },
  oam_al_wagan: {
    name: 'OAM Al Wagan 2cm',
    url: 'https://tiles.openaerialmap.org/600d0a2701e6c7000542b612/0/600d0a2701e6c7000542b613/{z}/{x}/{y}',
    attribution: 'OpenAerialMap CC BY 4.0 — Al Wagan 2021',
    minZoom: 16, maxZoom: 23,
    bounds: { west: 55.3, east: 55.4, south: 23.6, north: 23.6 },
    category: 'uav',
  },
  // Esri Wayback temporal releases (no API key). Wayback only stores NEW tiles
  // where imagery changed, so a given release is blank where that area wasn't
  // re-flown — the placeholder-fallback layer handles blanks by stretching the
  // nearest real tile. 2014 + 2026 verified to carry real imagery over the
  // Musandam interior (z17); 2019/2023 are blank there but useful over the coast.
  esri_wayback_2014: {
    name: 'Wayback ’14',
    url: 'https://wayback.maptiles.arcgis.com/arcgis/rest/services/world_imagery/MapServer/tile/10/{z}/{y}/{x}',
    attribution: 'Esri Wayback 2014',
    maxZoom: 19,
    category: 'historical',
  },
  esri_wayback_2019: {
    name: 'Wayback ’19',
    url: 'https://wayback.maptiles.arcgis.com/arcgis/rest/services/world_imagery/MapServer/tile/35635/{z}/{y}/{x}',
    attribution: 'Esri Wayback 2019',
    maxZoom: 19,
    category: 'historical',
  },
  esri_wayback_2023: {
    name: 'Wayback ’23',
    url: 'https://wayback.maptiles.arcgis.com/arcgis/rest/services/world_imagery/MapServer/tile/29318/{z}/{y}/{x}',
    attribution: 'Esri Wayback 2023',
    maxZoom: 19,
    category: 'historical',
  },
  esri_wayback_2026: {
    name: 'Wayback ’26',
    url: 'https://wayback.maptiles.arcgis.com/arcgis/rest/services/world_imagery/MapServer/tile/22252/{z}/{y}/{x}',
    attribution: 'Esri Wayback 2026-01',
    maxZoom: 19,
    category: 'historical',
  },
  osm_topo: {
    name: 'OpenTopo',
    url: 'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenTopoMap',
    maxZoom: 17,
    category: 'topo',
  },
  esri_topo: {
    name: 'Topo',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Esri World Topo',
    maxZoom: 19,
    category: 'topo',
  },
  esri_hillshade: {
    name: 'Hillshade',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/Elevation/World_Hillshade/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Esri Hillshade',
    maxZoom: 16,
    category: 'topo',
  },
  local_esri: {
    name: 'Cached Esri',
    url: '/tiles/esri/{z}/{x}/{y}.jpg',
    attribution: 'Local archive',
    minZoom: 13, maxZoom: 19,
    bounds: ARCHIVE_BOUNDS,
    category: 'archive',
  },
  local_google: {
    name: 'Cached Google HR',
    url: '/tiles/google_sat/{z}/{x}/{y}.jpg',
    attribution: 'Local archive — Google z20-21 native high-res',
    minZoom: 13, maxZoom: 21,
    bounds: ARCHIVE_BOUNDS,
    category: 'archive',
  },
  local_clarity: {
    name: 'Cached HR',
    url: '/tiles/esri_clarity/{z}/{x}/{y}.jpg',
    attribution: 'Local archive',
    minZoom: 13, maxZoom: 19,
    bounds: ARCHIVE_BOUNDS,
    category: 'archive',
  },
  local_s2cloudless: {
    name: 'Cached S2 10m',
    url: '/tiles/s2cloudless_2024/{z}/{x}/{y}.jpg',
    attribution: 'Local archive — EOX Sentinel-2 cloudless 2024 (CC-BY)',
    minZoom: 8, maxZoom: 14,
    bounds: ARCHIVE_BOUNDS,
    category: 'archive',
  },
  // EOS (EOSDA) fetched via scripts/eos_fetch.py — fresh low-cloud Sentinel-2.
  // PNG tiles; no bounds gating (AOI is configurable at fetch time; missing tiles 404).
  local_eos_truecolor: {
    name: 'EOS S2 true-color (fresh)',
    url: '/tiles/eos_truecolor/{z}/{x}/{y}.png',
    attribution: 'Local archive — EOSDA Sentinel-2 true-color',
    minZoom: 8, maxZoom: 14,
    category: 'archive',
  },
  local_eos_ndvi: {
    name: 'EOS NDVI',
    url: '/tiles/eos_ndvi/{z}/{x}/{y}.png',
    attribution: 'Local archive — EOSDA Sentinel-2 NDVI',
    minZoom: 8, maxZoom: 14,
    category: 'archive',
  },
}

function isBasemapAvailable(b: BasemapDef, zoom: number, center: { lat: number; lng: number }): { available: boolean; reason: string } {
  // Past native maxZoom we upscale rather than disable, so don't block on it.
  if (b.minZoom !== undefined && zoom < b.minZoom) {
    return { available: false, reason: `min z${b.minZoom}` }
  }
  if (b.bounds) {
    const inBounds = center.lat >= b.bounds.south && center.lat <= b.bounds.north
      && center.lng >= b.bounds.west && center.lng <= b.bounds.east
    if (!inBounds) return { available: false, reason: 'out of cache' }
  }
  return { available: true, reason: '' }
}

function normalizeDetection(d: Partial<Detection>): Detection {
  return {
    id: d.id ?? '',
    chip_id: d.chip_id ?? '',
    lat: d.lat ?? 0,
    lng: d.lng ?? 0,
    confidence: d.confidence ?? 0,
    category: d.category ?? 'unknown',
    label: d.label ?? '',
    region: d.region ?? '',
    elevation_m: d.elevation_m ?? 0,
    area_sq_m: d.area_sq_m ?? 0,
    imagery_date: d.imagery_date ?? '',
    thumbnail: d.thumbnail ?? null,
    annotated_chip_url: d.annotated_chip_url ?? null,
    raw_chip_url: d.raw_chip_url ?? null,
    bbox_pixels: Array.isArray(d.bbox_pixels) ? d.bbox_pixels : [],
    cluster_id: d.cluster_id ?? 0,
    notes: d.notes ?? '',
    status: (['pending', 'confirmed', 'dismissed', 'flagged'].includes(d.status as string)
      ? d.status : 'pending') as Detection['status'],
    review_notes: d.review_notes ?? '',
    reviewed_at: d.reviewed_at ?? null,
    reviewer_decision_reason: d.reviewer_decision_reason ?? '',
    flagged_bbox: d.flagged_bbox,
    tier: d.tier,
  }
}

// Confidence tiers for the expert dataset (S gold ... N modern/negative).
const TIERS: Record<Tier, { label: string; color: string; hint: string }> = {
  S: { label: 'S · Ground-truth', color: '#FACC15', hint: 'Visited, documented, on-site photos — certain' },
  A: { label: 'A · Photo-backed', color: '#4ADE80', hint: 'High confidence + personal photography' },
  B: { label: 'B · Expert visual', color: '#60A5FA', hint: 'Expert call from imagery alone' },
  C: { label: 'C · Flagged', color: '#A78BFA', hint: 'Uncertain — needs further research' },
  N: { label: 'N · Modern/neg', color: '#F87171', hint: 'Modern / active farm / natural — hard negative' },
}

function mergeReviewState(base: Detection[], saved: Partial<Detection>[] | null): Detection[] {
  const savedById = new Map((saved ?? []).map(d => [d.id, d]))
  return base.map(d => {
    const prior = savedById.get(d.id)
    if (!prior) return d
    return normalizeDetection({ ...d, ...prior })
  })
}

function downloadText(filename: string, content: string, mime = 'application/json') {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

function exportCsv(rows: Detection[]) {
  const headers = ['id', 'chip_id', 'label', 'category', 'tier', 'status', 'confidence', 'region', 'lat', 'lng', 'box_w_m', 'box_h_m', 'box_refined', 'reviewer_decision_reason', 'review_notes', 'reviewed_at'] as const
  const escape = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`
  const cell = (row: Detection, h: string) => {
    if (h === 'box_w_m') return row.flagged_bbox?.width_m ?? ''
    if (h === 'box_h_m') return row.flagged_bbox?.height_m ?? ''
    if (h === 'box_refined') return row.flagged_bbox?.refined ? 'yes' : ''
    return (row as unknown as Record<string, unknown>)[h]
  }
  return [headers.join(','), ...rows.map(row => headers.map(h => escape(cell(row, h))).join(','))].join('\n')
}

// Box as a GeoJSON Polygon ring (or null if no box) — preserves the refined extent.
function boxPolygon(d: Detection): number[][][] | null {
  const b = d.flagged_bbox
  if (!b) return null
  return [[[b.west, b.south], [b.east, b.south], [b.east, b.north], [b.west, b.north], [b.west, b.south]]]
}

// Required steps per decision — enforced so every reviewed point carries the
// maximum data. Confirm is strictest (it enters the dataset as a real site).
function getDecisionCompleteness(detection: Detection | null) {
  const empty = { complete: false, needsAttention: false, required: [] as { key: string; label: string; done: boolean }[], missing: [] as { key: string; label: string; done: boolean }[], missingReason: false, missingNotes: false, label: 'Pending review' }
  if (!detection || detection.status === 'pending') return empty

  const hasReason = !!String(detection.reviewer_decision_reason ?? '').trim()
  const hasNotes = !!String(detection.review_notes ?? '').trim()
  const hasTier = !!detection.tier
  const hasCategory = !!detection.category && detection.category !== 'unknown'

  const required: { key: string; label: string; done: boolean }[] = []
  if (detection.status === 'confirmed') {
    required.push(
      { key: 'category', label: 'Feature type', done: hasCategory },
      { key: 'tier', label: 'Tier', done: hasTier },
      { key: 'reason', label: 'Rationale', done: hasReason },
      { key: 'notes', label: 'Notes', done: hasNotes },
    )
  } else if (detection.status === 'flagged') {
    required.push(
      { key: 'reason', label: 'Rationale', done: hasReason },
      { key: 'notes', label: 'Notes', done: hasNotes },
    )
  } else if (detection.status === 'dismissed') {
    required.push({ key: 'reason', label: 'Rationale', done: hasReason })
  }

  const missing = required.filter(r => !r.done)
  const complete = missing.length === 0
  return {
    complete,
    needsAttention: !complete,
    required,
    missing,
    missingReason: !hasReason,
    missingNotes: !hasNotes,
    label: complete ? 'Review complete' : `Needs ${missing.map(m => m.label.toLowerCase()).join(', ')}`,
  }
}

function formatReviewTime(value: string | null) {
  if (!value) return 'not yet reviewed'
  try { return new Date(value).toLocaleString() } catch { return value }
}

// ── Generate archaeological notes from detection metadata ──
function suggestNotes(d: Detection): string {
  const parts: string[] = []
  const box = d.flagged_bbox
  const dimW = box ? Math.round(box.width_m) : 0
  const dimH = box ? Math.round(box.height_m) : 0
  const aspect = box ? Math.max(dimW, dimH) / Math.max(Math.min(dimW, dimH), 1) : 1

  // 1. Geometric description (from the cells the model flagged)
  if (box) {
    const area = box.area_m2
    const sizeDesc = area < 5000 ? 'small' : area < 30000 ? 'medium' : area < 100000 ? 'large' : 'very large'
    const shapeWord = aspect > 3 ? 'distinctly linear' : aspect > 1.8 ? 'elongated' : 'compact, sub-rectangular'
    parts.push(`${sizeDesc.charAt(0).toUpperCase() + sizeDesc.slice(1)} ${shapeWord} flagged footprint, ${box.n_cells} cell${box.n_cells === 1 ? '' : 's'} (~${Math.round(area/1000)}k m², ${dimW}×${dimH}m).`)
  } else {
    parts.push(`Point feature at ${d.lat.toFixed(5)}N, ${d.lng.toFixed(5)}E.`)
  }

  // 2. Archaeological interpretation hypothesis based on footprint shape + size
  if (box) {
    const a = box.area_m2
    if (aspect > 3) {
      parts.push(`Linear morphology consistent with falaj channel, qanat alignment, ancient road, or boundary wall.`)
    } else if (aspect > 1.8) {
      parts.push(`Elongated geometry suggests terraced field system, defensive wall line, or linear settlement.`)
    } else if (a < 5000) {
      parts.push(`Compact footprint — possible single structure (house, store, cairn, or small enclosure).`)
    } else if (a < 50000) {
      parts.push(`Settlement-scale footprint: walled compound, hamlet, or small fortified site.`)
    } else {
      parts.push(`Large footprint — possible multi-structure occupation or ruin complex with associated field systems.`)
    }
  }

  // 3. Spectral evidence from the model
  const confPct = Math.round(d.confidence * 100)
  if (d.notes && d.notes.toLowerCase().includes('rf p=')) {
    // Pull the RF probability and any spectral hints from the existing model notes
    const ironMatch = /iron/i.test(d.notes)
    const clayMatch = /clay/i.test(d.notes)
    if (confPct >= 90) {
      parts.push(`High RF confidence (${confPct}%) with mineralogical signature consistent with weathered stone construction (iron oxide + clay).`)
    } else if (confPct >= 70) {
      parts.push(`Moderate-to-strong RF probability (${confPct}%).`)
    } else {
      parts.push(`Lower model confidence (${confPct}%) — interpret cautiously.`)
    }
  } else {
    parts.push(`Model confidence ${confPct}%.`)
  }

  // 4. Spatial context — distance to nearest known site
  const distMatch = d.notes && d.notes.match(/(\d+)m from\s+([\w_]+):\s*(.+)/)
  if (distMatch) {
    const distM = parseInt(distMatch[1])
    const cat = distMatch[2].replace(/_/g, ' ')
    const name = distMatch[3].trim()
    if (distM < 500) {
      parts.push(`Located only ${distM}m from documented ${cat} ("${name}") — likely extension of the known site.`)
    } else if (distM < 2000) {
      parts.push(`${distM}m from nearest known ${cat} ("${name}") — within plausible cultural catchment.`)
    } else if (distM < 5000) {
      parts.push(`${distM}m from any documented site — isolated location, requires verification.`)
    } else {
      parts.push(`${distM}m from any documented archaeology — significant distance, potential new discovery.`)
    }
  }

  // 5. Terrain context
  const slopeMatch = d.notes && d.notes.match(/slope=(\d+(?:\.\d+)?)/)
  if (slopeMatch) {
    const slope = parseFloat(slopeMatch[1])
    if (slope < 5) {
      parts.push(`Sited on near-level ground — favorable for permanent habitation or cultivation.`)
    } else if (slope < 15) {
      parts.push(`Gentle slope (${Math.round(slope)}°) — consistent with hillside settlement or terraced agriculture.`)
    } else if (slope < 25) {
      parts.push(`Moderate slope (${Math.round(slope)}°) — typical for defensive sites or terraced field systems.`)
    } else if (slope < 35) {
      parts.push(`Steep terrain (${Math.round(slope)}°) — habitation unlikely without terracing; possible watchtower or refuge.`)
    } else {
      parts.push(`Very steep slope (${Math.round(slope)}°) — natural geology more likely than construction.`)
    }
  }

  // 6. Recommendation
  if (d.status === 'flagged') {
    parts.push(`Recommend prioritized ground reconnaissance and photo documentation.`)
  } else if (d.status === 'confirmed') {
    parts.push(`Add to verified site database; cross-reference with regional typology for period assignment.`)
  } else if (d.status === 'dismissed') {
    parts.push(`Dismissed — pattern attributable to natural geological process.`)
  } else if (box && box.area_m2 > 50000 && confPct > 80) {
    parts.push(`Recommend field verification — size and signal strength warrant priority survey.`)
  } else {
    parts.push(`Review imagery across multiple basemaps before commitment; check for crop-mark variation.`)
  }

  return parts.join(' ')
}

function MapFlyTo({ lat, lng, trigger }: { lat: number; lng: number; trigger: number }) {
  const map = useMap()
  useEffect(() => {
    map.flyTo([lat, lng], Math.max(map.getZoom(), 16), { duration: 0.5 })
  }, [map, lat, lng, trigger])
  return null
}

// Detect a provider "no data / not yet available" placeholder tile: near-uniform
// light-gray. Needs a CORS-clean image (Esri/ArcGIS send ACAO:*); if the canvas
// is tainted we can't read it, so we assume the tile is real.
function isPlaceholderTile(img: HTMLImageElement): boolean {
  try {
    const c = document.createElement('canvas')
    c.width = 16; c.height = 16
    const ctx = c.getContext('2d')
    if (!ctx) return false
    ctx.drawImage(img, 0, 0, 16, 16)
    const d = ctx.getImageData(0, 0, 16, 16).data
    let sum = 0, sum2 = 0, r = 0, g = 0, b = 0
    const n = d.length / 4
    for (let i = 0; i < d.length; i += 4) {
      r += d[i]; g += d[i + 1]; b += d[i + 2]
      const l = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]
      sum += l; sum2 += l * l
    }
    const mean = sum / n
    const variance = sum2 / n - mean * mean
    const mr = r / n, mg = g / n, mb = b / n
    const grayish = Math.max(mr, mg, mb) - Math.min(mr, mg, mb) < 14  // placeholder is neutral gray; desert is tan
    return grayish && mean > 175 && variance < 120  // flat + light + gray → "no data" tile
  } catch {
    return false
  }
}

// Bing/Virtual-Earth tile URLs are keyed by a quadkey rather than x/y/z.
// Exposed to URL templates as the {q} token so a single GridLayer impl serves
// both XYZ and quadkey providers.
function toQuadKey(x: number, y: number, z: number): string {
  let qk = ''
  for (let i = z; i > 0; i--) {
    let d = 0
    const mask = 1 << (i - 1)
    if ((x & mask) !== 0) d += 1
    if ((y & mask) !== 0) d += 2
    qk += d
  }
  return qk
}

// A basemap layer that, when the requested tile 404s OR is a "no data" placeholder,
// walks UP to the nearest real lower-zoom tile and stretches it to fill — so zooming
// past a provider's coverage shows the previous resolution instead of a blank/placeholder.
function createBasemapLayer(cfg: BasemapDef): L.GridLayer {
  const tmpl = cfg.url
  const minZ = cfg.minZoom ?? 0
  const Layer = L.GridLayer.extend({
    createTile(coords: L.Coords, done: (err: Error | null, tile: HTMLElement) => void) {
      const size = (this as L.GridLayer).getTileSize().x
      const tile = document.createElement('div')
      tile.style.backgroundRepeat = 'no-repeat'

      const tryLevel = (steps: number) => {
        const z = coords.z - steps
        if (z < minZ || steps > 8) { done(null, tile); return }
        const scale = 2 ** steps
        const px = Math.floor(coords.x / scale)
        const py = Math.floor(coords.y / scale)
        const url = L.Util.template(tmpl, { x: px, y: py, z, q: toQuadKey(px, py, z), s: 'a', r: '' })
        const img = new Image()
        img.crossOrigin = 'anonymous'
        img.onload = () => {
          // Reject "no data" placeholders at every level (CORS-clean providers only).
          if (isPlaceholderTile(img)) { tryLevel(steps + 1); return }
          const bg = size * scale
          const offX = (coords.x - px * scale) * size
          const offY = (coords.y - py * scale) * size
          tile.style.backgroundImage = `url("${url}")`
          tile.style.backgroundSize = `${bg}px ${bg}px`
          tile.style.backgroundPosition = `-${offX}px -${offY}px`
          done(null, tile)
        }
        img.onerror = () => tryLevel(steps + 1)
        img.src = url
      }
      tryLevel(0)
      return tile
    },
  })
  return new (Layer as new (opts: L.GridLayerOptions) => L.GridLayer)({ minZoom: 0, maxZoom: UPSCALE_MAX, attribution: cfg.attribution })
}

function BasemapSwitcher({ current, onChange }: { current: string; onChange: (id: string) => void }) {
  const map = useMap()
  const layerRef = useRef<L.GridLayer | null>(null)
  const [zoom, setZoom] = useState(map.getZoom())
  const [center, setCenter] = useState({ lat: map.getCenter().lat, lng: map.getCenter().lng })

  useEffect(() => {
    function onMove() {
      setZoom(map.getZoom())
      setCenter({ lat: map.getCenter().lat, lng: map.getCenter().lng })
    }
    map.on('moveend', onMove)
    map.on('zoomend', onMove)
    return () => { map.off('moveend', onMove); map.off('zoomend', onMove) }
  }, [map])

  useEffect(() => {
    if (layerRef.current) map.removeLayer(layerRef.current)
    const cfg = BASEMAPS[current] ?? BASEMAPS.esri_imagery
    // Fallback layer stretches the nearest real lower-zoom tile when the
    // requested tile is missing (404) or a provider "no data" placeholder.
    const layer = createBasemapLayer(cfg)
    layer.addTo(map)
    layerRef.current = layer
    return () => { if (layerRef.current) map.removeLayer(layerRef.current) }
  }, [map, current])

  const categoryOrder: Array<BasemapDef['category']> = ['satellite', 'uav', 'historical', 'archive', 'topo']
  const categoryLabels = { satellite: 'Satellite', uav: 'UAV', historical: 'Historical', archive: 'Cached', topo: 'Topo' }

  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement | null>(null)

  // Close the panel on an outside click so it behaves like a normal dropdown.
  useEffect(() => {
    if (!open) return
    function onDocClick(e: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  const activeCfg = BASEMAPS[current] ?? BASEMAPS.esri_imagery

  return (
    <div ref={rootRef} style={{
      position: 'absolute', top: 6, left: '50%', transform: 'translateX(-50%)', zIndex: 1000,
      display: 'flex', flexDirection: 'column', alignItems: 'center',
    }}>
      {/* Collapsed pill — shows only the active layer, so the bar can never overflow. */}
      <div style={{
        display: 'flex', gap: 6, alignItems: 'center', background: 'rgba(10,14,23,0.92)',
        padding: '4px 8px', borderRadius: 6, border: '1px solid rgba(255,255,255,0.1)',
      }}>
        <div style={{ fontSize: 9, color: '#52525B', fontFamily: 'monospace' }}>z{zoom}</div>
        <button onClick={() => setOpen(o => !o)}
          title="Switch basemap"
          style={{
            fontSize: 10, padding: '3px 9px', borderRadius: 4, cursor: 'pointer',
            border: '1px solid #E8A838', background: 'rgba(232,168,56,0.2)', color: '#E8A838',
            fontFamily: 'monospace', whiteSpace: 'nowrap', display: 'flex', alignItems: 'center', gap: 6,
          }}>
          <span>🛰 {activeCfg.name}</span>
          <span style={{ fontSize: 8, opacity: 0.8 }}>{open ? '▲' : '▼'}</span>
        </button>
      </div>

      {/* Expanded panel — categories stacked, buttons wrap; fixed width + scroll so it
          grows DOWN, never sideways off-screen. */}
      {open && (
        <div style={{
          marginTop: 4, background: 'rgba(10,14,23,0.97)', border: '1px solid rgba(255,255,255,0.12)',
          borderRadius: 6, padding: 8, width: 'min(440px, 92vw)', maxHeight: '70vh', overflowY: 'auto',
          boxShadow: '0 8px 24px rgba(0,0,0,0.5)',
        }}>
          {categoryOrder.map((cat) => {
            const items = Object.entries(BASEMAPS).filter(([_, b]) => b.category === cat)
            if (!items.length) return null
            return (
              <div key={cat} style={{ marginBottom: 7 }}>
                <div style={{ fontSize: 8, color: '#52525B', letterSpacing: '0.08em', fontFamily: 'monospace', marginBottom: 4, textTransform: 'uppercase' }}>{categoryLabels[cat]}</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                  {items.map(([id, cfg]) => {
                    const { available, reason } = isBasemapAvailable(cfg, zoom, center)
                    const isActive = id === current
                    return (
                      <button key={id} onClick={() => { if (available) { onChange(id); setOpen(false) } }} disabled={!available}
                        title={available ? cfg.attribution : `Unavailable: ${reason}`}
                        style={{
                          fontSize: 10, padding: '4px 8px', borderRadius: 3,
                          cursor: available ? 'pointer' : 'not-allowed',
                          border: isActive ? '1px solid #E8A838' : '1px solid rgba(255,255,255,0.08)',
                          background: isActive ? 'rgba(232,168,56,0.2)' : 'rgba(255,255,255,0.03)',
                          color: isActive ? '#E8A838' : available ? '#A1A1AA' : '#3F3F46',
                          fontFamily: 'monospace', whiteSpace: 'nowrap',
                          opacity: available ? 1 : 0.4,
                          textDecoration: available ? 'none' : 'line-through',
                        }}>
                        {cfg.name}
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

// ── Spectral / probability overlay layers ──
const HEATMAP_LAYERS: Record<string, { label: string; png: string; meta: string; legend: string[] }> = {
  rf_v7: {
    label: 'RF Probability (v7 · calibrated)',
    png: 'rf_probability_overlay_v7.png', meta: 'rf_probability_overlay_v7.json',
    legend: ['calibrated P', 'viridis dark→yellow', 'spatial-CV ROC 0.835'],
  },
  rf_v5: {
    label: 'RF Probability (v5)',
    png: 'rf_probability_overlay_v5.png', meta: 'rf_probability_overlay_v5.json',
    legend: ['low', 'purple→red→yellow', 'high site likelihood'],
  },
  rf_v4: {
    label: 'RF Probability (v4)',
    png: 'rf_probability_overlay_v4.png', meta: 'rf_probability_overlay_v4.json',
    legend: ['low', 'purple→red→yellow', 'high (662-sample model)'],
  },
  mineral: {
    label: 'Mineral (clay/calcite/gypsum)',
    png: 'spectral_mineral_overlay.png', meta: 'spectral_mineral_overlay.json',
    legend: ['R=clay', 'G=calcite', 'B=gypsum — construction glows yellow/orange'],
  },
  iron: {
    label: 'Iron + Moisture',
    png: 'spectral_iron_overlay.png', meta: 'spectral_iron_overlay.json',
    legend: ['R=hematite', 'G=goethite', 'B=H2O — habitation red, irrigation purple'],
  },
  rx: {
    label: 'RX Anomaly',
    png: 'spectral_rx_overlay.png', meta: 'spectral_rx_overlay.json',
    legend: ['low', 'brighter = spectrally unusual', 'investigate'],
  },
}

function SpectralOverlay({ enabled, opacity, layer }: { enabled: boolean; opacity: number; layer: string }) {
  const map = useMap()
  const overlayRef = useRef<L.ImageOverlay | null>(null)

  useEffect(() => {
    if (overlayRef.current) { map.removeLayer(overlayRef.current); overlayRef.current = null }
    if (!enabled) return

    const cfg = HEATMAP_LAYERS[layer] ?? HEATMAP_LAYERS.rf_v5
    fetch(`${BASE}${cfg.meta}`)
      .then(r => r.ok ? r.json() : null)
      .then(meta => {
        if (!meta) { console.warn(`Overlay ${layer} not found (not built yet?)`); return }
        const bounds = L.latLngBounds(
          [meta.bounds.south, meta.bounds.west],
          [meta.bounds.north, meta.bounds.east],
        )
        const overlay = L.imageOverlay(`${BASE}${cfg.png}`, bounds, { opacity, interactive: false })
        overlay.addTo(map)
        overlayRef.current = overlay
      })
      .catch(e => console.warn('Failed to load overlay:', e))

    return () => { if (overlayRef.current) map.removeLayer(overlayRef.current) }
  }, [map, enabled, opacity, layer])

  return null
}

// ── Click-to-add-pin handler ──
function AddPinHandler({ enabled, onAdd }: { enabled: boolean; onAdd: (lat: number, lng: number) => void }) {
  const map = useMap()
  useEffect(() => {
    if (!enabled) return
    const container = map.getContainer()
    container.style.cursor = 'crosshair'

    function onClick(e: L.LeafletMouseEvent) {
      onAdd(e.latlng.lat, e.latlng.lng)
    }
    map.on('click', onClick)
    return () => {
      map.off('click', onClick)
      container.style.cursor = ''
    }
  }, [map, enabled, onAdd])
  return null
}

// ── Draggable pin for refining detection location ──
function RefinementMarker({ detection, enabled, onMove }: {
  detection: Detection | null
  enabled: boolean
  onMove: (lat: number, lng: number) => void
}) {
  const map = useMap()
  const markerRef = useRef<L.Marker | null>(null)

  useEffect(() => {
    if (markerRef.current) { map.removeLayer(markerRef.current); markerRef.current = null }
    if (!detection || !enabled) return

    const icon = L.divIcon({
      className: 'refine-marker',
      html: `<div style="
        width:28px;height:28px;border-radius:50%;
        background:rgba(232,168,56,0.3);
        border:3px solid #E8A838;
        box-shadow:0 0 12px #E8A838,inset 0 0 8px rgba(232,168,56,0.6);
        cursor:grab;
      "><div style="position:absolute;top:50%;left:50%;width:4px;height:4px;background:#E8A838;border-radius:50%;transform:translate(-50%,-50%);"></div></div>`,
      iconSize: [28, 28], iconAnchor: [14, 14],
    })

    const marker = L.marker([detection.lat, detection.lng], { icon, draggable: true })
    marker.addTo(map)
    marker.on('dragend', () => {
      const p = marker.getLatLng()
      onMove(p.lat, p.lng)
    })
    markerRef.current = marker

    return () => { if (markerRef.current) map.removeLayer(markerRef.current) }
  }, [map, detection?.id, detection?.lat, detection?.lng, enabled, onMove])

  return null
}

// ── Editable bounding box: drag 4 corners to resize, center to move ──
function BoxEditor({ detection, enabled, onChange }: {
  detection: Detection | null
  enabled: boolean
  onChange: (bounds: { north: number; south: number; east: number; west: number }) => void
}) {
  const map = useMap()
  const groupRef = useRef<L.LayerGroup | null>(null)

  useEffect(() => {
    if (groupRef.current) { map.removeLayer(groupRef.current); groupRef.current = null }
    if (!enabled || !detection?.flagged_bbox) return

    const b = detection.flagged_bbox
    const s = { north: b.north, south: b.south, east: b.east, west: b.west }
    const group = L.layerGroup().addTo(map)

    const rect = L.rectangle([[s.south, s.west], [s.north, s.east]], {
      color: '#22C55E', weight: 2, fillColor: '#22C55E', fillOpacity: 0.12, dashArray: '5 4',
    })
    group.addLayer(rect)

    const cornerIcon = L.divIcon({
      className: 'box-handle',
      html: '<div style="width:14px;height:14px;background:#22C55E;border:2px solid #0A0E17;border-radius:3px;box-shadow:0 0 6px #22C55E;cursor:grab;"></div>',
      iconSize: [14, 14], iconAnchor: [7, 7],
    })
    const moveIcon = L.divIcon({
      className: 'box-move',
      html: '<div style="width:20px;height:20px;background:rgba(34,197,94,0.35);border:2px solid #22C55E;border-radius:50%;cursor:move;box-shadow:0 0 8px #22C55E;"></div>',
      iconSize: [20, 20], iconAnchor: [10, 10],
    })

    const nw = L.marker([s.north, s.west], { icon: cornerIcon, draggable: true }).addTo(group)
    const ne = L.marker([s.north, s.east], { icon: cornerIcon, draggable: true }).addTo(group)
    const sw = L.marker([s.south, s.west], { icon: cornerIcon, draggable: true }).addTo(group)
    const se = L.marker([s.south, s.east], { icon: cornerIcon, draggable: true }).addTo(group)
    const center = L.marker([(s.north + s.south) / 2, (s.east + s.west) / 2], { icon: moveIcon, draggable: true }).addTo(group)

    // Refresh all handles + rect, optionally skipping the one being dragged.
    const refresh = (skip?: L.Marker) => {
      rect.setBounds([[s.south, s.west], [s.north, s.east]])
      if (skip !== nw) nw.setLatLng([s.north, s.west])
      if (skip !== ne) ne.setLatLng([s.north, s.east])
      if (skip !== sw) sw.setLatLng([s.south, s.west])
      if (skip !== se) se.setLatLng([s.south, s.east])
      if (skip !== center) center.setLatLng([(s.north + s.south) / 2, (s.east + s.west) / 2])
    }
    const commit = () => { refresh(); onChange({ ...s }) }
    const EPS = 1e-5

    nw.on('drag', e => { const p = (e.target as L.Marker).getLatLng(); s.north = Math.max(p.lat, s.south + EPS); s.west = Math.min(p.lng, s.east - EPS); refresh(nw) })
    ne.on('drag', e => { const p = (e.target as L.Marker).getLatLng(); s.north = Math.max(p.lat, s.south + EPS); s.east = Math.max(p.lng, s.west + EPS); refresh(ne) })
    sw.on('drag', e => { const p = (e.target as L.Marker).getLatLng(); s.south = Math.min(p.lat, s.north - EPS); s.west = Math.min(p.lng, s.east - EPS); refresh(sw) })
    se.on('drag', e => { const p = (e.target as L.Marker).getLatLng(); s.south = Math.min(p.lat, s.north - EPS); s.east = Math.max(p.lng, s.west + EPS); refresh(se) })

    let start: { lat: number; lng: number; n: number; s: number; e: number; w: number } | null = null
    center.on('dragstart', e => { const p = (e.target as L.Marker).getLatLng(); start = { lat: p.lat, lng: p.lng, n: s.north, s: s.south, e: s.east, w: s.west } })
    center.on('drag', e => {
      if (!start) return
      const p = (e.target as L.Marker).getLatLng()
      const dLat = p.lat - start.lat, dLng = p.lng - start.lng
      s.north = start.n + dLat; s.south = start.s + dLat; s.east = start.e + dLng; s.west = start.w + dLng
      refresh(center)
    })
    ;[nw, ne, sw, se, center].forEach(m => m.on('dragend', commit))

    groupRef.current = group
    return () => { if (groupRef.current) map.removeLayer(groupRef.current) }
  }, [map, enabled, detection?.id, detection?.flagged_bbox, onChange])

  return null
}

// ── Haversine distance in meters ──
function haversineMeters(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const R = 6371000
  const p = Math.PI / 180
  const a = 0.5 - Math.cos((lat2 - lat1) * p) / 2
    + Math.cos(lat1 * p) * Math.cos(lat2 * p) * (1 - Math.cos((lng2 - lng1) * p)) / 2
  return 2 * R * Math.asin(Math.sqrt(a))
}

// ── Measuring tool: click points, shows running distance ──
function MeasureTool({ enabled, onClear }: { enabled: boolean; onClear: () => void }) {
  const map = useMap()
  const pointsRef = useRef<L.LatLng[]>([])
  const layerGroupRef = useRef<L.LayerGroup | null>(null)

  useEffect(() => {
    if (!layerGroupRef.current) {
      layerGroupRef.current = L.layerGroup().addTo(map)
    }
    const group = layerGroupRef.current

    if (!enabled) {
      group.clearLayers()
      pointsRef.current = []
      return
    }

    function redraw() {
      group.clearLayers()
      const pts = pointsRef.current
      if (pts.length === 0) return
      let total = 0
      pts.forEach((pt, i) => {
        L.circleMarker(pt, { radius: 5, color: '#E8A838', fillColor: '#E8A838', fillOpacity: 1, weight: 2 }).addTo(group)
        if (i > 0) {
          const segDist = haversineMeters(pts[i-1].lat, pts[i-1].lng, pt.lat, pt.lng)
          total += segDist
          L.polyline([pts[i-1], pt], { color: '#E8A838', weight: 2, dashArray: '4,4' }).addTo(group)
          const mid = L.latLng((pts[i-1].lat + pt.lat) / 2, (pts[i-1].lng + pt.lng) / 2)
          L.marker(mid, {
            icon: L.divIcon({
              className: 'measure-label',
              html: `<div style="background:rgba(10,14,23,0.95);color:#E8A838;padding:2px 6px;border-radius:3px;font-size:11px;font-family:monospace;border:1px solid #E8A838;white-space:nowrap;">${segDist < 1000 ? Math.round(segDist) + 'm' : (segDist/1000).toFixed(2) + 'km'}</div>`,
              iconSize: [0, 0], iconAnchor: [0, 0],
            }),
          }).addTo(group)
        }
      })
      if (pts.length > 1) {
        L.marker(pts[pts.length - 1], {
          icon: L.divIcon({
            className: 'measure-total',
            html: `<div style="background:#E8A838;color:#0A0E17;padding:4px 8px;border-radius:4px;font-size:12px;font-weight:700;font-family:monospace;white-space:nowrap;margin-top:12px;">Total: ${total < 1000 ? Math.round(total) + 'm' : (total/1000).toFixed(2) + 'km'}</div>`,
            iconSize: [0, 0], iconAnchor: [-8, -16],
          }),
        }).addTo(group)
      }
    }

    function onClick(e: L.LeafletMouseEvent) {
      pointsRef.current = [...pointsRef.current, e.latlng]
      redraw()
    }

    function onContextMenu() {
      pointsRef.current = []
      redraw()
      onClear()
    }

    map.on('click', onClick)
    map.on('contextmenu', onContextMenu)
    return () => {
      map.off('click', onClick)
      map.off('contextmenu', onContextMenu)
    }
  }, [map, enabled, onClear])

  return null
}

// ── Flagged-cell box overlay for detections ──
// Draws a rectangle wrapping ONLY the 60m RF cells the model flagged (grid-snapped).
function FlaggedBoxes({ detections, selectedId, visible, editingId, categoryConfig, statusConfig }: {
  detections: Detection[]
  selectedId: string | null
  visible: boolean
  editingId: string | null
  categoryConfig: Record<string, { icon: string; color: string; bg: string; label: string }>
  statusConfig: Record<string, { label: string; color: string; bg: string }>
}) {
  const map = useMap()
  const layerRef = useRef<L.LayerGroup | null>(null)

  useEffect(() => {
    if (layerRef.current) { map.removeLayer(layerRef.current); layerRef.current = null }
    if (!visible) return

    const group = L.layerGroup()

    detections.forEach(d => {
      const b = d.flagged_bbox
      if (!b) return
      if (d.id === editingId) return  // the editable overlay handles this one

      const cat = categoryConfig[d.category] ?? categoryConfig.unknown
      const st = statusConfig[d.status] ?? statusConfig.pending
      const isSelected = d.id === selectedId

      // Color by status; fall back to category color if pending
      const baseColor = d.status === 'pending' ? cat.color : st.color
      const fillOpacity = isSelected ? 0.3 : d.status === 'confirmed' ? 0.2 : d.status === 'flagged' ? 0.16 : 0.08
      const weight = isSelected ? 3 : 1.5

      const rect = L.rectangle(
        [[b.south, b.west], [b.north, b.east]],
        { color: baseColor, fillColor: baseColor, fillOpacity, weight, opacity: 0.9 },
      )

      rect.bindTooltip(
        `${d.id} · ${b.n_cells} flagged cell${b.n_cells === 1 ? '' : 's'} (${b.cell_size_m}m)<br/>` +
        `${Math.round(b.width_m)}×${Math.round(b.height_m)}m · peak P=${b.max_probability.toFixed(2)}`,
        { sticky: true, direction: 'top' }
      )

      group.addLayer(rect)
    })

    group.addTo(map)
    layerRef.current = group
    return () => { if (layerRef.current) map.removeLayer(layerRef.current) }
  }, [map, detections, selectedId, visible, editingId, categoryConfig, statusConfig])

  return null
}

// ── Marker cluster wrapper using leaflet.markercluster ──
function ClusteredMarkers({ detections, selectedId, onSelect, categoryConfig, statusConfig }: {
  detections: Detection[]
  selectedId: string | null
  onSelect: (id: string) => void
  categoryConfig: Record<string, { icon: string; color: string; bg: string; label: string }>
  statusConfig: Record<string, { label: string; color: string; bg: string }>
}) {
  const map = useMap()
  const clusterRef = useRef<L.MarkerClusterGroup | null>(null)

  useEffect(() => {
    if (clusterRef.current) {
      map.removeLayer(clusterRef.current)
    }
    const mcg = L.markerClusterGroup({
      chunkedLoading: true,
      maxClusterRadius: 50,
      spiderfyOnEveryZoom: true,
    })

    detections.forEach(d => {
      const cat = categoryConfig[d.category] ?? categoryConfig.unknown
      const st = statusConfig[d.status] ?? statusConfig.pending
      const isSelected = d.id === selectedId
      const pct = Math.round(d.confidence * 100)
      const size = isSelected ? 14 : 8
      const fillColor = d.status === 'pending' ? cat.color : st.color
      const borderColor = isSelected ? '#F5F5F5' : cat.color

      const icon = L.divIcon({
        className: 'hajar-marker',
        html: `<div style="
          width:${size}px;height:${size}px;
          border-radius:50%;
          background:${fillColor};
          border:${isSelected ? 3 : 1.5}px solid ${borderColor};
          box-shadow: 0 0 ${isSelected ? 6 : 2}px ${fillColor}88;
          opacity:${isSelected ? 1 : 0.85};
        "></div>`,
        iconSize: [size, size],
        iconAnchor: [size / 2, size / 2],
      })

      const marker = L.marker([d.lat, d.lng], { icon })
      marker.bindPopup(`
        <div style="font-family:monospace;font-size:11px;line-height:1.6">
          <strong>${d.label}</strong><br/>
          ${d.region} · ${pct}% · ${statusConfig[d.status]?.label ?? 'PENDING'}<br/>
          ${d.lat.toFixed(5)}N, ${d.lng.toFixed(5)}E · ${d.elevation_m}m
        </div>
      `)
      marker.on('click', () => onSelect(d.id))
      mcg.addLayer(marker)
    })

    map.addLayer(mcg)
    clusterRef.current = mcg

    return () => {
      if (clusterRef.current) {
        map.removeLayer(clusterRef.current)
      }
    }
  }, [map, detections, selectedId, onSelect, categoryConfig, statusConfig])

  return null
}

// ── Training-sites GeoJSON overlay layer ──
function TrainingSitesLayer({ visible, categoryConfig }: {
  visible: boolean
  categoryConfig: Record<string, { icon: string; color: string; bg: string; label: string }>
}) {
  const [data, setData] = useState<GeoJSON.FeatureCollection | null>(null)
  const map = useMap()

  useEffect(() => {
    fetch(`${BASE}training_sites.geojson`)
      .then(r => r.json())
      .then(setData)
      .catch(() => setData(null))
  }, [])

  if (!visible || !data) return null

  return (
    <GeoJSON
      key={JSON.stringify(data.features.length)}
      data={data}
      pointToLayer={(feature, latlng) => {
        const cat = categoryConfig[feature.properties.category] ?? categoryConfig.unknown
        return L.circleMarker(latlng, {
          radius: 4,
          color: cat.color,
          fillColor: cat.color,
          fillOpacity: 0.6,
          weight: 1,
        })
      }}
      onEachFeature={(feature, layer) => {
        const p = feature.properties
        layer.bindTooltip(`${p.name} [${p.category} · ${p.country}]`, { direction: 'top', offset: [0, -6] })
      }}
    />
  )
}

function StatCard({ label, value, color, subtitle }: { label: string; value: string | number; color: string; subtitle?: string }) {
  return (
    <div style={{ flex: 1, padding: '12px 16px', textAlign: 'center' }}>
      <div style={{ fontSize: 22, fontWeight: 700, color, fontFamily: 'monospace' }}>{value}</div>
      <div style={{ fontSize: 9, color: '#71717A', letterSpacing: '0.1em', marginTop: 2 }}>{label}</div>
      {subtitle ? <div style={{ fontSize: 10, color: '#52525B', marginTop: 4 }}>{subtitle}</div> : null}
    </div>
  )
}

function ReviewQueueCard({ title, count, color, subtitle, onClick, disabled }: { title: string; count: number; color: string; subtitle: string; onClick: () => void; disabled: boolean }) {
  return (
    <button onClick={onClick} disabled={disabled} style={{ flex: 1, textAlign: 'left', padding: '12px 14px', borderRadius: 8, border: `1px solid ${disabled ? 'rgba(255,255,255,0.06)' : `${color}33`}`, background: disabled ? 'rgba(255,255,255,0.02)' : `${color}10`, color: disabled ? '#52525B' : '#E4E4E7', cursor: disabled ? 'default' : 'pointer' }}>
      <div style={{ fontSize: 11, color: disabled ? '#52525B' : color, letterSpacing: '0.08em', fontWeight: 700 }}>{title}</div>
      <div style={{ fontSize: 24, fontWeight: 700, fontFamily: 'monospace', marginTop: 4 }}>{count}</div>
      <div style={{ fontSize: 11, color: '#71717A', marginTop: 4 }}>{subtitle}</div>
    </button>
  )
}

export default function App() {
  const [detections, setDetections] = useState<Detection[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [filterCategory, setFilterCategory] = useState('all')
  const [filterStatus, setFilterStatus] = useState('all')
  const [sortBy, setSortBy] = useState('confidence')
  const [showExport, setShowExport] = useState(false)
  const [dataSource, setDataSource] = useState('loading...')
  const [query, setQuery] = useState('')
  const [showOnlyUnreviewed, setShowOnlyUnreviewed] = useState(false)
  const [autosaveState, setAutosaveState] = useState('idle')
  const [showImport, setShowImport] = useState(false)
  const [banner, setBanner] = useState('')
  const [showTrainingSites, setShowTrainingSites] = useState(false)
  const [basemapId, setBasemapId] = useState('esri_imagery')
  const [measureMode, setMeasureMode] = useState(false)
  const [refineMode, setRefineMode] = useState(false)
  const [editBoxMode, setEditBoxMode] = useState(false)
  const [addPinMode, setAddPinMode] = useState(false)
  const [showBoxes, setShowBoxes] = useState(true)
  const [refiningId, setRefiningId] = useState<string | null>(null)
  const [refineError, setRefineError] = useState<string | null>(null)
  const [showHeatmap, setShowHeatmap] = useState(false)
  const [heatmapOpacity, setHeatmapOpacity] = useState(0.6)
  const [heatmapLayer, setHeatmapLayer] = useState('rf_v5')
  const [flyTrigger, setFlyTrigger] = useState(0)

  const addUserPin = useCallback((lat: number, lng: number) => {
    setDetections(prev => {
      const userPins = prev.filter(d => d.id.startsWith('USER-'))
      const nextNum = userPins.length + 1
      const newDet: Detection = {
        id: `USER-${String(nextNum).padStart(4, '0')}`,
        chip_id: `user_${lat.toFixed(4)}_${lng.toFixed(4)}`,
        lat: Math.round(lat * 1000000) / 1000000,
        lng: Math.round(lng * 1000000) / 1000000,
        confidence: 1.0,
        category: 'unknown',
        label: `User-added candidate`,
        region: lat > 25.8 ? 'RAK Foothills' : 'Hajar Mountains',
        elevation_m: 0,
        area_sq_m: 0,
        imagery_date: new Date().toISOString().slice(0, 7),
        thumbnail: null,
        annotated_chip_url: null,
        raw_chip_url: null,
        bbox_pixels: [],
        cluster_id: 0,
        notes: `Manually added by analyst at (${lat.toFixed(5)}, ${lng.toFixed(5)})`,
        status: 'confirmed',
        review_notes: '',
        reviewed_at: new Date().toISOString(),
        reviewer_decision_reason: 'analyst-identified site',
      }
      const next = [newDet, ...prev]
      setSelectedId(newDet.id)
      setFlyTrigger(t => t + 1)
      return next
    })
  }, [])
  const selectAndFly = useCallback((id: string) => {
    setSelectedId(id)
    setFlyTrigger(t => t + 1)
  }, [])
  const fileInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let cancelled = false
    async function loadData() {
      const params = new URLSearchParams(window.location.search)
      const dataset = params.get('dataset') || 'mountain'
      const datasetUrls: Record<string, string> = {
        mountain: `${BASE}candidates_mountain.json`,
        submerged: `${BASE}candidates_submerged.json`,
        all: `${BASE}rf_candidates.json`,
        musandam: `${BASE}candidates_musandam.json`,
      }
      const candidates = [
        datasetUrls[dataset] || datasetUrls.mountain,
        `${BASE}rf_candidates.json`,
        `${BASE}classifier_review.json`,
        `${BASE}dashboard_data.json`,
        `${BASE}demo_data.json`,
        './dashboard_data.json',
        './data/detections/dashboard_data.json',
      ]
      for (const url of candidates) {
        try {
          const res = await fetch(url)
          if (!res.ok) continue
          const json = await res.json()
          if (!cancelled && Array.isArray(json) && json.length) {
            const normalized = json.map(normalizeDetection)
            const saved = localStorage.getItem(STORAGE_KEY)
            const savedDetections = saved ? JSON.parse(saved)?.detections : null
            const merged = mergeReviewState(normalized, savedDetections)
            setDetections(merged)
            setSelectedId(merged[0]?.id ?? null)
            setDataSource(url.includes('demo') ? 'demo (80 synthetic detections)' : url)
            return
          }
        } catch { /* try next */ }
      }
      if (!cancelled) setDataSource('no data found')
    }
    loadData()
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (!detections.length) return
    const timer = setTimeout(() => {
      try {
        setAutosaveState('saving')
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ saved_at: new Date().toISOString(), detections }))
        setAutosaveState('saved')
      } catch { setAutosaveState('error') }
    }, 250)
    return () => clearTimeout(timer)
  }, [detections])

  useEffect(() => {
    if (!banner) return
    const timer = setTimeout(() => setBanner(''), 2500)
    return () => clearTimeout(timer)
  }, [banner])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return [...detections]
      .filter(d => filterCategory === 'all' || d.category === filterCategory)
      .filter(d => filterStatus === 'all' || d.status === filterStatus)
      .filter(d => !showOnlyUnreviewed || d.status === 'pending')
      .filter(d => {
        if (!q) return true
        return [d.id, d.label, d.region, d.category, d.review_notes, d.notes, d.chip_id]
          .filter(Boolean)
          .some(v => String(v).toLowerCase().includes(q))
      })
      .sort((a, b) => {
        if (sortBy === 'region') return a.region.localeCompare(b.region)
        if (sortBy === 'reviewed') return (b.reviewed_at ?? '').localeCompare(a.reviewed_at ?? '')
        if (sortBy === 'area') return b.area_sq_m - a.area_sq_m
        if (sortBy === 'attention') return Number(getDecisionCompleteness(b).needsAttention) - Number(getDecisionCompleteness(a).needsAttention)
        return b.confidence - a.confidence
      })
  }, [detections, filterCategory, filterStatus, sortBy, query, showOnlyUnreviewed])

  const selected = detections.find(d => d.id === selectedId) ?? filtered[0] ?? null

  useEffect(() => {
    if (!selected && filtered[0]) setSelectedId(filtered[0].id)
  }, [selected, filtered])

  const stats = useMemo(() => {
    const pending = detections.filter(d => d.status === 'pending').length
    const confirmed = detections.filter(d => d.status === 'confirmed').length
    const dismissed = detections.filter(d => d.status === 'dismissed').length
    const flagged = detections.filter(d => d.status === 'flagged').length
    const reviewed = confirmed + dismissed + flagged
    const completionPct = detections.length ? Math.round((reviewed / detections.length) * 100) : 0
    const needsAttention = detections.filter(d => getDecisionCompleteness(d).needsAttention).length
    return { total: detections.length, pending, confirmed, dismissed, flagged, reviewed, completionPct, needsAttention }
  }, [detections])

  const nextPending = useMemo(() => filtered.find(d => d.status === 'pending') ?? null, [filtered])
  const attentionQueue = useMemo(() => filtered.filter(d => getDecisionCompleteness(d).needsAttention), [filtered])

  const updateDetection = useCallback((id: string, patch: Partial<Detection>) => {
    setDetections(prev => prev.map(d => d.id === id ? { ...d, ...patch } : d))
  }, [])

  // Send the reviewer's edited notes to the Claude proxy for professional rewrite.
  const refineNotes = useCallback(async (d: Detection) => {
    setRefineError(null)
    setRefiningId(d.id)
    try {
      const res = await fetch(`${import.meta.env.VITE_REFINE_ENDPOINT || '/api/refine-notes'}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          notes: d.review_notes,
          context: {
            id: d.id, lat: d.lat, lng: d.lng, confidence: d.confidence,
            flagged_bbox: d.flagged_bbox,
            nearest_site: (d as Detection & { nearest_site?: unknown }).nearest_site,
          },
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      updateDetection(d.id, { review_notes: data.refined })
    } catch (err) {
      setRefineError(err instanceof Error ? err.message : 'Refine failed — is refine-server running?')
    } finally {
      setRefiningId(null)
    }
  }, [updateDetection])

  // Persist a human-refined bounding box (resize/move). Recomputes size + marks refined.
  const onBoxChange = useCallback((id: string, b: { north: number; south: number; east: number; west: number }) => {
    setDetections(prev => prev.map(d => {
      if (d.id !== id) return d
      const midLat = (b.north + b.south) / 2
      const height_m = Math.round((b.north - b.south) * 111320)
      const width_m = Math.round((b.east - b.west) * 111320 * Math.cos(midLat * Math.PI / 180))
      const prevBox = d.flagged_bbox
      return {
        ...d,
        flagged_bbox: {
          north: +b.north.toFixed(6), south: +b.south.toFixed(6),
          east: +b.east.toFixed(6), west: +b.west.toFixed(6),
          width_m, height_m,
          n_cells: prevBox?.n_cells ?? 0,
          cell_size_m: prevBox?.cell_size_m ?? 60,
          area_m2: Math.round(width_m * height_m),
          max_probability: prevBox?.max_probability ?? d.confidence,
          refined: true,
          source: 'human',
        },
      }
    }))
  }, [])

  const updateStatus = useCallback((id: string, status: Detection['status']) => {
    // Don't auto-fill the rationale — the human must choose it. Don't auto-advance
    // either: stay on the item so the required fields get filled before moving on.
    setDetections(prev => prev.map(d => d.id === id ? {
      ...d,
      status,
      reviewed_at: status === 'pending' ? null : new Date().toISOString(),
      reviewer_decision_reason: status === 'pending' ? '' : d.reviewer_decision_reason,
    } : d))
  }, [])

  const currentIndex = selected ? filtered.findIndex(d => d.id === selected.id) : -1
  const selectedCompleteness = getDecisionCompleteness(selected)
  // Hard gate: no export while any reviewed item is missing required fields.
  const exportBlocked = stats.needsAttention > 0
  const exportBlockedMsg = `${stats.needsAttention} reviewed item${stats.needsAttention === 1 ? '' : 's'} missing required fields — complete them to export`

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!selected) return
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes((document.activeElement as HTMLElement)?.tagName)) return
      if (e.key === 'c' || e.key === 'C') updateStatus(selected.id, 'confirmed')
      if (e.key === 'f' || e.key === 'F') updateStatus(selected.id, 'flagged')
      if (e.key === 'x' || e.key === 'X') updateStatus(selected.id, 'dismissed')
      if (e.key === 'n' || e.key === 'N') { if (nextPending) selectAndFly(nextPending.id) }
      if (e.key === 'ArrowDown' && currentIndex >= 0 && filtered[currentIndex + 1]) selectAndFly(filtered[currentIndex + 1].id)
      if (e.key === 'ArrowUp' && currentIndex > 0) selectAndFly(filtered[currentIndex - 1].id)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [filtered, selected, currentIndex, nextPending, updateStatus])

  const reviewedManifest = useMemo(() => JSON.stringify({
    exported_at: new Date().toISOString(),
    data_source: dataSource,
    total: detections.length,
    summary: stats,
    detections,
  }, null, 2), [detections, dataSource, stats])

  const confirmedGeoJSON = useMemo(() => JSON.stringify({
    type: 'FeatureCollection',
    features: detections.filter(d => d.status === 'confirmed').map(d => {
      const ring = boxPolygon(d)
      return {
        type: 'Feature',
        // Polygon (the box extent) when available, else fall back to the point.
        geometry: ring ? { type: 'Polygon', coordinates: ring } : { type: 'Point', coordinates: [d.lng, d.lat] },
        properties: {
          id: d.id, chip_id: d.chip_id, label: d.label, category: d.category, tier: d.tier ?? null,
          confidence: d.confidence, region: d.region, elevation_m: d.elevation_m,
          center: [d.lng, d.lat], box_refined: !!d.flagged_bbox?.refined, box_source: d.flagged_bbox?.source ?? null,
          review_notes: d.review_notes, reviewed_at: d.reviewed_at,
        },
      }
    }),
  }, null, 2), [detections])

  const flaggedGeoJSON = useMemo(() => JSON.stringify({
    type: 'FeatureCollection',
    features: detections.filter(d => d.status === 'flagged').map(d => {
      const ring = boxPolygon(d)
      return {
        type: 'Feature',
        geometry: ring ? { type: 'Polygon', coordinates: ring } : { type: 'Point', coordinates: [d.lng, d.lat] },
        properties: { id: d.id, label: d.label, category: d.category, tier: d.tier ?? null, confidence: d.confidence, center: [d.lng, d.lat], box_refined: !!d.flagged_bbox?.refined, review_notes: d.review_notes },
      }
    }),
  }, null, 2), [detections])

  const csvExport = useMemo(() => exportCsv(detections), [detections])

  const handleImportFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    try {
      const text = await file.text()
      const parsed = JSON.parse(text)
      const incoming = Array.isArray(parsed) ? parsed : parsed.detections
      if (!Array.isArray(incoming) || !incoming.length) throw new Error('No detections array found')
      const merged = mergeReviewState(detections.map(normalizeDetection), incoming.map(normalizeDetection))
      setDetections(merged)
      setSelectedId(merged[0]?.id ?? null)
      setShowImport(false)
      setBanner(`Imported review state from ${file.name}`)
    } catch { setBanner('Import failed — expected reviewed JSON') }
    finally { event.target.value = '' }
  }

  const resetLocalReviews = () => {
    localStorage.removeItem(STORAGE_KEY)
    setDetections(prev => prev.map(d => normalizeDetection({ ...d, status: 'pending', review_notes: '', reviewed_at: null, reviewer_decision_reason: '' })))
    setBanner('Local review state cleared')
  }

  const mapCenter: [number, number] = useMemo(() => {
    if (!detections.length) return [25.2, 56.1]
    const avgLat = detections.reduce((s, d) => s + d.lat, 0) / detections.length
    const avgLng = detections.reduce((s, d) => s + d.lng, 0) / detections.length
    return [avgLat, avgLng]
  }, [detections])

  // suppress unused ref warning
  void fileInputRef

  return (
    <div style={{ minHeight: '100vh', background: '#0A0E17', color: '#D4D4D8', fontFamily: "'DM Sans', 'Segoe UI', system-ui, sans-serif" }}>
      {/* Header */}
      <div style={{ background: 'linear-gradient(180deg, #111827 0%, #0A0E17 100%)', borderBottom: '1px solid rgba(255,255,255,0.06)', padding: '14px 24px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <div style={{ width: 36, height: 36, borderRadius: 8, background: 'linear-gradient(135deg, #E8A838 0%, #D97706 100%)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>{'\u{1F3D4}'}</div>
          <div>
            <div style={{ fontSize: 16, fontWeight: 700, color: '#F5F5F5', letterSpacing: '-0.01em' }}>HAJAR HERITAGE SURVEYOR</div>
            <div style={{ fontSize: 11, color: '#71717A', letterSpacing: '0.05em' }}>ANALYST REVIEW UI · {dataSource} · AUTOSAVE: {autosaveState.toUpperCase()}</div>
          </div>
        </div>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
          <div style={{ display: 'flex', gap: 4, background: 'rgba(255,255,255,0.04)', padding: 3, borderRadius: 6, border: '1px solid rgba(255,255,255,0.06)' }}>
            {[
              { id: 'mountain', label: '⛰ Mountain' },
              { id: 'submerged', label: '🌊 Submerged' },
              { id: 'all', label: 'All' },
            ].map(d => {
              const params = new URLSearchParams(window.location.search)
              const current = params.get('dataset') || 'mountain'
              const active = current === d.id
              return (
                <button key={d.id} onClick={() => {
                  const url = new URL(window.location.href)
                  url.searchParams.set('dataset', d.id)
                  window.location.href = url.toString()
                }} style={{
                  padding: '4px 10px', fontSize: 11, borderRadius: 4, cursor: 'pointer',
                  border: 'none', background: active ? 'rgba(232,168,56,0.2)' : 'transparent',
                  color: active ? '#E8A838' : '#A1A1AA', fontWeight: active ? 600 : 400,
                }}>{d.label}</button>
              )
            })}
          </div>
          <button onClick={() => nextPending && selectAndFly(nextPending.id)} style={{ padding: '7px 12px', background: 'rgba(255,255,255,0.05)', color: nextPending ? '#F5F5F5' : '#52525B', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, fontSize: 12, cursor: nextPending ? 'pointer' : 'default' }}>NEXT PENDING</button>
          <button onClick={() => setShowImport(true)} style={{ padding: '7px 12px', background: 'rgba(255,255,255,0.05)', color: '#A1A1AA', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, fontSize: 12, cursor: 'pointer' }}>IMPORT</button>
          <button onClick={() => !exportBlocked && downloadText(`reviewed_detections_${Date.now()}.json`, reviewedManifest)} disabled={exportBlocked} title={exportBlocked ? exportBlockedMsg : 'Quick download — saves immediately'} style={{ padding: '7px 14px', background: exportBlocked ? 'rgba(255,255,255,0.06)' : '#22C55E', color: exportBlocked ? '#52525B' : '#0A0E17', border: 'none', borderRadius: 6, fontSize: 12, fontWeight: 700, cursor: exportBlocked ? 'not-allowed' : 'pointer' }}>↓ DOWNLOAD</button>
          <button onClick={() => setShowExport(!showExport)} style={{ padding: '7px 16px', background: '#E8A838', color: '#0A0E17', border: 'none', borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>EXPORT →</button>
        </div>
      </div>

      {banner ? <div style={{ padding: '10px 24px', background: 'rgba(232,168,56,0.08)', color: '#E8A838', borderBottom: '1px solid rgba(232,168,56,0.12)', fontSize: 12 }}>{banner}</div> : null}

      {/* Stats bar */}
      <div style={{ display: 'flex', gap: 1, padding: '0 24px', background: 'rgba(255,255,255,0.02)', borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
        <StatCard label="TOTAL" value={stats.total} color="#A1A1AA" />
        <StatCard label="PENDING" value={stats.pending} color="#FFB547" />
        <StatCard label="CONFIRMED" value={stats.confirmed} color="#4ADE80" />
        <StatCard label="DISMISSED" value={stats.dismissed} color="#F87171" />
        <StatCard label="FLAGGED" value={stats.flagged} color="#A78BFA" />
        <StatCard label="ATTN" value={stats.needsAttention} color="#FACC15" subtitle="reviewed, incomplete" />
        <StatCard label="PROGRESS" value={`${stats.completionPct}%`} color="#60A5FA" subtitle={`${stats.reviewed}/${stats.total} reviewed`} />
      </div>

      {/* Main layout */}
      <div style={{ display: 'flex', height: 'calc(100vh - 130px)' }}>
        {/* Left sidebar */}
        <div style={{ width: 430, borderRight: '1px solid rgba(255,255,255,0.06)', display: 'flex', flexDirection: 'column' }}>
          <div style={{ padding: '12px 16px', borderBottom: '1px solid rgba(255,255,255,0.04)', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ display: 'flex', gap: 8 }}>
              <ReviewQueueCard title="NEXT PENDING" count={stats.pending} color="#FFB547" subtitle={nextPending ? `Jump to ${nextPending.id}` : 'Queue is clear'} onClick={() => nextPending && selectAndFly(nextPending.id)} disabled={!nextPending} />
              <ReviewQueueCard title="INCOMPLETE" count={stats.needsAttention} color="#FACC15" subtitle={attentionQueue[0] ? `Start with ${attentionQueue[0].id}` : 'No gaps'} onClick={() => attentionQueue[0] && selectAndFly(attentionQueue[0].id)} disabled={!attentionQueue.length} />
            </div>
            <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search id, region, label, notes..." style={{ width: '100%', background: 'rgba(255,255,255,0.04)', color: '#E4E4E7', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 5, padding: '8px 10px', fontSize: 12, boxSizing: 'border-box' }} />
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <select value={filterCategory} onChange={e => setFilterCategory(e.target.value)} style={{ background: 'rgba(255,255,255,0.04)', color: '#A1A1AA', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 5, padding: '6px 10px', fontSize: 11, flex: 1 }}>
                <option value="all">All Types</option>
                {Object.entries(CATEGORY_CONFIG).filter(([k]) => k !== 'unknown').map(([key, cfg]) => <option key={key} value={key}>{cfg.label}</option>)}
              </select>
              <select value={filterStatus} onChange={e => setFilterStatus(e.target.value)} style={{ background: 'rgba(255,255,255,0.04)', color: '#A1A1AA', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 5, padding: '6px 10px', fontSize: 11, flex: 1 }}>
                <option value="all">All Status</option>
                <option value="pending">Pending</option>
                <option value="confirmed">Confirmed</option>
                <option value="dismissed">Dismissed</option>
                <option value="flagged">Flagged</option>
              </select>
              <select value={sortBy} onChange={e => setSortBy(e.target.value)} style={{ background: 'rgba(255,255,255,0.04)', color: '#A1A1AA', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 5, padding: '6px 10px', fontSize: 11 }}>
                <option value="confidence">Confidence ↓</option>
                <option value="attention">Needs attention ↓</option>
                <option value="region">Region A-Z</option>
                <option value="reviewed">Recently Reviewed</option>
                <option value="area">Area ↓</option>
              </select>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11, color: '#A1A1AA' }}>
                <input type="checkbox" checked={showOnlyUnreviewed} onChange={e => setShowOnlyUnreviewed(e.target.checked)} />
                pending only
              </label>
            </div>
          </div>

          <div style={{ padding: '8px 16px', borderBottom: '1px solid rgba(255,255,255,0.04)', fontSize: 11, color: '#71717A', display: 'flex', justifyContent: 'space-between' }}>
            <span>Showing {filtered.length} of {detections.length}{selected ? ` · ${currentIndex + 1}/${filtered.length}` : ''}</span>
          </div>

          <div style={{ flex: 1, overflowY: 'auto', padding: 8, minHeight: 0 }}>
            {filtered.map(d => {
              const cat = CATEGORY_CONFIG[d.category] ?? CATEGORY_CONFIG.unknown
              const st = STATUS_CONFIG[d.status] ?? STATUS_CONFIG.pending
              const completeness = getDecisionCompleteness(d)
              const isSelected = selected?.id === d.id
              const pct = Math.round(d.confidence * 100)
              return (
                <div key={d.id} onClick={() => selectAndFly(d.id)} style={{ padding: 10, marginBottom: 3, borderRadius: 6, cursor: 'pointer', background: isSelected ? 'rgba(232,168,56,0.08)' : 'rgba(255,255,255,0.02)', border: isSelected ? '1px solid rgba(232,168,56,0.3)' : '1px solid transparent' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 3 }}>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center', minWidth: 0 }}>
                      <span style={{ fontSize: 13 }}>{cat.icon}</span>
                      <span style={{ fontSize: 12, fontWeight: 600, color: '#E5E5E5', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{d.label}</span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                      <span style={{ fontSize: 10, color: pct > 80 ? '#4ADE80' : pct > 60 ? '#FACC15' : '#F87171', fontFamily: 'monospace' }}>{pct}%</span>
                      <span style={{ fontSize: 8, fontWeight: 600, color: st.color, background: st.bg, padding: '2px 6px', borderRadius: 3, letterSpacing: '0.05em' }}>{st.label}</span>
                    </div>
                  </div>
                  <div style={{ fontSize: 9, color: '#52525B', fontFamily: 'monospace' }}>{d.id} · {d.lat.toFixed(4)}N {d.lng.toFixed(4)}E</div>
                </div>
              )
            })}
          </div>

          {/* Review controls — pinned at bottom of sidebar */}
          {selected && (
            <div style={{ borderTop: '1px solid rgba(255,255,255,0.1)', padding: '12px 14px', background: 'rgba(10,14,23,0.98)', flexShrink: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <span style={{ fontSize: 12, fontWeight: 700, color: '#F5F5F5', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }}>{selected.id} · {Math.round(selected.confidence * 100)}%</span>
                <span style={{ fontSize: 8, fontWeight: 600, color: (STATUS_CONFIG[selected.status] ?? STATUS_CONFIG.pending).color, background: (STATUS_CONFIG[selected.status] ?? STATUS_CONFIG.pending).bg, padding: '2px 6px', borderRadius: 3 }}>{(STATUS_CONFIG[selected.status] ?? STATUS_CONFIG.pending).label}</span>
              </div>
              <div style={{ fontSize: 10, color: '#71717A', marginBottom: 8, lineHeight: 1.4, maxHeight: 36, overflow: 'hidden' }}>{selected.notes}</div>
              {selected.flagged_bbox && (
                <div style={{ display: 'flex', gap: 8, marginBottom: 8, fontSize: 10, color: '#A1A1AA', flexWrap: 'wrap' }}>
                  {selected.flagged_bbox.refined ? (
                    <span style={{ background: 'rgba(34,197,94,0.18)', color: '#22C55E', padding: '2px 8px', borderRadius: 3, fontWeight: 600 }}>✎ human-refined box</span>
                  ) : (
                    <span style={{ background: 'rgba(96,165,250,0.15)', color: '#60A5FA', padding: '2px 8px', borderRadius: 3, fontWeight: 600 }}>{selected.flagged_bbox.n_cells} flagged cell{selected.flagged_bbox.n_cells === 1 ? '' : 's'}</span>
                  )}
                  <span><strong style={{ color: '#E4E4E7' }}>{Math.round(selected.flagged_bbox.width_m)}×{Math.round(selected.flagged_bbox.height_m)}</strong>m</span>
                  <span><strong style={{ color: '#E4E4E7' }}>{(selected.flagged_bbox.area_m2 / 1000).toFixed(1)}k</strong> m²</span>
                  {!selected.flagged_bbox.refined && <span>peak P <strong style={{ color: '#E4E4E7' }}>{selected.flagged_bbox.max_probability.toFixed(2)}</strong></span>}
                </div>
              )}
              {/* Confidence tier — the dataset quality grade for this point */}
              <div style={{ display: 'flex', gap: 4, marginBottom: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <span style={{ fontSize: 9, color: '#52525B', marginRight: 2 }}>TIER</span>
                {(Object.keys(TIERS) as Tier[]).map(t => {
                  const active = selected.tier === t
                  const cfg = TIERS[t]
                  return (
                    <button key={t} onClick={() => updateDetection(selected.id, { tier: active ? undefined : t })} title={cfg.hint}
                      style={{ padding: '3px 7px', borderRadius: 4, border: '1px solid ' + (active ? cfg.color : 'rgba(255,255,255,0.1)'), background: active ? cfg.color + '28' : 'rgba(255,255,255,0.03)', color: active ? cfg.color : '#71717A', fontSize: 9, fontWeight: active ? 700 : 500, cursor: 'pointer', fontFamily: 'monospace' }}>
                      {t}
                    </button>
                  )
                })}
                {selected.tier && <span style={{ fontSize: 9, color: TIERS[selected.tier].color }}>{TIERS[selected.tier].label}</span>}
              </div>
              <div style={{ display: 'flex', gap: 5, marginBottom: 8 }}>
                <button onClick={() => updateStatus(selected.id, 'confirmed')} style={{ flex: 1, padding: '9px 0', background: selected.status === 'confirmed' ? '#166534' : 'rgba(74,222,128,0.08)', color: '#4ADE80', border: '1px solid rgba(74,222,128,0.2)', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>{'✓'} CONFIRM</button>
                <button onClick={() => updateStatus(selected.id, 'flagged')} style={{ flex: 1, padding: '9px 0', background: selected.status === 'flagged' ? '#4C1D95' : 'rgba(167,139,250,0.08)', color: '#A78BFA', border: '1px solid rgba(167,139,250,0.2)', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>{'⚑'} FLAG</button>
                <button onClick={() => updateStatus(selected.id, 'dismissed')} style={{ flex: 1, padding: '9px 0', background: selected.status === 'dismissed' ? '#7F1D1D' : 'rgba(248,113,113,0.08)', color: '#F87171', border: '1px solid rgba(248,113,113,0.2)', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: 'pointer' }}>{'✕'} DISMISS</button>
                {selected.status !== 'pending' && <button onClick={() => updateStatus(selected.id, 'pending')} style={{ padding: '9px 8px', background: 'rgba(255,255,255,0.04)', color: '#71717A', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, fontSize: 10, cursor: 'pointer' }}>{'↺'}</button>}
              </div>
              {/* Required-steps checklist — every reviewed point must carry max data */}
              {selected.status !== 'pending' && selectedCompleteness.required.length > 0 && (
                <div style={{ marginBottom: 8, padding: '6px 8px', borderRadius: 6,
                  background: selectedCompleteness.complete ? 'rgba(34,197,94,0.08)' : 'rgba(250,204,21,0.08)',
                  border: '1px solid ' + (selectedCompleteness.complete ? 'rgba(34,197,94,0.25)' : 'rgba(250,204,21,0.3)') }}>
                  <div style={{ fontSize: 9, fontWeight: 700, letterSpacing: '0.06em', marginBottom: 4, color: selectedCompleteness.complete ? '#4ADE80' : '#FACC15' }}>
                    {selectedCompleteness.complete ? '✓ ALL REQUIRED STEPS DONE' : '⚠ REQUIRED TO FINALIZE'}
                  </div>
                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                    {selectedCompleteness.required.map(r => (
                      <span key={r.key} style={{ fontSize: 10, color: r.done ? '#4ADE80' : '#F87171', fontWeight: r.done ? 500 : 700 }}>{r.done ? '✓' : '○'} {r.label}</span>
                    ))}
                  </div>
                </div>
              )}
              {/* Feature type — required to confirm */}
              {(selected.status === 'confirmed' || selected.status === 'flagged') && (
                <div style={{ marginBottom: 8 }}>
                  <div style={{ fontSize: 9, color: '#71717A', letterSpacing: '0.08em', marginBottom: 4, fontWeight: 600 }}>FEATURE TYPE {selected.status === 'confirmed' ? '(required)' : '(optional)'}</div>
                  <div style={{ display: 'flex', gap: 3, flexWrap: 'wrap' }}>
                    {Object.entries(CATEGORY_CONFIG).filter(([k]) => k !== 'unknown').map(([key, cfg]) => (
                      <button key={key} onClick={() => updateDetection(selected.id, { category: selected.category === key ? 'unknown' : key })} style={{
                        padding: '3px 8px', borderRadius: 999, cursor: 'pointer',
                        border: `1px solid ${selected.category === key ? cfg.color : 'rgba(255,255,255,0.08)'}`,
                        background: selected.category === key ? cfg.bg : 'rgba(255,255,255,0.04)',
                        color: selected.category === key ? cfg.color : '#71717A',
                        fontSize: 9, fontWeight: selected.category === key ? 600 : 400,
                      }}>{cfg.icon} {cfg.label}</button>
                    ))}
                  </div>
                </div>
              )}
              <div style={{ display: 'flex', gap: 3, flexWrap: 'wrap', marginBottom: 8 }}>
                {(DECISION_REASON_OPTIONS[selected.status] ?? DECISION_REASON_OPTIONS.confirmed ?? []).map(reason => (
                  <button key={reason} onClick={() => updateDetection(selected.id, { reviewer_decision_reason: reason })} style={{ padding: '3px 7px', borderRadius: 999, border: '1px solid rgba(255,255,255,0.08)', background: selected.reviewer_decision_reason === reason ? 'rgba(232,168,56,0.2)' : 'rgba(255,255,255,0.04)', color: selected.reviewer_decision_reason === reason ? '#E8A838' : '#52525B', fontSize: 9, cursor: 'pointer' }}>{reason}</button>
                ))}
              </div>
              <div style={{ position: 'relative' }}>
                <textarea value={selected.review_notes || ''} onChange={e => updateDetection(selected.id, { review_notes: e.target.value })} placeholder={(selected.status === 'confirmed' || selected.status === 'flagged') ? 'Notes (required)...' : 'Notes (optional)...'} style={{ width: '100%', height: 64, background: 'rgba(0,0,0,0.3)', border: '1px solid rgba(255,255,255,0.06)', borderRadius: 4, color: '#D4D4D8', padding: '6px 10px', paddingRight: 96, fontSize: 11, lineHeight: 1.4, resize: 'vertical', fontFamily: 'inherit', boxSizing: 'border-box' }} />
                {(() => {
                  const notes = (selected.review_notes || '').trim()
                  // Human edits = there's text that isn't just the unedited template suggestion.
                  const hasHumanEdits = notes !== '' && notes !== suggestNotes(selected).trim()
                  const busy = refiningId === selected.id
                  if (hasHumanEdits) {
                    return (
                      <button onClick={() => refineNotes(selected)} disabled={busy}
                        title="Rewrite your edits into professional, accurate prose (Claude) — preserves your facts, invents nothing"
                        style={{ position: 'absolute', right: 6, top: 6, padding: '4px 8px', fontSize: 10, fontWeight: 600, borderRadius: 4, cursor: busy ? 'wait' : 'pointer', border: '1px solid rgba(96,165,250,0.5)', background: 'rgba(96,165,250,0.18)', color: '#60A5FA', opacity: busy ? 0.6 : 1 }}>
                        {busy ? '… refining' : '♻ Refine/Rephrase'}
                      </button>
                    )
                  }
                  return (
                    <button onClick={() => updateDetection(selected.id, { review_notes: suggestNotes(selected) })}
                      title="Generate suggested notes from detection metadata — edit afterwards, then Refine"
                      style={{ position: 'absolute', right: 6, top: 6, padding: '4px 8px', fontSize: 10, fontWeight: 600, borderRadius: 4, cursor: 'pointer', border: '1px solid rgba(167,139,250,0.4)', background: 'rgba(167,139,250,0.15)', color: '#A78BFA' }}>✨ Suggest</button>
                  )
                })()}
              </div>
              {refineError && refiningId === null && (
                <div style={{ fontSize: 9, color: '#F87171', marginTop: 4 }}>{refineError}</div>
              )}
            </div>
          )}
        </div>

        {/* Right panel — map fills space, review controls overlay at bottom */}
        <div style={{ flex: 1, position: 'relative' }}>
          {/* Full-height map */}
          {detections.length > 0 && (
            <MapContainer center={mapCenter} zoom={10} maxZoom={UPSCALE_MAX} style={{ height: '100%', width: '100%', background: '#0A0E17' }} zoomControl={false}>
              <BasemapSwitcher current={basemapId} onChange={setBasemapId} />
              <ClusteredMarkers
                detections={filtered}
                selectedId={selected?.id ?? null}
                onSelect={setSelectedId}
                categoryConfig={CATEGORY_CONFIG}
                statusConfig={STATUS_CONFIG}
              />
              <TrainingSitesLayer
                visible={showTrainingSites}
                categoryConfig={CATEGORY_CONFIG}
              />
              <FlaggedBoxes
                detections={filtered}
                selectedId={selected?.id ?? null}
                visible={showBoxes}
                editingId={editBoxMode ? (selected?.id ?? null) : null}
                categoryConfig={CATEGORY_CONFIG}
                statusConfig={STATUS_CONFIG}
              />
              <BoxEditor detection={editBoxMode ? selected : null} enabled={editBoxMode}
                onChange={(b) => selected && onBoxChange(selected.id, b)} />
              {selected && !refineMode && !editBoxMode && <MapFlyTo lat={selected.lat} lng={selected.lng} trigger={flyTrigger} />}
              <MeasureTool enabled={measureMode} onClear={() => {}} />
              <RefinementMarker detection={refineMode ? selected : null} enabled={refineMode}
                onMove={(lat, lng) => selected && updateDetection(selected.id, { lat, lng })} />
              <AddPinHandler enabled={addPinMode} onAdd={addUserPin} />
              <SpectralOverlay enabled={showHeatmap} opacity={heatmapOpacity} layer={heatmapLayer} />
            </MapContainer>
          )}

          {/* Map overlays — legend + training sites toggle */}
          <div style={{ position: 'absolute', left: 16, bottom: 16, zIndex: 1000, display: 'flex', gap: 6, flexWrap: 'wrap', flexDirection: 'column', alignItems: 'flex-start' }}>
            <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
            {Object.entries(CATEGORY_CONFIG).filter(([k]) => k !== 'unknown').map(([key, cfg]) => (
              <span key={key} style={{ fontSize: 8, color: cfg.color, background: 'rgba(10,14,23,0.9)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 999, padding: '3px 6px' }}>{cfg.icon} {cfg.label}</span>
            ))}
            </div>
            <label style={{ fontSize: 10, color: '#A1A1AA', display: 'flex', alignItems: 'center', gap: 6, background: 'rgba(10,14,23,0.9)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '4px 8px', cursor: 'pointer', userSelect: 'none' }}>
              <input type="checkbox" checked={showTrainingSites} onChange={e => setShowTrainingSites(e.target.checked)} style={{ accentColor: '#E8A838' }} />
              Training sites (376)
            </label>
          </div>

          {/* Coordinate display + flagged-tile preview */}
          {selected && (
            <div style={{ position: 'absolute', right: 16, top: 40, zIndex: 1000, background: 'rgba(10,14,23,0.92)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: '8px 10px', fontSize: 10, color: '#A1A1AA', fontFamily: 'monospace', display: 'flex', flexDirection: 'column', gap: 6, alignItems: 'flex-end' }}>
              <div style={{ textAlign: 'right' }}>
                {selected.lat.toFixed(6)}N, {selected.lng.toFixed(6)}E<br />
                {selected.chip_id || '—'} · cluster {selected.cluster_id ?? '—'}
              </div>
              {(selected.thumbnail || selected.raw_chip_url) ? (
                <a href={`${BASE}${selected.raw_chip_url || selected.thumbnail}`} target="_blank" rel="noreferrer"
                  title="Actual imagery the scanner flagged — click to open full size">
                  <img src={`${BASE}${selected.thumbnail || selected.raw_chip_url}`} alt={`Flagged tile ${selected.id}`}
                    onError={e => { e.currentTarget.style.display = 'none' }}
                    style={{ width: 200, height: 200, objectFit: 'cover', borderRadius: 6, border: '1px solid rgba(96,165,250,0.5)', display: 'block' }} />
                </a>
              ) : (
                <div style={{ width: 200, height: 60, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', border: '1px dashed rgba(255,255,255,0.15)', borderRadius: 6, color: '#52525B', fontSize: 9 }}>
                  no cached tile for this spot
                </div>
              )}
              {selected.thumbnail && (selected as Detection & { chip_zoom?: number }).chip_zoom != null && (
                <div style={{ fontSize: 8, color: '#60A5FA' }}>
                  z{(selected as Detection & { chip_zoom?: number }).chip_zoom} · ~{(selected as Detection & { chip_ground_m?: number }).chip_ground_m ?? 180}m across · ⊕ pin
                </div>
              )}
            </div>
          )}

          {/* Map tools toolbar — bottom right (out of basemap switcher's way) */}
          <div style={{ position: 'absolute', right: 16, bottom: 36, zIndex: 1000, display: 'flex', gap: 6, flexDirection: 'column', alignItems: 'flex-end' }}>
            <button onClick={() => { setMeasureMode(!measureMode); if (!measureMode) setRefineMode(false) }} title="Click points to measure distance. Right-click to clear." style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: 'pointer',
              border: '1px solid ' + (measureMode ? '#E8A838' : 'rgba(255,255,255,0.15)'),
              background: measureMode ? 'rgba(232,168,56,0.2)' : 'rgba(10,14,23,0.9)',
              color: measureMode ? '#E8A838' : '#A1A1AA',
              fontFamily: 'monospace',
            }}>📏 {measureMode ? 'Measuring' : 'Measure'}</button>
            <button onClick={() => { setRefineMode(!refineMode); if (!refineMode) { setMeasureMode(false); setEditBoxMode(false) } }} disabled={!selected} title="Drag the pin to the actual feature location" style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: selected ? 'pointer' : 'default',
              border: '1px solid ' + (refineMode ? '#22C55E' : 'rgba(255,255,255,0.15)'),
              background: refineMode ? 'rgba(34,197,94,0.2)' : 'rgba(10,14,23,0.9)',
              color: !selected ? '#52525B' : refineMode ? '#22C55E' : '#A1A1AA',
              fontFamily: 'monospace', opacity: selected ? 1 : 0.5,
            }}>🎯 {refineMode ? 'Drag pin' : 'Refine pin'}</button>
            <button onClick={() => { setEditBoxMode(!editBoxMode); if (!editBoxMode) { setMeasureMode(false); setRefineMode(false); if (!showBoxes) setShowBoxes(true) } }} disabled={!selected || !selected.flagged_bbox} title="Drag the box corners to resize, center to move — sets the true feature extent" style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: (selected && selected.flagged_bbox) ? 'pointer' : 'default',
              border: '1px solid ' + (editBoxMode ? '#22C55E' : 'rgba(255,255,255,0.15)'),
              background: editBoxMode ? 'rgba(34,197,94,0.2)' : 'rgba(10,14,23,0.9)',
              color: !(selected && selected.flagged_bbox) ? '#52525B' : editBoxMode ? '#22C55E' : '#A1A1AA',
              fontFamily: 'monospace', opacity: (selected && selected.flagged_bbox) ? 1 : 0.5,
            }}>⛶ {editBoxMode ? 'Editing box' : 'Edit box'}</button>
            <button onClick={() => setShowBoxes(!showBoxes)} title="Toggle flagged-cell boxes on/off" style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: 'pointer',
              border: '1px solid ' + (showBoxes ? '#60A5FA' : 'rgba(255,255,255,0.15)'),
              background: showBoxes ? 'rgba(96,165,250,0.2)' : 'rgba(10,14,23,0.9)',
              color: showBoxes ? '#60A5FA' : '#A1A1AA',
              fontFamily: 'monospace',
            }}>▭ {showBoxes ? 'Flag boxes' : 'Boxes off'}</button>
            <button onClick={() => { setAddPinMode(!addPinMode); if (!addPinMode) { setMeasureMode(false); setRefineMode(false) } }} title="Click anywhere on the map to add a pin you discovered" style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: 'pointer',
              border: '1px solid ' + (addPinMode ? '#F87171' : 'rgba(255,255,255,0.15)'),
              background: addPinMode ? 'rgba(248,113,113,0.2)' : 'rgba(10,14,23,0.9)',
              color: addPinMode ? '#F87171' : '#A1A1AA',
              fontFamily: 'monospace',
            }}>📍 {addPinMode ? 'Click map' : 'Add pin'}</button>
            <button onClick={() => setShowHeatmap(!showHeatmap)} title="RF probability heatmap — purple to yellow = low to high archaeological likelihood" style={{
              padding: '6px 10px', fontSize: 11, fontWeight: 600, borderRadius: 6, cursor: 'pointer',
              border: '1px solid ' + (showHeatmap ? '#F59E0B' : 'rgba(255,255,255,0.15)'),
              background: showHeatmap ? 'rgba(245,158,11,0.2)' : 'rgba(10,14,23,0.9)',
              color: showHeatmap ? '#F59E0B' : '#A1A1AA',
              fontFamily: 'monospace',
            }}>🔥 {showHeatmap ? `Heat ${Math.round(heatmapOpacity*100)}%` : 'Heatmap'}</button>
            {showHeatmap && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4, alignItems: 'flex-end' }}>
                <select value={heatmapLayer} onChange={e => setHeatmapLayer(e.target.value)}
                  style={{ fontSize: 10, padding: '4px 6px', borderRadius: 4, background: 'rgba(10,14,23,0.95)', color: '#F59E0B', border: '1px solid rgba(245,158,11,0.4)', fontFamily: 'monospace', maxWidth: 200 }}>
                  {Object.entries(HEATMAP_LAYERS).map(([k, cfg]) => (
                    <option key={k} value={k} style={{ background: '#0A0E17' }}>{cfg.label}</option>
                  ))}
                </select>
                <input type="range" min="10" max="90" value={heatmapOpacity * 100}
                  onChange={e => setHeatmapOpacity(parseInt(e.target.value) / 100)}
                  title="Overlay opacity"
                  style={{ width: 140, accentColor: '#F59E0B' }} />
                <div style={{ fontSize: 8, color: '#71717A', fontFamily: 'monospace', background: 'rgba(10,14,23,0.9)', padding: '3px 6px', borderRadius: 4, maxWidth: 200, textAlign: 'right', lineHeight: 1.4 }}>
                  {(HEATMAP_LAYERS[heatmapLayer] ?? HEATMAP_LAYERS.rf_v5).legend.join(' · ')}
                </div>
              </div>
            )}
          </div>

          {/* Review panel — nothing here, moved to left sidebar */}
        </div>
      </div>

      {/* Export modal */}
      {showExport && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 2000 }} onClick={() => setShowExport(false)}>
          <div onClick={e => e.stopPropagation()} style={{ background: '#1A1F2E', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 12, padding: 24, width: 820, maxHeight: '80vh', overflow: 'auto' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
              <div style={{ fontSize: 16, fontWeight: 700, color: '#F5F5F5' }}>Export Reviewed Analyst Outputs</div>
              <button onClick={() => setShowExport(false)} style={{ background: 'transparent', border: '1px solid rgba(255,255,255,0.1)', color: '#A1A1AA', borderRadius: 6, padding: '4px 10px', fontSize: 12, cursor: 'pointer' }}>✕ Close</button>
            </div>
            <div style={{ fontSize: 12, color: '#71717A', marginBottom: 16 }}>Full manifest + GIS exports + CSV for confirmed and flagged detections.</div>
            {stats.needsAttention > 0 && (
              <div style={{ marginBottom: 16, padding: '10px 14px', background: 'rgba(250,204,21,0.08)', border: '1px solid rgba(250,204,21,0.18)', borderRadius: 8, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <div>
                  <div style={{ fontSize: 12, fontWeight: 600, color: '#FACC15' }}>⚠ {stats.needsAttention} reviewed detection{stats.needsAttention > 1 ? 's' : ''} missing required fields</div>
                  <div style={{ fontSize: 11, color: '#A1A1AA', marginTop: 2 }}>Export is blocked until every reviewed point has its required steps filled.</div>
                </div>
                <button onClick={() => { attentionQueue[0] && selectAndFly(attentionQueue[0].id); setShowExport(false) }} style={{ padding: '6px 12px', background: 'rgba(250,204,21,0.14)', color: '#FACC15', border: '1px solid rgba(250,204,21,0.25)', borderRadius: 6, fontSize: 11, fontWeight: 600, cursor: attentionQueue.length ? 'pointer' : 'default', whiteSpace: 'nowrap' }}>Fix first →</button>
              </div>
            )}
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 16 }}>
              <button onClick={() => !exportBlocked && downloadText('reviewed_detections.json', reviewedManifest)} disabled={exportBlocked} title={exportBlocked ? exportBlockedMsg : ''} style={{ padding: '8px 14px', background: exportBlocked ? 'rgba(255,255,255,0.06)' : '#E8A838', color: exportBlocked ? '#52525B' : '#0A0E17', border: 'none', borderRadius: 6, fontSize: 12, fontWeight: 600, cursor: exportBlocked ? 'not-allowed' : 'pointer' }}>Download reviewed JSON</button>
              <button onClick={() => !exportBlocked && downloadText('confirmed_sites.geojson', confirmedGeoJSON, 'application/geo+json')} disabled={exportBlocked} title={exportBlocked ? exportBlockedMsg : ''} style={{ padding: '8px 14px', background: 'rgba(74,222,128,0.14)', color: exportBlocked ? '#52525B' : '#4ADE80', border: '1px solid rgba(74,222,128,0.2)', borderRadius: 6, fontSize: 12, cursor: exportBlocked ? 'not-allowed' : 'pointer', opacity: exportBlocked ? 0.5 : 1 }}>Confirmed GeoJSON</button>
              <button onClick={() => !exportBlocked && downloadText('survey_queue.geojson', flaggedGeoJSON, 'application/geo+json')} disabled={exportBlocked} title={exportBlocked ? exportBlockedMsg : ''} style={{ padding: '8px 14px', background: 'rgba(167,139,250,0.14)', color: exportBlocked ? '#52525B' : '#A78BFA', border: '1px solid rgba(167,139,250,0.2)', borderRadius: 6, fontSize: 12, cursor: exportBlocked ? 'not-allowed' : 'pointer', opacity: exportBlocked ? 0.5 : 1 }}>Survey queue GeoJSON</button>
              <button onClick={() => !exportBlocked && downloadText('reviewed_detections.csv', csvExport, 'text/csv')} disabled={exportBlocked} title={exportBlocked ? exportBlockedMsg : ''} style={{ padding: '8px 14px', background: 'rgba(96,165,250,0.14)', color: exportBlocked ? '#52525B' : '#60A5FA', border: '1px solid rgba(96,165,250,0.2)', borderRadius: 6, fontSize: 12, cursor: exportBlocked ? 'not-allowed' : 'pointer', opacity: exportBlocked ? 0.5 : 1 }}>CSV</button>
              <button onClick={resetLocalReviews} style={{ padding: '8px 14px', background: 'rgba(248,113,113,0.14)', color: '#F87171', border: '1px solid rgba(248,113,113,0.2)', borderRadius: 6, fontSize: 12, cursor: 'pointer' }}>Clear local reviews</button>
            </div>
            <div style={{ fontSize: 11, color: '#A1A1AA', marginBottom: 12 }}>Reviewed: {stats.reviewed}/{stats.total} · Incomplete: {stats.needsAttention}</div>
            <pre style={{ background: 'rgba(0,0,0,0.4)', padding: 16, borderRadius: 8, fontSize: 11, color: '#A1A1AA', overflow: 'auto', maxHeight: 400, fontFamily: 'monospace', lineHeight: 1.5, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{reviewedManifest}</pre>
          </div>
        </div>
      )}

      {/* Import modal */}
      {showImport && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 2001 }} onClick={() => setShowImport(false)}>
          <div onClick={e => e.stopPropagation()} style={{ background: '#1A1F2E', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 12, padding: 24, width: 520 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: '#F5F5F5', marginBottom: 8 }}>Import reviewed state</div>
            <div style={{ fontSize: 12, color: '#71717A', marginBottom: 16 }}>Load a previously exported reviewed JSON file and merge statuses/notes back.</div>
            <input type="file" accept="application/json,.json" onChange={handleImportFile} style={{ width: '100%', marginBottom: 16, color: '#A1A1AA' }} />
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button onClick={() => setShowImport(false)} style={{ padding: '8px 16px', background: 'rgba(255,255,255,0.06)', color: '#A1A1AA', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 6, fontSize: 12, cursor: 'pointer' }}>Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
